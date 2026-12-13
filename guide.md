# Guida a Responsa: come funziona

Responsa risponde a domande sulla normativa della Repubblica di San Marino.
Ogni affermazione della risposta porta un link all'atto, all'articolo e al
comma da cui viene. Questa guida spiega come è fatto il sistema, dal portale da
cui vengono le leggi fino alla risposta che compare nel browser. È aggiornata
al 9 dicembre 2026 e descrive il codice di oggi. Dove un altro documento
approfondisce, c'è il rimando.

L'idea in una frase: **il modello non tocca mai il database.** Le leggi stanno
in un grafo Neo4j. Il modello può solo chiamare sette strumenti scritti a mano,
che interrogano il grafo con query fisse. Poi il codice controlla che ogni
citazione della risposta corrisponda a qualcosa che gli strumenti hanno davvero
restituito.

## Indice

**Panoramica**
- [1. Il quadro d'insieme](#1-il-quadro-dinsieme): i componenti e il percorso di una domanda

**I dati: le leggi e come entrano nel sistema**
- [2. Le leggi: il grafo](#2-le-leggi-il-grafo)
  - [Da dove vengono](#da-dove-vengono) · [Com'è fatto](#comè-fatto) · [Gli indici](#gli-indici)
- [3. La pipeline: dal portale al grafo](#3-la-pipeline-dal-portale-al-grafo)

**L'intelligenza: l'agente e i suoi strumenti**
- [4. L'agente](#4-lagente)
  - [Il motore](#il-motore) · [Le istruzioni](#le-istruzioni) · [I presidi intorno al ciclo](#i-presidi-intorno-al-ciclo) · [La memoria della conversazione](#la-memoria-della-conversazione) · [Quanto costa](#quanto-costa)
- [5. I sette strumenti](#5-i-sette-strumenti)
  - [Come cerca `cerca_testo`](#come-cerca-cerca_testo) · [I marchi di vigenza](#i-marchi-di-vigenza)
- [6. Dalla risposta allo schermo](#6-dalla-risposta-allo-schermo)
  - [Gli eventi](#gli-eventi) · [I controlli sulle citazioni](#i-controlli-sulle-citazioni) · [Il PDF](#il-pdf)

**L'applicazione: backend e interfaccia**
- [7. Il servizio](#7-il-servizio)
  - [Dove sta lo stato](#dove-sta-lo-stato)
- [8. Il frontend](#8-il-frontend)

**Esercizio e sviluppo**
- [9. In produzione](#9-in-produzione): AWS, rilasci, backup, avvisi
- [10. Lavorare sul progetto](#10-lavorare-sul-progetto): ambiente locale, prove, atti nuovi
- [Dove approfondire](#dove-approfondire)

---

## 1. Il quadro d'insieme

```mermaid
flowchart LR
    U(["Browser"]) --> CF["CloudFront<br/>responsarsm.com"]
    CF -->|"pagine e script"| S3["S3<br/>frontend React"]
    CF -->|"/chat, /conversazioni,<br/>/documenti, ..."| ALB["Load balancer<br/>interno"]
    ALB --> API["Backend FastAPI<br/>(Fargate)"]
    U -.->|"accesso"| COG["Cognito"]
    API --> AG["Agente<br/>LangChain"]
    AG <-->|"domanda + strumenti"| LLM["DeepSeek<br/>(gateway Alibaba)"]
    AG --> TOOLS["7 strumenti"]
    TOOLS -->|"Cypher fisso"| NEO[("Neo4j<br/>su EC2")]
    TOOLS -->|"vettore della domanda"| VOY["Voyage"]
    API --> DDB[("DynamoDB<br/>conversazioni, consumi")]
    API -->|"PDF originali"| PORT["Portale del<br/>Consiglio Grande e Generale"]
```

Cosa succede quando qualcuno fa una domanda:

1. **Il browser** manda la domanda a `POST /chat`, con il token di Cognito
   ottenuto all'accesso.
2. **Il backend** controlla il token e i tetti di consumo dell'utente, e
   verifica che la conversazione sia sua. Poi avvia l'agente.
3. **L'agente** passa al modello la domanda, le istruzioni e la descrizione dei
   sette strumenti. Il modello sceglie quali strumenti chiamare e con quali
   argomenti.
4. **Gli strumenti** interrogano Neo4j: ricerca per parole e per significato,
   lettura di articoli, rinvii, vigenza. Restituiscono al modello testo
   annotato.
5. Il ciclo si ripete finché il modello non ha abbastanza per rispondere, per
   un massimo di otto chiamate al modello per domanda.
6. **La risposta** contiene marcatori `{{cita:normaId:articolo:comma}}`. Il
   codice li controlla e li ripara contro le fonti lette davvero, poi il
   browser li trasforma in link al PDF.
7. Tutto il percorso arriva al browser **in diretta** come eventi SSE: quali
   strumenti stanno girando, quante fonti hanno trovato, la bozza della
   risposta mentre viene scritta.

---

## 2. Le leggi: il grafo

### Da dove vengono

Gli atti sono quelli pubblicati sul portale del Consiglio Grande e Generale:
leggi, decreti, regolamenti, statuti, errata corrige e così via. L'archivio è
**chiuso al 31 ottobre 2026**, cioè contiene gli atti fino a quella data.
L'atto più recente è del 29 ottobre. Il prompt dell'agente riporta questa data,
e va aggiornato a mano quando si aggiungono atti nuovi (vedi §9).

Il portale **non consolida** i testi: un articolo abrogato o riscritto resta
pubblicato com'era. Gran parte della complessità del progetto sta nel
ricostruire cosa vale oggi (vedi §4, "vigenza").

### Com'è fatto

```mermaid
erDiagram
    NORMA ||--o{ ARTICOLO : HA_ARTICOLO
    ARTICOLO ||--o{ COMMA : HA_COMMA
    COMMA ||--o{ FRAMMENTO : HA_FRAMMENTO
    COMMA }o--o{ NORMA : CITA
    COMMA }o--o{ ARTICOLO : CITA_ARTICOLO
    NORMA }o--o{ NORMA : ABROGA
    NORMA }o--o{ NORMA : ABROGA_PROPOSTO
    NORMA }o--o{ NORMA : "COORDINA / RATIFICA"
```

| Nodo | Cos'è | Esempio di id |
|---|---|---|
| `:Norma` | Un atto. Ha anche un'etichetta più precisa (`:Legge`, `:DecretoDelegato`, ...). `caricata: false` vuol dire che l'atto è solo citato e il suo testo non c'è. | `L-87-2026`, `LQ-186-2005`, `DD-4-2014` |
| `:Articolo` | Un articolo, con la sua rubrica (il titoletto) e la collocazione in titolo e capo. | `L-87-2026/art-7` |
| `:Comma` | **L'unità di ricerca**, perché è l'unità con cui il diritto cita se stesso. Porta il testo e il suo vettore. | `L-87-2026/art-7/c-2` |
| `:Frammento` | Un pezzo di un comma lunghissimo (tabelle, allegati), con il suo vettore. Serve a trovare il punto giusto dentro un testo di decine di migliaia di caratteri. | |

| Relazione | Significato |
|---|---|
| `HA_ARTICOLO`, `HA_COMMA`, `HA_FRAMMENTO` | La gerarchia. |
| `CITA` | Un comma richiama un atto. |
| `CITA_ARTICOLO` | Un comma richiama un articolo preciso. In questo ordinamento, citare un articolo vuol dire quasi sempre modificarlo: è il segnale principale delle novelle. |
| `ABROGA` | Abrogazione certa: dalle clausole dei commi o dai titoli marcati "ABROGATO" dal portale. |
| `ABROGA_PROPOSTO` | Abrogazione letta dal modello nei PDF e confermata da due letture indipendenti, ma **non** verificata da un giurista. L'agente la riferisce sempre come "segnalata", mai come certa. |
| `COORDINA`, `RATIFICA` | Gli "atti gemelli": un testo coordinato e la legge che coordina, un decreto e la sua ratifica. Gli strumenti li trattano come una cosa sola quando cercano chi li ha modificati. |

Al 3 novembre 2026 il grafo contiene 287.982 nodi, 381.027 archi e 238.139
vettori. Gli atti con il testo sono più di 11.000.

### Gli indici

| Indice | Tipo | Su cosa |
|---|---|---|
| `testo_normativo` | full-text Lucene, analizzatore italiano | testo dei commi e rubriche degli articoli |
| `titoli_norme` | full-text | titoli degli atti (lo usa `trova_norma`) |
| `testo_frammenti` | full-text | testo dei frammenti |
| `commi_vettoriale` | vettoriale, 1024 dimensioni, coseno | `Comma.embedding` |
| `rubriche_vettoriale` | vettoriale | `Articolo.embedding`, il vettore della rubrica |
| `frammenti_vettoriale` | vettoriale | `Frammento.embedding` |

I vettori li calcola **Voyage** (`voyage-4`): trasformano un testo in 1024
numeri, e testi con lo stesso significato finiscono vicini. È questo che fa
trovare "soggiorno culturale" a chi chiede "vacanza studio". Un comma senza
vettore è praticamente invisibile alla ricerca.

→ Schema completo, casi particolari e marcature di vigenza:
[docs/architettura-knowledge-graph.md](docs/architettura-knowledge-graph.md).

---

## 3. La pipeline: dal portale al grafo

Gli script numerati in `src/` costruiscono il grafo. Il caricamento usa
`MERGE`, quindi rilanciarli non duplica niente.

| Fase | Script | Cosa fa |
|---|---|---|
| Scaricare | `01_scrape.py` | Scarica scheda e PDF di ogni atto dal portale, con una cache su disco. Il portale ha tre trappole, descritte nel [README](README.md#la-fonte). |
| Leggere | `02_parse.py` (con `articoli.py`, `commi.py`, `allegati.py`, `comune.py`) | Dal PDF a un JSON strutturato: articoli, commi, rubriche, citazioni. Non usa la rete. |
| Caricare | `03_load.py` | Il JSON in Neo4j: nodi, gerarchia, archi di citazione, vincoli. |
| Completare | `05_risolvi_stub.py` | Scarica il testo degli atti che risultano solo citati. |
| Controllare | `04_verify.py`, `06_qa.py` | Conteggi attesi e misura della qualità del parsing. |
| Testi coordinati | `10_codice_penale.py`, `12_raccolta_coordinata.py`, `17_documenti_coordinati.py`, `23_codice_procedura_penale.py` | Integrano i testi aggiornati dei codici e delle raccolte, con l'origine di ogni modifica, e fanno aprire a ogni articolo la pagina giusta del PDF. |
| Citazioni | `09_riallinea_citazioni.py` | Riallinea gli archi `CITA_ARTICOLO` al riconoscimento corrente del parser. |
| Vigenza | `08_abrogazioni.py`, `18_entrata_in_vigore.py` | Archi `ABROGA` e marcature `abrogata`/`abrogato`, date di entrata in vigore lette nel testo. |
| Vettori | `07_embeddings.py`, `07b_embeddings_rubriche.py`, `19_frammenti.py` | Vettori di commi, rubriche e frammenti. Calcolano solo quelli che mancano. |
| Casi particolari | `11`, `13`–`16`, `20`–`22` | Atti schedati due volte, atti con più numerazioni, commi con lo stesso numero, articoli fusi, testi scambiati fra schede, atti gemelli. |

**L'ordine conta.** Dopo ogni caricamento si eseguono, in quest'ordine:
- i testi coordinati, perché lasciano le evidenze che l'08 legge;
- il riallineamento delle citazioni (09);
- le abrogazioni (08);
- i vettori (07, 07b, 19).

Se si salta l'ultimo passo, gli atti nuovi ci sono ma la ricerca non li trova.

La lettura delle abrogazioni fatta con il modello (`ABROGA_PROPOSTO`) sta in
`scripts/lettura_abrogazioni.py` e negli script `scripts/*proposte*.py`.

---

## 4. L'agente

Il codice sta in `src/agente/agente.py`, `src/agente/doppione.py` e
`src/agente/salvataggio.py`.

### Il motore

| | |
|---|---|
| Ciclo | `create_agent` di LangChain 1.x: il modello alterna chiamate agli strumenti e ragionamento finché non risponde. |
| Modello | `deepseek-v4.1-flash-1017`, servito dal gateway OpenAI-compatibile di Alibaba Model Studio. Ci si parla con `ChatOpenAI` cambiando `base_url`. È **l'unico modello ammesso**: un nome senza prezzo in `PREZZI` ferma l'avvio. Il meccanismo di riserva su altri modelli esiste ma è spento per scelta (`MODELLO_RISERVA` vuoto). |
| Impostazioni | Temperatura 0, perché la stessa domanda deve dare la stessa risposta. Ragionamento interno spento: misurato, rendeva le risposte tre volte più lente senza migliorare le fonti. |
| Memoria | Dentro una conversazione l'agente ricorda tutto: lo stato (messaggi e risultati degli strumenti) è un checkpoint di LangGraph su DynamoDB, salvato compresso e con una scadenza (vedi sotto). In locale, senza le variabili delle tabelle, resta in memoria. Fra una conversazione e l'altra non ricorda niente: non c'è una memoria dell'utente. |
| Istruzioni | Il prompt `ISTRUZIONI` in `agente.py`, in sei parti (vedi sotto). |

### Le istruzioni

1. **Prima cerca, poi rispondi.** Nessuna domanda di chiarimento prima di aver
   cercato. Se la prima ricerca rende poco si riformula, e solo dopo due
   tentativi si conclude che la materia non c'è. Mai colmare il vuoto con il
   diritto italiano.
2. **Citazioni.** Ogni affermazione porta la citazione in prosa e il marcatore
   `{{cita:normaId:articolo:comma}}` del passo da cui viene. Il numero in
   prosa e quello nel marcatore devono coincidere.
3. **Vigenza.** Cosa significa ogni marchio degli strumenti e cosa farne.
   "Vigente" si scrive solo con una prova letta.
4. **Leggere bene.** Si seguono i rinvii, si leggono le definizioni nella legge
   madre, un elenco si dice "completo" solo dopo una ricerca sistematica.
5. **Il diritto sammarinese.** Le parole del codice (*prigionia*, *misfatto*),
   le pene in gradi tradotte in durata con l'art. 81 del Codice Penale.
6. **La risposta.** In italiano, la regola di oggi in apertura, asciutta, con
   l'incertezza dichiarata. In coda c'è una lista di controlli da fare prima di
   inviare.

### I presidi intorno al ciclo

Tre middleware, in `agente.py`, agiscono a ogni domanda:

| Middleware | Cosa fa | Perché |
|---|---|---|
| `RiparaChiamateOrfane` | Toglie dalla cronologia le chiamate a strumenti rimaste senza risultato. | Una consultazione interrotta (un riavvio, un errore) lasciava la conversazione inutilizzabile per sempre. |
| `PotaturaFraDomande` | Accorcia a 200 caratteri i risultati degli strumenti delle domande **già chiuse**. Le risposte restano intere. | I risultati erano il 92% del contesto, e il contesto si ripaga a ogni giro. |
| `ChiudiDopoTroppiGiri` | All'ottava chiamata al modello per la stessa domanda toglie gli strumenti e chiede di rispondere con ciò che ha letto. | Evita le code lunghe senza troncare: l'utente riceve comunque una risposta. |

Il limite di passi del grafo LangGraph (48) è solo una rete di sicurezza
contro i cicli infiniti.

**Il doppione** (`doppione.py`): il gateway mette in coda le richieste, e
l'attesa del primo token varia da 2 a 27 secondi. Se dopo 3 secondi non è
arrivato niente, parte una seconda richiesta identica, e vince la prima che
risponde. L'altra viene chiusa.

**Il timeout**: ogni richiesta al gateway ha 10 secondi per aprire la
connessione e al massimo 90 secondi di silenzio, prima del primo frammento e
fra un frammento e l'altro (`TIMEOUT_CONNESSIONE`, `TIMEOUT_SILENZIO`).
Scaduti, la domanda finisce con un errore invece di restare appesa. Fino al
10 dicembre 2026 non c'era un limite.

### La memoria della conversazione

Il checkpointer è `SalvataggioDynamo`, in `salvataggio.py`: il `DynamoDBSaver`
della libreria `langgraph-checkpoint-dynamodb` con tre aggiunte. Senza di
esse, una conversazione abbastanza lunga si sarebbe bloccata per sempre, e
nessuna sarebbe mai stata cancellata.

| | |
|---|---|
| Compressione | La libreria scrive a ogni passo del grafo **l'intero stato** come un solo elemento, e DynamoDB rifiuta gli elementi oltre i 400 KB. Ora stato e scritture passano per zlib: il tipo salvato porta il prefisso `z:`, e gli elementi senza prefisso si leggono come prima. Misurato con l'agente vero su tre domande di seguito, lo stato finale scende da 23 a 6 KB e le unità di scrittura da 822 a 183. `COMPRIMI_STATI=0` spegne la scrittura compressa; la lettura capisce sempre entrambi i formati. |
| Misura | Ogni stato sopra i 64 KB grezzi lascia una riga nel log `graphresponsa.memoria`: un avviso sopra i 300 KB compressi, un errore oltre i 400. La riga riporta solo l'id della conversazione e i byte, mai il contenuto. Sono i numeri per decidere se riassumere le conversazioni lunghe. Oggi non si riassume: la potatura fra le domande basta a tenere piccolo lo stato, e il riassunto di LangChain cancellerebbe la cronologia che l'interfaccia ricostruisce dal checkpoint. |
| Scadenza | Ogni elemento, stato e scritture, porta l'attributo `scadenza`, che il TTL di DynamoDB usa per cancellarlo: 91 giorni dall'ultima scrittura (`GIORNI_CONSERVAZIONE_CHAT` + 1). La memoria di una conversazione sparisce così un giorno **dopo** la sua riga nella barra laterale, mai prima: una riga ancora in elenco non apre mai una conversazione vuota. |

**Mai tornare a un'immagine precedente a `bedb771`.** Una versione che non
conosce il formato compresso si ferma con "Unknown serialization type:
z:msgpack", e le conversazioni salvate dal 9 dicembre 2026 non si aprirebbero
più. Per questo il formato è entrato in due rilasci: prima una versione che lo
sapeva leggere (`bedb771`), poi quella che lo scrive (`7eb5c01`).

### Quanto costa

`PREZZI` in `agente.py` ha il listino del modello: 0,30 $ per milione di token
in ingresso e 1,20 $ in uscita nelle ore di punta del gateway, dalle 8 alle 22
in UTC+8, cioè dall'1 alle 15 italiane d'inverno. Fuori da quelle ore costa la
metà. Il costo si calcola chiamata per chiamata, alla tariffa della sua ora.
Viene mostrato all'utente e alimenta i suoi tetti di spesa (§6).

---

## 5. I sette strumenti

Il codice sta in `src/agente/strumenti.py`. Il modello vede solo questi sette strumenti, con la loro descrizione. Non
scrive Cypher e non vede lo schema del database.

| Strumento | Argomenti | Cosa restituisce | Quando |
|---|---|---|---|
| `cerca_testo` | `query`, `limite` (default 4, max 10), `norma_id` (dentro un atto, con il suo testo coordinato o la sua ratifica), `dal_anno`, `al_anno`, `tipi` (prefissi: `L`, `LQ`, `DD`, ...), `escludi_abrogati` | I passi più pertinenti. Per ciascuno: id e titolo dell'atto, articolo, comma, rubrica, titolo e capo, il testo fino a 2.000 caratteri (`troncato` se tagliato), `rango`, le due date (`inVigoreDal` e `dataAtto`) e i marchi di vigenza. Per un comma lunghissimo restituisce il punto che corrisponde alla ricerca, con `daCarattere`, `lunghezzaComma` e `altriPassi`. | Per primo, su qualunque domanda di merito. |
| `leggi_articolo` | `norma_id`, `numero`, `comma`, `da_carattere` | Il testo dell'articolo comma per comma, con rubrica, collocazione e gli stessi marchi di vigenza di `cerca_testo`. Gli articoli enormi arrivano a porzioni: 10.000 caratteri per comma e 15.000 per articolo. In quel caso la risposta dice `parziale`, e i commi tagliati o saltati portano `troncato`/`continua` o `omesso`. Il seguito si legge con `comma` e `da_carattere`. Con un numero inesistente restituisce `articoliDisponibili` e `quantiArticoli`. Se l'atto non ha il testo in archivio, dà un errore distinto. | Prima di citare un passo, e sempre quando un risultato è `troncato`. |
| `struttura_norma` | `norma_id` | L'indice dell'atto: articoli, rubriche, numero di commi, titoli e capi. | "Quanti articoli ha", "di cosa parla l'art. N". |
| `trova_norma` | `numero`, `anno`, `tipo`, oppure `testo` del titolo; `limite` (default 10, max 50) per la ricerca nel titolo | L'id e i dati dell'atto, con `testoDisponibile`: dice se il testo è in archivio o se l'atto è solo citato. Con l'anno sbagliato restituisce in `altriCandidati` lo stesso numero negli altri anni, dal più vicino. Con un numero inesistente suggerisce di cercare per materia. | Risolvere "Legge 140 del 2017", o trovare gli atti di una materia dal titolo. |
| `elenco_norme` | `tipo`, `anno`, `mese`, `limite` (default 50, max 100) | Conteggi per tipologia e un elenco di atti, ciascuno con la data di emanazione (`dataAtto`). | "Cosa c'è in archivio", "la legge di giugno 1977". |
| `citazioni_da` | `norma_id` | Gli atti che la norma richiama, con il punto del richiamo e la base giuridica del preambolo. | Presupposti e rinvii. |
| `chi_cita` | `norma_id`, `dal_anno` | Fino a 20 atti che richiamano la norma, ciascuno con gli articoli in cui la richiama. Senza `dal_anno` sono ordinati per numero di rinvii, con `dal_anno` dal più recente. Vale anche per gli atti gemelli: per un testo coordinato include chi richiama la legge coordinata, per un decreto chi richiama la sua ratifica. | Capire chi ha modificato o applicato la norma dopo, anche quando non cita un articolo preciso. |

Quando non trovano qualcosa, gli strumenti restituiscono indizi invece di un
semplice "non trovato". Ogni tentativo alla cieca costerebbe al modello un giro
del ciclo, e all'utente secondi d'attesa. Per lo stesso motivo i risultati sono
compattati prima di arrivare al modello: niente campi vuoti, niente URL
completi, niente dati ripetuti identici su ogni comma dello stesso atto.

### Come cerca `cerca_testo`

```mermaid
flowchart LR
    Q["domanda"] --> V["un vettore Voyage<br/>(calcolato una volta)"]
    Q --> L["ramo per parole<br/>Lucene, italiano"]
    V --> S1["commi"]
    V --> S2["rubriche"]
    V --> S3["frammenti"]
    S1 --> F["fusione a ranghi reciproci<br/>peso / (20 + rango)"]
    S2 --> F
    S3 --> F
    L --> F
    F --> D["doppioni accorpati<br/>(ancheIn)"]
    D --> M["marchi di vigenza"]
    M --> R["risultati"]
```

- **Due rami in parallelo.** Il ramo semantico interroga i tre indici
  vettoriali con un solo vettore della domanda. Il ramo lessicale usa l'indice
  full-text. Ogni ramo pesca tre volte i risultati chiesti, e con i filtri il
  semantico pesca ancora di più, perché i filtri si applicano dopo.
- **Dentro un atto** (`norma_id`) il ramo semantico non usa gli indici: i vicini
  di tutto l'archivio raramente cadono in un atto solo, quindi confronta la
  domanda con ogni comma, rubrica e frammento dell'atto. Sono al più qualche
  migliaio, e il confronto è esatto. Il ramo per parole filtra dopo l'indice,
  che restituisce tutte le corrispondenze. Un id che non c'è, o un atto senza
  testo, dà un errore e non zero risultati.
- **La fusione** somma, per ogni passo, `peso / (20 + rango)` su tutte le
  liste in cui compare: peso 1,0 al semantico e 0,75 al lessicale. Così
  nessun ramo può imporre il primo posto da solo, e un passo trovato da
  entrambi sale in cima. I pesi sono stati tarati su prove misurate.
- **I doppioni**: lo stesso testo ricorre in più atti (tariffari riemessi ogni
  anno, decreti che ne ripubblicano altri). Si mostra una volta sola, nella
  versione più recente, e gli altri atti finiscono in `ancheIn`.
- **Niente punteggio.** Il punteggio di pertinenza non viene esposto: il primo
  risultato aveva sempre lo stesso valore, anche per domande su materie che
  l'archivio non contiene. Al suo posto c'è `rango`, che dice solo l'ordine.
  La ricerca restituisce **sempre** qualcosa, e la pertinenza la stabilisce il
  modello leggendo il testo.
- **Testo tagliato a 2.000 caratteri**, e dichiarato con `troncato: true`.
- **Riordino opzionale** con il cross-encoder `rerank-2.5` di Voyage, che però
  è spento (`RERANK` nell'ambiente).

### I marchi di vigenza

Il portale conserva i testi come furono pubblicati, quindi gli strumenti
annotano ogni risultato con ciò che il grafo sa del dopo:

| Marchio | Significato |
|---|---|
| `abrogata`, `abrogataDa` | L'atto è caduto per intero. |
| `passoAbrogato` (articolo), `abrogato` (comma) | Quel passo è stato soppresso dentro un atto ancora in vigore. È il caso più insidioso, perché il testo si legge intero e sensato. |
| `partiAbrogate` | È abrogata una parte non separata nel testo (una lettera, un punto), con la clausola che lo dice. |
| `abrogazioneSegnalata` | Un'abrogazione letta dal modello nel PDF (`ABROGA_PROPOSTO`): da riferire sempre come segnalata. |
| `citatoDaAttiSuccessivi` | Un atto posteriore cita quell'articolo, cioè quasi sempre lo modifica. Porta con sé il testo della modifica. |
| `attoNovellatoDa` | L'atto è stato modificato da leggi successive, negli articoli elencati. |
| `testoCoordinatoAl` | L'articolo viene da un testo coordinato aggiornato a quella data. |
| `testoAggiornatoIn` | L'articolo ha scritto il suo testo dentro un altro atto. |
| `disposizioniPosteriori` | Commi di atti successivi simili per contenuto, anche se non lo citano: la legge nuova che detta la regola di oggi senza nominare la vecchia. |
| `versionePiuRecente`, `ancheIn` | La stessa rubrica o lo stesso testo compaiono in un atto più recente. |

L'assenza di un marchio non prova che un atto sia vigente, e le istruzioni lo
dicono al modello.

---

## 6. Dalla risposta allo schermo

### Gli eventi

`rispondi()` in `agente.py` è un generatore di eventi, che il server inoltra
come SSE:

| Evento | Quando |
|---|---|
| `strumento` | Uno strumento sta per partire: nome e argomenti. |
| `risultato` | Lo strumento ha risposto: quanti risultati, o l'errore. |
| `fonti_lette` | I commi appena letti, perché le citazioni della bozza trovino subito la loro fonte. |
| `bozza` | Pezzi della risposta mentre il modello la scrive. Le frasi di servizio ("Verifico...") vengono trattenute e scartate. |
| `testo` | La risposta rifinita, che sostituisce la bozza. |
| `fonti` | Tutte le fonti della risposta, per la finestra delle fonti. |
| `fine` | Token, costo, id della conversazione, eventuali citazioni sospette. |
| `errore` | Qualcosa è andato storto. Porta comunque il conto dei giri fatti, che il gateway ha fatturato. |

### I controlli sulle citazioni

Prima di consegnare il testo, `rifinisci()` sistema i marcatori. Gli stessi
passaggi si applicano quando si riapre una conversazione dal checkpoint, così
ricaricare la pagina non cambia le citazioni.

- **Marcatori senza fonte:** vengono riportati al livello che la fonte ha
  davvero. Un comma non letto di un articolo letto diventa l'articolo. Un
  marcatore verso qualcosa che l'archivio non ha viene tolto.
- **Atti nominati in prosa ma senza marcatore:** diventano cliccabili, ma solo
  se fra le fonti c'è davvero quell'atto.
- **Fonti dei turni precedenti:** se la risposta cita qualcosa letto in una
  domanda prima, quella fonte viene recuperata.

Poi due verifiche deterministiche finiscono nei log come avviso:
- **citazioni non verificate:** atti citati che nessuno strumento ha
  restituito;
- **citazioni discordi:** la prosa dice "art. 33" e il marcatore punta
  all'art. 18.

Il frontend applica la stessa regola per conto suo, in `citazioni.ts`: un
marcatore che non corrisponde a una fonte consultata non diventa mai un link.

### Il PDF

Cliccando una citazione si apre la finestra della fonte, al centro dello
schermo, con il testo del comma e il link al PDF. Sul telefono è un foglio che
sale dal basso. `GET /documenti/{norma}/{articolo}` scarica il PDF originale dal
portale e lo rimanda al browser perché si apra nel visualizzatore. Per i testi
coordinati estrae il PDF giusto dallo ZIP e salta alla pagina dell'articolo.

---

## 7. Il servizio

FastAPI, avviato con uvicorn: `src/server.py` per le rotte, `src/servizio/` per
identità, stato, password e richieste di demo.

| Rotta | Accesso | Cosa fa |
|---|---|---|
| `GET /salute` | pubblica | "Sono vivo", per il load balancer e il controllo di Route 53. Non interroga Neo4j di proposito: un singhiozzo del database non deve far ricreare i container. |
| `GET /stato` | pubblica | Conteggi del grafo, con una cache di 60 secondi. L'interfaccia non li mostra. |
| `GET /documenti/...` | pubblica | Il PDF originale dal portale (sono atti pubblici). |
| `POST /chat` | con accesso | La consultazione, in SSE. |
| `GET /conversazioni` | con accesso | Lo storico dell'utente e i suoi consumi. |
| `GET /conversazioni/{id}` | con accesso | Una conversazione ricostruita dal checkpoint. |
| `POST /riscontro` | con accesso | Il giudizio dell'utente su una risposta (utile o no), con motivo e categorie d'errore. |
| `POST /recupero-password` | pubblica, con limiti | Una password temporanea per email. |
| `POST /richiesta-demo` | pubblica, con limiti | La richiesta di demo dalla pagina di presentazione. |

Il comportamento di ciascun modulo:

- **Identità** (`identita.py`). Il token di Cognito viene validato nel
  backend, con le chiavi pubbliche del pool. L'identità dell'utente è il suo
  `sub` di Cognito, che non cambia nemmeno se cambia l'email. In locale, senza
  `COGNITO_POOL_ID`, l'accesso si spegne e tutti sono "locale".
- **Tetti di consumo** (`archivio.py`). Si controllano **prima** di chiamare
  il modello, e sono due: consultazioni al giorno e spesa al mese. Le fasce
  vengono dai gruppi Cognito:

  | Fascia | Consultazioni al giorno | Spesa al mese |
  |---|---|---|
  | `prova` | 10 | 2 $ |
  | `base` | 50 | 5 $ |
  | `pro` | 100 | 25 $ |

  Chi è in più gruppi prende il tetto più generoso. Chi non ne ha nessuno
  ricade sui limiti globali (`LIMITE_RICHIESTE_GIORNO`, `LIMITE_COSTO_MESE`),
  che in produzione sono 100 consultazioni al giorno e 20 $ al mese.
  Il giorno si azzera a mezzanotte, ora di Roma.
- **Proprietà delle conversazioni.** Una conversazione si legge o si continua
  solo se è registrata a nome di chi la chiede. Un id che ha già una storia ma
  appartiene a un altro risponde 403. Una conversazione scaduta ma non ancora
  cancellata dal TTL non compare più nello storico.
- **Connessione viva.** La consultazione gira in un thread a parte. Ogni 15
  secondi di silenzio il server manda un commento SSE, perché CloudFront
  chiude le connessioni mute dopo 120. Se l'utente chiude la pagina, il thread
  arriva comunque in fondo e registra la spesa.
- **Password smarrita** (`recupero.py`). Rimanda l'invito di Cognito con una
  password temporanea nuova. Limiti: una richiesta per indirizzo ogni 15
  minuti, 5 per IP ogni 15 minuti, 30 in tutto all'ora. La risposta è la
  stessa per indirizzi registrati e no.
- **Richieste di demo** (`demo.py`). Si salvano in DynamoDB e partono per
  email via SES. Contro i bot ci sono un campo nascosto e un limite per IP:
  5 all'ora, 60 al giorno in tutto.

### Dove sta lo stato

| Tabella DynamoDB | Contenuto |
|---|---|
| `checkpoint`, `scritture` | I checkpoint di LangGraph: i messaggi delle conversazioni, compressi. Scadono 91 giorni dopo l'ultima scrittura (TTL su `scadenza`, attivo su entrambe le tabelle). Agli elementi scritti prima del 9 dicembre 2026 la scadenza è stata aggiunta con una passata sulle chiavi, uguale per tutti: le conversazioni vecchie e mai riprese spariranno insieme verso il 10 marzo 2027. |
| `conversazioni` | L'elenco delle conversazioni di ogni utente, con il titolo. Scade 90 giorni dopo l'ultima domanda. |
| `utenti` | Email, nome, primo e ultimo accesso di ogni utente. |
| `consumi` | I contatori giornalieri e mensili. |
| `riscontri` | I giudizi sulle risposte: utile o no, motivo, categorie d'errore, fonti. |
| `richieste-demo` | Le richieste dalla pagina pubblica. |

Le conversazioni non stanno in Neo4j: ricaricare il grafo le cancellerebbe.

---

## 8. Il frontend

In `frontend/`: React 19, Vite e Tailwind 4. Viene servito come file statici da S3 attraverso
CloudFront. Le animazioni della presentazione e dell'accesso usano `motion` (l'erede di Framer
Motion), caricato con `LazyMotion` e solo da chi non è dentro: la chat non lo scarica.

| File | Ruolo |
|---|---|
| `App.tsx` | Presentazione per chi non è dentro, poi la chat. Presentazione e accesso sono pezzi a parte, scaricati in anticipo da chi non è dentro e letti con `use()`: una volta arrivati si disegnano subito, senza la pagina d'attesa. |
| `components/Presentazione.tsx`, `components/presentazione/` | La pagina per chi non è dentro, raccontata con lo scorrimento. Il titolo entra parola per parola; una barra di vetro compare quando il primo schermo esce e segna la sezione in cui si è. Il racconto della consultazione (`Racconto.tsx`) dal desktop resta fermo mentre si scorre: la domanda si scrive, parte, le fonti si leggono, arriva la risposta e si apre il comma. Sul telefono lo stesso racconto va da solo, a tempo. Le figure si raddrizzano entrando (`Posa.tsx`) e seguono il puntatore dove c'è un mouse. L'accesso si chiede, perché così funziona: il pulsante principale chiede l'accesso, e la richiesta (`PrenotaDemo.tsx`, sempre su `/richiesta-demo`) fissa una dimostrazione privata. Ma la pagina non fa dell'accesso chiuso un pregio: il desiderio lo cerca in quello che Responsa fa. `Origine.tsx` racconta il nome come una voce di dizionario; `Archivio.tsx` ("Quattro secoli di leggi. Tu fai solo la domanda.") è un muro di atti veri, dallo Statuto del 1600 alle leggi del 2026, che scorre piano e risponde allo scorrimento, con una lente al centro che accende gli atti che la attraversano. Niente conteggi. Anno e titolo di ogni atto vengono da `data/parsed`; "2026" e "quattro secoli" vanno aggiornati quando l'archivio si allunga. |
| `components/Accesso.tsx` | L'accesso, nello stesso stile: titolo diverso per ogni passo (accesso, password smarrita, primo accesso), e il titolo resta fermo mentre il modulo cambia sotto. |
| `passaggio.ts` | Il passaggio fra presentazione e accesso, con le View Transitions: una pagina sfuma, l'altra entra, e il pannello scuro col prisma resta dov'è. Con il movimento ridotto, o senza View Transitions, si cambia pagina e basta. |
| `components/EmptyState.tsx`, `TitoloAFuoco.tsx` | La pagina vuota, con la tipografia della presentazione: titolo nel bastoni pieno che entra parola per parola andando a fuoco (`TitoloAFuoco.tsx` e la classe `.parola`, solo CSS: la chat non scarica la libreria di animazioni della presentazione). Sul desktop il saluto è un'etichetta azzurra sopra il titolo, e sotto c'è un indice annotato: quattro domande d'esempio, ciascuna con a margine la legge da cui arriverà la risposta. Al passaggio l'inchiostro sottolinea la domanda. Sul telefono c'è un saluto con il nome, e le domande diventano pillole che scorrono sopra il riquadro. Il testo inviato è più preciso di quello mostrato, perché nomina la legge. |
| `components/Sidebar.tsx` | Lo storico, sullo stesso blu notte del pannello dell'accesso in entrambi i temi: la classe `.notte` in `index.css` ridefinisce i colori solo lì dentro. Sul desktop "Nuova consultazione" è una pillola bianca. |
| `volo.ts` | Il volo della domanda scelta: con le View Transitions del browser si stacca dalla pagina vuota e diventa il primo messaggio. Dove il browser non le ha, o con il movimento ridotto, la domanda parte e basta. |
| `components/InputBar.tsx` | Il riquadro della domanda. Al focus un tratto azzurro ne ripassa il bordo in senso orario, partendo da dove comincia il testo. |
| `auth/cognito.ts` | Accesso con email e password direttamente sull'API di Cognito (`USER_PASSWORD_AUTH`), rinnovo del token, primo accesso con cambio password. I token stanno nel `localStorage`. |
| `hooks/useChat.ts` | Manda la domanda a `/chat` e legge gli eventi SSE. |
| `hooks/useConversazioni.ts` | Storico e contatori di consumo. Una consultazione dello storico si scarica già al passaggio del puntatore, così al clic è quasi sempre pronta. |
| `components/MessageList.tsx` | La consultazione sullo schermo: si rimonta a ogni cambio, si posiziona prima di essere disegnata e segue la risposta solo se l'occhio era in fondo. |
| `components/MessageItem.tsx` | La risposta: Markdown con `marked`, in bastoni sul desktop e in serif sul telefono, con i sottotitoli sempre nel bastoni pieno; ripulito con DOMPurify, e citazioni cliccabili. L'HTML si ricalcola solo quando cambiano testo o fonti: React 19 riscrive l'innerHTML a ogni oggetto nuovo, e prima lo faceva a ogni tasto premuto nel riquadro della domanda. |
| `citazioni.ts` | Trasforma i marcatori in link, scartando quelli senza fonte. Il riferimento si legge come si scrive: `art. 204-bis, c. 1`, senza parentesi. |
| `components/ThinkingTrail.tsx`, `Avanzamento.tsx` | Il percorso della consultazione, dal vivo. |
| `components/SourceDrawer.tsx`, `finestra.ts` | La fonte citata, con il comma e il PDF. Dal tablet in su è una finestra al centro che nasce dal riferimento cliccato e ci rientra alla chiusura (l'animazione è in `finestra.ts`, con le Web Animations). Sul telefono è un foglio dal basso, che si chiude trascinandolo. In testa la sigla dell'atto, piccola, e sotto il titolo per esteso ("Art. 204-bis, comma 1"). |
| `components/Riscontro.tsx` | Il giudizio sulla risposta, con le categorie d'errore tipiche. |
| `errori.ts` | Traduce gli errori tecnici del server in frasi per l'utente. |

In sviluppo `vite.config.ts` inoltra le rotte del backend alla porta 8000:
una rotta nuova del server va aggiunta anche lì.

---

## 9. In produzione

Tutto sta in `eu-central-1`, tranne ciò che AWS tiene in `us-east-1`
(certificato di CloudFront, metriche di Route 53).

| Pezzo | Dove |
|---|---|
| Dominio | `responsarsm.com` su Route 53, alias su CloudFront. |
| CloudFront | Nove comportamenti. Il default serve il frontend da S3; `/chat`, `/riscontro`, `/richiesta-demo`, `/recupero-password`, `/conversazioni*`, `/salute`, `/stato` e `/documenti/*` vanno al backend. Applica gli header di sicurezza (HSTS, `X-Frame-Options`, `nosniff`). |
| Backend | Un task Fargate (0,25 vCPU, 1 GB) del servizio ECS `graphresponsa-api`. Sta dietro un load balancer **interno**, raggiunto da CloudFront con una VPC origin: non ha un indirizzo pubblico. L'immagine è su ECR. |
| Neo4j | Neo4j Community in Docker su una EC2 `t4g.small`. La porta 7687 accetta solo il backend. Dal PC ci si arriva con il tunnel di Session Manager (`aws/tunnel-neo4j.ps1`). |
| Segreti | Secrets Manager: credenziali di Neo4j, `QWEN_API_KEY` per il modello, `VOYAGE_API_KEY`. Nella task definition c'è ancora `ANTHROPIC_API_KEY`, che il codice non legge più dal novembre 2026. |
| Utenti | Cognito, solo su invito. Il pool è protetto dalla cancellazione. |
| Posta | SES: invia dal dominio e riceve tutto `@responsarsm.com`, inoltrato alla casella del team da una Lambda (`aws/inoltro_posta.py`). |
| Backup | Snapshot notturno del disco di Neo4j, ne restano 7. Le copie logiche fatte con `scripts/backup_grafo.py` vanno nel bucket `graphresponsa-backups`. DynamoDB ha il ripristino a un istante qualsiasi degli ultimi 35 giorni. |
| Avvisi | Quattro allarmi CloudWatch mandano un'email se il sito non risponde, se il backend non ha task sani, se ci sono errori 5xx o se l'istanza di Neo4j ha problemi (`aws/configura_avvisi.py`). |
| Registro | Un trail di CloudTrail conserva per un anno chi ha fatto cosa sull'account (`aws/configura_registro.py`). |

**Rilasciare.**
- Backend: `aws/rilascia-backend.ps1` costruisce l'immagine, la carica su ECR
  e riavvia il servizio. Vuole Docker Desktop acceso e un `git status` pulito.
  Per tornare indietro non si scende mai sotto `bedb771` (vedi §4, "La
  memoria della conversazione").
- Frontend: `aws/rilascia-frontend.ps1` fa la build, la carica su S3 e
  invalida la cache di CloudFront.

**Attenzione:** lo stack CloudFormation (`aws/infrastruttura.yaml`) è fermo al
settembre 2026, e molte cose sono state cambiate fuori dallo stack.
Aggiornarlo così com'è rimetterebbe in produzione la configurazione di allora.
→ [aws/README.md](aws/README.md)

---

## 10. Lavorare sul progetto

- **Ambiente locale:** Python 3.12 e Node. Il `.env` e i comandi sono nel
  [README](README.md#lavorare-in-locale). Il grafo si raggiunge solo con il
  tunnel aperto.
- **Attenzione al `.env`:** le `TABELLA_*` del `.env` sono le tabelle di
  produzione. Un agente fatto girare in locale con quelle scrive nelle
  conversazioni vere.
- **Prove:** non c'è una suite di test. Gli script `scripts/prova_*.py`
  stampano un esito per ogni controllo ed escono con un codice d'errore se
  qualcosa fallisce. Il benchmark si rilancia con
  `scripts/esegui_benchmark.py --locale`.
- **Aggiungere atti nuovi:**
  1. scaricarli con `scripts/scarica_periodo.py`;
  2. lanciare la pipeline del §3 nell'ordine indicato;
  3. ricontrollare il risultato contro i PDF;
  4. aggiornare a mano, nel prompt (`ISTRUZIONI` in `agente.py`), la data di
     chiusura dell'archivio.
- **Cambiare modello:** si può solo passare a uno snapshot nuovo dello stesso
  modello. Prima si aggiunge la sua voce in `PREZZI`, poi si imposta `MODELLO`
  nella task definition.
- **Cosa guardare nei log** (CloudWatch, `/ecs/graphresponsa`):
  - gli avvisi "citazioni non verificate";
  - le righe del doppione, che dicono quanto spesso parte;
  - le righe di `graphresponsa.memoria` ("stato grande", "vicino al limite",
    "oltre il limite"), che dicono se esistono conversazioni abbastanza
    lunghe da doverle riassumere.

## Dove approfondire

- [README.md](README.md): presentazione, ambiente locale, rilasci, la fonte.
- [docs/architettura-knowledge-graph.md](docs/architettura-knowledge-graph.md):
  il grafo in dettaglio, i casi particolari della normativa, la vigenza.
- [docs/architettura-agente.md](docs/architettura-agente.md): le misure dietro
  le scelte della ricerca e del prompt. In più punti descrive la configurazione
  precedente al novembre 2026 (Claude come modello, Neo4j su Aura); per quella
  attuale vale questa guida.
- [aws/README.md](aws/README.md): l'infrastruttura, gli avvisi, i backup.
- [LIMITI_NOTI.md](LIMITI_NOTI.md): ciò che il sistema sa di non fare bene.
- [docs/piano-costi-2026-10-02.md](docs/piano-costi-2026-10-02.md): i costi.
