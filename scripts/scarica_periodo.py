"""Scarica dall'archivio gli atti di un intervallo di date, non di pagine.

`01_scrape.py` scorre l'archivio per pagine, un tipo d'atto per volta: giusto
per la prima costruzione, inservibile per tenerlo aggiornato, perche' "le
ultime due pagine di ogni tipo" non e' un periodo. Qui si danno due date.

Quattro cose del portale, misurate il 03/11/2026 e non deducibili dal form:

1. `P0_tipo` NON puo' essere vuoto. Il form offre "Tutti i tipi" con valore
   "", ma la ricerca risponde 200 con zero risultati - uguale a "non c'e'
   niente di nuovo", che e' il modo peggiore di sbagliare. Si itera sui 16
   valori veri, letti dal form.
2. `annoiniziale` e `annofinale` sono ignorati: il totale resta identico con e
   senza. Il periodo si filtra qui, non sul server.
3. I valori di `P0_tipo` sono termini lucene, non tipi esatti: `+Legge` pesca
   anche "Decreto - Legge" e "Legge Qualificata". Gli insiemi si sovrappongono
   e i risultati vanno deduplicati per schedaId.
4. `P0_orderBy=data_ordered,numero` con `P0_order=desc,desc` funziona e da' un
   ordine cronologico inverso pulito. E' cio' che permette di fermarsi: appena
   una pagina e' tutta anteriore all'inizio del periodo, quel tipo e' finito.

La data per decidere dove fermarsi si legge dal TITOLO, che e' l'unica cosa che
la pagina dei risultati porta; quella che finisce in `scheda.json` viene dalla
scheda, come sempre. Un titolo illeggibile non fa scartare l'atto: lo fa
passare, e sara' `scarica_uno` a saltarlo se e' gia' su disco.

Uso:
    .venv/Scripts/python.exe scripts/scarica_periodo.py 2026-09-01 2026-10-31
    .venv/Scripts/python.exe scripts/scarica_periodo.py 2026-09-01 2026-10-31 --elenca
"""
import argparse
import datetime
import importlib.util
import re
import sys
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

_spec = importlib.util.spec_from_file_location("scrape", RADICE / "src" / "01_scrape.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

from bs4 import BeautifulSoup       # noqa: E402

# I 16 valori di P0_tipo come il form li scrive, refuso compreso
# ("Costituziuonale"): sono termini lucene e vanno passati alla lettera.
TIPI = [
    "+Legge",
    "+Legge AND +Costituzionale",
    "+Legge AND +Qualificata",
    "+Legge AND +Revisione AND +Costituziuonale",
    "+Decreto",
    "+Decreto AND +Reggenziale",
    "+Decreto AND +Legge",
    "+Decreto AND +Consiliare",
    "+Decreto AND +Delegato",
    "+Regolamento",
    "+Notifica",
    "+Statuto",
    "+Verbale",
    "+Ordinanza",
    "+Errata AND +Corrige",
    "+Non AND +definito",
]

MESI = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
        "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10,
        "novembre": 11, "dicembre": 12}
RE_DATA = re.compile(r"(\d{1,2})\s+(" + "|".join(MESI) + r")\s+((?:19|20)\d{2})", re.I)

# La riga sotto il titolo, nel primo fratello della card: porta tipo, numero e
# data in chiaro - "Ordinanza numero 2 del 30/05/2003". E' la sola fonte di
# data affidabile della pagina dei risultati: il TITOLO non ce l'ha per tutti i
# tipi, e fidarsi di quello significa non filtrare affatto le ordinanze e le
# notifiche, che hanno titoli descrittivi ("occupazione temporanea d'urgenza").
RE_ESTREMI = re.compile(r"^(.*?)\s+numero\s+(\S+)\s+del\s+(\d{1,2})/(\d{1,2})/(\d{4})", re.I)

PAGINE_MAX = 8          # oltre, qualcosa non va nell'ordinamento: meglio dirlo


def data_dal_titolo(titolo):
    m = RE_DATA.search(titolo or "")
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), MESI[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None


def estremi_accanto(card):
    """(tipo, numero, data) dalla riga accanto alla card, o (None, None, None).

    Si guardano i primi fratelli, non solo il primo: la pagina alterna div di
    impaginazione e non garantisce la posizione.
    """
    n = card
    for _ in range(4):
        n = n.find_next_sibling()
        if n is None:
            return None, None, None
        m = RE_ESTREMI.match(" ".join(n.get_text(" ", strip=True).split()))
        if m:
            try:
                d = datetime.date(int(m.group(5)), int(m.group(4)), int(m.group(3)))
            except ValueError:
                d = None
            return m.group(1).strip(), m.group(2), d
    return None, None, None


def pagina_di(tipo, pagina):
    """I risultati di una pagina, in ordine cronologico inverso."""
    params = dict(S.PARAMS_BASE, P0_tipo=tipo, P0_pagina=str(pagina),
                  P0_orderBy="data_ordered,numero", P0_order="desc,desc")
    html = S.html_di(S.get(S.ARCHIVIO, params=params))
    soup = BeautifulSoup(html, "lxml")
    fuori = []
    for card in soup.select('div[id^="card_"]'):
        h3 = card.find("h3")
        link = card.find("a", href=re.compile(r"documento\d+\.html"))
        if not h3 or not link:
            continue
        titolo = S.normalizza(h3.get_text(" ", strip=True))
        sid = card["id"].replace("card_", "")
        did = re.search(r"documento(\d+)\.html", link["href"]).group(1)
        base = f"{S.BASE}/on-line/home/archivio-leggi-decreti-e-regolamenti"
        tipo_riga, numero, data = estremi_accanto(card)
        fuori.append({
            "schedaId": sid,
            "documentoId": did,
            "titolo": titolo,
            "tipoRiga": tipo_riga,
            "numeroRiga": numero,
            # la riga accanto alla card; il titolo resta come ripiego
            "data": data or data_dal_titolo(titolo),
            "dataCerta": data is not None,
            "urlScheda": f"{base}/scheda{sid}.html",
            "urlDocumento": f"{base}/documento{did}.html",
        })
    return fuori


def raccogli(da, a):
    """Gli atti dell'intervallo, deduplicati per schedaId.

    Restituisce anche le righe di cui non si e' letta la data: non si prendono
    - senza data, "nel periodo" non vuol dire niente, e la prima versione di
    questo script si tirava dentro atti dell'Ottocento - ma si contano e si
    dicono, perche' una riga scartata in silenzio e' un atto che manca.
    """
    trovati, visti, senza_data = {}, set(), []
    for tipo in TIPI:
        preso = 0
        for pagina in range(1, PAGINE_MAX + 1):
            time.sleep(S.PAUSA)
            try:
                righe = pagina_di(tipo, pagina)
            except Exception as e:
                print(f"   {tipo}: pagina {pagina} non letta ({type(e).__name__}), si passa")
                break
            if not righe:
                break
            for r in righe:
                if r["data"] is None:
                    senza_data.append((tipo, r))
                    continue
                if da <= r["data"] <= a and r["schedaId"] not in visti:
                    visti.add(r["schedaId"])
                    trovati[r["schedaId"]] = r
                    preso += 1
            date = [r["data"] for r in righe if r["data"]]
            # l'ordine e' decrescente: se tutta la pagina e' anteriore
            # all'inizio del periodo, questo tipo e' esaurito
            if date and max(date) < da:
                break
        else:
            print(f"   {tipo:<44} ATTENZIONE: {PAGINE_MAX} pagine senza uscire dal "
                  f"periodo, potrebbe mancare qualcosa")
        print(f"   {tipo:<44} {preso:>3} nel periodo")
    return trovati, senza_data


def main():
    p = argparse.ArgumentParser()
    p.add_argument("da", help="data iniziale, AAAA-MM-GG")
    p.add_argument("a", help="data finale compresa, AAAA-MM-GG")
    p.add_argument("--elenca", action="store_true",
                   help="mostra cosa scaricherebbe e non scarica")
    args = p.parse_args()
    da = datetime.date.fromisoformat(args.da)
    a = datetime.date.fromisoformat(args.a)

    print(f"periodo: {da} .. {a}   tipi da interrogare: {len(TIPI)}\n")
    trovati, senza_data = raccogli(da, a)
    righe = sorted(trovati.values(),
                   key=lambda r: (r["data"] or datetime.date.min), reverse=True)
    print(f"\natti distinti nel periodo: {len(righe)}")
    if senza_data:
        print(f"righe senza data leggibile, NON prese: {len(senza_data)}")
        for tipo, r in senza_data[:5]:
            print(f"     [{tipo}] {r['titolo'][:80]}")
        if len(senza_data) > 5:
            print(f"     ... e altre {len(senza_data) - 5}")

    indice = S.carica_indice()
    nuovi = [r for r in righe if r["schedaId"] not in indice]
    print(f"   di cui mai scaricati: {len(nuovi)}")
    print(f"   gia' in archivio    : {len(righe) - len(nuovi)}\n")
    for r in righe:
        segno = " " if r["schedaId"] in indice else "+"
        print(f"  {segno} {str(r['data']):<11} {(r['tipoRiga'] or '?'):<24} "
              f"n.{(r['numeroRiga'] or '?'):<6} {r['titolo'][:62]}")

    if args.elenca:
        print("\nNulla scaricato (--elenca).")
        return
    if not nuovi:
        print("\nNiente da scaricare.")
        return

    print(f"\n=== scarico {len(nuovi)} atti")
    fatti, falliti = [], []
    for i, r in enumerate(nuovi, 1):
        try:
            nid = S.scarica_uno(r, indice)
        except Exception as e:
            falliti.append((r["titolo"][:70], f"{type(e).__name__}: {str(e)[:90]}"))
            print(f"  {i:>3}/{len(nuovi)}  ERRORE  {r['titolo'][:70]}")
            continue
        if nid:
            fatti.append(nid)
            print(f"  {i:>3}/{len(nuovi)}  {nid:<16} {r['titolo'][:70]}")
        S.salva_indice(indice)

    print(f"\n  scaricati: {len(fatti)}   falliti: {len(falliti)}")
    for t, e in falliti:
        print(f"     {t}  ->  {e}")
    if fatti:
        print("\n  Ora: 02_parse, 03_load, 04_verify.")


if __name__ == "__main__":
    main()
