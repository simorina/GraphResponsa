"""
Revisione della vigenza, una legge per volta, dal PDF di origine.

Lo scopo non e' marcare: e' SAPERE. Per ogni atto si confronta il documento in
`data/raw/<id>/testo.pdf` con cio' che il grafo ne dice, e si registra l'esito
in un registro riprendibile: cosi' si sa sempre quante leggi sono state viste
e quali restano. Senza il registro una revisione da undicimila atti non si puo'
ne' interrompere ne' riprendere, e non si sa mai a che punto e'.

Tre confronti, in ordine di quanto costano se sbagliati:

1. VIGENZA. Il PDF contiene una clausola di cessazione (abrogato, soppresso,
   revocato, cessa di avere efficacia...) e il grafo non ha nessun arco ABROGA
   che esca da questo atto? Allora quella clausola non e' stata letta, e
   qualche norma risulta viva senza esserlo. E' il buco che conta: il
   riconoscimento attuale copre il 43% delle clausole.
   Il contrario - archi nel grafo senza clausola nel testo - e' il falso
   positivo, che e' l'errore peggiore disponibile perche' nega un diritto.

2. STRUTTURA. Gli articoli nel grafo coincidono con quelli parsati? E quanti
   articoli hanno un solo comma implicito numerato "1"? Quello e' il muro del
   parser: finche' un articolo e' un comma solo, "il secondo comma" non ha un
   nodo da marcare, e nessuna lettura puo' rimediare.

3. ANAGRAFICA. Anno fuori da ogni intervallo plausibile, titolo vuoto. Un atto
   datato 2224 non puo' essere abrogato da nulla, perche' il riconoscitore
   scarta i bersagli posteriori alla fonte.

Uso:
    .venv/Scripts/python.exe scripts/revisione_vigenza.py                # 200 atti
    .venv/Scripts/python.exe scripts/revisione_vigenza.py --quante 2000
    .venv/Scripts/python.exe scripts/revisione_vigenza.py --tutte
    .venv/Scripts/python.exe scripts/revisione_vigenza.py --quante 500 --scrivi
    .venv/Scripts/python.exe scripts/revisione_vigenza.py --rivedi       # azzera e riparte

Il registro sta in data/revisione-vigenza.jsonl, una riga per atto, e si
riprende da solo: gli atti gia' presenti non si rileggono. Con --scrivi
l'avanzamento si deposita anche nel grafo come (:RevisioneVigenza), accanto a
(:StatoVigenza) di 08, cosi' chi interroga il grafo sa fin dove si e' guardato.
Senza --scrivi il grafo non viene toccato: si legge, e si scrive solo il file.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

RAW = RADICE / "data" / "raw"
PARSED = RADICE / "data" / "parsed"
REGISTRO = RADICE / "data" / "revisione-vigenza.jsonl"

# I verbi della cessazione. La rete e' larga di proposito: qui non si decide
# niente, si decide solo se un atto MERITA di essere guardato. Un candidato in
# piu' costa una riga nel registro; uno in meno e' una norma che resta viva per
# sbaglio.
# Il giro completo sugli 11.156 atti ha misurato dove la rete larga sbagliava,
# e la correzione e' qui. "revocat", "revoca" e "annullat" sono stati togliere:
# in italiano giuridico colpiscono quasi sempre ATTI AMMINISTRATIVI, non norme -
# la revoca di un'abilitazione (L-24-1986), di un'interdizione (L-0-1911), di un
# atto di fondazione (L-68-1990), l'annullamento di una sentenza (D-0-1999). Su
# sei Leggi segnalate e rilette a mano erano rumore sei volte su sei, e
# tenendoli i candidati passavano da 575 a 1.296.
VERBI = re.compile(
    r"abrogat[oaie]\b|abroga\b|abrogano\b|soppress[oaie]\b"
    r"|cessa(?:no)?\s+di\s+avere\s+(?:efficacia|vigore|applicazione)"
    r"|perd(?:e|ono)\s+efficacia|privo\s+di\s+efficacia"
    r"|non\s+ha\s+piu['’]?\s+vigore|cessano\s+di\s+applicarsi",
    re.I)

# Le forme STORICHE: l'atto RACCONTA un'abrogazione disposta da altri, non la
# dispone. In L-18-1920: "Decreto 5 Luglio 1906, il quale venne abrogato dallo
# art. 37 della Legge Elettorale 6 Maggio 1909". La citazione accanto c'e', il
# bersaglio e' nominato, e non c'e' niente da marcare su questo atto.
STORICA = re.compile(
    r"(?:venne|vennero|fu|furono|era|erano|sono\s+stat[ie]|e['’]\s+stat[oa]"
    r"|gia['’])\s+(?:stat[oaie]\s+)?abrogat",
    re.I)

# Il verbo da solo non basta, e il primo giro l'ha dimostrato subito: in
# D-0-1902, un trattato di estradizione, "soppressione" e' un REATO - "Ratto,
# occultazione, soppressione, sostituzione o supposizione di un infante" - non
# una clausola. Lo stesso vale per "la revoca della licenza" o "annullato il
# contratto": sono effetti su atti amministrativi, non su norme.
#
# Una clausola di cessazione nomina sempre il suo bersaglio, e il bersaglio e'
# una norma o una sua parte. Si chiede percio' che entro FINESTRA caratteri dal
# verbo ci sia un riferimento normativo. Non e' una garanzia - serve a separare
# i candidati dal rumore, non a decidere - ma togliere il rumore e' la
# condizione perche' il registro si possa leggere.
# Il primo giro con la sola parola "legge" nella finestra non bastava: su
# quattro casi riletti a mano, tre erano atti amministrativi - "revoca della
# licenza d'esercizio", "il sequestro delle stalle sono revocati", "sentenza
# annullata o sospesa" - dove accanto al verbo la parola legge compare per
# altre ragioni. Il discriminante vero e' che il bersaglio sia una CITAZIONE:
# un tipo d'atto con un numero, o un numero con un anno, o un articolo.
CITAZIONE = re.compile(
    r"(?:legge|decreto|regolamento|ordinanza|statuto)[^.;]{0,60}?n\.?\s*\d+"
    r"|n\.?\s*\d+[^.;]{0,30}?\b(?:19|20)\d{2}\b"
    r"|\b\d{1,4}\s*/\s*(?:19|20)\d{2}\b"
    r"|[A-Z]{1,3}-\d+-\d{4}"
    r"|\bartt?\.?\s*\d+|\barticolo\s+\d+|\bcomma\s+\d+",
    re.I)

# Le clausole generali: reali, giuridicamente pesanti, e per costruzione non
# marcabili perche' non nominano nessuno. Il prompt dell'agente le tratta gia'
# a parte ("la norma anteriore vale solo in quanto compatibile"), e qui vanno
# contate separatamente: confonderle coi bersagli mancati gonfierebbe il buco.
# La forma "tutte le disposizioni contrarie o incompatibili" mancava, e L-12-1962
# finiva percio' fra i bersagli nominati: la clausola e' generale, il bersaglio
# non esiste, e contarla come buco gonfia il conto.
GENERALE = re.compile(
    r"ogni\s+(?:altra\s+)?(?:precedente\s+)?(?:disposizion|norm)"
    r"|tutt[ei]\s+(?:le\s+)?(?:disposizion|norm)"
    r"|(?:norme|disposizioni)\s+(?:in\s+contrasto|contrarie)"
    r"|quanto\s+in\s+contrasto|tacitamente\s+abrogat|incompatibil",
    re.I)
FINESTRA = 160


def classifica_clausole(testo):
    """Separa i verbi di cessazione in tre mucchi.

    Restituisce (con_bersaglio, generali). Il terzo mucchio - il verbo senza
    ne' citazione ne' formula generale - e' rumore e non si restituisce: sono
    revoche di licenze, annullamenti di sentenze, soppressioni che sono reati.
    """
    con_bersaglio, generali = [], []
    for m in VERBI.finditer(testo):
        intorno = testo[max(0, m.start() - FINESTRA):m.end() + FINESTRA]
        if STORICA.search(intorno):
            continue                      # racconta, non dispone
        # L'ordine di questi due controlli non e' indifferente, e averlo messo
        # al contrario e' costato 44 falsi allarmi e un numero sottostimato.
        # Una clausola fa spesso ENTRAMBE le cose nella stessa frase:
        #   "E' abrogato il Regolamento 18 maggio 2016 n.9 nonche' ogni altra
        #    norma in contrasto con la presente legge"   (L-167-2022)
        # Cercando prima la formula generale, il bersaglio nominato finiva nel
        # mucchio sbagliato e sembrava che il grafo avesse marcato senza
        # clausola. Il bersaglio nominato viene prima: e' quello che si marca.
        if CITAZIONE.search(intorno):
            con_bersaglio.append(m.group(0))
        elif GENERALE.search(intorno):
            generali.append(m.group(0))
    return con_bersaglio, generali


def normalizza(t):
    """L'accento combinante e l'apostrofo tipografico.

    Nella storia di questo progetto un dettaglio di codifica ha dimezzato il
    recall senza che nulla segnalasse un errore (candidati da 1.728 a 1.114):
    il testo si normalizza prima di cercarci dentro, sempre.
    """
    return (t or "").replace("̀", "").replace("’", "'")


def testo_pdf(percorso):
    import pymupdf
    try:
        with pymupdf.open(percorso) as doc:
            return " ".join(p.get_text() for p in doc)
    except Exception as e:
        return f"__ERRORE__{type(e).__name__}: {e}"


def letti():
    """Gli id gia' rivisti, per riprendere dove si era rimasti."""
    if not REGISTRO.exists():
        return set()
    visti = set()
    with REGISTRO.open(encoding="utf-8") as f:
        for riga in f:
            try:
                visti.add(json.loads(riga)["id"])
            except Exception:
                continue    # una riga troncata da un'interruzione non ferma la ripresa
    return visti


def dal_grafo(grafo, ids):
    """Cio' che il grafo dice di questi atti, in una query sola per lotto."""
    q = """
    UNWIND $ids AS id
    OPTIONAL MATCH (n:Norma {id: id})
    OPTIONAL MATCH (n)-[:HA_ARTICOLO|HA_PARTIZIONE*1..3]->(a:Articolo)
    WITH id, n, collect(DISTINCT a) AS arts
    OPTIONAL MATCH (n)-[:ABROGA]->(b:Norma)
    WITH id, n, arts, collect(DISTINCT b.id) AS abroga
    // Le marcature che nominano QUESTO atto come autore. La direzione conta:
    // n.abrogata dice che l'atto e' stato ucciso, non che ha ucciso. Qui
    // serve il contrario, perche' la domanda e' se le clausole che l'atto
    // SCRIVE sono state lette.
    OPTIONAL MATCH (v:Articolo) WHERE id IN coalesce(v.abrogatoDa, [])
                                   OR id IN coalesce(v.partiAbrogateDa, [])
    WITH id, n, arts, abroga, count(DISTINCT v) AS artVittime
    OPTIONAL MATCH (c:Comma) WHERE id IN coalesce(c.abrogatoDa, [])
    WITH id, n, arts, abroga, artVittime, count(DISTINCT c) AS commaVittime
    OPTIONAL MATCH (m:Norma) WHERE id IN coalesce(m.partiAbrogateDa, [])
    RETURN id,
           n IS NOT NULL               AS esiste,
           n.anno                      AS anno,
           n.titolo                    AS titolo,
           size(arts)                  AS articoli,
           coalesce(n.abrogata, false) AS abrogata,
           abroga                      AS abrogaQuesti,
           artVittime                  AS articoliCheHaAbrogato,
           commaVittime                AS commiCheHaAbrogato,
           count(DISTINCT m)           AS normeConPartiCheHaAbrogato
    """
    return {r["id"]: r for r in grafo.query(q, params={"ids": list(ids)})}


def rivedi(id_atto, g):
    """Il verdetto su un atto: le anomalie trovate, e le misure che le spiegano."""
    anomalie = []
    if not g.get("esiste"):
        return ["assente dal grafo"], {}

    pdf = RAW / id_atto / "testo.pdf"
    if not pdf.exists():
        anomalie.append("nessun testo.pdf fra i sorgenti")
        testo = ""
    else:
        testo = normalizza(testo_pdf(pdf))
        if testo.startswith("__ERRORE__"):
            anomalie.append(f"PDF illeggibile: {testo[10:90]}")
            testo = ""

    # 1. vigenza
    con_bersaglio, generali = classifica_clausole(testo) if testo else ([], [])
    clausole, generiche = len(con_bersaglio), len(generali)
    archi = len([x for x in (g.get("abrogaQuesti") or []) if x])
    # Non bastano gli archi: quelli sono di livello ATTO. Una clausola che
    # colpisce un articolo o un comma marca il nodo del passo e non crea nessun
    # arco fra norme, quindi confrontare le clausole coi soli archi fa
    # sembrare mancante tutto il livello parziale. Si guarda se quest'atto ha
    # prodotto una marcatura di QUALSIASI livello.
    marcature = (archi + (g.get("articoliCheHaAbrogato") or 0)
                 + (g.get("commiCheHaAbrogato") or 0)
                 + (g.get("normeConPartiCheHaAbrogato") or 0))
    if clausole and not marcature:
        anomalie.append(f"{clausole} clausole con bersaglio citato, nessuna marcatura "
                        "di alcun livello nel grafo")
    if archi and not clausole:
        anomalie.append(f"{archi} archi ABROGA nel grafo, nessuna clausola col bersaglio "
                        "nel testo (sospetto falso positivo)")
    if generiche and not g.get("abrogata"):
        # Non e' un'anomalia del grafo: e' una cosa che l'agente deve sapere e
        # che nessun marchio segnala. Si registra per poterla esporre.
        anomalie.append(f"{generiche} clausole generali di abrogazione (nessun bersaglio nominato)")

    # 2. struttura
    art_parsati = commi_parsati = impliciti = None
    pars = PARSED / f"{id_atto}.json"
    if pars.exists():
        try:
            d = json.loads(pars.read_text(encoding="utf-8"))
            arts = d.get("articoli") or []
            art_parsati = len(arts)
            commi_parsati = sum(len(a.get("commi") or []) for a in arts)
            impliciti = sum(1 for a in arts
                            if len(a.get("commi") or []) == 1
                            and str((a["commi"][0] or {}).get("numero", "")).strip() in ("1", ""))
            if art_parsati != g.get("articoli"):
                anomalie.append(f"articoli: {art_parsati} parsati, {g.get('articoli')} nel grafo")
        except Exception as e:
            anomalie.append(f"parsato illeggibile: {type(e).__name__}")
    else:
        anomalie.append("nessun json parsato")

    # 3. anagrafica
    anno = g.get("anno")
    try:
        plausibile = anno is not None and 1600 <= int(anno) <= datetime.date.today().year
    except (TypeError, ValueError):
        plausibile = False
    if not plausibile:
        anomalie.append(f"anno implausibile: {anno}")
    if not (g.get("titolo") or "").strip():
        anomalie.append("titolo vuoto nel grafo")

    return anomalie, {"clausoleColBersaglio": clausole, "clausoleGenerali": generiche,
                      "archiAbroga": archi,
                      "articoliParsati": art_parsati, "commiParsati": commi_parsati,
                      "articoliUnSoloCommaImplicito": impliciti,
                      "marcatureProdotte": marcature,
                      "abrogata": g.get("abrogata")}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--quante", type=int, default=200)
    p.add_argument("--tutte", action="store_true")
    p.add_argument("--scrivi", action="store_true", help="deposita l'avanzamento nel grafo")
    p.add_argument("--rivedi", action="store_true", help="azzera il registro e riparte")
    p.add_argument("--sparso", action="store_true",
                   help="campiona a passo fisso su tutto l'archivio invece di seguire "
                        "l'ordine degli id: i primi mille id sono tutti decreti "
                        "dell'Ottocento, e misurarli non dice nulla del corpus moderno")
    a = p.parse_args()

    if a.rivedi and REGISTRO.exists():
        REGISTRO.unlink()
        print("registro azzerato")

    from agente.strumenti import grafo as apri_grafo
    grafo = apri_grafo()      # grafo() e' la connessione condivisa, aperta qui

    tutti = sorted(d.name for d in RAW.iterdir() if d.is_dir())
    visti = letti()
    coda = [i for i in tutti if i not in visti]
    if not a.tutte:
        if a.sparso and len(coda) > a.quante:
            passo = len(coda) / a.quante
            coda = [coda[int(k * passo)] for k in range(a.quante)]
        else:
            coda = coda[:a.quante]

    print(f"sorgenti: {len(tutti)}   gia' rivisti: {len(visti)}   in questo giro: {len(coda)}")
    if not coda:
        print("niente da rivedere.")
        return

    oggi = datetime.date.today().isoformat()
    pulite = con_anomalie = 0
    tipi = {}
    LOTTO = 200
    with REGISTRO.open("a", encoding="utf-8") as reg:
        for i in range(0, len(coda), LOTTO):
            lotto = coda[i:i + LOTTO]
            g = dal_grafo(grafo, lotto)
            for id_atto in lotto:
                anomalie, misure = rivedi(id_atto, g.get(id_atto, {}))
                reg.write(json.dumps({"id": id_atto, "rivistaIl": oggi,
                                      "anomalie": anomalie, "misure": misure},
                                     ensure_ascii=False) + "\n")
                if anomalie:
                    con_anomalie += 1
                    for x in anomalie:
                        chiave = re.sub(r"\d+", "N", x)[:62]
                        tipi[chiave] = tipi.get(chiave, 0) + 1
                else:
                    pulite += 1
            reg.flush()
            print(f"  {min(i + LOTTO, len(coda)):>6}/{len(coda)}   "
                  f"senza anomalie {pulite}   con anomalie {con_anomalie}")

    print(f"\n  RIVISTI IN QUESTO GIRO: {len(coda)}")
    print(f"  senza anomalie: {pulite}")
    print(f"  con anomalie:   {con_anomalie}")
    print("\n  anomalie per tipo:")
    for k, v in sorted(tipi.items(), key=lambda x: -x[1]):
        print(f"    {v:>6}  {k}")
    fatti = len(letti())
    print(f"\n  registro: {REGISTRO}")
    print(f"  rivisti in tutto: {fatti}   restano: {len(tutti) - fatti}")

    if a.scrivi:
        grafo.query("""
            MERGE (r:RevisioneVigenza {id: 'revisione'})
            SET r.aggiornataIl = date($oggi), r.attiRivisti = $fatti,
                r.attiTotali = $tot, r.restano = $restano
        """, params={"oggi": oggi, "fatti": fatti, "tot": len(tutti),
                     "restano": len(tutti) - fatti})
        print("\n  depositato nel grafo: (:RevisioneVigenza {id:'revisione'})")
    else:
        print("\n  Nulla scritto nel grafo. Aggiungi --scrivi per depositare l'avanzamento.")


if __name__ == "__main__":
    main()
