# Responsa: la normativa di San Marino, interrogata

Responsa risponde a domande sulla normativa della Repubblica di San Marino e
cita l'atto, l'articolo e il comma da cui ricava ogni affermazione. È online su
[responsarsm.com](https://responsarsm.com), con accesso riservato.

Le fonti sono gli atti pubblicati sul portale del Consiglio Grande e Generale.
Il progetto li scarica, li scompone in un grafo Neo4j e ci mette sopra un
agente che consulta il grafo con strumenti scritti a mano: il modello non
scrive mai una query.

## Com'è fatto

**Il grafo.** Ogni atto è una `:Norma`, con un'etichetta più precisa
(`:Legge`, `:Decreto`, `:DecretoDelegato`…), che contiene `:Articolo`, che
contengono `:Comma`. Citazioni (`CITA`, `CITA_ARTICOLO`) e abrogazioni
(`ABROGA`) sono archi; le abrogazioni lette dal modello e non ancora confermate
stanno a parte, in `ABROGA_PROPOSTO`. Il comma è l'unità di ricerca, perché è
l'unità con cui il diritto cita se stesso. Al 03/11/2026: 287.982 nodi,
381.027 archi, 238.139 vettori, più di 11.000 atti con il testo.
→ [docs/architettura-knowledge-graph.md](docs/architettura-knowledge-graph.md)

**La pipeline.** Gli script numerati in `src/` (`01_scrape.py`,
`02_parse.py`, `03_load.py`, …) scaricano, leggono e caricano; quelli dopo
aggiungono embedding e abrogazioni e trattano i casi particolari: testi
coordinati, codici, atti gemelli. Il caricamento usa `MERGE`, quindi
rilanciarlo non duplica niente. → sezione 3 dello stesso documento.

**L'agente** (`src/agente/`). `create_agent` di LangChain 1.x con sette
strumenti tipizzati: `cerca_testo` (ricerca ibrida, per significato e per
parole, sui commi), `leggi_articolo`, `struttura_norma`, `trova_norma`,
`elenco_norme`, `citazioni_da`, `chi_cita`. Il modello è
`deepseek-v4.1-flash-1017` su un gateway compatibile OpenAI, gli embedding sono
`voyage-4`. Ogni citazione della risposta viene controllata contro ciò che gli
strumenti hanno davvero restituito. → [docs/architettura-agente.md](docs/architettura-agente.md)

**Il servizio.** `src/server.py` (FastAPI) risponde in streaming (SSE).
L'accesso passa da Cognito; conversazioni, checkpoint, riscontri e tetti di
spesa stanno in DynamoDB. Il frontend (`frontend/`: React, Vite, Tailwind) è
servito da S3 e CloudFront.

**In produzione.** Il backend gira su Fargate dietro un load balancer interno,
raggiunto da CloudFront; Neo4j Community sta su una EC2 che non ha porte aperte
verso internet. → [aws/README.md](aws/README.md)

## Lavorare in locale

Servono Python 3.12 e Node.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
```

Il `.env` nella radice, che non è nel repository, contiene:

- `NEO4J_URI=bolt://localhost:7687`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`,
  `NEO4J_DATABASE`. Il grafo si raggiunge solo dal tunnel di
  [`aws/tunnel-neo4j.ps1`](aws/tunnel-neo4j.ps1), che va tenuto aperto e cade
  da solo se resta inattivo;
- `QWEN_API_KEY` per il modello, `VOYAGE_API_KEY` per gli embedding;
- `COGNITO_POOL_ID`, `COGNITO_CLIENT_ID` e le `TABELLA_*` di DynamoDB.

> **Attenzione:** le `TABELLA_*` del `.env` sono le tabelle di produzione. Un
> agente fatto girare in locale con quelle scrive nelle conversazioni vere: le
> prove in `scripts/` le svuotano prima di importare qualsiasi cosa.

```bash
.venv/Scripts/python.exe src/server.py      # -> http://127.0.0.1:8000
cd frontend && npm install && npm run dev    # -> http://localhost:5173
```

In sviluppo Vite inoltra le chiamate alle API al server sulla porta 8000, e
l'accesso passa dallo stesso Cognito della produzione.

## Prove

Non c'è una suite di test. Le prove sono gli script `scripts/prova_*.py`:
stampano un esito per ogni controllo ed escono con un codice diverso da zero se
qualcosa fallisce. Diverse girano senza rete: `prova_conversazioni.py`, per
esempio, copre il controllo di proprietà delle conversazioni e il conteggio dei
consumi. Molti moduli hanno anche controlli che girano quando vengono importati
(`assert`), che `python -O` toglierebbe.

## Rilasci

Dalla radice del repository, con il profilo AWS di default:

```powershell
.\aws\rilascia-backend.ps1     # immagine -> ECR -> nuovo deployment ECS
.\aws\rilascia-frontend.ps1    # build di Vite -> S3 -> invalidazione di CloudFront
```

Il backend vuole Docker Desktop acceso, e si ferma se `git status` non è
pulito, perché un'immagine che non corrisponde a un commit non si può
ricostruire: `-Forza` va avanti lo stesso, `-SoloVerifica` controlla soltanto.
Le versioni dei pacchetti Python dell'immagine sono fissate in
[`vincoli-servizio.txt`](vincoli-servizio.txt).

## Backup del grafo

Ogni notte AWS fa uno snapshot del disco dell'istanza Neo4j e tiene gli ultimi
7 (vedi [aws/README.md](aws/README.md#backup-del-grafo)). In più,
[`scripts/backup_grafo.py`](scripts/backup_grafo.py) copia il grafo per intero
attraverso il tunnel, senza fermare il database: circa un'ora, quasi tutta per
i vettori. `--verifica <cartella>` ricontrolla una copia contro il grafo vivo,
e [`scripts/ripristina_grafo.py`](scripts/ripristina_grafo.py) la rimette in un
Neo4j vuoto. Le copie stanno nel bucket S3 privato `graphresponsa-backups`. La
prima, del 03/11/2026, è stata provata rimettendola dentro un database vuoto.

## La fonte

Il portale ha tre comportamenti che fanno fallire uno scraper ingenuo, tutti
gestiti in `src/01_scrape.py`:

1. La ricerca si attiva solo con `indicericerca=-1` e tutti i campi del form,
   anche vuoti. Con meno parametri il server risponde `200` con zero risultati,
   cioè fallisce in silenzio.
2. Le pagine dichiarano `charset=utf-8` ma sono windows-1252, e scrivono gli
   apostrofi come `&#146;`.
3. `documento<ID>.html` non è HTML: è un PDF, oppure uno ZIP se l'atto ha
   allegati.

Lo scraper fa una pausa fra le richieste e tiene una cache su disco: il portale
viene interrogato una volta sola per documento.

## Documentazione

- [docs/architettura-knowledge-graph.md](docs/architettura-knowledge-graph.md):
  il grafo, la pipeline, gli embedding, i casi particolari della normativa
- [docs/architettura-agente.md](docs/architettura-agente.md): l'agente, gli
  strumenti, la ricerca, i presidi contro le risposte inventate
- [docs/piano-costi-2026-10-02.md](docs/piano-costi-2026-10-02.md): i costi AWS
  e il passaggio al load balancer interno
- [docs/debolezze-2026-09-18.md](docs/debolezze-2026-09-18.md): le debolezze
  note al 18/09/2026
- `docs/report-*.md`: i report dei lavori
