"""Di chi e' una conversazione, e cosa paga una consultazione interrotta.
Nessuna chiamata di rete: DynamoDB passa da uno Stubber di botocore o da una
tabella in memoria, i checkpoint da InMemorySaver, il modello da un grafo finto.

    .venv\\Scripts\\python.exe scripts\\prova_conversazioni.py

Due guasti trovati il 06/12/2026.

archivio.appartiene() cercava le conversazioni altrui con una scansione a
Limit=1, e in DynamoDB il Limit conta gli elementi LETTI, non quelli trovati:
si leggeva un elemento qualunque, e ogni conversazione altrui risultava di
nessuno. Il sito ricorda l'ultima conversazione nel browser anche dopo
l'uscita, quindi chi entrava dopo la continuava con la prima domanda, e poi la
leggeva per intero dalla barra laterale.

I tetti di spesa li alimentava solo l'evento `fine`, che non parte quando la
consultazione si interrompe: una domanda che cadeva al settimo giro aveva
pagato sei giri che non finivano da nessuna parte.
"""
import json
import os
import pathlib
import sys
from types import SimpleNamespace

RADICE = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE), str(RADICE / "src")]
# Il .env locale punta alle tabelle vere, checkpoint compresi. Si svuotano
# tutte prima di qualunque import: load_dotenv non sovrascrive cio' che c'e'.
for _nome in ("TABELLA_CHECKPOINT", "TABELLA_SCRITTURE", "TABELLA_UTENTI",
              "TABELLA_CONVERSAZIONI", "TABELLA_RISCONTRI", "TABELLA_CONSUMI",
              "TABELLA_DEMO", "MODELLO_RISERVA"):
    os.environ[_nome] = ""
os.environ.setdefault("MODELLO", "deepseek-v4.1-flash-1017")

import boto3                                                  # noqa: E402
from botocore.stub import ANY, Stubber                        # noqa: E402
from fastapi.testclient import TestClient                     # noqa: E402
from langchain_core.messages import AIMessage, ToolMessage    # noqa: E402
from langgraph.checkpoint.base import empty_checkpoint        # noqa: E402

from agente import agente as A                                # noqa: E402  (lo stesso modulo che usa server.py)
import server                                                 # noqa: E402
from servizio import archivio                                 # noqa: E402
from servizio.identita import Utente                          # noqa: E402

assert type(A.memoria()).__name__ == "InMemorySaver", "le prove userebbero i checkpoint veri"
assert not (archivio.T_CONVERSAZIONI or archivio.T_CONSUMI), "le prove userebbero le tabelle vere"

errori = 0


def controlla(nome, ok, dettaglio=""):
    global errori
    errori += not ok
    print(f'  {"OK " if ok else "NO "} {nome:<70} {"" if ok else dettaglio}')


TABELLA = "prova-conversazioni"
ANNA = Utente(id="anna", email="anna@prova", nome="Anna")
BRUNO = Utente(id="bruno", email="bruno@prova", nome="Bruno")
RIFIUTO = RuntimeError("Error code: 400 - {'error': {'code': 'data_inspection_failed'}}")


class Conversazioni:
    """La tabella delle conversazioni, in memoria. Senza scan, di proposito."""

    def __init__(self, *righe):
        self.righe = {(u, c): {"utente": u, "conversazione": c} for u, c in righe}

    def get_item(self, Key):
        riga = self.righe.get((Key["utente"], Key["conversazione"]))
        return {"Item": riga} if riga else {}

    def update_item(self, Key, **_):
        self.righe.setdefault((Key["utente"], Key["conversazione"]), dict(Key))


class Grafo:
    """Sta al posto dell'agente: ripete gli eventi dati, poi solleva `errore`."""

    def __init__(self, eventi=(), errore=None):
        self.eventi, self.errore, self.domande = list(eventi), errore, 0

    def stream(self, ingresso, config=None, stream_mode=None):
        self.domande += 1
        yield from self.eventi
        if self.errore:
            raise self.errore

    def get_state(self, config):
        return SimpleNamespace(values={"messages": []})


def uso(dentro, fuori):
    return {"input_tokens": dentro, "output_tokens": fuori, "total_tokens": dentro + fuori}


def giro(id_, dentro=100_000, fuori=2_000):
    """Una chiamata al modello che chiede uno strumento, e il suo risultato."""
    chiamata = {"name": "cerca_testo", "args": {"query": "x"}, "id": id_ + "-c", "type": "tool_call"}
    return [("updates", {"model": {"messages": [AIMessage(
                content="", id=id_, tool_calls=[chiamata], usage_metadata=uso(dentro, fuori))]}}),
            ("updates", {"tools": {"messages": [ToolMessage(
                content='{"risultati": []}', tool_call_id=id_ + "-c", name="cerca_testo")]}})]


def risposta(id_, testo, dentro=50_000, fuori=1_000):
    return [("updates", {"model": {"messages": [AIMessage(
        content=testo, id=id_, usage_metadata=uso(dentro, fuori))]}})]


def con_storia(conversazione):
    """Un checkpoint per quella conversazione, come lo lascia una domanda."""
    A.memoria().put({"configurable": {"thread_id": conversazione, "checkpoint_ns": ""}},
                    empty_checkpoint(), {}, {})


def eventi(r):
    return [json.loads(riga[len("data: "):]) for riga in r.text.split("\n\n")
            if riga.startswith("data: ")]


def tipi(r):
    return [e["tipo"] for e in eventi(r)]


chi = {"utente": None}
cliente = TestClient(server.app)


def come(utente):
    chi["utente"] = utente
    return cliente


vero = {"agente": A.agente, "rifinisci": A.rifinisci, "tabella": archivio._tabella,
        "registra_consumo": archivio.registra_consumo}
server.app.dependency_overrides[server.utente_corrente] = lambda: chi["utente"]
archivio.T_CONVERSAZIONI = TABELLA
try:
    print("Di chi e' una conversazione")

    # Lo Stubber fallisce su qualunque operazione non prevista: una scan qui
    # diventa un errore, non un risultato.
    risorsa = boto3.resource("dynamodb", region_name="eu-central-1",
                             aws_access_key_id="x", aws_secret_access_key="x")
    stub = Stubber(risorsa.meta.client)
    stub.add_response("get_item", {"Item": {"utente": {"S": "anna"}, "conversazione": {"S": "c-anna"}}},
                      {"TableName": TABELLA, "Key": ANY})
    stub.add_response("get_item", {}, {"TableName": TABELLA, "Key": ANY})
    archivio._risorsa = risorsa
    try:
        with stub:
            tua = archivio.appartiene("anna", "c-anna")
            altrui = archivio.appartiene("bruno", "c-anna")
            stub.assert_no_pending_responses()
        guasto = None
    except Exception as e:  # noqa: BLE001
        tua = altrui = None
        guasto = f"{type(e).__name__}: {e}"
    finally:
        archivio._risorsa = None
    controlla("una lettura per domanda, nessuna scansione", guasto is None, guasto or "")
    controlla("registrata a nome tuo: e' tua", tua is True, repr(tua))
    controlla("registrata a nome di un altro: non e' tua", altrui is False, repr(altrui))

    con_storia("c-anna")
    con_storia("c-scaduta")       # checkpoint senza piu' una riga: la riga e' scaduta
    controlla("una conversazione con checkpoint ha storia", A.ha_storia("c-anna"))
    controlla("un id mai usato non ne ha", not A.ha_storia("c-nuova"))

    tabella = Conversazioni(("anna", "c-anna"))
    archivio._tabella = lambda nome: tabella
    grafo = Grafo(risposta("a1", "Risposta."))
    A.agente = lambda nome=None: grafo

    r = come(BRUNO).get("/conversazioni/c-anna")
    controlla("Bruno non legge la conversazione di Anna", r.status_code == 403, str(r.status_code))
    r = come(BRUNO).post("/chat", json={"domanda": "E adesso?", "conversazione": "c-anna"})
    controlla("Bruno non la continua", r.status_code == 403, str(r.status_code))
    controlla("...il modello non parte", grafo.domande == 0, str(grafo.domande))
    controlla("...e non gli resta nella barra laterale", ("bruno", "c-anna") not in tabella.righe)
    r = come(BRUNO).post("/riscontro", json={"conversazione": "c-anna", "indiceMessaggio": 1,
                                             "giudizio": "utile"})
    controlla("Bruno non la giudica", r.status_code == 403, str(r.status_code))
    r = come(ANNA).get("/conversazioni/c-anna")
    controlla("Anna la legge", r.status_code == 200, str(r.status_code))
    r = come(BRUNO).get("/conversazioni/c-scaduta")
    controlla("una riga scaduta non rende la storia di nessuno", r.status_code == 403, str(r.status_code))
    r = come(BRUNO).post("/chat", json={"domanda": "Cosa prevede?", "conversazione": "c-nuova"})
    controlla("un id senza storia riparte da capo", r.status_code == 200 and "fine" in tipi(r),
              f"{r.status_code} {tipi(r) if r.status_code == 200 else r.text[:80]}")
    controlla("...e diventa di chi l'ha usato", ("bruno", "c-nuova") in tabella.righe)

    print("\nCosa paga una consultazione interrotta")

    registrati = []
    archivio.registra_consumo = lambda utente, dentro, fuori, costo: registrati.append(
        (utente, dentro, fuori, costo))

    A.agente = lambda nome=None: Grafo(giro("g1") + giro("g2"), errore=RIFIUTO)
    uscita = list(A.rispondi("Quali incentivi?", "c-prova"))
    errore = next((e for e in uscita if e["tipo"] == "errore"), {})
    controlla("l'errore porta i token dei due giri pagati",
              (errore.get("tokenIn"), errore.get("tokenOut")) == (200_000, 4_000), str(errore))
    controlla("...e il loro costo", (errore.get("costo") or 0) > 0, str(errore.get("costo")))
    controlla("...con gli stessi campi di `fine`",
              {"tokenIn", "tokenOut", "tokenDaCache", "costo", "modello"} <= errore.keys(), str(errore.keys()))
    controlla("...e nessun `fine`", "fine" not in [e["tipo"] for e in uscita])

    r = come(ANNA).post("/chat", json={"domanda": "Quali incentivi?"})
    controlla("la spesa interrotta finisce nei tetti, una volta",
              [(u, d, f) for u, d, f, _ in registrati] == [("anna", 200_000, 4_000)], str(registrati))
    controlla("...e chi chiede vede l'errore", tipi(r)[-1:] == ["errore"], str(tipi(r)))

    registrati.clear()
    A.agente = lambda nome=None: Grafo(errore=RIFIUTO)
    r = come(ANNA).post("/chat", json={"domanda": "Quali incentivi?"})
    controlla("un errore che non ha speso nulla non si conta", registrati == [], str(registrati))
    controlla("...ma si vede", tipi(r) == ["errore"], str(tipi(r)))

    registrati.clear()
    A.agente = lambda nome=None: Grafo(giro("g1") + risposta("a1", "Risposta."))
    r = come(ANNA).post("/chat", json={"domanda": "Quali incentivi?"})
    controlla("una consultazione riuscita si conta una volta, come prima",
              [(u, d, f) for u, d, f, _ in registrati] == [("anna", 150_000, 3_000)], str(registrati))
    controlla("...e finisce con `fine`", tipi(r)[-1:] == ["fine"], str(tipi(r)))

    def rifinitura_rotta(*_a, **_k):
        raise ValueError("rifinitura rotta")

    registrati.clear()
    A.rifinisci = rifinitura_rotta
    r = come(ANNA).post("/chat", json={"domanda": "Quali incentivi?"})
    controlla("se cade la rifinitura, i giri pagati si contano lo stesso",
              [(u, d, f) for u, d, f, _ in registrati] == [("anna", 150_000, 3_000)], str(registrati))
    controlla("...e l'errore arriva da rispondi(), col conto", tipi(r)[-1:] == ["errore"]
              and eventi(r)[-1].get("tokenIn") == 150_000, str(eventi(r)[-1:]))
finally:
    A.agente, A.rifinisci = vero["agente"], vero["rifinisci"]
    archivio._tabella, archivio.registra_consumo = vero["tabella"], vero["registra_consumo"]
    archivio.T_CONVERSAZIONI = ""
    server.app.dependency_overrides.clear()

print("\nfallite:", errori)
sys.exit(1 if errori else 0)
