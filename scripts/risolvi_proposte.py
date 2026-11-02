"""
Da clausola letta a proposta rivedibile: risolve il bersaglio in un id del grafo.

Il lettore (lettura_abrogazioni.py) restituisce il bersaglio come lo scrive il
testo - "Decreto Delegato 30 luglio 2015 n.128" - e finche' resta una stringa
non si puo' ne' confrontare col grafo ne' scrivere niente. Qui diventa un id
(DD-128-2015), e ogni proposta finisce in uno di tre mucchi:

  CONFERMA   il grafo ha gia' quell'arco: due fonti indipendenti concordano
  NUOVA      bersaglio risolto, arco assente: e' una proposta da rileggere
  IRRISOLTO  il bersaglio non si risolve a una norma sola, o non esiste

I controlli sono quelli di 08, perche' sono stati pagati con errori veri:
- il tipo dichiarato deve concordare col prefisso dell'id, e si confronta col
  PREFISSO e non con Norma.tipo, che e' scritto a mano e contiene "Decreto
  Delagato", "Decreto Delega5to", "Decreto Conisliare";
- l'atto deve risolvere a UNA sola norma: se numero e anno ne pescano due di
  tipo diverso, non si indovina;
- il bersaglio non puo' essere POSTERIORE alla fonte, perche' nessun atto
  abroga un atto futuro. E' il controllo che salva dagli id con l'anno
  sbagliato - in archivio c'e' una L-194-2224.

Non scrive nel grafo. Produce data/proposte-vigenza.json, da leggere.

Uso:
    .venv/Scripts/python.exe scripts/risolvi_proposte.py
    .venv/Scripts/python.exe scripts/risolvi_proposte.py --livello articolo
"""
import argparse
import collections
import json
import os
import re
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

from dotenv import load_dotenv           # noqa: E402

load_dotenv(RADICE / ".env")

LETTURA = RADICE / "data" / "lettura-abrogazioni.jsonl"
PROPOSTE = RADICE / "data" / "proposte-vigenza.json"

# Tipo d'atto -> prefisso dell'id, letto dal grafo e non indovinato. L'ordine
# conta: i nomi composti vanno provati PRIMA dei semplici, altrimenti "Decreto
# Delegato" si riconosce come "Decreto" e il prefisso esce sbagliato. E' lo
# stesso inciampo che il parser aveva sui codici citati per nome.
TIPI = [
    ("decreto consiliare", "DC"), ("decreto consigliare", "DC"),
    ("decreto delegato", "DD"),
    ("decreto reggenziale", "DR"),
    ("decreto - legge", "DL"), ("decreto-legge", "DL"), ("decreto legge", "DL"),
    ("legge costituzionale", "LC"),
    ("legge qualificata", "LQ"),
    ("legge ordinaria", "L"),
    ("errata corrige", "EC"),
    ("regolamento", "R"), ("ordinanza", "O"), ("notifica", "N"),
    ("statuto", "S"),
    ("decreto", "D"), ("legge", "L"),
]

# Strumenti che NON sono norme di questo archivio. Vanno esclusi prima di
# cercare numero e anno, perche' altrimenti la data basta a far risolvere il
# bersaglio a una norma qualunque di quell'anno. E' successo: L-41-1978 abroga
# "la delibera adottata dal Consiglio Grande e Generale del 22 luglio 1977" e
# il risolutore l'ha agganciata a L-19-1977, una legge viva. Un falso positivo
# cosi' nega un diritto, ed e' l'errore peggiore disponibile.
NON_NORME = re.compile(
    r"\bdelibera|\bdeliberazion|\bcircolar|\bprovvediment|\bdecision|\bparere"
    r"|\bordine\s+del\s+giorno|\bcontratt|\bconvenzion|\bprotocoll|\baccord"
    r"|\bbando|\bavviso|\bnomina|\bautorizzazion|\bconcession|\babilitazion"
    r"|\blicenz|\bsentenz|\bgiunta|\bcommission|\bufficio|\bente\b",
    re.I)

RE_NUMERO = re.compile(r"n\.?\s*(\d{1,4})\b", re.I)
RE_NUMERO_NUDO = re.compile(r"\b(\d{1,4})\s*/\s*((?:1[5-9]|20)\d{2})\b")
RE_ANNO = re.compile(r"\b((?:1[5-9]|20)\d{2})\b")


def normalizza(s):
    return " ".join((s or "").replace("’", "'").split())


def spezza(bersaglio):
    """Un bersaglio puo' contenerne piu' di uno.

    "Decreti 16 Settembre 1939 - N. 17; 10 Luglio 1942 - N. 23" ne nomina due,
    e trattarlo come uno solo ne perde uno e sbaglia l'altro. Si spezza sui
    punti e virgola, che e' il separatore che gli atti usano negli elenchi.
    """
    s = normalizza(bersaglio)
    pezzi = [p.strip() for p in re.split(r";|\be\s+il\b|\bed\s+il\b|\be\s+la\b", s) if p.strip()]
    return pezzi or [s]


def candidato(bersaglio, tipo_eredita=None):
    """(prefisso, numero, anno) dal bersaglio, o None se non si legge."""
    s = normalizza(bersaglio).lower()
    if NON_NORME.search(s):
        return None
    pre = None
    for nome, p in TIPI:
        if nome in s:
            pre = p
            break
    # In un elenco il tipo compare una volta e governa il seguito: "Decreti ...
    # N. 17; 10 Luglio 1942 - N. 23" - la seconda voce non ripete "Decreto".
    # L'eredita' si concede SOLO a una voce che sia fatta come una voce di
    # elenco - poco piu' di una data e un numero - e non a una frase che
    # descrive qualcos'altro: era cosi' che "la delibera adottata dal
    # Consiglio Grande e Generale del 22 luglio 1977" prendeva il tipo "Legge".
    if pre is None and tipo_eredita and len(s) <= 45 and RE_NUMERO.search(s):
        pre = tipo_eredita

    m = RE_NUMERO_NUDO.search(s)
    if m:
        return (pre, int(m.group(1)), int(m.group(2))) if pre else None

    mn = RE_NUMERO.search(s)
    anni = RE_ANNO.findall(s)
    if not (pre and mn and anni):
        return None
    # L'anno dell'atto e' quello che accompagna la data, non un anno citato
    # dentro il titolo: si prende il primo, che nella forma "Decreto 4 dicembre
    # 1991 n.150" e' quello giusto.
    return (pre, int(mn.group(1)), int(anni[0]))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--livello", default="atto",
                   choices=["atto", "articolo", "comma", "parte"])
    p.add_argument("--certezza", default="alta,media")
    a = p.parse_args()
    certezze = set(a.certezza.split(","))

    letti = [json.loads(r) for r in LETTURA.open(encoding="utf-8") if r.strip()]

    # Una lettura fallita ha zero clausole, ed e' indistinguibile da un atto che
    # non abroga niente: da qui in poi il silenzio e' identico. Il registro
    # pero' lo sa, in `errori`, e va detto - altrimenti un atto che abroga
    # risulta pulito per un JSON troncato o un 400 del gateway, e nessuno se ne
    # accorge mai. Si avvisa e non si interrompe: il giro resta utile anche con
    # qualche atto da rileggere.
    # L'ultima lettura di ogni atto e' quella che vale: il registro si allunga,
    # non si riscrive, e un atto riletto con successo ha ancora in archivio la
    # riga del tentativo fallito.
    ultima = {x["id"]: x for x in letti}
    falliti = sorted(i for i, x in ultima.items() if x.get("errori"))
    persi = sorted(i for i, x in ultima.items()
                   if x.get("errori") and not (x.get("clausole") or []))
    senza_pdf = sorted(i for i, x in ultima.items() if x.get("errore"))
    if senza_pdf:
        print(f"{len(senza_pdf)} atti non hanno un PDF leggibile fra i sorgenti: "
              f"nessuna lettura li coprira' mai.")
    if falliti:
        print(f"ATTENZIONE: {len(falliti)} atti hanno un errore di lettura nel registro, "
              f"e {len(persi)} di questi non hanno NESSUNA clausola: per loro questo "
              f"giro non prova nulla.")
        print(f"  da rileggere: {', '.join(sorted(persi)[:12])}"
              + (" ..." if len(persi) > 12 else ""))
        print("  (lettura_abrogazioni.py --elenco <file con gli id>)")
        print()

    grezze = []
    for x in letti:
        for c in (x.get("clausole") or []):
            if (not c.get("generale") and c.get("livello") == a.livello
                    and c.get("effetto") in ("abrogazione", "soppressione")
                    and c.get("certezza") in certezze and c.get("bersaglio")):
                grezze.append((x["id"], c))
    print(f"clausole di livello '{a.livello}', bersaglio nominato, certezza {a.certezza}: {len(grezze)}")

    # un bersaglio puo' nominare piu' atti: si espande
    coppie = []
    for fonte, c in grezze:
        eredita = None
        for pezzo in spezza(c["bersaglio"]):
            cand = candidato(pezzo, eredita)
            if cand and cand[0]:
                eredita = cand[0]
            coppie.append((fonte, pezzo, cand, c))
    print(f"bersagli dopo l'espansione degli elenchi: {len(coppie)}")

    from neo4j import GraphDatabase
    drv = GraphDatabase.driver(os.environ["NEO4J_URI"],
                               auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]))
    with drv.session(database=os.environ.get("NEO4J_DATABASE", "neo4j")) as s:
        # tutte le norme con numero e anno, per risolvere senza una query per voce
        indice = collections.defaultdict(list)
        for r in s.run("MATCH (n:Norma) RETURN n.id AS id, n.anno AS anno, n.data AS data"):
            parti = (r["id"] or "").split("-")
            if len(parti) >= 3:
                try:
                    indice[(parti[0], int(parti[1]), int(parti[2]))].append(r["id"])
                except ValueError:
                    continue
        date = {r["id"]: str(r["data"])[:10] if r["data"] else None
                for r in s.run("MATCH (n:Norma) RETURN n.id AS id, n.data AS data")}
        archi = set()
        for r in s.run("MATCH (f:Norma)-[:ABROGA]->(b:Norma) RETURN f.id AS f, b.id AS b"):
            archi.add((r["f"], r["b"]))
    drv.close()
    print(f"norme indicizzate: {sum(len(v) for v in indice.values())}   archi esistenti: {len(archi)}")

    mucchi = {"CONFERMA": [], "NUOVA": [], "IRRISOLTO": []}
    perche = collections.Counter()
    for fonte, pezzo, cand, c in coppie:
        if not cand:
            mucchi["IRRISOLTO"].append({"fonte": fonte, "bersaglio": pezzo,
                                        "motivo": "numero, anno o tipo illeggibili",
                                        "citazione": c.get("citazione")})
            perche["numero, anno o tipo illeggibili"] += 1
            continue
        ids = indice.get(cand, [])
        if len(ids) != 1:
            motivo = "nessuna norma con questo id" if not ids else f"{len(ids)} norme omonime"
            mucchi["IRRISOLTO"].append({"fonte": fonte, "bersaglio": pezzo, "candidato": "-".join(map(str, cand)),
                                        "motivo": motivo, "citazione": c.get("citazione")})
            perche[motivo] += 1
            continue
        bid = ids[0]
        # il bersaglio non puo' essere posteriore alla fonte
        df, db = date.get(fonte), date.get(bid)
        if df and db and db > df:
            mucchi["IRRISOLTO"].append({"fonte": fonte, "bersaglio": pezzo, "candidato": bid,
                                        "motivo": "bersaglio posteriore alla fonte",
                                        "citazione": c.get("citazione")})
            perche["bersaglio posteriore alla fonte"] += 1
            continue
        voce = {"fonte": fonte, "bersaglio": bid, "comeScritto": pezzo,
                "citazione": c.get("citazione"), "certezza": c.get("certezza"),
                "decorrenza": c.get("decorrenza"), "salvezza": c.get("salvezza")}
        mucchi["CONFERMA" if (fonte, bid) in archi else "NUOVA"].append(voce)

    print()
    for k in ("CONFERMA", "NUOVA", "IRRISOLTO"):
        print(f"  {k:<10} {len(mucchi[k]):>5}")
    print()
    print("  perche' irrisolti:")
    for k, v in perche.most_common():
        print(f"    {v:>5}  {k}")

    nuove_fonti = {v["fonte"] for v in mucchi["NUOVA"]}
    print(f"\n  atti che guadagnerebbero un arco: {len(nuove_fonti)}")
    print(f"  archi nuovi proposti: {len(mucchi['NUOVA'])}  (oggi nel grafo: {len(archi)})")

    PROPOSTE.write_text(json.dumps(mucchi, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n  scritto: {PROPOSTE}")
    print("  Nulla nel grafo: sono proposte, da rileggere prima di scrivere.")


if __name__ == "__main__":
    main()
