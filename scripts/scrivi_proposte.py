"""
Deposita nel grafo le proposte che DUE letture indipendenti confermano.

Scrive un arco a parte, `ABROGA_PROPOSTO`, e non tocca `Norma.abrogata` ne'
gli archi `ABROGA`. E' deliberato, per tre ragioni:

1. Non e' `abrogata`. Dal 02/11/2026 l'agente LEGGE questi archi - li espone
   `strumenti.py` come `abrogazioneSegnalata` - ma il prompt gli impone di
   attribuirli e gli vieta la forma secca "e' abrogato": una segnalazione, non
   un accertamento. Resta fuori da `abrogata` perche' quello e' un booleano, e
   perderebbe la clausola, la decorrenza e la salvezza, cioe' cio' che rende 31
   di questi archi condizionati ("a far data dall'adozione dei provvedimenti
   attuativi": se non sono arrivati, l'atto e' vivo) e 63 qualificati.
2. La provenienza resta distinta. Il grafo tiene gia' separate due fonti (la
   clausola letta da 08 e il "ABROGATO -" redazionale dell'archivio) e le usa
   come conferma reciproca: una terza fonte che si fondesse dentro `abrogata`
   distruggerebbe la possibilita' di sapere cosa viene da chi.
3. Si annulla con una riga: MATCH ()-[r:ABROGA_PROPOSTO]->() DELETE r.

Si depositano SOLO le proposte con verdetto "conferma" nella seconda lettura.
Le smentite e le incerte no: sulle 684 verificate il 24% e' stato smentito, e
tutte le smentite lette a mano erano errori veri - bersagli risolti male,
"annulla e sostituisce" al posto di un'abrogazione, abrogazioni parziali con
clausola di esclusione.

Uso:
    .venv/Scripts/python.exe scripts/scrivi_proposte.py            # mostra e non scrive
    .venv/Scripts/python.exe scripts/scrivi_proposte.py --scrivi
    .venv/Scripts/python.exe scripts/scrivi_proposte.py --cancella  # toglie lo strato
"""
import argparse
import datetime
import hashlib
import json
import os
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

from dotenv import load_dotenv           # noqa: E402

load_dotenv(RADICE / ".env")

PROPOSTE = RADICE / "data" / "proposte-vigenza.json"
VERIFICA = RADICE / "data" / "verifica-proposte.jsonl"
RAW = RADICE / "data" / "raw"

_impronte = {}


def impronta(id_atto):
    """L'md5 del PDF di un atto, o None se non c'e'. Si ricorda."""
    if id_atto not in _impronte:
        f = RAW / id_atto / "testo.pdf"
        _impronte[id_atto] = (hashlib.md5(f.read_bytes()).hexdigest()
                              if f.exists() else None)
    return _impronte[id_atto]


def da_rispecchiare(archi, tutti):
    """Gli archi che un nodo gemello IDENTICO non ha, e dovrebbe avere.

    Il grafo tiene lo stesso documento due volte quando l'archivio lo pubblica
    due volte (428 nodi col suffisso `~` hanno anche la base). Su `abrogata` le
    copie concordano sempre; qui si fa lo stesso, ma solo fra PDF identici
    all'md5: dove il suffisso distingue atti DIVERSI - numero 0 o None, dove
    l'id non e' unico - copiare inventerebbe un'abrogazione.
    """
    famiglie = {}
    for i in tutti:
        famiglie.setdefault(i.split("~")[0], []).append(i)
    presenti, fuori = set(archi), []
    for f, b in archi:
        for ruolo, atto in (("fonte", f), ("bersaglio", b)):
            for gemello in famiglie.get(atto.split("~")[0], []):
                if gemello == atto:
                    continue
                nuova = (gemello, b) if ruolo == "fonte" else (f, gemello)
                if nuova in presenti or nuova in {x[0] for x in fuori}:
                    continue
                if impronta(atto) and impronta(atto) == impronta(gemello):
                    fuori.append((nuova, (f, b)))
    return fuori


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scrivi", action="store_true")
    p.add_argument("--cancella", action="store_true",
                   help="toglie tutto lo strato ABROGA_PROPOSTO e il nodo di stato")
    a = p.parse_args()

    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(os.environ["NEO4J_URI"],
                               auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]))
    db = os.environ.get("NEO4J_DATABASE", "neo4j")

    if a.cancella:
        with drv.session(database=db) as s:
            prima = s.run("MATCH ()-[r:ABROGA_PROPOSTO]->() RETURN count(r) AS n").single()["n"]
            s.run("MATCH ()-[r:ABROGA_PROPOSTO]->() DELETE r")
            s.run("MATCH (v:StatoProposteVigenza) DELETE v")
            dopo = s.run("MATCH ()-[r:ABROGA_PROPOSTO]->() RETURN count(r) AS n").single()["n"]
            archi = s.run("MATCH ()-[r:ABROGA]->() RETURN count(r) AS n").single()["n"]
        drv.close()
        print(f"cancellati {prima} archi ABROGA_PROPOSTO, ne restano {dopo}")
        print(f"archi ABROGA intatti: {archi}")
        return

    verdetti = {}
    for riga in VERIFICA.open(encoding="utf-8"):
        if not riga.strip():
            continue
        try:
            v = json.loads(riga)
        except Exception:
            continue
        if v.get("verdetto"):
            verdetti[v["chiave"]] = v

    nuove = json.loads(PROPOSTE.read_text(encoding="utf-8"))["NUOVA"]
    da_scrivere, scartate, non_verificate = [], 0, 0
    for x in nuove:
        k = f"{x['fonte']}|{x['bersaglio']}"
        v = verdetti.get(k)
        if not v:
            non_verificate += 1
        elif v["verdetto"] == "conferma":
            da_scrivere.append({**x, "fraseSeconda": v.get("frase"),
                                "percheSeconda": v.get("perche")})
        else:
            scartate += 1

    print(f"proposte nuove          : {len(nuove)}")
    print(f"confermate da due letture: {len(da_scrivere)}")
    print(f"smentite o incerte       : {scartate}")
    print(f"non verificate           : {non_verificate}")
    print(f"atti che guadagnerebbero un arco proposto: {len({x['fonte'] for x in da_scrivere})}")

    if not a.scrivi:
        drv.close()
        print("\nNulla scritto. Aggiungi --scrivi per depositare lo strato.")
        return

    oggi = datetime.date.today().isoformat()
    modello = os.environ.get("MODELLO", "deepseek-v4.1-flash-1017")

    # Prima di scrivere: quali voci non hanno i due nodi? Un MERGE dentro un
    # MATCH che non trova niente non scrive e non protesta, e la voce sparisce
    # senza lasciare traccia. E' andata cosi' a quattro proposte confermate da
    # due letture, la cui fonte aveva il suffisso `~` di una cartella doppia
    # dell'archivio: 451 cartelle ce l'hanno, 428 sono nodi, le altre no.
    with drv.session(database=db) as s:
        presenti = {r["id"] for r in s.run(
            "MATCH (n:Norma) WHERE n.id IN $ids RETURN n.id AS id",
            ids=sorted({x["fonte"] for x in da_scrivere}
                       | {x["bersaglio"] for x in da_scrivere}))}
    orfane = [x for x in da_scrivere
              if x["fonte"] not in presenti or x["bersaglio"] not in presenti]
    if orfane:
        print(f"\nATTENZIONE: {len(orfane)} voci non hanno i nodi nel grafo e NON "
              f"verrebbero scritte, in silenzio:")
        for x in orfane[:10]:
            manca = "fonte" if x["fonte"] not in presenti else "bersaglio"
            print(f"   {x['fonte']} -> {x['bersaglio']}   manca il {manca}")
        if len(orfane) > 10:
            print(f"   ... e altre {len(orfane) - 10}")
        base = [x for x in orfane
                if "~" in x["fonte"] and x["fonte"].split("~")[0] in presenti]
        if base:
            print(f"   di queste, {len(base)} hanno una fonte col suffisso `~` la cui "
                  f"base invece c'e': vanno guardate a mano, perche' col numero 0 o "
                  f"None l'id non e' unico e la base puo' essere un altro atto.")
        da_scrivere = [x for x in da_scrivere if x not in orfane]
        print(f"   si scrivono le altre {len(da_scrivere)}.")

    with drv.session(database=db) as s:
        # Si riscrive da zero, come fa 08: senza cancellare prima, una proposta
        # che smette di essere confermata sopravvivrebbe alla correzione.
        s.run("MATCH ()-[r:ABROGA_PROPOSTO]->() DELETE r")
        fatti = s.run("""
            UNWIND $voci AS v
            MATCH (f:Norma {id: v.fonte}), (b:Norma {id: v.bersaglio})
            MERGE (f)-[r:ABROGA_PROPOSTO]->(b)
            SET r.citazione = v.citazione,
                r.comeScritto = v.comeScritto,
                r.decorrenza = v.decorrenza,
                r.salvezza = v.salvezza,
                r.certezzaPrimaLettura = v.certezza,
                r.fraseSecondaLettura = v.fraseSeconda,
                r.letture = 2,
                r.fonte = 'lettura-modello',
                r.modello = $modello,
                r.verificatoIl = date($oggi)
            RETURN count(r) AS n
        """, voci=da_scrivere, modello=modello, oggi=oggi).single()
        nota = ("Strato separato: nessuno lo legge, Norma.abrogata non viene toccata. "
                "Due letture indipendenti concordi. Si annulla con "
                "MATCH ()-[r:ABROGA_PROPOSTO]->() DELETE r")
        # Prima si contano gli archi davvero presenti, poi si scrive lo stato:
        # `count(r)` dentro l'UNWIND conta le righe, e due clausole che nominano
        # la stessa coppia diventano un arco solo.
        # Gli stessi archi sui nodi gemelli identici: vedi da_rispecchiare().
        archi = [(r["f"], r["b"]) for r in
                 s.run("MATCH (f:Norma)-[:ABROGA_PROPOSTO]->(b:Norma) "
                       "RETURN f.id AS f, b.id AS b")]
        tutti = {r["id"] for r in s.run("MATCH (n:Norma) RETURN n.id AS id")}
        specchi = da_rispecchiare(archi, tutti)
        if specchi:
            s.run("""
                UNWIND $voci AS v
                MATCH (of:Norma {id: v.of})-[o:ABROGA_PROPOSTO]->(ob:Norma {id: v.ob})
                MATCH (f:Norma {id: v.f}), (b:Norma {id: v.b})
                MERGE (f)-[r:ABROGA_PROPOSTO]->(b)
                SET r = properties(o), r.copiaSuGemello = true
            """, voci=[{"f": a, "b": b, "of": oa, "ob": ob}
                      for (a, b), (oa, ob) in specchi])
            print(f"  rispecchiati su nodi gemelli identici: {len(specchi)} archi")

        conferma = s.run("MATCH ()-[r:ABROGA_PROPOSTO]->() RETURN count(r) AS n").single()["n"]
        s.run("""
            MERGE (v:StatoProposteVigenza {id: 'proposte'})
            SET v.aggiornatoIl = date($oggi), v.modello = $modello,
                v.archiProposti = $n, v.vociConfermate = $voci,
                v.smentite = $sm, v.nota = $nota
        """, oggi=oggi, modello=modello, n=conferma, voci=len(da_scrivere),
             sm=scartate, nota=nota)
        intatti = s.run("MATCH ()-[r:ABROGA]->() RETURN count(r) AS n").single()["n"]
        abrogate = s.run("MATCH (n:Norma) WHERE n.abrogata RETURN count(n) AS n").single()["n"]
    drv.close()
    print(f"\n  scritti: {fatti['n']} archi ABROGA_PROPOSTO   (nel grafo: {conferma})")
    print(f"  INTATTI: archi ABROGA {intatti}, norme con abrogata {abrogate}")
    print("\n  ATTENZIONE: dal rilascio del 02/11/2026 l'agente LEGGE questi archi,")
    print("  come `abrogazioneSegnalata`: cio' che si scrive qui arriva agli utenti.")
    print("  Li riferisce attribuendoli e non li da' per accertati, ma non e' piu'")
    print("  uno strato inerte. Si annulla con --cancella.")


if __name__ == "__main__":
    main()
