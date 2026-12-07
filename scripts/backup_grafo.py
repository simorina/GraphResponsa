"""Backup logico del grafo in file sul disco, senza fermare il database.

Perche' non `neo4j-admin database dump`: su Neo4j Community il dump vuole il
database FERMO, cioe' il sito giu'. E da qui non e' nemmeno lanciabile -
l'utente IAM del profilo di default ha `ssm:StartSession` ma non
`ssm:SendCommand`, quindi sull'istanza non si eseguono comandi. Questo backup passa per Bolt dentro il
tunnel: niente fermo del servizio, nessuna credenziale in piu'.

Il prezzo e' il tunnel: 0,33 MB/s misurati il 03/11/2026, uguali in sequenziale
e con quattro letture in parallelo (il collo e' il canale SSM, non il
database). Per il grafo intero e' circa un'ora.

I vettori sono il 90% del peso - 238.139 nodi x 1024 numeri - e vanno in un
file binario a parte, float32 in fila: 975 MB. Gli stessi numeri scritti in
JSON sarebbero 4,6 GB, cioe' tre ore e mezza di tunnel invece di cinquanta
minuti.

Cosa produce, in una cartella:

    manifesto.json           conteggi, versioni, impronte sha256, quando
    schema.cypher            vincoli e indici, come li dichiara il database
    nodi.jsonl.gz            un nodo per riga, senza i vettori
    archi.jsonl.gz           una relazione per riga
    vettori.f32              i vettori, float32 in fila
    vettori-indice.jsonl.gz  quale nodo, quale proprieta', a quale offset
    ripristina_grafo.py      rimette tutto in un database vuoto

Si rilancia senza rifare il lavoro: il progresso tiene i byte scritti di ogni
file e una ripresa li tronca a quel punto. Serve, perche' il tunnel cade da
solo per inattivita' e un'ora e' lunga.

    python scripts/backup_grafo.py
    python scripts/backup_grafo.py --dove D:\\altrove
    python scripts/backup_grafo.py --senza-vettori     # ~7 minuti invece di un'ora
    python scripts/backup_grafo.py --verifica <cartella>
"""
import argparse
import atexit
import base64
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import struct
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

RADICE = Path(__file__).resolve().parent.parent
load_dotenv(RADICE / ".env")
from neo4j import GraphDatabase       # noqa: E402
from neo4j.exceptions import (         # noqa: E402
    ServiceUnavailable, SessionExpired, TransientError)

PAGINA = 2000            # nodi per query, senza vettori
PAGINA_VETTORI = 200     # con vettori: ~800 KB per pagina, una transazione corta
LOTTO_ARCHI = 20000      # righe fra un salvataggio del progresso e il successivo

# I file di dati, nell'ordine in cui si scrivono. I .jsonl si comprimono alla
# fine: durante la scrittura restano in chiaro perche' una ripresa li tronca
# per offset, e un .gz non si tronca a meta'.
NODI, ARCHI = "nodi.jsonl", "archi.jsonl"
VETTORI, VETTORI_IDX = "vettori.f32", "vettori-indice.jsonl"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# Il tunnel SSM non e' una rete. Il 03/11/2026, a 72.400 vettori su 238.139,
# la connessione e' morta da sola (ServiceUnavailable sopra un socket in
# timeout) mentre il tunnel era ancora aperto e la porta in ascolto. Un'ora di
# lettura non puo' finire per un pacchetto perso: ogni pagina si riprova, con
# attesa che raddoppia. Il progresso sta su disco, quindi anche dodici
# tentativi falliti costano solo l'ultima pagina.
TRANSITORI = (ServiceUnavailable, SessionExpired, TransientError, OSError)
# Pochi tentativi, e corti. Quando il tunnel e' davvero giu' - e non solo
# incerto per un istante - l'unica cosa che lo rimette in piedi e' riaprirlo,
# e quello lo fa chi ha lanciato questo script. Insistere dodici volte per
# dieci minuti ritarda solo il rimedio vero.
TENTATIVI = 5


def leggi(drv, db, query, **par):
    """Una pagina di risultati, riprovando se la connessione cade."""
    for n in range(1, TENTATIVI + 1):
        try:
            with drv.session(database=db) as s:
                return list(s.run(query, **par))
        except TRANSITORI as e:
            if n == TENTATIVI:
                raise
            attesa = min(15, 2 ** n)
            log(f"   connessione caduta ({type(e).__name__}): riprovo fra "
                f"{attesa}s  [{n}/{TENTATIVI}]")
            time.sleep(attesa)


def valore(v):
    """Da tipo Neo4j a JSON, senza perdere niente.

    Le date tornano come oggetti con un marchio `_t`: scritte come semplici
    stringhe, al ripristino diventerebbero stringhe davvero, e una proprieta'
    temporale si trasformerebbe in testo senza che nessuno se ne accorga.
    """
    if v is None or isinstance(v, (str, bool, int, float)):
        return v
    if isinstance(v, (list, tuple)):
        return [valore(x) for x in v]
    if isinstance(v, (bytes, bytearray)):
        return {"_t": "bytes", "v": base64.b64encode(bytes(v)).decode()}
    nome = type(v).__name__
    if nome in ("Date", "Time", "DateTime", "LocalTime", "LocalDateTime"):
        return {"_t": nome, "v": v.iso_format()}
    if nome == "Duration":
        return {"_t": "Duration", "v": v.iso_format()}
    if nome in ("Point", "CartesianPoint", "WGS84Point"):
        return {"_t": "Point", "srid": v.srid, "v": [float(x) for x in v]}
    # Meglio fermarsi che scrivere un backup in cui un tipo e' diventato altro.
    raise TypeError(f"proprieta' di tipo non previsto: {nome} ({v!r})")


# Codici d'uscita: chi sorveglia questo script deve sapere se vale la pena
# rilanciarlo. RIPROVABILE vuol dire "e' caduta la linea, riprendi"; FATALE
# vuol dire "c'e' qualcosa da guardare, insistere non serve a niente".
RIPROVABILE = 1
FATALE = 3


class Incoerente(Exception):
    """La cartella del backup non e' in uno stato da cui si possa riprendere."""


def processo_vivo(pid):
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        # SYNCHRONIZE (0x00100000) basta a chiedere "sei ancora li'?" senza
        # poter toccare il processo. os.kill(pid, 0) su Windows non e' una
        # domanda: chiama TerminateProcess, cioe' ammazzerebbe proprio il
        # backup che stiamo cercando.
        h = k.OpenProcess(0x00100000, False, pid)
        if not h:
            return False
        vivo = k.WaitForSingleObject(h, 0) == 0x00000102  # WAIT_TIMEOUT
        k.CloseHandle(h)
        return vivo
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def prendi_lucchetto(cartella):
    """Un solo backup per cartella, e la prova e' un file.

    Il 03/11/2026 due processi hanno scritto insieme negli stessi file: uno era
    rimasto vivo dopo che il suo sorvegliante era stato fermato. In append non
    se ne accorge nessuno - le righe si mescolano e gli offset dei vettori
    diventano falsi - e il danno si vede solo nei conteggi finali, dopo un'ora.
    Quella volta sono usciti 165.339 vettori di troppo.
    """
    f = cartella / "_in-corso.lock"
    if f.exists():
        try:
            vecchio = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            vecchio = {}
        pid = vecchio.get("pid")
        if pid and pid != os.getpid() and processo_vivo(pid):
            log(f"c'e' gia' un backup in corso in questa cartella "
                f"(pid {pid}, dalle {vecchio.get('quando', '?')}): mi fermo.")
            sys.exit(FATALE)
        if pid and pid != os.getpid():
            log(f"   lucchetto lasciato dal pid {pid}, che non c'e' piu': "
                f"lo prendo io")
    f.write_text(json.dumps({"pid": os.getpid(),
                             "quando": datetime.now().strftime("%H:%M:%S")}),
                 encoding="utf-8")
    return f


class Uscita:
    """Un file di dati che sa a che punto era rimasto.

    Il byte conta, non la riga: troncare per offset e' l'unico modo di
    riprendere senza riscrivere ne' duplicare.
    """

    def __init__(self, cartella, nome, byte_fatti):
        self.percorso = cartella / nome
        self.nome = nome
        if byte_fatti:
            # Il progresso dice che qui dentro ci sono dei byte. Se il file non
            # c'e' piu' (la compressione lo cancella) o e' piu' corto, aprirlo
            # in scrittura ricomincerebbe da zero mentre il progresso continua
            # a dire "fatto": ne esce un backup vuoto che si dichiara buono.
            # Il 03/11/2026 e' andata esattamente cosi' e ha cancellato un'ora
            # di lavoro giusto. Meglio fermarsi e dire cos'e' successo.
            if not self.percorso.exists():
                raise Incoerente(
                    f"{nome} non c'e' piu', ma il progresso dice "
                    f"{byte_fatti:,} byte scritti. Se era un backup finito e "
                    f"compresso, e' gia' a posto e non va rifatto; altrimenti "
                    f"questa cartella non si puo' riprendere: cancellala e "
                    f"rilancia.")
            vero = self.percorso.stat().st_size
            if vero < byte_fatti:
                raise Incoerente(
                    f"{nome} e' lungo {vero:,} byte ma il progresso dice "
                    f"{byte_fatti:,}: qualcuno l'ha accorciato sotto il punto "
                    f"da cui dovrei riprendere. Cancella la cartella e "
                    f"rilancia.")
            with self.percorso.open("r+b") as f:
                f.truncate(byte_fatti)
            self.f = self.percorso.open("ab")
        else:
            self.f = self.percorso.open("wb")

    def riga(self, oggetto):
        self.f.write(json.dumps(oggetto, ensure_ascii=False,
                                separators=(",", ":")).encode("utf-8") + b"\n")

    def grezzo(self, dati):
        self.f.write(dati)

    def sincronizza(self):
        self.f.flush()
        os.fsync(self.f.fileno())
        return self.f.tell()

    def riavvolgi(self, byte):
        """Torna a un punto noto: serve a rifare da zero un tipo di relazione
        interrotto a meta'. In append le scritture vanno sempre in coda, e
        dopo il troncamento la coda e' qui."""
        self.f.flush()
        self.f.truncate(byte)
        self.f.seek(byte)

    def chiudi(self):
        self.f.close()


class Progresso:
    def __init__(self, cartella):
        self.percorso = cartella / "_progresso.json"
        if self.percorso.exists():
            self.d = json.loads(self.percorso.read_text(encoding="utf-8"))
        else:
            self.d = {"nodi": {}, "vettori": {}, "archi": [], "byte": {},
                      "tipi_speciali": []}

    def salva(self):
        tmp = self.percorso.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(self.percorso)

    def byte(self, nome):
        return self.d["byte"].get(nome, 0)


def etichette_cypher(etichette):
    return "".join(f":`{e}`" for e in etichette)


def gruppi_di_nodi(s):
    """I nodi si leggono per combinazione di etichette, non per etichetta.

    Un Decreto e' anche una Norma: iterando le etichette una per una lo si
    leggerebbe due volte, e due volte sul tunnel sono minuti. Le combinazioni
    invece partizionano: ogni nodo sta in una sola.
    """
    return [(r["l"], r["c"]) for r in s.run(
        "MATCH (n) RETURN labels(n) AS l, count(*) AS c ORDER BY c DESC")]


def scrivi_schema(s, cartella):
    vincoli = [r["createStatement"] for r in s.run(
        "SHOW CONSTRAINTS YIELD createStatement RETURN createStatement")]
    indici = [dict(r) for r in s.run(
        "SHOW INDEXES YIELD name, type, owningConstraint, createStatement, "
        "labelsOrTypes, properties, options "
        "WHERE type <> 'LOOKUP' AND owningConstraint IS NULL "
        "RETURN name, type, createStatement, labelsOrTypes, properties, options")]
    righe = [
        "// Schema del grafo, come lo dichiara il database stesso",
        "// (SHOW CONSTRAINTS / SHOW INDEXES, createStatement).",
        "// I LOOKUP non ci sono: Neo4j li crea da se'.",
        "//",
        "// L'ordine conta al ripristino: prima i vincoli, poi i dati, e gli",
        "// indici full-text e vettoriali per ultimi, a dati fermi.",
        "",
        "// --- vincoli ---",
    ]
    righe += [v if v.rstrip().endswith(";") else v + ";" for v in vincoli]
    righe += ["", "// --- indici (dopo i dati) ---"]
    righe += [i["createStatement"] if i["createStatement"].rstrip().endswith(";")
              else i["createStatement"] + ";" for i in indici]
    (cartella / "schema.cypher").write_text("\n".join(righe) + "\n", encoding="utf-8")
    # Il JSON serve al ripristino, che deve distinguere i vettoriali.
    (cartella / "schema.json").write_text(
        json.dumps({"vincoli": vincoli, "indici": indici},
                   ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")
    log(f"schema: {len(vincoli)} vincoli, {len(indici)} indici")
    return vincoli, indici


def esporta_nodi(drv, db, cartella, prog, gruppi):
    u = Uscita(cartella, NODI, prog.byte(NODI))
    speciali = set(prog.d.get("tipi_speciali", []))
    fatti = 0
    for etichette, quanti in gruppi:
        chiave = ",".join(etichette)
        ultimo = prog.d["nodi"].get(chiave)
        if ultimo == "__fine__":
            log(f"   nodi {chiave}: gia' fatti")
            continue
        et = etichette_cypher(etichette)
        letti = 0
        while True:
            # Due filtri, e servono entrambi.
            #
            # Sull'id si scrive solo quando c'e' da scrivere: con
            # `WHERE $u IS NULL OR n.id > $u` il planner non puo' usare
            # l'indice, e ogni pagina diventerebbe una scansione dei 179.495
            # Comma piu' un ordinamento.
            #
            # Sulle etichette perche' `MATCH (n:Norma)` NON vuol dire "che ha
            # soltanto l'etichetta Norma": prende anche i Decreti e le Leggi.
            # Senza questo filtro, il 03/11/2026 il gruppo "Norma" ha
            # riesportato tutti gli 11.442 atti - 11.440 nodi doppi, e nella
            # copia il sottotipo era perduto.
            condizioni = ["size(labels(n)) = $quante",
                          "all(x IN labels(n) WHERE x IN $et)"]
            if ultimo is not None:
                condizioni.append("n.id > $u")
            righe = leggi(
                drv, db,
                f"MATCH (n{et}) WHERE " + " AND ".join(condizioni) +
                # Le etichette tornano dal nodo, non dal gruppo: se il filtro
                # qui sopra sbagliasse, il backup resterebbe comunque giusto.
                " RETURN elementId(n) AS eid, n.id AS id, labels(n) AS e, "
                # L'embedding si esclude QUI: chiederlo e poi scartarlo in
                # Python vorrebbe dire tirarlo giu' dal tunnel per niente.
                "[k IN keys(n) WHERE k <> 'embedding' | [k, n[k]]] AS p "
                "ORDER BY n.id LIMIT $p",
                u=ultimo, p=PAGINA, quante=len(etichette), et=list(etichette))
            if not righe:
                break
            for r in righe:
                props = {}
                for k, v in r["p"]:
                    vv = valore(v)
                    if isinstance(vv, dict) and "_t" in vv:
                        speciali.add(vv["_t"])
                    props[k] = vv
                u.riga({"eid": r["eid"], "e": sorted(r["e"]), "p": props})
            ultimo = righe[-1]["id"]
            letti += len(righe)
            fatti += len(righe)
            prog.d["byte"][NODI] = u.sincronizza()
            prog.d["nodi"][chiave] = ultimo
            prog.d["tipi_speciali"] = sorted(speciali)
            prog.salva()
            if letti % (PAGINA * 10) == 0:
                log(f"   nodi {chiave}: {letti:,}/{quanti:,}")
        prog.d["nodi"][chiave] = "__fine__"
        prog.salva()
        log(f"   nodi {chiave}: {letti:,} scritti")
    u.chiudi()
    return fatti


def esporta_vettori(drv, db, cartella, prog, gruppi):
    """I vettori in binario, e un indice che dice a chi appartengono.

    float32 e non float64, e non e' una scelta di comodo: Neo4j tiene le
    proprieta' FLOAT a 64 bit, quindi scriverne 32 sarebbe una perdita - se i
    valori non ci stessero. Misurato il 03/11/2026 su 20.480 numeri presi dal
    grafo vivo: tutti identici dopo un giro float64 -> float32 -> float64,
    differenza massima 0. Sono valori float32 allargati, perche' tali li
    restituisce voyage. Cosi' il file e' 975 MB invece di 1,95 GB e non manca
    un bit.
    """
    dati = Uscita(cartella, VETTORI, prog.byte(VETTORI))
    idx = Uscita(cartella, VETTORI_IDX, prog.byte(VETTORI_IDX))
    offset = prog.byte(VETTORI)
    scritti = 0
    for etichette, _ in gruppi:
        chiave = ",".join(etichette)
        if prog.d["vettori"].get(chiave) == "__fine__":
            log(f"   vettori {chiave}: gia' fatti")
            continue
        et = etichette_cypher(etichette)
        esatto = ("size(labels(n)) = $quante AND "
                  "all(x IN labels(n) WHERE x IN $et)")
        # Il conteggio si fa dopo aver letto dove si era rimasti, e col filtro
        # della ripresa dentro: cosi' `quanti` e' quello che RESTA, e la stima
        # dei minuti nel registro non mente a chi riprende.
        ultimo = prog.d["vettori"].get(chiave)
        ultimo = None if ultimo in (None, "__fine__") else ultimo
        resto = "" if ultimo is None else "AND n.id > $u "
        quanti = leggi(drv, db,
                       f"MATCH (n{et}) WHERE n.embedding IS NOT NULL "
                       f"AND {esatto} {resto}RETURN count(*) AS q",
                       u=ultimo, quante=len(etichette),
                       et=list(etichette))[0]["q"]
        if not quanti:
            prog.d["vettori"][chiave] = "__fine__"
            prog.salva()
            continue
        log(f"   vettori {chiave}: {quanti:,} da scrivere")
        letti = 0
        t0 = time.time()
        while True:
            dove = "" if ultimo is None else "AND n.id > $u "
            righe = leggi(
                drv, db,
                f"MATCH (n{et}) WHERE n.embedding IS NOT NULL AND {esatto} {dove}"
                "RETURN elementId(n) AS eid, n.id AS id, n.embedding AS v "
                "ORDER BY n.id LIMIT $p",
                u=ultimo, p=PAGINA_VETTORI, quante=len(etichette),
                et=list(etichette))
            if not righe:
                break
            for r in righe:
                v = r["v"]
                dati.grezzo(struct.pack(f"<{len(v)}f", *v))
                idx.riga({"eid": r["eid"], "id": r["id"], "k": "embedding",
                          "off": offset, "n": len(v)})
                offset += len(v) * 4
            ultimo = righe[-1]["id"]
            letti += len(righe)
            scritti += len(righe)
            prog.d["byte"][VETTORI] = dati.sincronizza()
            prog.d["byte"][VETTORI_IDX] = idx.sincronizza()
            prog.d["vettori"][chiave] = ultimo
            prog.salva()
            if letti % (PAGINA_VETTORI * 25) == 0:
                vel = letti / max(1e-9, time.time() - t0)
                resta = (quanti - letti) / max(1e-9, vel) / 60
                log(f"   vettori {chiave}: {letti:,}/{quanti:,}  "
                    f"{vel:,.0f} nodi/s  restano ~{resta:,.0f} min")
        prog.d["vettori"][chiave] = "__fine__"
        prog.salva()
        log(f"   vettori {chiave}: {letti:,} scritti")
    dati.chiudi()
    idx.chiudi()
    return scritti


def esporta_archi(drv, db, cartella, prog):
    u = Uscita(cartella, ARCHI, prog.byte(ARCHI))
    with drv.session(database=db) as s:
        tipi = [(r["t"], r["q"]) for r in s.run(
            "MATCH ()-[x]->() RETURN type(x) AS t, count(*) AS q ORDER BY q DESC")]
    scritti = 0
    for tipo, quanti in tipi:
        if tipo in prog.d["archi"]:
            log(f"   archi {tipo}: gia' fatti")
            continue
        # Le relazioni non hanno una chiave su cui paginare, quindi un tipo si
        # legge in un colpo e, se la connessione cade, si rifa' da zero: il
        # troncamento riporta il file a prima del tipo. Il piu' grosso,
        # HA_COMMA, sono 179.495 righe leggere - un minuto, non un'ora.
        base = prog.d["byte"].get(ARCHI, 0)
        for tentativo in range(1, TENTATIVI + 1):
            letti = 0
            t0 = time.time()
            try:
                with drv.session(database=db) as s:
                    for r in s.run(f"MATCH (a)-[x:`{tipo}`]->(b) "
                                   "RETURN elementId(a) AS da, elementId(b) AS a2, "
                                   "[k IN keys(x) | [k, x[k]]] AS p"):
                        u.riga({"t": tipo, "da": r["da"], "a": r["a2"],
                                "p": {k: valore(v) for k, v in r["p"]}})
                        letti += 1
                        if letti % LOTTO_ARCHI == 0:
                            u.sincronizza()
                            vel = letti / max(1e-9, time.time() - t0)
                            log(f"   archi {tipo}: {letti:,}/{quanti:,}  {vel:,.0f}/s")
                break
            except TRANSITORI as e:
                if tentativo == TENTATIVI:
                    raise
                attesa = min(15, 2 ** tentativo)
                log(f"   archi {tipo}: connessione caduta a {letti:,} righe "
                    f"({type(e).__name__}): rifaccio il tipo fra {attesa}s "
                    f"[{tentativo}/{TENTATIVI}]")
                time.sleep(attesa)
                u.riavvolgi(base)
        prog.d["byte"][ARCHI] = u.sincronizza()
        prog.d["archi"].append(tipo)
        prog.salva()
        scritti += letti
        log(f"   archi {tipo}: {letti:,} scritti (erano {quanti:,} nel grafo)")
    u.chiudi()
    return scritti


def impronta(percorso):
    h = hashlib.sha256()
    with percorso.open("rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            h.update(pezzo)
    return h.hexdigest()


def comprimi(cartella, nome):
    """I .jsonl diventano .gz alla fine. Il .f32 no: sono numeri casuali, gzip
    non li stringe (si guadagna qualche punto percentuale) e comprimerli
    impedirebbe di leggere un vettore per offset senza srotolare tutto."""
    sorgente = cartella / nome
    if not sorgente.exists():
        return None
    destinazione = cartella / (nome + ".gz")
    with sorgente.open("rb") as i, gzip.open(destinazione, "wb", compresslevel=6) as o:
        shutil.copyfileobj(i, o, 1 << 20)
    sorgente.unlink()
    return destinazione


def conta_righe(percorso):
    """Le righe di un .jsonl non compresso, contate sui byte."""
    if not percorso.exists():
        return 0
    n = 0
    with percorso.open("rb") as f:
        for pezzo in iter(lambda: f.read(1 << 20), b""):
            n += pezzo.count(b"\n")
    return n


def ultima_riga(percorso):
    """L'ultima riga di un file di testo, letta dalla coda."""
    if not percorso.exists() or percorso.stat().st_size == 0:
        return None
    with percorso.open("rb") as f:
        f.seek(0, io.SEEK_END)
        fine = f.tell()
        indietro = min(fine, 4096)
        f.seek(fine - indietro)
        righe = f.read(indietro).splitlines()
    return righe[-1].decode("utf-8") if righe else None


def conta_righe_gz(percorso):
    n = 0
    with gzip.open(percorso, "rb") as f:
        for _ in f:
            n += 1
    return n


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dove", default=str(Path.home() / "Desktop"),
                   help="cartella madre del backup (default: il Desktop)")
    p.add_argument("--nome", default=None, help="nome della cartella del backup")
    p.add_argument("--senza-vettori", action="store_true",
                   help="salta gli embedding: ~7 minuti invece di un'ora")
    p.add_argument("--verifica", metavar="CARTELLA", default=None,
                   help="ricontrolla un backup gia' fatto contro il grafo")
    a = p.parse_args()

    drv = GraphDatabase.driver(os.environ["NEO4J_URI"],
                               auth=(os.environ["NEO4J_USERNAME"],
                                     os.environ["NEO4J_PASSWORD"]))
    db = os.environ.get("NEO4J_DATABASE", "neo4j")
    # Anche l'avvio si riprova: il tunnel SSM non cade e resta caduto, lampeggia
    # - il 03/11/2026 la porta rifiutava le connessioni con il plugin vivo e la
    # sessione aperta. Morire sulla prima stretta di mano, con mezzo backup
    # gia' sul disco, era il modo piu' stupido di perdere un'ora.
    leggi(drv, db, "RETURN 1 AS su")

    if a.verifica:
        sys.exit(0 if verifica(drv, db, Path(a.verifica)) else 1)

    giorno = datetime.now().strftime("%Y-%m-%d")
    cartella = Path(a.dove) / (a.nome or f"backup-grafo-responsa-{giorno}")
    cartella.mkdir(parents=True, exist_ok=True)
    log(f"backup in {cartella}")

    lucchetto = prendi_lucchetto(cartella)
    atexit.register(lambda: lucchetto.unlink(missing_ok=True))

    prog = Progresso(cartella)
    inizio = time.time()

    with drv.session(database=db) as s:
        versioni = [dict(r) for r in s.run("CALL dbms.components()")]
        gruppi = gruppi_di_nodi(s)
        nodi_grafo = s.run("MATCH (n) RETURN count(n) AS q").single()["q"]
        archi_grafo = s.run("MATCH ()-[x]->() RETURN count(x) AS q").single()["q"]
        vettori_grafo = s.run("MATCH (n) WHERE n.embedding IS NOT NULL "
                              "RETURN count(n) AS q").single()["q"]
        vincoli, indici = scrivi_schema(s, cartella)

    log(f"nel grafo: {nodi_grafo:,} nodi, {archi_grafo:,} archi, "
        f"{vettori_grafo:,} vettori")

    log("--- nodi ---")
    esporta_nodi(drv, db, cartella, prog, gruppi)
    log("--- archi ---")
    esporta_archi(drv, db, cartella, prog)
    # I vettori per ultimi, e non per gusto dell'ordine: sono il 90% del peso e
    # l'unica parte che il tunnel non finisce quasi mai in un colpo. Se si
    # interrompono, sul disco c'e' gia' tutto il resto - e il testo degli atti
    # non si puo' ricalcolare, gli embedding si.
    if a.senza_vettori:
        log("--- vettori: saltati (--senza-vettori) ---")
    else:
        log("--- vettori ---")
        esporta_vettori(drv, db, cartella, prog, gruppi)

    # Si conta PRIMA di comprimere, e si comprime solo se i conti tornano:
    # comprimere cancella il .jsonl, e un .jsonl cancellato non si riprende.
    nodi_scritti = conta_righe(cartella / NODI)
    archi_scritti = conta_righe(cartella / ARCHI)
    vett_scritti = conta_righe(cartella / VETTORI_IDX)
    completo = (nodi_scritti == nodi_grafo and archi_scritti == archi_grafo
                and (a.senza_vettori or vett_scritti == vettori_grafo))
    troppi = (nodi_scritti > nodi_grafo or archi_scritti > archi_grafo
              or vett_scritti > vettori_grafo)

    log("")
    log(f"nodi  {nodi_scritti:,} scritti / {nodi_grafo:,} nel grafo")
    log(f"archi {archi_scritti:,} scritti / {archi_grafo:,} nel grafo")
    log(f"vett. {vett_scritti:,} scritti / {vettori_grafo:,} nel grafo")

    # L'indice dice dove finisce l'ultimo vettore: se il .f32 e' piu' lungo,
    # dentro c'e' roba che nessun indice reclama, e gli offset non sono piu'
    # affidabili. E' il segno che qualcuno ha scritto in coda insieme a noi.
    coda = ultima_riga(cartella / VETTORI_IDX)
    if coda and (cartella / VETTORI).exists():
        v = json.loads(coda)
        atteso = v["off"] + v["n"] * 4
        vero = (cartella / VETTORI).stat().st_size
        if vero != atteso:
            log(f"vettori.f32 e' {vero:,} byte, l'indice ne reclama "
                f"{atteso:,}: differenza {vero - atteso:,}")
            completo = False
            troppi = troppi or vero > atteso

    if completo:
        log("--- compressione ---")
        for nome in (NODI, ARCHI, VETTORI_IDX):
            f = comprimi(cartella, nome)
            if f:
                log(f"   {f.name}: {f.stat().st_size/1e6:,.1f} MB")
    else:
        log("i conti non tornano: non comprimo niente, i .jsonl restano come "
            "sono per poter riprendere")

    # Il ripristino viaggia col backup: un archivio che non si sa rimettere
    # dentro non e' un backup.
    for strumento in ("ripristina_grafo.py",):
        src = RADICE / "scripts" / strumento
        if src.exists():
            shutil.copy2(src, cartella / strumento)

    log("--- manifesto ---")
    file_elenco = {}
    for f in sorted(cartella.iterdir()):
        # Il lucchetto non e' parte del backup e si cancella da solo quando
        # il processo esce: se finisse nel manifesto, la verifica cercherebbe
        # un file che non puo' esistere e direbbe che il backup e' rotto.
        if f.name in ("_progresso.json", "manifesto.json",
                      "_in-corso.lock") or f.is_dir():
            continue
        file_elenco[f.name] = {"byte": f.stat().st_size, "sha256": impronta(f)}
        log(f"   {f.name:<26} {f.stat().st_size/1e6:>9,.1f} MB")

    manifesto = {
        "quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "durata_minuti": round((time.time() - inizio) / 60, 1),
        "origine": {
            "uri": os.environ["NEO4J_URI"],
            "nota": "bolt://localhost e' il tunnel SSM verso l'istanza EC2 "
                    "graphresponsa-neo4j",
            "database": db,
            "versioni": versioni,
        },
        "metodo": "export logico per Bolt, a database in servizio. Non e' un "
                  "neo4j-admin dump: non contiene i file dello store, e il "
                  "ripristino ricostruisce indici e identificatori interni.",
        "nel_grafo": {"nodi": nodi_grafo, "archi": archi_grafo,
                      "nodi_con_vettore": vettori_grafo},
        "nel_backup": {"nodi": nodi_scritti, "archi": archi_scritti,
                       "vettori": vett_scritti},
        "completo": completo,
        "vettori_inclusi": not a.senza_vettori,
        "tipi_speciali_incontrati": prog.d.get("tipi_speciali", []),
        "nodi_per_etichetta": {",".join(e): q for e, q in gruppi},
        "vincoli": len(vincoli),
        "indici": [{"nome": i["name"], "tipo": i["type"]} for i in indici],
        "file": file_elenco,
    }
    (cartella / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=1, default=str),
        encoding="utf-8")

    log("")
    if completo:
        log(f"BACKUP COMPLETO in {manifesto['durata_minuti']} minuti: {cartella}")
        (cartella / "_progresso.json").unlink(missing_ok=True)
        drv.close()
        return
    drv.close()
    if troppi:
        log("BACKUP DA RIFARE: nei file c'e' scritto PIU' di quello che sta "
            "nel grafo. Qualcuno ha scritto qui insieme a me: rilanciare non "
            "lo aggiusta, va cancellata la cartella.")
        sys.exit(FATALE)
    log("BACKUP INCOMPLETO: rilancia per riprendere da dove e' rimasto")
    sys.exit(RIPROVABILE)


def verifica(drv, db, cartella):
    """Ricontrolla un backup contro il grafo: conteggi, impronte, e un campione
    di nodi riletti dal vivo e confrontati riga per riga."""
    man = json.loads((cartella / "manifesto.json").read_text(encoding="utf-8"))
    esito = True
    log("== impronte dei file ==")
    for nome, atteso in man["file"].items():
        f = cartella / nome
        if not f.exists():
            log(f"   {nome}: MANCA")
            esito = False
            continue
        vero = impronta(f)
        ok = vero == atteso["sha256"]
        log(f"   {nome:<26} {'ok' if ok else 'DIVERSO'}")
        esito &= ok

    log("== conteggi, adesso, nel grafo ==")
    with drv.session(database=db) as s:
        ora = {
            "nodi": s.run("MATCH (n) RETURN count(n) AS q").single()["q"],
            "archi": s.run("MATCH ()-[x]->() RETURN count(x) AS q").single()["q"],
            "nodi_con_vettore": s.run("MATCH (n) WHERE n.embedding IS NOT NULL "
                                      "RETURN count(n) AS q").single()["q"],
        }
    for k, v in ora.items():
        allora = man["nel_grafo"][k]
        log(f"   {k:<18} backup {allora:>9,}   ora {v:>9,}"
            f"{'' if v == allora else '   <- il grafo e cambiato da allora'}")

    log("== campione: 200 nodi riletti dal vivo ==")
    righe = []
    with gzip.open(cartella / "nodi.jsonl.gz", "rt", encoding="utf-8") as f:
        for i, riga in enumerate(f):
            if i % 97 == 0:
                righe.append(json.loads(riga))
            if len(righe) >= 2000:
                break
    campione = random.sample(righe, min(200, len(righe)))
    diversi = 0
    with drv.session(database=db) as s:
        for r in campione:
            vivo = s.run("MATCH (n) WHERE elementId(n) = $e "
                         "RETURN [k IN keys(n) WHERE k <> 'embedding' | [k, n[k]]] AS p",
                         e=r["eid"]).single()
            if not vivo:
                diversi += 1
                continue
            p = {k: valore(v) for k, v in vivo["p"]}
            if p != r["p"]:
                diversi += 1
    log(f"   {len(campione) - diversi}/{len(campione)} identici")
    esito &= diversi == 0
    log("VERIFICA RIUSCITA" if esito else "VERIFICA: CI SONO DIFFERENZE")
    return esito


if __name__ == "__main__":
    try:
        main()
    except Incoerente as e:
        log("")
        log(f"CARTELLA INCOERENTE: {e}")
        sys.exit(FATALE)
