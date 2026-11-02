"""
La seconda lettura: ogni proposta richiesta da capo, con una domanda diversa.

La prima lettura (lettura_abrogazioni.py) chiede «cosa trovi in questo atto»,
ed e' una domanda aperta: il modello cerca. Qui la domanda e' chiusa e mirata -
«questa clausola, in questo atto, abroga DAVVERO quest'altro atto?» - con
davanti il contesto attorno alla frase preso dal PDF e il titolo del bersaglio
come il grafo lo conosce.

Due letture indipendenti che concordano valgono molto piu' di una lettura sola,
e questo e' il motivo per cui si spende una seconda volta: dove concordano la
proposta e' accettata, dove discordano finisce in una coda da leggere a mano.
Nella storia di questo progetto i falsi positivi non li ha trovati nessuna
prova automatica, e un atto dichiarato morto per sbaglio nega un diritto che
esiste.

Risolve anche un difetto misurato della prima lettura: le citazioni di elenco
non si reggono da sole come prova. In DD-119-2023 la clausola registrata era
«b) Decreto Delegato 17 aprile 2018 n.40;» - il modello aveva capito dalla
frase che apre l'elenco, ma chi rilegge non la vede. Qui la finestra attorno
alla frase, presa dal documento, la rimette davanti.

Non scrive nel grafo. Produce data/verifica-proposte.jsonl.

Uso:
    .venv/Scripts/python.exe scripts/verifica_proposte.py --quante 20
    .venv/Scripts/python.exe scripts/verifica_proposte.py --tutte --operai 8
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
PROPOSTE = RADICE / "data" / "proposte-vigenza.json"
TITOLI = RADICE / "data" / "_titoli-bersagli.json"
REGISTRO = RADICE / "data" / "verifica-proposte.jsonl"

FINESTRA = 1200          # caratteri attorno alla clausola: la frase che governa
                         # un elenco puo' stare parecchio prima della voce

ISTRUZIONI = """Sei un giurista che controlla una schedatura altrui.

Ti do: un brano dal testo di un atto, e una AFFERMAZIONE da verificare, cioe'
che quell'atto abroga un altro atto preciso.

Devi dire se il brano sostiene l'affermazione. Rispondi SOLO con JSON:

{"verdetto": "conferma" | "smentisce" | "incerto",
 "perche": "una frase, concreta",
 "frase": "la frase del brano che decide, copiata alla lettera, o null"}

Rispondi "conferma" solo se nel brano c'e' una disposizione di questo atto che
fa cessare l'atto indicato, per intero.

Rispondi "smentisce" se il brano dice altro: se abroga solo una PARTE di quel
bersaglio (un articolo, un comma, una lettera); se abroga un altro atto; se
quello che cessa non e' una norma ma un atto amministrativo, un organo, una
commissione, un'autorizzazione, un contratto, una delibera; se il brano
RACCONTA un'abrogazione disposta da qualcun altro invece di disporla; se l'atto
viene sostituito o modificato e non abrogato.

Rispondi "incerto" se il brano non basta a decidere.

Guarda anche il titolo del bersaglio che ti viene dato: se non c'entra niente
con cio' che il brano abroga, e' il segno che la schedatura ha agganciato
l'atto sbagliato, e allora "smentisce".

Non essere indulgente: questa e' la seconda lettura, e serve a trovare gli
errori della prima."""


_lucchetto = threading.Lock()
_conta = {"conferma": 0, "smentisce": 0, "incerto": 0, "errore": 0,
          "dentro": 0, "fuori": 0}


def testo_pdf(percorso):
    import pymupdf
    with pymupdf.open(percorso) as doc:
        return " ".join(p.get_text() for p in doc)


def finestra(testo, citazione):
    """Il brano attorno alla clausola. Se la citazione non si ritrova, tutto."""
    t = " ".join((testo or "").split())
    c = " ".join((citazione or "").split())
    i = -1
    if c:
        i = t.find(c[:60])
        if i < 0:
            # la citazione puo' avere apostrofi e accenti resi diversamente
            chiave = re.sub(r"[^\w\s]", " ", c[:50])
            chiave = " ".join(chiave.split())
            if chiave:
                m = re.search(re.escape(chiave).replace(r"\ ", r"\W+"), t, re.I)
                i = m.start() if m else -1
    if i < 0:
        return t[:FINESTRA * 2]
    return t[max(0, i - FINESTRA):i + len(c) + FINESTRA // 2]


def modello():
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=os.environ.get("MODELLO", "deepseek-v4.1-flash-1017"),
        base_url=os.environ.get("QWEN_BASE_URL",
                                "https://maas.qwencloudapi.com/compatible-mode/v1"),
        api_key=os.environ.get("QWEN_API_KEY") or os.environ["DASHSCOPE_API_KEY"],
        temperature=0,
        extra_body={"max_tokens": 700, "enable_thinking": False},
    )


def json_dalla_risposta(s):
    s = (s or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-z]*\s*|\s*```$", "", s)
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        raise ValueError(f"nessun JSON: {s[:100]}")
    return json.loads(s[i:j + 1])


def chiave(v):
    return f"{v['fonte']}|{v['bersaglio']}"


def letti():
    if not REGISTRO.exists():
        return set()
    fuori = set()
    with REGISTRO.open(encoding="utf-8") as f:
        for riga in f:
            try:
                fuori.add(json.loads(riga)["chiave"])
            except Exception:
                continue
    return fuori


def verifica(llm, v, titoli):
    pdf = RAW / v["fonte"] / "testo.pdf"
    if not pdf.exists():
        return {"chiave": chiave(v), "errore": "nessun testo.pdf"}
    try:
        brano = finestra(testo_pdf(pdf), v.get("citazione"))
    except Exception as e:
        return {"chiave": chiave(v), "errore": f"PDF: {type(e).__name__}"}

    tit = titoli.get(v["bersaglio"]) or "(titolo non disponibile)"
    domanda = (
        f"BRANO dall'atto {v['fonte']}:\n\"\"\"\n{brano}\n\"\"\"\n\n"
        f"AFFERMAZIONE da verificare: l'atto {v['fonte']} abroga per intero "
        f"l'atto {v['bersaglio']}.\n"
        f"Il bersaglio e' nominato nel testo come: {v.get('comeScritto')}\n"
        f"Titolo del bersaglio secondo l'archivio: {tit}\n"
    )
    for tentativo in range(4):
        try:
            r = llm.invoke([("system", ISTRUZIONI), ("human", domanda)])
            u = getattr(r, "usage_metadata", None) or {}
            d = json_dalla_risposta(r.content)
            return {"chiave": chiave(v), "fonte": v["fonte"], "bersaglio": v["bersaglio"],
                    "verdetto": d.get("verdetto"), "perche": d.get("perche"),
                    "frase": d.get("frase"),
                    "certezzaPrimaLettura": v.get("certezza"),
                    "tokenDentro": u.get("input_tokens", 0) or 0,
                    "tokenFuori": u.get("output_tokens", 0) or 0,
                    "vistoIl": datetime.date.today().isoformat()}
        except Exception as e:
            if tentativo == 3:
                return {"chiave": chiave(v), "errore": f"{type(e).__name__}: {str(e)[:110]}"}
    return {"chiave": chiave(v), "errore": "tentativi esauriti"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--quante", type=int, default=20)
    p.add_argument("--tutte", action="store_true")
    p.add_argument("--operai", type=int, default=8)
    p.add_argument("--rivedi", action="store_true")
    a = p.parse_args()

    if a.rivedi and REGISTRO.exists():
        REGISTRO.unlink()

    nuove = json.loads(PROPOSTE.read_text(encoding="utf-8"))["NUOVA"]
    titoli = json.loads(TITOLI.read_text(encoding="utf-8")) if TITOLI.exists() else {}
    if not titoli:
        print("ATTENZIONE: nessun titolo dei bersagli. Esegui prima la query che "
              "scrive data/_titoli-bersagli.json, o la seconda lettura perde "
              "il controllo sul titolo.")
    gia = letti()
    coda = [v for v in nuove if chiave(v) not in gia]
    if not a.tutte:
        coda = coda[:a.quante]
    print(f"proposte nuove: {len(nuove)}   gia' verificate: {len(gia)}   "
          f"in questo giro: {len(coda)}   operai: {a.operai}\n")
    if not coda:
        print("niente da verificare.")
        return

    llm = modello()
    reg = REGISTRO.open("a", encoding="utf-8")

    def lavora(v):
        esito = verifica(llm, v, titoli)
        with _lucchetto:
            reg.write(json.dumps(esito, ensure_ascii=False) + "\n")
            reg.flush()
            _conta["dentro"] += esito.get("tokenDentro", 0) or 0
            _conta["fuori"] += esito.get("tokenFuori", 0) or 0
            _conta[esito.get("verdetto") if esito.get("verdetto") in _conta else "errore"] += 1
            n = sum(_conta[k] for k in ("conferma", "smentisce", "incerto", "errore"))
            if n % 20 == 0 or n == len(coda):
                costo = _conta["dentro"] / 1e6 * 0.15 + _conta["fuori"] / 1e6 * 0.6
                print(f"  {n:>5}/{len(coda)}   conferma {_conta['conferma']}   "
                      f"smentisce {_conta['smentisce']}   incerto {_conta['incerto']}   "
                      f"errori {_conta['errore']}   ${costo:.2f}")

    try:
        with ThreadPoolExecutor(max_workers=a.operai) as pool:
            list(pool.map(lavora, coda))
    finally:
        reg.close()

    costo = _conta["dentro"] / 1e6 * 0.15 + _conta["fuori"] / 1e6 * 0.6
    print(f"\n  VERIFICATE: {len(coda)}")
    for k in ("conferma", "smentisce", "incerto", "errore"):
        print(f"  {k:<10} {_conta[k]:>5}")
    print(f"\n  spesa: ${costo:.2f}")
    print(f"  registro: {REGISTRO}")
    print("\n  Accettare solo le 'conferma'. Le 'smentisce' e le 'incerto' "
          "vanno lette a mano.")


if __name__ == "__main__":
    main()
