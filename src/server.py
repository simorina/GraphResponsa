"""
Server web: serve la UI e trasmette le risposte dell'agente in streaming.

    python src/server.py
    -> http://127.0.0.1:8000

Gli eventi dell'agente viaggiano come SSE, cosi' il browser mostra il
ragionamento e le chiamate agli strumenti mentre accadono.

In produzione sta dietro CloudFront, l'identita' arriva da Cognito e lo stato
applicativo da DynamoDB. In locale, senza quelle variabili d'ambiente, tutto
degrada a vuoto e il server continua a funzionare da solo.
"""

import json
import logging
import mimetypes
import queue
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

# Il .env si carica QUI, prima degli import locali. servizio/archivio.py legge
# i nomi delle tabelle all'import e, se non le trova, diventa un no-op
# silenzioso: niente conversazioni, niente contatori, barre a zero. Finora
# funzionava solo perche' agente.agente, importato una riga sopra, caricava il
# .env per conto suo - un ordine di import che nessuno avrebbe saputo di dover
# rispettare.
from dotenv import load_dotenv                            # noqa: E402
load_dotenv(ROOT / ".env")

from agente.agente import ha_storia, rispondi, nuova_conversazione  # noqa: E402
from agente.strumenti import grafo, url_documento         # noqa: E402
from servizio import archivio, demo, recupero             # noqa: E402
from servizio.identita import Utente, utente_corrente     # noqa: E402

from fastapi.staticfiles import StaticFiles

WEB = ROOT / "web"
FRONTEND_DIST = ROOT / "frontend" / "dist"

registro = logging.getLogger("graphresponsa")
# I log del progetto vanno su stderr, e da li' su CloudWatch, anche sotto
# WARNING: uvicorn gira a "warning", e senza un handler Python scarterebbe le
# righe informative - come quelle del doppione (agente/doppione.py), che dicono
# quanto spesso parte e se ripaga. Quelli di uvicorn restano come sono.
if not registro.handlers:
    _uscita = logging.StreamHandler()
    _uscita.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    registro.addHandler(_uscita)
    registro.setLevel(logging.INFO)

# Secondi di silenzio dopo cui /chat manda un commento SSE: CloudFront chiude
# le connessioni mute dopo 120.
BATTITO = 15

app = FastAPI(title="graphResponsa")

if FRONTEND_DIST.exists() and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


class Domanda(BaseModel):
    domanda: str
    conversazione: str | None = None


class Riscontro(BaseModel):
    conversazione: str
    indiceMessaggio: int
    giudizio: str = Field(pattern="^(utile|non_utile)$")
    motivo: str = ""
    categorie: list[str] = []
    domanda: str = ""
    estrattoRisposta: str = ""
    fonti: list[str] = []


class RichiestaRecupero(BaseModel):
    email: str = Field(max_length=254)


class RichiestaDemo(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
    ente: str = Field(default="", max_length=160)
    ruolo: str = Field(default="", max_length=80)
    messaggio: str = Field(default="", max_length=2000)
    consenso: bool
    # Nascosto nella pagina: un utente lo lascia vuoto, un bot lo compila.
    sito: str = Field(default="", max_length=300)


# --------------------------------------------------------------- diagnostica

@app.get("/salute")
def salute():
    """
    Sonda per il bilanciatore. Non interroga Neo4j di proposito.

    Se l'health check dipendesse da Aura, un suo singhiozzo farebbe uccidere e
    ricreare i container in ciclo: un problema del database diventerebbe
    un'interruzione totale del servizio. Qui si risponde alla sola domanda che
    interessa all'ALB, cioe' se il processo e' vivo.
    """
    return {"ok": True}


@app.get("/")
def home():
    if (FRONTEND_DIST / "index.html").exists():
        return FileResponse(FRONTEND_DIST / "index.html")
    return FileResponse(WEB / "index.html")


_stato_cache = None
_stato_cache_time = 0


@app.get("/stato")
def stato():
    """Riepilogo dell'archivio e metriche del Knowledge Graph."""
    global _stato_cache, _stato_cache_time
    import time
    if _stato_cache and (time.time() - _stato_cache_time < 60):
        return _stato_cache

    try:
        r = grafo().query("""
            MATCH (n:Norma)
            WITH sum(CASE WHEN n.caricata THEN 1 ELSE 0 END) AS conTesto,
                 sum(CASE WHEN n.caricata THEN 0 ELSE 1 END) AS soloCitate,
                 count(n) AS totaleNorme
            MATCH (a:Articolo)
            WITH conTesto, soloCitate, totaleNorme, count(a) AS articoli
            MATCH (c:Comma)
            WITH conTesto, soloCitate, totaleNorme, articoli, count(c) AS commi
            RETURN conTesto, soloCitate, totaleNorme, articoli, commi,
                   (totaleNorme + articoli + commi) AS totaleNodi
        """)[0]

        rel = grafo().query("MATCH ()-[r]->() RETURN count(r) AS totaleRelazioni")[0]

        _stato_cache = {"ok": True, **r, **rel}
        _stato_cache_time = time.time()
        return _stato_cache
    except Exception as e:
        return {"ok": False, "errore": str(e)}


# ------------------------------------------------------------------ documenti

@app.get("/documenti/{norma_id}/{articolo}")
def documento_articolo(norma_id: str, articolo: str):
    """Il PDF dove si legge l'articolo. L'articolo sta nel percorso e non in
    `?articolo=`: la cache di CloudFront su /documenti/* ignora i parametri, e
    ogni articolo del Codice Penale avrebbe ricevuto per un giorno la legge di
    emanazione, messa in cache per l'atto."""
    return documento(norma_id, articolo)


@app.get("/documenti/{norma_id}")
def documento(norma_id: str, articolo: str | None = None):
    """
    Proxy verso il PDF originale della norma sul portale del Consiglio Grande
    e Generale, senza autenticazione: sono atti pubblici, e a differenza di
    /chat non spendono la chiave del modello, quindi non c'e' conto da proteggere.

    Il portale marca la risposta `Content-Disposition: attachment`: il browser
    la scarica invece di mostrarla. Qui si rilegge il file e lo si re-inoltra
    con `inline`, cosi' si apre nel visualizzatore PDF del browser.
    """
    url = url_documento(norma_id, articolo)
    if not url:
        raise HTTPException(status_code=404,
                            detail="Documento non disponibile per questa norma.")

    try:
        richiesta = urllib.request.Request(
            url, headers={"User-Agent": "graphResponsa/1.0"})
        risposta = urllib.request.urlopen(richiesta, timeout=20)
    except urllib.error.URLError as e:
        raise HTTPException(status_code=502,
                            detail=f"Portale del Consiglio non raggiungibile: {e}")

    tipo = risposta.headers.get_content_type() or "application/pdf"

    # Quasi sempre e' un PDF - verificato su tutte le 11.134 norme con
    # documento, il campione serve application/pdf da 18 a 209 KB - ma non
    # sempre: gli atti con allegati arrivano impacchettati, e L-171-2022 rende
    # 17,7 MB di application/download_zip. Un archivio chiamato .pdf e servito
    # `inline` lascia il browser a fissare byte che non sa disegnare, quindi
    # solo il PDF si apre nel visualizzatore: il resto si scarica, col suo nome.
    ESTENSIONI = {"application/pdf": ".pdf", "application/download_zip": ".zip",
                  "application/zip": ".zip", "application/x-zip-compressed": ".zip"}
    estensione = ESTENSIONI.get(tipo) or mimetypes.guess_extension(tipo) or ".pdf"
    disposizione = "inline" if tipo == "application/pdf" else "attachment"

    # Il testo coordinato di un articolo arriva impacchettato: il Codice
    # Penale e l'Edilizia sono ZIP con due PDF, "SENZA NOTE" e quello completo.
    # Le pagine degli articoli (17_documenti_coordinati.py) sono contate sul
    # completo, che e' il piu' grande: si estrae quello e si apre nel
    # visualizzatore, dove #page=N funziona. Un ZIP di norma resta un download.
    if articolo and estensione == ".zip":
        with risposta:
            dati = risposta.read()
        try:
            archivio_zip = zipfile.ZipFile(BytesIO(dati))
            pdf = max((i for i in archivio_zip.infolist() if i.filename.lower().endswith(".pdf")),
                      key=lambda i: i.file_size, default=None)
        except zipfile.BadZipFile:
            pdf = None
        if pdf is not None:
            return Response(
                archivio_zip.read(pdf), media_type="application/pdf",
                headers={"Content-Disposition": f'inline; filename="{norma_id}.pdf"',
                         "Cache-Control": "public, max-age=86400"})
        return Response(dati, media_type=tipo, headers={
            "Content-Disposition": f'attachment; filename="{norma_id}{estensione}"'})

    def a_pezzi():
        # Non l'intero file in memoria: un allegato puo' pesare diversi MB, e
        # ogni richiesta concorrente terrebbe una copia completa piu' un
        # thread del pool per tutta la durata del download.
        with risposta:
            while pezzo := risposta.read(65536):
                yield pezzo

    return StreamingResponse(
        a_pezzi(), media_type=tipo,
        headers={"Content-Disposition":
                 f'{disposizione}; filename="{norma_id}{estensione}"',
                 "Cache-Control": "public, max-age=86400"})


# ---------------------------------------------------------------- consultazione

def _puoi_usare(utente: Utente, conversazione: str) -> bool:
    """Si puo' leggere o continuare questa conversazione?

    Si', se e' registrata a nome tuo. Altrimenti solo se non ha storia: un id
    senza checkpoint non e' di nessuno e riparte da capo, come quello che il
    browser ripropone passando da un ambiente all'altro. Un id con dei
    checkpoint e' la consultazione di un altro, o una tua la cui riga e'
    scaduta: chi la chiede non deve vederne il contenuto, e il sito, al 403,
    dimentica l'id e ne apre una nuova.
    """
    return archivio.appartiene(utente.id, conversazione) or not ha_storia(conversazione)


@app.post("/chat")
def chat(d: Domanda, utente: Utente = Depends(utente_corrente)):
    archivio.registra_accesso(utente)

    # I tetti si verificano PRIMA di chiamare il modello: dopo sarebbe inutile,
    # i soldi sono gia' spesi.
    rifiuto = archivio.verifica_limiti(utente.id, utente.fasce)
    if rifiuto:
        raise HTTPException(status_code=429, detail=rifiuto)

    conversazione = d.conversazione or nuova_conversazione()

    # Una conversazione si continua solo se e' tua: senza questo controllo, un
    # identificativo indovinato aprirebbe le consultazioni di chiunque.
    if d.conversazione and not _puoi_usare(utente, d.conversazione):
        raise HTTPException(status_code=403, detail="Conversazione non tua.")

    archivio.annota_conversazione(utente.id, conversazione, d.domanda)

    # La consultazione gira in un thread e gli eventi passano da una coda.
    #
    # La risposta arriva a pezzi mentre il modello la scrive (eventi "bozza"),
    # ma fra un passo e l'altro - la coda del gateway, uno strumento lento -
    # dal server puo' non uscire nulla per decine di secondi, e CloudFront
    # chiude una connessione muta dopo 120. Ogni BATTITO secondi di silenzio
    # parte un commento SSE (": attesa"), che il sito ignora e che tiene viva
    # la connessione.
    #
    # Il thread registra i consumi da se': se chi chiede chiude la pagina a
    # meta', la consultazione arriva in fondo comunque, e la spesa - che prima
    # andava persa insieme al generatore - finisce nei tetti.
    coda: queue.Queue = queue.Queue()
    FINE = object()

    def consulta():
        try:
            for ev in rispondi(d.domanda, conversazione):
                tipo = ev.get("tipo")
                # Una consultazione interrotta ha pagato i giri fatti prima
                # dell'errore, e il suo `errore` porta il conto come `fine`.
                # Uno senza token - il gateway che non risponde, il filtro che
                # respinge la domanda alla prima chiamata - non e' costato
                # nulla: contarlo fra le consultazioni del giorno farebbe
                # pagare un nostro guasto a chi chiede.
                if tipo == "fine" or (tipo == "errore" and (ev.get("tokenIn") or ev.get("tokenOut"))):
                    archivio.registra_consumo(
                        utente.id, ev.get("tokenIn", 0), ev.get("tokenOut", 0),
                        float(ev.get("costo", 0)))
                if tipo == "fine":
                    # Una citazione che nessuno strumento ha restituito e' un
                    # atto che il modello non ha letto. Va a giornale perche'
                    # e' l'unico difetto di qualita' misurabile senza un
                    # giudizio umano: o quella norma e' stata consultata, o no.
                    sospette = ev.get("citazioniNonVerificate") or []
                    if sospette:
                        registro.warning(
                            "citazioni non verificate conversazione=%s: %s",
                            conversazione, ", ".join(sospette))
                coda.put(ev)
        except Exception as e:
            coda.put({"tipo": "errore", "messaggio": f"{type(e).__name__}: {e}"})
        finally:
            coda.put(FINE)

    threading.Thread(target=consulta, daemon=True).start()

    def eventi():
        while True:
            try:
                ev = coda.get(timeout=BATTITO)
            except queue.Empty:
                yield ": attesa\n\n"
                continue
            if ev is FINE:
                return
            yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"

    return StreamingResponse(
        eventi(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# -------------------------------------------------------------------- riscontro

@app.post("/riscontro")
def riscontro(r: Riscontro, utente: Utente = Depends(utente_corrente)):
    """
    Registra il giudizio su una risposta.

    Idempotente sulla coppia conversazione + indice: ripensarci sovrascrive,
    non accumula. Salva anche domanda, estratto e fonti, perche' fra un mese un
    record che dice solo «non utile» non e' analizzabile - e i checkpoint
    saranno scaduti.
    """
    if not _puoi_usare(utente, r.conversazione):
        raise HTTPException(status_code=403, detail="Conversazione non tua.")

    archivio.salva_riscontro(
        utente_id=utente.id, conversazione=r.conversazione, indice=r.indiceMessaggio,
        giudizio=r.giudizio, motivo=r.motivo, categorie=r.categorie,
        domanda=r.domanda, estratto=r.estrattoRisposta, fonti=r.fonti)
    return {"ok": True}


# -------------------------------------------------------------- password smarrita

def _ip_del_visitatore(request: Request) -> str:
    """L'IP di chi chiede, per i limiti del recupero.

    Davanti al servizio ci sono CloudFront e il bilanciatore: CloudFront
    aggiunge a X-Forwarded-For l'IP del visitatore, il bilanciatore quello di
    CloudFront. Il visitatore e' quindi il penultimo; il primo lo puo' scrivere
    chiunque, e fidarsene renderebbe i limiti per IP aggirabili.
    """
    voci = [v.strip() for v in request.headers.get("x-forwarded-for", "").split(",") if v.strip()]
    if len(voci) >= 2:
        return voci[-2]
    if voci:
        return voci[0]
    return request.client.host if request.client else "?"


@app.post("/recupero-password")
def recupero_password(r: RichiestaRecupero, request: Request):
    """
    Manda una password temporanea all'email, se ha un account: si entra con
    quella e al primo accesso se ne sceglie una nuova (vedi servizio/recupero).

    Senza autenticazione per forza - chi la usa non riesce a entrare - e con la
    stessa risposta per ogni indirizzo, registrato o no.
    """
    try:
        recupero.manda_password_temporanea(r.email, _ip_del_visitatore(request))
    except recupero.Indisponibile as e:
        registro.error("recupero della password non riuscito: %s", e)
        raise HTTPException(status_code=503, detail="Recupero della password non disponibile.")
    return {"ok": True}


# -------------------------------------------------------------- richiesta di demo

@app.post("/richiesta-demo")
def richiesta_demo(r: RichiestaDemo, request: Request):
    """
    "Prenota una demo" dalla pagina di presentazione: la richiesta si salva e
    parte un'email alla casella commerciale (vedi servizio/demo).

    Senza autenticazione per forza: chi chiede una demo non ha un account.
    """
    if not r.consenso:
        raise HTTPException(status_code=422, detail="Serve il consenso per essere ricontattati.")
    try:
        demo.registra(r.nome, r.email, r.ente, r.ruolo, r.messaggio,
                      _ip_del_visitatore(request), trappola=r.sito)
    except demo.Indisponibile as e:
        registro.error("richiesta di demo non registrata: %s", e)
        raise HTTPException(status_code=503, detail="Richiesta non registrata.")
    return {"ok": True}


# ----------------------------------------------------------------- conversazioni

@app.get("/conversazioni")
def conversazioni(utente: Utente = Depends(utente_corrente)):
    return {
        "conversazioni": archivio.elenca_conversazioni(utente.id),
        "consumi": archivio.consumi_correnti(utente.id, utente.fasce),
        "utente": {"nome": utente.nome, "email": utente.email},
    }


@app.get("/conversazioni/{conversazione}")
def conversazione(conversazione: str, utente: Utente = Depends(utente_corrente)):
    """
    Ricostruisce i messaggi dal checkpoint.

    Non si rilegge da una copia in DynamoDB: i messaggi vivono nei checkpoint di
    LangGraph, e duplicarli creerebbe due verita' che prima o poi divergono.
    """
    if not _puoi_usare(utente, conversazione):
        raise HTTPException(status_code=403, detail="Conversazione non tua.")

    from agente.agente import _fonti_da, _frase_di_servizio, agente, rifinisci
    stato = agente().get_state({"configurable": {"thread_id": conversazione}})
    messaggi = []
    # Le fonti si ricostruiscono dai ToolMessage del checkpoint, esattamente
    # come fa rispondi() dal vivo. Senza, il frontend scarta ogni marcatore -
    # non ha modo di sapere se corrisponde a qualcosa - e ricaricando la pagina
    # le citazioni sparivano dalla risposta, che restava giusta ma non piu'
    # verificabile. Il testo non basta: la citazione e' testo PIU' fonte.
    fonti, viste = [], set()
    # Le fonti dei turni gia' passati: una risposta di seguito le cita senza
    # rileggerle, come dal vivo (rifinisci).
    precedenti = []
    for m in (stato.values or {}).get("messages", []):
        tipo = getattr(m, "type", "")
        if tipo == "tool":
            esito = m.content
            if isinstance(esito, str):
                try:
                    esito = json.loads(esito)
                except (ValueError, TypeError):
                    pass
            for f in _fonti_da(getattr(m, "name", "") or "", esito):
                chiave = (f["norma"], f["articolo"], f["comma"])
                if chiave not in viste:
                    viste.add(chiave)
                    fonti.append(f)
            continue
        ruolo = {"human": "user", "ai": "assistant"}.get(tipo, None)
        if not ruolo:
            continue
        if ruolo == "assistant" and _frase_di_servizio(m):
            # Come dal vivo: la frase prima di uno strumento non e' la risposta.
            # Mostrata, diventava una risposta a se'; e le fonti lette fin li'
            # restavano attaccate a lei invece che alla risposta vera.
            continue
        contenuto = m.content
        if isinstance(contenuto, list):
            contenuto = "".join(b.get("text", "") for b in contenuto
                                if isinstance(b, dict) and b.get("type") == "text")
        if not contenuto:
            continue
        if ruolo == "assistant":
            # Lo stesso ancoraggio del percorso dal vivo: il checkpoint
            # conserva il testo grezzo del modello, non quello gia' ancorato.
            messaggi.append({"role": ruolo,
                             "content": rifinisci(contenuto, fonti, viste, precedenti),
                             "fonti": fonti})
            precedenti = precedenti + [f for f in fonti if f not in precedenti]
            fonti, viste = [], set()
        else:
            messaggi.append({"role": ruolo, "content": contenuto})
    return {"conversazione": conversazione, "messaggi": messaggi}


if __name__ == "__main__":
    print("graphResponsa -> http://127.0.0.1:8000")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
