"""Rimette in un database Neo4j vuoto un backup fatto con backup_grafo.py.

Un archivio che nessuno sa riaprire non e' un backup: questo script e' la
seconda meta' dell'altro, e viaggia dentro la cartella del backup.

Come ritrova le relazioni: il backup identifica i nodi con l'`elementId` del
database di origine, che nel database nuovo non esiste piu'. Allora i nodi
entrano con quell'id in `_eid`, sotto l'etichetta temporanea `_Copia` e con un
indice sopra; le relazioni ci si agganciano; alla fine etichetta e proprieta'
spariscono. E' lo stesso meccanismo di aws/neo4j-copia-da-aura.py, che ha gia'
portato dentro l'intero grafo una volta.

L'ordine non e' negoziabile: prima i vincoli (cosi' i duplicati si fermano
subito), poi i dati, e gli indici full-text e vettoriali per ultimi, a dati
fermi - costruirli prima significa ricostruirli a ogni scrittura.

    python ripristina_grafo.py --da . --uri bolt://localhost:7687 \
        --utente neo4j --password ****

Non scrive su un database che contiene gia' qualcosa, a meno di --forza. Il
default non e' il .env di nessuno: l'indirizzo va scritto a mano, perche' il
.env di questo progetto punta alla produzione.
"""
import argparse
import base64
import gzip
import hashlib
import json
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

from neo4j import GraphDatabase
from neo4j.time import Date, DateTime, Duration, Time

LOTTO = 1000             # nodi o relazioni per transazione
LOTTO_VETTORI = 200      # ~800 KB di numeri per transazione


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def ri_valore(v):
    """L'inverso di valore() in backup_grafo.py."""
    if isinstance(v, list):
        return [ri_valore(x) for x in v]
    if not isinstance(v, dict) or "_t" not in v:
        return v
    t = v["_t"]
    if t == "bytes":
        return base64.b64decode(v["v"])
    if t == "Date":
        return Date.from_iso_format(v["v"])
    if t in ("DateTime", "LocalDateTime"):
        return DateTime.from_iso_format(v["v"])
    if t in ("Time", "LocalTime"):
        return Time.from_iso_format(v["v"])
    if t == "Duration":
        return Duration.from_iso_format(v["v"])
    if t == "Point":
        # srid non si assegna a mano: lo fissa la sottoclasse giusta.
        from neo4j.spatial import CartesianPoint, WGS84Point
        classe = WGS84Point if v["srid"] in (4326, 4979) else CartesianPoint
        return classe(tuple(v["v"]))
    raise TypeError(f"tipo non riconosciuto nel backup: {t}")


def impronta(percorso):
    h = hashlib.sha256()
    with percorso.open("rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


def etichette_cypher(etichette):
    return "".join(f":`{e}`" for e in etichette)


def a_lotti(iterabile, quanti):
    lotto = []
    for x in iterabile:
        lotto.append(x)
        if len(lotto) >= quanti:
            yield lotto
            lotto = []
    if lotto:
        yield lotto


def righe_gz(percorso):
    with gzip.open(percorso, "rt", encoding="utf-8") as f:
        for riga in f:
            if riga.strip():
                yield json.loads(riga)


def crea_schema(s, istruzione):
    """CREATE ... IF NOT EXISTS, cosi' rilanciare non e' un errore."""
    istr = istruzione.rstrip().rstrip(";")
    for parola in ("CONSTRAINT", "INDEX"):
        if " IF NOT EXISTS" not in istr and f"{parola} `" in istr:
            testa, coda = istr.split(" FOR ", 1)
            istr = f"{testa} IF NOT EXISTS FOR {coda}"
            break
    s.run(istr).consume()


def carica_nodi(cartella):
    """I nodi si raggruppano per combinazione di etichette: le etichette
    entrano nel testo della query, e una query per gruppo vale per migliaia di
    nodi."""
    per_gruppo = defaultdict(list)
    totale = 0
    for r in righe_gz(cartella / "nodi.jsonl.gz"):
        per_gruppo[tuple(r["e"])].append(r)
        totale += 1
        # Non si tiene tutto in memoria: appena un gruppo e' pieno, si scrive.
        if len(per_gruppo[tuple(r["e"])]) >= LOTTO:
            yield tuple(r["e"]), per_gruppo.pop(tuple(r["e"]))
    for et, righe in per_gruppo.items():
        yield et, righe


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--da", default=".", help="la cartella del backup")
    p.add_argument("--uri", required=True, help="es. bolt://localhost:7687")
    p.add_argument("--utente", default="neo4j")
    p.add_argument("--password", required=True)
    p.add_argument("--database", default="neo4j")
    p.add_argument("--forza", action="store_true",
                   help="scrivi anche in un database che contiene gia' dei nodi")
    p.add_argument("--salta-impronte", action="store_true",
                   help="non ricontrollare gli sha256 (il .f32 e' grande)")
    p.add_argument("--senza-vettori", action="store_true",
                   help="non ricaricare gli embedding (si rifanno con 07_embeddings.py)")
    a = p.parse_args()

    cartella = Path(a.da).resolve()
    man = json.loads((cartella / "manifesto.json").read_text(encoding="utf-8"))
    schema = json.loads((cartella / "schema.json").read_text(encoding="utf-8"))
    log(f"backup del {man['quando']}, da {man['origine']['uri']}")
    log(f"   {man['nel_backup']['nodi']:,} nodi, {man['nel_backup']['archi']:,} archi, "
        f"{man['nel_backup']['vettori']:,} vettori")
    if not man.get("completo"):
        log("ATTENZIONE: il manifesto dice che questo backup e' incompleto")

    if not a.salta_impronte:
        log("controllo le impronte")
        for nome, atteso in man["file"].items():
            f = cartella / nome
            if f.exists() and impronta(f) != atteso["sha256"]:
                log(f"   {nome}: IMPRONTA DIVERSA - il file e' cambiato o e' rotto")
                sys.exit(1)
        log("   tutte giuste")

    log(f"destinazione: {a.uri} / {a.database}")
    drv = GraphDatabase.driver(a.uri, auth=(a.utente, a.password))
    drv.verify_connectivity()
    with drv.session(database=a.database) as s:
        presenti = s.run("MATCH (n) RETURN count(n) AS q").single()["q"]
    if presenti and not a.forza:
        log(f"il database contiene gia' {presenti:,} nodi: mi fermo. "
            "Usa --forza se vuoi scriverci sopra.")
        sys.exit(1)

    inizio = time.time()

    log("--- vincoli ---")
    with drv.session(database=a.database) as s:
        for v in schema["vincoli"]:
            crea_schema(s, v)
        s.run("CREATE INDEX copia_eid IF NOT EXISTS FOR (n:_Copia) ON (n._eid)").consume()
        s.run("CALL db.awaitIndexes(600)").consume()
    log(f"   {len(schema['vincoli'])} vincoli, piu' l'indice temporaneo su _eid")

    log("--- nodi ---")
    fatti = 0
    with drv.session(database=a.database) as s:
        for etichette, righe in carica_nodi(cartella):
            et = etichette_cypher(etichette)
            s.run(f"UNWIND $r AS x CREATE (n:_Copia{et}) "
                  "SET n = x.p SET n._eid = x.eid",
                  r=[{"eid": x["eid"],
                      "p": {k: ri_valore(v) for k, v in x["p"].items()}}
                     for x in righe]).consume()
            fatti += len(righe)
            if fatti % (LOTTO * 20) == 0:
                log(f"   {fatti:,} nodi")
    log(f"   {fatti:,} nodi caricati")

    if not a.senza_vettori and (cartella / "vettori.f32").exists():
        log("--- vettori ---")
        messi = 0
        with (cartella / "vettori.f32").open("rb") as bin_, \
                drv.session(database=a.database) as s:
            for lotto in a_lotti(righe_gz(cartella / "vettori-indice.jsonl.gz"),
                                 LOTTO_VETTORI):
                righe = []
                for v in lotto:
                    bin_.seek(v["off"])
                    numeri = struct.unpack(f"<{v['n']}f", bin_.read(v["n"] * 4))
                    righe.append({"eid": v["eid"], "v": list(numeri)})
                s.run("UNWIND $r AS x MATCH (n:_Copia {_eid: x.eid}) "
                      "SET n.embedding = x.v", r=righe).consume()
                messi += len(righe)
                if messi % (LOTTO_VETTORI * 50) == 0:
                    log(f"   {messi:,} vettori")
        log(f"   {messi:,} vettori rimessi")
    else:
        log("--- vettori: saltati (si rifanno con src/07_embeddings.py) ---")

    log("--- archi ---")
    per_tipo = defaultdict(list)
    messi = 0
    with drv.session(database=a.database) as s:
        def scarica(tipo, righe):
            s.run(f"UNWIND $r AS x MATCH (a:_Copia {{_eid: x.da}}), "
                  f"(b:_Copia {{_eid: x.a}}) CREATE (a)-[y:`{tipo}`]->(b) SET y = x.p",
                  r=righe).consume()

        for r in righe_gz(cartella / "archi.jsonl.gz"):
            per_tipo[r["t"]].append({"da": r["da"], "a": r["a"],
                                     "p": {k: ri_valore(v) for k, v in r["p"].items()}})
            if len(per_tipo[r["t"]]) >= LOTTO:
                scarica(r["t"], per_tipo.pop(r["t"]))
                messi += LOTTO
                if messi % (LOTTO * 20) == 0:
                    log(f"   {messi:,} archi")
        for tipo, righe in per_tipo.items():
            scarica(tipo, righe)
            messi += len(righe)
    log(f"   {messi:,} archi caricati")

    log("--- tolgo le tracce temporanee ---")
    with drv.session(database=a.database) as s:
        while True:
            n = s.run("MATCH (n:_Copia) WITH n LIMIT 50000 "
                      "REMOVE n:_Copia REMOVE n._eid RETURN count(n) AS q"
                      ).single()["q"]
            if not n:
                break
        s.run("DROP INDEX copia_eid IF EXISTS").consume()

    log("--- indici (gli ultimi, a dati fermi) ---")
    with drv.session(database=a.database) as s:
        for ind in schema["indici"]:
            log(f"   {ind['name']} ({ind['type']})")
            try:
                crea_schema(s, ind["createStatement"])
            except Exception as e:
                if ind["type"] != "VECTOR":
                    raise
                # Una versione che scrive opzioni che un'altra non conosce:
                # si ripiega sulle due che contano davvero.
                conf = ind["options"]["indexConfig"]
                log(f"      opzioni non accettate ({type(e).__name__}): "
                    "ripiego su dimensioni e similarita'")
                s.run(f"CREATE VECTOR INDEX `{ind['name']}` IF NOT EXISTS "
                      f"FOR (n:`{ind['labelsOrTypes'][0]}`) ON (n.`{ind['properties'][0]}`) "
                      "OPTIONS {indexConfig: {`vector.dimensions`: $d, "
                      "`vector.similarity_function`: $f}}",
                      d=conf["vector.dimensions"],
                      f=conf["vector.similarity_function"]).consume()
        log("   attendo che siano pronti (i vettoriali richiedono qualche minuto)")
        s.run("CALL db.awaitIndexes(7200)").consume()

    log("--- verifica ---")
    esito = True
    with drv.session(database=a.database) as s:
        for nome, query, atteso in (
            ("nodi", "MATCH (n) RETURN count(n) AS q", man["nel_backup"]["nodi"]),
            ("archi", "MATCH ()-[x]->() RETURN count(x) AS q", man["nel_backup"]["archi"]),
            ("vettori", "MATCH (n) WHERE n.embedding IS NOT NULL RETURN count(n) AS q",
             0 if a.senza_vettori else man["nel_backup"]["vettori"]),
        ):
            vero = s.run(query).single()["q"]
            ok = vero == atteso
            esito &= ok
            log(f"   {nome:<8} {vero:>9,} / {atteso:>9,}  {'ok' if ok else 'DIVERSO'}")
        resti = s.run("MATCH (n:_Copia) RETURN count(n) AS q").single()["q"]
        log(f"   residui _Copia: {resti}")
        esito &= resti == 0

    log(f"{'RIPRISTINO RIUSCITO' if esito else 'RIPRISTINO: I CONTI NON TORNANO'} "
        f"in {(time.time() - inizio) / 60:.1f} minuti")
    drv.close()
    sys.exit(0 if esito else 1)


if __name__ == "__main__":
    main()
