"""
Legge il PDF INTERO di ogni legge e registra cosa dispone sulla vigenza.

Perche' esiste, in una riga: il riconoscimento a pattern non ce la fa, ed e'
stato misurato tre volte nello stesso giorno. "soppressione" in un trattato di
estradizione e' un reato (D-0-1902); "i numeri civici degli ingressi che
saranno soppressi" (L-102-1981) ha il verbo giusto e un bersaglio che non e'
una norma; "la revoca dell'abilitazione" (L-24-1986) non tocca nessuna legge.
Distinguere questi da "e' abrogato il Decreto n.106 del 6 agosto 2003" e'
semantica, non forma, e serve un lettore che capisca.

Cosa NON fa: non scrive nel grafo. Produce uno strato di PROPOSTE con la
clausola citata alla lettera, in data/lettura-abrogazioni.jsonl. Le proposte si
diffano contro le marcature esistenti e si rileggono prima di scrivere: nella
storia di questo progetto i falsi positivi non li ha trovati nessuna prova
automatica, li ha trovati la rilettura a mano. Un atto dichiarato morto per
sbaglio nega un diritto che esiste, ed e' l'errore peggiore disponibile.

Riprendibile: un atto gia' nel registro non si rilegge. Si puo' interrompere.

Uso:
    .venv/Scripts/python.exe scripts/lettura_abrogazioni.py --quante 30
    .venv/Scripts/python.exe scripts/lettura_abrogazioni.py --quante 300 --sparso
    .venv/Scripts/python.exe scripts/lettura_abrogazioni.py --tutte --operai 8

Misurato sul corpus: 11.135 atti, 114M caratteri, mediana 2.005 caratteri per
atto - metà delle leggi entra in una richiesta sola. Solo 161 atti superano i
100k caratteri e vanno spezzati. L'ingresso di un giro intero costa circa 10
dollari nelle ore di punta: il giro del 01/11/2026 e' stato fatturato $10,19 per
35,1 milioni di token non in cache. Fuori punta (dalle 15 all'1 da noi
d'inverno) costa la meta'.
"""
import argparse
import datetime
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "src")]
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

from dotenv import load_dotenv            # noqa: E402

load_dotenv(RADICE / ".env")

RAW = RADICE / "data" / "raw"
REGISTRO = RADICE / "data" / "lettura-abrogazioni.jsonl"

# Un pezzo per richiesta. Sotto i 60k caratteri sta il 99% degli atti; i pochi
# piu' lunghi si spezzano con una sovrapposizione, perche' una clausola tagliata
# a meta' dal confine non si legge piu'.
PEZZO = 60000
SOVRAPPOSIZIONE = 2000

# Il filtro contenuti del gateway respinge a intermittenza richieste legittime,
# e dall'01/11/2026 non c'e' piu' nessun modello di riserva dietro: su un lavoro
# da undicimila richieste lo si incontra molte volte. Qui non c'e' un utente che
# aspetta, quindi si ritenta lo stesso elemento.
RIFIUTI = ("data_inspection_failed", "inappropriate content")
TENTATIVI = 4
MINIMO_PEZZO = 4000     # sotto questa taglia non si divide piu': se il filtro
                        # rifiuta anche 4.000 caratteri, non e' una questione
                        # di taglia e dividere non serve

ISTRUZIONI = """Sei un giurista che schedava la vigenza della normativa sammarinese.

Ti do il testo integrale di UN atto. Devi trovare ogni punto in cui questo atto
FA CESSARE o LIMITA l'efficacia di una norma, o di una parte di una norma.

Rispondi SOLO con un oggetto JSON, senza commenti e senza testo attorno:

{"clausole": [
  {"citazione": "la frase esatta, copiata alla lettera dal testo",
   "bersaglio": "l'atto o la parte colpita, come il testo la nomina",
   "livello": "atto" | "articolo" | "comma" | "parte",
   "effetto": "abrogazione" | "soppressione" | "sostituzione" | "sospensione",
   "generale": true se NON nomina un bersaglio preciso, false se lo nomina,
   "decorrenza": "la data da cui ha effetto, se il testo la dice, altrimenti null",
   "salvezza": "cosa resta salvo, se il testo lo dice, altrimenti null",
   "certezza": "alta" | "media" | "bassa"}
]}

Se l'atto non fa cessare nulla, rispondi {"clausole": []}.

REGOLE, e sono quelle che contano:

1. Solo NORME. Non e' una clausola di vigenza la revoca o l'annullamento di un
   atto amministrativo, di un'autorizzazione, di un'abilitazione, di una
   concessione, di una sentenza, di un atto privato, di una nomina, di un
   sequestro. "La revoca dell'abilitazione di cui all'articolo 3" NON va
   riportata. Nemmeno la soppressione di cose materiali o di uffici: "i numeri
   civici degli ingressi che saranno soppressi" NON va riportata. E nemmeno i
   reati che nel nome contengono queste parole ("soppressione di infante").

2. L'atto deve DISPORRE, non RACCONTARE. "Il Decreto del 1906, il quale venne
   abrogato dall'art. 37 della Legge del 1909" riferisce un'abrogazione
   disposta da un altro atto: non va riportata.

3. Le clausole GENERALI vanno riportate con generale: true e bersaglio null.
   Sono quelle che non nominano nessuno: "ogni altra norma in contrasto",
   "tutte le disposizioni contrarie o incompatibili", "sono altresi' da
   intendersi tacitamente abrogate".

4. Una frase sola puo' fare DUE cose: "E' abrogato il Regolamento n.9 nonche'
   ogni altra norma in contrasto". In quel caso riporta DUE voci, una col
   bersaglio nominato e una generale.

5. Il LIVELLO e' quello che il testo colpisce davvero. "All'articolo 2 della
   Legge n.55/1994, il punto 8.0 e' abrogato" colpisce un PUNTO, non
   l'articolo 2 e non la legge: livello "parte", bersaglio il punto. Sbagliare
   questo livello dichiara morta una norma viva.

6. "Abrogato e cosi' sostituito: ..." non e' un'abrogazione: l'atto resta e
   cambia contenuto. Effetto "sostituzione". Diverso da "abrogato e sostituito
   dal presente decreto", dove a sostituirlo e' un altro atto.

7. La SALVEZZA va distinta: salvare gli EFFETTI gia' prodotti ("sono fatti
   salvi gli atti e gli effetti") non tiene in vita l'atto; salvare una
   DISPOSIZIONE ("ad esclusione dell'articolo 6") si', e in quel caso
   l'articolo 6 resta in vigore e va scritto in salvezza.

8. Copia la citazione ALLA LETTERA. Serve come prova: chi rilegge deve poter
   ritrovare la frase nel documento.

9. Nel dubbio, certezza "bassa", e riportala comunque. Meglio una voce da
   rileggere che un'abrogazione non vista. Ma non inventare: se il bersaglio
   non e' nel testo, bersaglio null."""


_lucchetto = threading.Lock()
_fatti = {"ok": 0, "vuoti": 0, "errori": 0, "clausole": 0,
          "dentro": 0, "fuori": 0, "fermato": False}

# Il listino sta in agente.PREZZI, che e' la fonte unica: duplicarlo qui
# significherebbe che un domani il conto mostrato all'utente e quello di questo
# lavoro divergono senza che nessuno se ne accorga. Si usa il prezzo di PUNTA
# anche quando il giro cade fuori punta: il registro non dice a che ora e' stato
# letto ogni atto, e un tetto deve scattare prima, mai dopo.
def prezzi():
    nome = os.environ.get("MODELLO", "deepseek-v4.1-flash-1017")
    try:
        from agente.agente import PREZZI
        return PREZZI[nome][:2]
    except Exception:
        return (0.30, 1.2)      # flash di punta, listino QwenCloud del 03/12/2026


def spesa(dentro, fuori):
    pin, pout = PREZZO
    return dentro / 1e6 * pin + fuori / 1e6 * pout


PREZZO = (0.30, 1.2)            # sovrascritto in main() dal listino vero


def testo_pdf(percorso):
    import pymupdf
    with pymupdf.open(percorso) as doc:
        return " ".join(p.get_text() for p in doc)


def pezzi(t):
    """Il testo in pezzi che stiano in una richiesta, sovrapposti."""
    t = " ".join((t or "").split())
    if len(t) <= PEZZO:
        return [t]
    fuori, i = [], 0
    while i < len(t):
        fuori.append(t[i:i + PEZZO])
        i += PEZZO - SOVRAPPOSIZIONE
    return fuori


def modello():
    """Lo stesso gateway e lo stesso modello dell'agente, senza ragionamento.

    Non si passa da agente.agente(): qui non servono strumenti ne' grafo, e
    quella funzione costruisce un agente intero con i checkpoint.
    """
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=os.environ.get("MODELLO", "deepseek-v4.1-flash-1017"),
        base_url=os.environ.get("QWEN_BASE_URL",
                                "https://maas.qwencloudapi.com/compatible-mode/v1"),
        api_key=os.environ.get("QWEN_API_KEY") or os.environ["DASHSCOPE_API_KEY"],
        temperature=0,
        # Senza timeout una richiesta che non risponde non solleva niente, e il
        # ciclo dei tentativi non la vede: il 02/11 un giro e' rimasto appeso 39
        # minuti sull'ultimo atto, con 103 su 104 gia' fatti e zero CPU. I
        # tentativi li gestisce questo script, quindi al client se ne lasciano 0.
        timeout=180,
        max_retries=0,
        # 4.000 token in uscita non bastano: un atto che abroga molto produce
        # una scheda piu' lunga, la risposta viene tagliata a meta', il JSON non
        # si apre e dopo quattro tentativi l'atto risulta senza clausole. E'
        # successo a L-136-2007 (21 clausole nella copia che e' passata, zero
        # qui), DL-215-2021, DL-5-2022 e a un pezzo di L-87-1995: il taglio
        # colpisce proprio gli atti che abrogano di piu'. Il tetto si riconosce
        # nel registro, perche' `tokenFuori` arriva a 4 x il tetto - quattro
        # tentativi tutti troncati - e `errori` porta un JSONDecodeError.
        extra_body={"max_tokens": 16000, "enable_thinking": False},
    )


def json_dalla_risposta(s):
    """Il JSON dentro la risposta, anche se il modello lo incornicia."""
    s = (s or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\s*|\s*```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError(f"nessun oggetto JSON: {s[:120]}")
    return json.loads(s[i:j + 1])


def leggi_atto(llm, id_atto):
    """Le clausole di vigenza di un atto, lette dal PDF intero."""
    pdf = RAW / id_atto / "testo.pdf"
    if not pdf.exists():
        return {"id": id_atto, "errore": "nessun testo.pdf"}
    try:
        testo = testo_pdf(pdf)
    except Exception as e:
        return {"id": id_atto, "errore": f"PDF illeggibile: {type(e).__name__}"}

    parti = pezzi(testo)
    clausole, errori = [], []
    dentro = fuori = 0
    # Coda invece di un ciclo fisso: il filtro del gateway
    # (`data_inspection_failed`) rifiuta il testo in ingresso, e ritentarlo non
    # serve - la richiesta non arriva nemmeno al modello. Dividendo il pezzo in
    # due, il passaggio che fa scattare il filtro si isola in una meta' e
    # l'altra passa: su L-94-2022 falliva 1 pezzo su 6, e perderlo tutto per una
    # frase e' una perdita gratuita. Non si cambia modello per aggirare il
    # filtro: resta DeepSeek.
    coda = [(str(n), parte) for n, parte in enumerate(parti, 1)]
    totale_pezzi = len(parti)
    while coda:
        n, parte = coda.pop(0)
        intestazione = (f"Atto {id_atto}"
                        + (f", pezzo {n} di {totale_pezzi}" if totale_pezzi > 1 else "")
                        + ":\n\n")
        for tentativo in range(1, TENTATIVI + 1):
            try:
                r = llm.invoke([("system", ISTRUZIONI), ("human", intestazione + parte)])
                u = getattr(r, "usage_metadata", None) or {}
                dentro += u.get("input_tokens", 0) or 0
                fuori += u.get("output_tokens", 0) or 0
                clausole += (json_dalla_risposta(r.content).get("clausole") or [])
                break
            except Exception as e:
                msg = str(e)
                ultimo = tentativo == TENTATIVI
                # Il filtro del gateway e gli errori di rete si ritentano; un
                # JSON malfatto pure, perche' a temperatura 0 ma con un testo
                # diverso nel prompt il modello a volte si riprende.
                rifiutato = any(x in msg.lower() for x in RIFIUTI)
                if rifiutato and len(parte) > MINIMO_PEZZO:
                    meta = len(parte) // 2
                    sconfino = SOVRAPPOSIZIONE // 2
                    coda[:0] = [(f"{n}a", parte[:meta + sconfino]),
                                (f"{n}b", parte[max(0, meta - sconfino):])]
                    break                      # si lavora sulle due meta'
                if ultimo:
                    errori.append(f"pezzo {n}: {type(e).__name__}: {msg[:120]}")
                continue
    esito = {"id": id_atto, "lettoIl": datetime.date.today().isoformat(),
             "caratteri": len(" ".join(testo.split())), "pezzi": len(parti),
             "tokenDentro": dentro, "tokenFuori": fuori,
             "clausole": clausole}
    if errori:
        esito["errori"] = errori
    return esito


def letti():
    if not REGISTRO.exists():
        return set()
    visti = set()
    with REGISTRO.open(encoding="utf-8") as f:
        for riga in f:
            try:
                visti.add(json.loads(riga)["id"])
            except Exception:
                continue
    return visti


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--quante", type=int, default=30)
    p.add_argument("--tutte", action="store_true")
    p.add_argument("--sparso", action="store_true",
                   help="campiona a passo fisso: i primi mille id sono tutti "
                        "decreti dell'Ottocento e non dicono nulla del corpus moderno")
    p.add_argument("--operai", type=int, default=6,
                   help="richieste in parallelo. La coda del gateway va da 2,6 a 27 "
                        "secondi, quindi in serie un giro intero sarebbe trenta ore")
    p.add_argument("--rivedi", action="store_true")
    p.add_argument("--elenco", type=Path,
                   help="rilegge SOLO gli id elencati in questo file, uno per riga, "
                        "anche se il registro li ha gia'. Serve per i vuoti sospetti: "
                        "la stessa lettura ripetuta sullo stesso PDF e' tornata diversa "
                        "una volta su 81 (L-136-2007: zero clausole contro quattro), e "
                        "una mancata totale non si vede da nessuna parte. Le righe "
                        "nuove si aggiungono: chi legge il registro somma le clausole, "
                        "e una riga vuota non ne aggiunge nessuna")
    p.add_argument("--tetto-dollari", type=float, default=12.0,
                   help="spesa massima, ricominciando dal conto gia' speso secondo il "
                        "registro. Il credito e' in euro e qui si conta in dollari: "
                        "trattare 13 euro come 12 dollari tiene il margine dalla parte "
                        "giusta, perche' l'euro non vale meno del dollaro")
    a = p.parse_args()

    if a.rivedi and REGISTRO.exists():
        REGISTRO.unlink()
        print("registro azzerato")

    tutti = sorted(d.name for d in RAW.iterdir() if d.is_dir())
    if a.elenco:
        scelti = [r.strip() for r in a.elenco.read_text(encoding="utf-8").splitlines() if r.strip()]
        ignoti = [i for i in scelti if not (RAW / i).is_dir()]
        if ignoti:
            print(f"ATTENZIONE: {len(ignoti)} id dell'elenco non hanno una cartella in "
                  f"raw e vengono saltati: {', '.join(ignoti[:5])}")
        coda = [i for i in scelti if (RAW / i).is_dir()]
        print(f"elenco: {a.elenco}   id da rileggere: {len(coda)}")
    else:
        coda = [i for i in tutti if i not in letti()]
    if not a.tutte and not a.elenco:
        if a.sparso and len(coda) > a.quante:
            passo = len(coda) / a.quante
            coda = [coda[int(k * passo)] for k in range(a.quante)]
        else:
            coda = coda[:a.quante]

    print(f"atti: {len(tutti)}   gia' letti: {len(tutti) - len([i for i in tutti if i not in letti()])}"
          f"   in questo giro: {len(coda)}   operai: {a.operai}")
    if not coda:
        print("niente da leggere.")
        return
    global PREZZO
    PREZZO = prezzi()
    speso_prima = 0.0
    if REGISTRO.exists():
        with REGISTRO.open(encoding="utf-8") as f:
            for riga in f:
                try:
                    d = json.loads(riga)
                except Exception:
                    continue
                speso_prima += spesa(d.get("tokenDentro", 0) or 0,
                                     d.get("tokenFuori", 0) or 0)
    print(f"modello: {os.environ.get('MODELLO', 'deepseek-v4.1-flash-1017')}   "
          f"listino: ${PREZZO[0]}/${PREZZO[1]} per milione")
    print(f"gia' speso secondo il registro: ${speso_prima:.2f}   "
          f"tetto: ${a.tetto_dollari:.2f}\n")

    llm = modello()
    reg = REGISTRO.open("a", encoding="utf-8")

    def lavora(id_atto):
        # Il tetto non e' un ornamento: il credito e' finito e un giro intero
        # ci sta dentro per stima, non per certezza. Chi arriva dopo che e'
        # stato toccato non parte, e il registro resta riprendibile.
        if _fatti["fermato"]:
            return
        esito = leggi_atto(llm, id_atto)
        with _lucchetto:
            reg.write(json.dumps(esito, ensure_ascii=False) + "\n")
            reg.flush()
            _fatti["dentro"] += esito.get("tokenDentro", 0) or 0
            _fatti["fuori"] += esito.get("tokenFuori", 0) or 0
            if esito.get("errore") or esito.get("errori"):
                _fatti["errori"] += 1
            elif esito.get("clausole"):
                _fatti["ok"] += 1
                _fatti["clausole"] += len(esito["clausole"])
            else:
                _fatti["vuoti"] += 1
            n = _fatti["ok"] + _fatti["vuoti"] + _fatti["errori"]
            costo = speso_prima + spesa(_fatti["dentro"], _fatti["fuori"])
            if costo >= a.tetto_dollari and not _fatti["fermato"]:
                _fatti["fermato"] = True
                print(f"\n  TETTO RAGGIUNTO: ${costo:.2f} su ${a.tetto_dollari:.2f}. "
                      f"Mi fermo; il registro riprende da qui.\n")
            if n % 10 == 0 or n == len(coda):
                print(f"  {n:>6}/{len(coda)}   con clausole {_fatti['ok']}   "
                      f"senza {_fatti['vuoti']}   errori {_fatti['errori']}   "
                      f"clausole {_fatti['clausole']}   spesa ${costo:.2f}")

    try:
        with ThreadPoolExecutor(max_workers=a.operai) as pool:
            list(pool.map(lavora, coda))
    finally:
        reg.close()

    letti_ora = _fatti["ok"] + _fatti["vuoti"] + _fatti["errori"]
    print(f"\n  LETTI IN QUESTO GIRO: {letti_ora}" + ("  (fermato dal tetto)" if _fatti["fermato"] else ""))
    print(f"  con clausole: {_fatti['ok']}   senza: {_fatti['vuoti']}   errori: {_fatti['errori']}")
    print(f"  clausole trovate: {_fatti['clausole']}")
    costo = speso_prima + spesa(_fatti["dentro"], _fatti["fuori"])
    print(f"  token: {_fatti['dentro']:,} dentro, {_fatti['fuori']:,} fuori")
    print(f"  spesa di questo giro: ${spesa(_fatti['dentro'], _fatti['fuori']):.2f}   "
          f"totale dal registro: ${costo:.2f}")
    restano = len(tutti) - len(letti())
    if letti_ora and restano:
        per_atto = spesa(_fatti["dentro"], _fatti["fuori"]) / letti_ora
        print(f"  a questo ritmo, i {restano} che restano costano ~${per_atto * restano:.2f}")
    print(f"\n  registro: {REGISTRO}")
    print(f"  restano da leggere: {restano}")
    print("\n  Nulla scritto nel grafo: sono proposte, da diffare e rileggere.")


if __name__ == "__main__":
    main()
