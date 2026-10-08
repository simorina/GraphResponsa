"""
23 - Integra nel grafo il testo coordinato del Codice di Procedura Penale.

Il Codice di Procedura Penale (2 gennaio 1878) non era nell'archivio: il
portale pubblica gli atti nella forma in cui nascono, e il Codice e' anteriore
all'archivio. Lo nominavano 61 atti, in 111 commi, e 55 di quei commi lo
modificavano - la L-43/1963, la L-24/2022, la variazione di bilancio
L-132/2023 - ma nel grafo non c'era nulla a cui agganciarli. L'agente
ricostruiva un articolo dalla legge che l'aveva riscritto quando la ricerca la
trovava: chiesto dell'art. 200 il 07/10, ha letto la L-132/2023 art. 36. Un
articolo mai modificato non poteva leggerlo affatto, e di uno riscritto due
volte non sapeva quale fosse l'ultima versione.

Il testo coordinato del Consiglio (data/coordinati/codice procedura
penale.pdf, aggiornato al 28 gennaio 2026) ha la forma di quello del Codice
Penale, e se ne usano le funzioni di 10: articoli, note, modifiche,
abrogazioni. Le differenze sono tre:

  - il Codice non e' nel grafo: si crea il nodo L-0-1878, come si chiamano gli
    atti senza numero dell'Ottocento (il Codice Penale del 1865 e' L-0-1865);
  - il corpo e' composto a 9,96pt e la soglia di 10 lo mandava fra le note:
    qui e' 9;
  - i capoversi non rientrano. Un comma finisce dove la riga, chiusa da un
    punto, si ferma prima del margine destro, o comincia dove il testo numera
    i commi ("1.", "2 bis."). Col solo rientro, come nel Codice Penale, 254
    articoli su 262 restavano un comma solo e un elenco si spezzava a meta'
    frase (art. 200).

Le novelle si agganciano come nel Codice Penale (Q_NOVELLE di 10, stessa
origine); le abrogazioni si depositano in data/derivato/ e le scrive 08.

Dopo: 08_abrogazioni.py --scrivi (marca gli abrogati), 07_embeddings.py (i
commi nuovi non hanno vettore), 22_atti_gemelli.py --scrivi (dopo 08).

Uso:
    .venv/Scripts/python.exe src/23_codice_procedura_penale.py            # solo misura
    .venv/Scripts/python.exe src/23_codice_procedura_penale.py --scrivi
"""

import argparse
import importlib.util
import json
import re
import sys
from collections import Counter
from pathlib import Path

import fitz

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)


def _modulo(nome, file):
    spec = importlib.util.spec_from_file_location(nome, RADICE / "src" / file)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# Le funzioni si prendono da chi le ha collaudate sul Codice Penale.
cp = _modulo("codice_penale10", "10_codice_penale.py")

PDF_DEFAULT = RADICE / "data" / "coordinati" / "codice procedura penale.pdf"
EVIDENZE = RADICE / "data" / "derivato" / "abrogazioni_codice_procedura_penale.json"
NORMA = "L-0-1878"
TITOLO = "Codice di Procedura Penale (2 gennaio 1878)"
FONTE = cp.FONTE
SOGLIA_NOTE = 9

# Un comma numerato: "1.", "2 bis.", "3-ter." in apertura di riga, seguito dal
# testo. Gli articoli riscritti di recente (art. 200, dalla L-132/2023) li
# numerano cosi'.
RE_COMMA_NUMERATO = re.compile(
    r"^\d{1,2}\s*(?:[-\s]?(?:" + cp.ORDINALI + r"))?\s*\.\s+\S", re.I)
# La riga chiude una frase: punto, punto interrogativo o esclamativo, anche
# dentro virgolette o parentesi che si chiudono.
RE_FINE_FRASE = re.compile(r"[.!?][”\"»)\]]*$")
# Quanto prima del margine deve fermarsi una riga per dire che il capoverso e'
# finito. Le righe giustificate arrivano a ~542, quelle di chiusura molto prima
# (455, 528 col richiamo di nota): 10 punti separano i due casi.
SCARTO_MARGINE = 10


def righe(pdf):
    """Come cp.righe_pdf, con in piu' dove la riga finisce a destra.

    Si ricopia invece di estenderla perche' 10 spacchetta le sue righe in tre
    valori, e aggiungerne un quarto lo romperebbe. Il quarto serve qui: e' il
    solo segno che un capoverso e' finito (vedi estrai_articoli).
    """
    corpo, note = [], []
    for pagina in fitz.open(pdf):
        visive = {}
        for blocco in pagina.get_text("dict")["blocks"]:
            for riga in blocco.get("lines", []):
                span = riga["spans"]
                dim = max((s["size"] for s in span), default=0)
                if dim < SOGLIA_NOTE:
                    note.append("".join(s["text"] for s in span).rstrip())
                    continue
                visive.setdefault(round(riga["bbox"][1]), []).append((riga, dim))
        for quota in sorted(visive):
            pezzi = sorted(visive[quota], key=lambda r: r[0]["bbox"][0])
            testo, richiami = "", []
            for riga, dim in pezzi:
                for s in riga["spans"]:
                    if s["size"] < dim - 1 and s["text"].strip().isdigit():
                        richiami.append(int(s["text"].strip()))
                    else:
                        testo += s["text"]
                testo += " "
            corpo.append((re.sub(r"\s+", " ", testo).strip(), round(pezzi[0][0]["bbox"][0]),
                          richiami, round(max(r["bbox"][2] for r, _ in pezzi))))
    return corpo, note


def solo_codice(corpo):
    """Dal primo articolo a 'ALTRE NORME', come cp.solo_codice."""
    inizio = next(i for i, r in enumerate(corpo) if cp.RE_ART.match(r[0]))
    fine = next(i for i, r in enumerate(corpo) if r[0] == "ALTRE NORME")
    return corpo[inizio:fine]


def margine(corpo):
    """Dove arrivano le righe giustificate: la fine di riga piu' frequente."""
    fini = Counter(round(f / 2) * 2 for t, x, _, f in corpo if t and x < cp.X_RIENTRO)
    return fini.most_common(1)[0][0]


def estrai_articoli(corpo, destra):
    """Gli articoli coi loro commi. La struttura e' quella di cp.estrai_articoli;
    cambia solo dove comincia un comma (vedi l'intestazione)."""
    articoli, corrente, precedente = [], None, None
    for testo, x, richiami, fine in corpo:
        m = cp.RE_ART.match(testo)
        if m:
            numero = m.group(1) + ("-" + m.group(2).lower() if m.group(2) else "")
            corrente = {"numero": numero, "rubrica": None, "commi": [], "note": list(richiami)}
            articoli.append(corrente)
            precedente = None
            continue
        if corrente is None or not testo:
            continue
        corrente["note"] += richiami
        if cp.RE_PARTIZIONE.match(testo) or re.fullmatch(r"\d{1,3}", testo):
            continue
        # Intestazioni di capitolo e titoli centrati ("CAP. I.", "Delle azioni
        # nascenti dai reati."), e quelle tutte maiuscole: non sono testo.
        if x >= cp.X_CENTRATO and "[" not in testo:
            continue
        if testo.upper() == testo and re.search(r"[A-ZÀ-Ù]{3}", testo) and "[" not in testo:
            continue
        nuovo = (not corrente["commi"]
                 or RE_COMMA_NUMERATO.match(testo) is not None
                 or (precedente is not None
                     and precedente[1] < destra - SCARTO_MARGINE
                     and RE_FINE_FRASE.search(precedente[0]) is not None
                     and (testo[:1].isupper() or testo[:1].isdigit() or testo[:1] in "[«“\"")))
        if nuovo:
            corrente["commi"].append([testo])
        else:
            corrente["commi"][-1].append(testo)
        precedente = (testo, fine)
    return articoli


# Le note del Codice di Procedura Penale non elencano sempre le modifiche sotto
# "Modifiche legislative", come quelle del Codice Penale. Le forme in piu':
#   - l'intestazione dell'atto anche fuori da quell'elenco, e anche non per
#     prima: "Legge 2 marzo 2022 n.24, Articolo 1: 1. Gli articoli da 53 a 58
#     ... sono sostituiti" apre la nota dei 53-bis ... 58-terdecies, e in quella
#     del 58-quater segue "Legge 23 dicembre 2022 n.171, articolo 25:";
#   - l'atto senza numero, come le leggi del 1913: "Legge 24 maggio 1913,
#     Articolo 1:" (artt. 174 e 183). E' la L-0-1913;
#   - il testo originario con l'atto per esteso: "Testo originario (Legge 2
#     marzo 2022 n.24, Articolo 23)" (97-bis, 98-bis, 136-bis, 196-bis...) o
#     abbreviato con l'articolo fuori: "(Legge n.100/2013) Art. 13";
#   - "Articolo cosi' introdotto dalla Legge 29 luglio 2013 n.100, Articolo 13";
#   - l'"Articolo Unico" del Decreto Delegato n.12/2026, e l'intestazione senza
#     i due punti ("Legge 24 febbraio 2000 n.20, Articolo 4 Gli articoli 200 e
#     201..."), dove l'espressione di 10 trova l'atto ma non l'articolo.
# Con la sola forma di 10 nove delle diciannove leggi che il frontespizio
# dichiara modificanti non erano legate al Codice. Resta fuori la L-83-1992, e
# di proposito: il PDF la nomina solo nelle note che INTERPRETANO ("la
# disposizione deve considerarsi abrogata ai sensi della Legge 28 ottobre 1992
# n.83"), commenti del curatore su una legge che l'articolo non lo nomina.
_ESTREMI = (r"(?:\s+\d{1,2}\s+(?:" + cp.MESI + r")\s+(?P<anno>\d{4})\s*,?\s*n\.?\s*(?P<numero>\d+)"
            r"|\s*n\.?\s*(?P<numero2>\d+)\s*/\s*(?P<anno2>\d{4})"
            r"|\s+\d{1,2}\s+(?:" + cp.MESI + r")\s+(?P<anno3>\d{4})(?!\s*,?\s*n\.?\s*\d))")
_ATTO = r"(?P<tipo>" + cp.TIPO + r")" + _ESTREMI
_ARTICOLO = r"\s*,?\s*(?:Articolo|Art\.?)\s*(?P<articolo>Unico|\d+(?:[\s-](?:" + cp.ORDINALI + r"))?)\b"
RE_INTESTAZIONE = re.compile(_ATTO + _ARTICOLO + r"(?:\s*,\s*(?:ultimo\s+)?comma\s+[^:“\"]{1,15}?)?\s*:", re.I)
RE_INTRODOTTO = re.compile(
    r"(?:cos[iì]['’]?)\s+(?:introdott|aggiunt|inserit|sostituit)\w*\s+dal(?:la|lo|l['’])?\s*"
    + _ATTO + _ARTICOLO, re.I)
RE_ORIGINE_ESTESA = re.compile(r"Testo originario\s*\(\s*" + _ATTO + _ARTICOLO, re.I)
RE_ORIGINE_BREVE = re.compile(
    r"Testo originario\s*\(\s*(?P<tipo>" + cp.TIPO + r")\s*n\.?\s*(?P<numero2>\d+)\s*/\s*(?P<anno2>\d{4})\s*\)"
    + _ARTICOLO, re.I)
RE_ATTO_ARTICOLO = re.compile(_ATTO + _ARTICOLO, re.I)


def _estremi(m):
    """(numero, anno) dell'atto; 0 per gli atti senza numero."""
    g = m.groupdict()
    if g.get("anno3"):
        return 0, int(g["anno3"])
    return int(g.get("numero") or g["numero2"]), int(g.get("anno") or g["anno2"])


def _modifica(m, testo=""):
    articolo = m.group("articolo")
    numero, anno = _estremi(m)
    return {"tipo": re.sub(r"\s+", " ", m.group("tipo")).strip(),
            "anno": anno, "numero": numero,
            "articolo": "Unico" if articolo.lower() == "unico" else re.sub(r"\s+", "-", articolo.lower()),
            "comma": None, "testo": testo}


def nomina(nota, numero):
    """La nota nomina l'articolo: "97-bis", "97 bis", "58- decies"."""
    base, _, suffisso = numero.partition("-")
    coda = r"\s*-?\s*" + suffisso if suffisso else r"(?!\s*-?\s*(?:" + cp.ORDINALI + r")\b)"
    return re.search(r"(?<![\d.,])" + base + coda + r"(?![\d])", nota, re.I) is not None


def modifiche(nota, numero):
    """Le modifiche della nota: quelle che legge 10 e le forme del Codice di
    Procedura Penale. Le forme nuove valgono solo se la nota nomina l'articolo
    a cui e' attaccata: i vecchi artt. 58-bis e 58-ter, introdotti dalla
    L-100-2013 e poi sostituiti dalla L-24-2022, restano fra quadre dentro
    l'art. 58-nonies con le loro note, e la L-100-2013 finiva sul 58-nonies."""
    fuori = cp.modifiche(nota)
    for x in fuori:
        if not x["articolo"]:
            m = next((m for m in RE_ATTO_ARTICOLO.finditer(nota)
                      if _estremi(m) == (x["numero"], x["anno"])), None)
            if m:
                x["articolo"] = _modifica(m)["articolo"]
    if not nomina(nota, numero):
        return fuori

    def nuova(x):
        return not any((y["numero"], y["anno"], y["articolo"]) == (x["numero"], x["anno"], x["articolo"])
                       for y in fuori)

    # Il testo di un'intestazione arriva fino alla successiva, come in 10: e'
    # li' che abroganti() cerca la formula d'abrogazione.
    intestazioni = list(RE_INTESTAZIONE.finditer(nota))
    for i, m in enumerate(intestazioni):
        fine = intestazioni[i + 1].start() if i + 1 < len(intestazioni) else len(nota)
        x = _modifica(m, nota[m.end():fine].strip())
        if nuova(x):
            fuori.append(x)
    for espressione in (RE_INTRODOTTO, RE_ORIGINE_ESTESA, RE_ORIGINE_BREVE):
        for m in espressione.finditer(nota):
            x = _modifica(m)
            if nuova(x):
                fuori.append(x)
    return fuori


def leggi(pdf):
    corpo, righe_note = righe(pdf)
    codice = solo_codice(corpo)
    articoli = cp.rifinisci(estrai_articoli(codice, margine(codice)))
    quante = max((n for a in articoli for n in a["note"]), default=0)
    note = cp.spezza_note(righe_note, quante)
    for a in articoli:
        a["modifiche"], a["origine"] = [], None
        for n in a["note"]:
            testo = note.get(n, "")
            a["modifiche"] += modifiche(testo, a["numero"])
            a["origine"] = a["origine"] or cp.origine(testo)
    aggiornato = next((m.group(1).strip().lower() for t, _, _, _ in corpo[:400]
                       for m in [cp.RE_AGGIORNATO.search(t)] if m), None)
    return articoli, note, aggiornato


Q_NORMA = """
MERGE (n:Norma {id: $id})
  ON CREATE SET n.tipo = 'Legge', n.numero = 0, n.anno = 1878,
                n.data = date('1878-01-02'), n.caricata = true
SET n:Legge, n.titolo = $titolo
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", default=str(PDF_DEFAULT))
    ap.add_argument("--scrivi", action="store_true")
    args = ap.parse_args()

    pdf = Path(args.pdf)
    if not pdf.exists():
        sys.exit(f"PDF non trovato: {pdf}")
    articoli, note, aggiornato = leggi(pdf)
    numeri = [a["numero"] for a in articoli]
    doppi = [n for n, c in Counter(numeri).items() if c > 1]
    print(f"\n  {pdf.name} - {FONTE}, aggiornato al {aggiornato}")
    print(f"  articoli {len(articoli)} (da {numeri[0]} a {numeri[-1]}, col suffisso "
          f"{sum('-' in n for n in numeri)}) | numeri ripetuti {doppi}")
    print(f"  commi {sum(len(a['commi']) for a in articoli)} | per articolo "
          f"{sorted(Counter(min(len(a['commi']), 6) for a in articoli).items())}")
    print(f"  abrogati {sum(a['abrogato'] for a in articoli)} | abrogati in parte "
          f"{sum(a['abrogatoInParte'] for a in articoli)} | note {len(note)}")
    for n in ("7", "200"):
        a = next((x for x in articoli if x["numero"] == n), None)
        if a:
            print(f"  art. {n}: {len(a['commi'])} commi")
            for c in a["commi"]:
                print(f"     | {c[:110]}")

    g = cp.grafo()
    esiste = g.query("MATCH (n:Norma {id: $n}) RETURN n.titolo AS t", {"n": NORMA})
    print(f"\n  nodo {NORMA}: {'esiste gia' if esiste else 'da creare'}")
    atti = {}
    for a in articoli:
        for m in a["modifiche"] + ([a["origine"]] if a["origine"] else []):
            atti.setdefault(cp.id_atto(m), []).append((a, m))
    noti = {r["id"] for r in g.query(
        "UNWIND $ids AS id MATCH (n:Norma {id: id}) RETURN n.id AS id", {"ids": sorted(atti)})}
    novelle = [{"atto": aid, "articolo": m["articolo"], "bersaglio": f"{NORMA}/art-{a['numero']}",
                "numeroBersaglio": re.match(r"\d+", a["numero"]).group(0)}
               for aid, coppie in atti.items() if aid in noti
               for a, m in coppie if m["articolo"]]
    senza_articolo = sum(1 for coppie in atti.values() for _, m in coppie if not m["articolo"])
    print(f"  atti modificanti {len(atti)} | in archivio {len(noti)} | assenti "
          f"{sorted(set(atti) - noti)}")
    print(f"  novelle agganciabili {len(novelle)} | senza articolo dell'atto (non agganciabili) "
          f"{senza_articolo}")
    evidenze = [{"articolo": a["numero"], "fonti": cp.abroganti(a)} for a in articoli if a["abrogato"]]
    for e in evidenze:
        print(f"   abrogato art. {e['articolo']:<8} {', '.join(e['fonti']) or '(fonte non dichiarata)'}")

    if not args.scrivi:
        print("\n  Nulla scritto. Aggiungi --scrivi per applicare al grafo.")
        return

    g.query(Q_NORMA, {"id": NORMA, "titolo": TITOLO})
    for i, a in enumerate(articoli, 1):
        a["id"] = f"{NORMA}/art-{a['numero']}"
        a["ordine"] = i
        a["commiId"] = [f"{a['id']}/c-{k}" for k in range(1, len(a["commi"]) + 1)]
    for i in range(0, len(articoli), 200):
        lotto = articoli[i:i + 200]
        g.query(cp.Q_ARTICOLI, {"norma": NORMA, "fonte": FONTE, "aggiornato": aggiornato,
                                "articoli": [{k: a[k] for k in ("id", "numero", "rubrica", "testo", "ordine")}
                                             for a in lotto]})
        g.query(cp.Q_PULISCI_COMMI, {"articoli": [{"id": a["id"], "commiId": a["commiId"]} for a in lotto]})
        g.query(cp.Q_COMMI, {"commi": [
            {"articoloId": a["id"], "id": cid, "numero": str(k), "ordine": k, "testo": testo}
            for a in lotto for k, (cid, testo) in enumerate(zip(a["commiId"], a["commi"]), 1)]})
    g.query(cp.Q_PULISCI_NOVELLE, {"norma": NORMA, "origine": FONTE})
    for i in range(0, len(novelle), 200):
        g.query(cp.Q_NOVELLE, {"novelle": novelle[i:i + 200], "origine": FONTE})
    EVIDENZE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENZE.write_text(json.dumps(
        {"norma": NORMA, "fonte": FONTE, "aggiornatoAl": aggiornato,
         "articoli": [{**e, "articoloId": f"{NORMA}/art-{e['articolo']}"} for e in evidenze]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    conta = g.query("""
        MATCH (n:Norma {id: $n})-[:HA_ARTICOLO]->(a:Articolo)
        OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
        WITH n, count(DISTINCT a) AS articoli, count(c) AS commi
        OPTIONAL MATCH (n)-[:HA_ARTICOLO]->()<-[r:CITA_ARTICOLO {origine: $o}]-()
        RETURN articoli, commi, count(r) AS novelle
    """, {"n": NORMA, "o": FONTE})[0]
    print(f"\n  scritto {NORMA}: {conta['articoli']} articoli, {conta['commi']} commi, "
          f"{conta['novelle']} archi di novella")
    print(f"  evidenze di abrogazione in {EVIDENZE.relative_to(RADICE)} ({len(evidenze)} articoli)")
    print("\n  Ora: 08_abrogazioni.py --scrivi, 07_embeddings.py, 22_atti_gemelli.py --scrivi.")


if __name__ == "__main__":
    main()
