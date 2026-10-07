# Architettura del Knowledge Graph

Grafo Neo4j della normativa della Repubblica di San Marino, costruito per essere
interrogato da un agente in modalità Graph RAG.

**Stato aggiornato (17/09/2026):** **267.903 nodi**, **339.606 relazioni**, **11.054
norme con testo integrale** su 11.136 scaricabili dal portale, distribuite su 16
tipologie di atto: leggi, decreti in tutte le loro forme, regolamenti, notifiche,
ordinanze, statuti, errata corrige e verbali. Tutti i 164.669 commi e i 17.766
frammenti dei commi lunghissimi hanno un embedding; 476 norme (38 decadute), 240
articoli e 68 commi portano una marcatura di abrogazione.

---

## 1. Modello Concettuale ed Entità

Un corpus normativo ha tre strutture sovrapposte:
1. **Struttura Gerarchica:** `Norma ➔ Articolo ➔ Comma`. Consente l'ancoraggio preciso e la risalita dal frammento al contesto normativo.
2. **Rete delle Citazioni e Rinvii:** collegamenti incrociati tra commi/norme ed altri atti richiamati (`CITA`, `CITA_ARTICOLO`).
3. **Vigenza:** quali atti, articoli e commi sono ancora diritto vivo (`ABROGA`, `abrogata`, `abrogato`). È la struttura più difficile da ricostruire e la più incompleta, perché **l'archivio non è consolidato**: conserva gli atti come furono pubblicati, e un articolo soppresso resta scritto per esteso, indistinguibile da uno vigente.

### Schema Entità-Relazioni (Mermaid)

```mermaid
erDiagram
    NORMA ||--o{ ARTICOLO : HA_ARTICOLO
    ARTICOLO ||--o{ COMMA : HA_COMMA
    COMMA }o--o{ NORMA : CITA
    COMMA }o--o{ ARTICOLO : CITA_ARTICOLO
    NORMA }o--o{ NORMA : CITA
    NORMA }o--o{ NORMA : ABROGA

    NORMA {
        string id PK "es. L-87-2026, LQ-186-2005"
        string tipo "Legge, Legge Qualificata, Legge Costituzionale"
        int numero "Numero atto"
        int anno "Anno emanazione"
        boolean caricata "true se con testo, false se stub"
        string titolo "Titolo ufficiale della norma"
        string preambolo "Formula di promulgazione"
        date dataPubblicazione "Data Bollettino"
        date dataEntrataVigore "Data efficacia"
        boolean abrogata "L'atto e' caduto per intero"
        stringArray abrogataDa "Gli atti che l'hanno abrogato"
    }

    ARTICOLO {
        string id PK "es. L-87-2026/art-7"
        string numero "es. 7, 7-bis"
        int ordine "Ordinamento progressivo"
        string rubrica "Rubrica articolo"
        string titolo "Titolo di appartenenza"
        string capo "Capo di appartenenza"
        string testo "Testo aggregato"
        floatArray embedding "Vettore della rubrica, 1024d"
        boolean abrogato "Soppresso dentro un atto vivo"
        stringArray abrogatoDa "Gli atti che l'hanno soppresso"
    }

    COMMA {
        string id PK "es. L-87-2026/art-7/c-2"
        string numero "es. 1, 2, 2-bis"
        int ordine "Ordinamento nel comma"
        string testo "Testo integrale atomico"
        floatArray embedding "Vettore Voyage-4 1024d"
        boolean numerazioneAnomala "Flag duplicati ufficiali"
        string parte "capoverso, punto, allegato: non un comma proprio"
        string numeroOriginale "Il numero che la parte aveva nel testo"
        boolean commaImplicito "Flag comma non numerato"
        boolean abrogato "Soppresso dentro un atto vivo"
        stringArray abrogatoDa "Gli atti che l'hanno soppresso"
    }

```

### 1.1 Cosa sono le "Rubriche" e perché sono fondamentali

Nel diritto e nella tecnica legislativa, la **rubrica** è il **titolo sintetico o intestazione che dà il nome a un articolo** (o a un Capo/Titolo), posto subito dopo il numero dell'articolo tra parentesi o in grassetto.

```text
Art. 4                              ◄─── Numero Articolo
(Incompatibilità con altre cariche) ◄─── RUBRICA DELL'ARTICOLO
1. La carica di Capitano Reggente...◄─── Testo del Comma 1
```

Nel nostro Knowledge Graph, le rubriche svolgono due funzioni cruciali:
1. **Navigazione dell'Indice in 1ms (`struttura_norma`):** l'agente riceve in una sola chiamata l'elenco di tutti gli articoli con le rispettive rubriche, individuando immediatamente l'articolo pertinente senza dover leggere l'intera legge.
2. **Doppia Indicizzazione Full-Text (`[n.testo, n.rubrica]`):** l'indice Lucene indicizza sia il corpo dei commi sia le rubriche degli articoli. Se un utente cerca un termine (es. *"Incompatibilità"* o *"Sanzioni"*), il sistema individua l'articolo anche se la parola chiave compare solo nel titolo dell'articolo e non nel corpo del comma.

---

## 2. Metriche e Consistenza del Grafo

| Entità / Label | Quantità | Ruolo nel Modello |
|---|---|---|
| **`:Comma`** | **`177.369`** | Unità atomica di testo, ricerca semantica e retrieval |
| **`:Articolo`** | **`77.387`** | Articoli con rubriche, capi e collocazione tematica |
| **`:Norma`** | **`11.387`** | Tutti gli atti normativi censiti: |
| ↳ *con testo integrale (`caricata: true`)* | *`11.110`* | *Su 11.136 scaricabili dal portale, 16 tipologie* |
| ↳ *stub citati (`caricata: false`)* | *`277`* | *Atti richiamati nei testi per tracciare i rinvii* |
| **`:Frammento`** | **`18.742`** | Pezzi dei commi oltre 6.000 caratteri, con vettore proprio (vedi 4.6) |
| **`:StatoVigenza`** | **`1`** | Stato del calcolo delle abrogazioni |
| **TOTALE NODI** | **`284.886`** | |

### Relazioni (Archi)

| Relazione | Quantità | Direzione | Significato |
|---|---|---|---|
| **`HA_COMMA`** | **`177.369`** | `Articolo ➔ Comma` | Contenimento strutturale |
| **`HA_ARTICOLO`** | **`77.387`** | `Norma ➔ Articolo` | Contenimento strutturale |
| **`CITA`** | **`68.267`** | `(Comma/Norma) ➔ Norma` | Rinvio normativo formale |
| **`CITA_ARTICOLO`** | **`26.356`** | `Comma ➔ Articolo` | Rinvio puntuale ad articolo specifico risolto |
| **`ABROGA`** | **`615`** | `Norma ➔ Norma` | Abrogazione di un atto per intero, riconosciuta senza ambiguità |
| **`HA_FRAMMENTO`** | **`18.742`** | `Comma ➔ Frammento` | Il comma lunghissimo e i suoi pezzi |
| **TOTALE ARCHI** | **`368.736`** | | |

`CITA_ARTICOLO` era fermo a 16.763 finche' `RE_BERSAGLIO`, nel parser,
pretendeva che il numero d'articolo fosse **adiacente** al nome dell'atto. Nel
linguaggio degli atti quasi mai lo e' — *«l'ultimo comma dell'art. 2 Cap. IV
della Legge n.38/1974»* — e il 6% delle citazioni nominava l'articolo senza che
venisse letto. Allargata l'espressione con una **lista bianca** di parole
strutturali (commi, capi, titoli, ordinali, numeri romani) invece di uno spazio
libero, che avrebbe agganciato l'articolo di una frase vicina. Le citazioni
risolte a livello d'articolo passano dal **32,4% al 46,1%**, e gli articoli con
una novella rilevabile sono 5.922.

Il guadagno vale per i caricamenti futuri; sul grafo esistente lo applica
`src/09_riallinea_citazioni.py`, che riusa le espressioni **importandole dal
parser** invece di ricopiarle — se divergessero, il grafo smetterebbe di
corrispondere a cio' che un caricamento pulito produrrebbe.

**Il primo del mese.** «Legge 1° marzo 2010 n.42»: col giorno scritto da
ordinale `RE_CITAZIONE` non riconosceva la data, e la citazione andava persa
per intero. Erano 144 archi `CITA` e 60 `CITA_ARTICOLO`, e l'atto più colpito
era proprio la legge sul trust: la L. 123/2019, che fa dell'«Autorità
Giudiziaria» la Corte per il Trust, non risultava modificare l'art. 1 della
L. 42/2010, e il DD 50/2010 non risultava citarla affatto. Il parser ora
accetta `°`/`º`; `09_riallinea_citazioni.py` rilegge i testi che contengono
l'ordinale e aggiunge gli archi che mancano, senza toccare gli esistenti (i
quattro nodi in più sono stub citati).

**Le altre forme di citazione (17/09).** Il parser perdeva anche:

- la virgola dopo l'anno ("27 febbraio 1947, n. 2", 1.444 citazioni);
- le abbreviazioni ("D.D. n.128/2013", 572);
- il plurale ("Leggi 28 giugno 1974 n. 46", 221);
- "del" davanti alla data (118);
- "Decreto Consigliare".

Di "Decreto – Legge" col trattino leggeva solo "Legge n. X": 1.858 archi
puntavano alla legge con quel numero. L'intestazione in apertura del
preambolo ("REPUBBLICA DI SAN MARINO DECRETO 20 settembre 2004 n. 119")
diventava la citazione di un atto inesistente quando il tipo scritto non era
quello dell'archivio: 716 archi. `09_riallinea_citazioni.py` rilegge tutti i
testi con `estrai_citazioni()`: +4.461 `CITA`, +1.655 `CITA_ARTICOLO`, e gli
archi sbagliati sono stati tolti.

**Il tipo sbagliato nella citazione.** Il testo chiama un atto con un tipo,
l'archivio lo cataloga con un altro: "Decreto Reggenziale 1° settembre 2003
n.113" è in archivio come D-113-2003. L'id costruito dal tipo scritto non
esisteva, e 769 citazioni finivano su atti fantasma con la stessa data di un
atto caricato. `comune.risolutore_per_data` le porta sull'atto giusto quando la
citazione ha una data e un solo atto caricato con quel numero e anno ha
quella data. Tipi diversi possono avere lo stesso numero nello stesso anno
(DD-12-2017 e R-12-2017): senza data non si decide.

Un atto che nomina se stesso con un altro tipo ("Decreto Delegato 26
febbraio 2021 n.33" dentro il DC-33-2021) si ritroverebbe, risolto, come
citazione di se stesso: quelle si scartano. Lo usano 03, 09 e 15.
`20_pulizia_grafo.py` l'ha applicato al grafo esistente
(l'arco spostato ricorda l'id di prima in `risoltoDa`) e ha tolto 333 atti
fantasma rimasti isolati.

**Titoli e date del portale.**

- 269 titoli erano letti con la codifica sbagliata ("NÂ° 27"):
  `comune.ripara_mojibake` li ripara coppia per coppia.
- 23 date erano segnaposto ("1200-01-01", tolte) o avevano l'anno troncato
  ("0006-01-11", completata con l'anno dell'atto), con `comune.data_pulita`.

03 applica entrambe al caricamento; `20_pulizia_grafo.py` le ha applicate al
grafo.

**Intestazioni che il parser non vedeva, e testo che perdeva.** Due difetti del
parser, trovati confrontando il testo del grafo con quello dei PDF (101 atti
sospetti):

- **Intestazioni con la rubrica sulla stessa riga.** `RE_ARTICOLO` voleva la
  riga col solo numero. "Art. 1 (Prima seduta della legislatura)", "Art.1 -
  Quorum...", "- Art. 3 -" finivano nel testo: la L-21-1981 (53 articoli) era
  un articolo unico. `RE_ARTICOLO_ESTESO` le riconosce, ma solo se il numero
  continua la sequenza, perché una riga che comincia con "Art. 3 Legge..."
  può essere il seguito di una frase. Una serie fitta di intestazioni che poi
  ricomincia da 1 è un indice e resta testo, anche quando il testo usa
  intestazioni semplici ("Art. 1"): la prima versione guardava solo quelle
  estese, e l'indice della L-2-2015 era diventato 46 articoli vuoti. Le voci
  coi puntini e il numero di pagina sono indice comunque; "(1)" è il rimando a
  una nota, non una rubrica.
- **Testo scartato dopo un TITOLO o un CAPO.** Il parser chiudeva l'articolo
  corrente, e se l'intestazione successiva non veniva riconosciuta tutto il
  testo fino a lì andava perso: lo Statuto allegato al D-100-1995 (30.000
  caratteri) non era nel grafo. Ora il testo oltre i 200 caratteri si
  attacca all'articolo precedente.

Riletto tutto l'archivio, cambiano 201 atti e rientrano 2,18 milioni di
caratteri (più altri 86.000 dopo la correzione sugli indici). Nessuna parola del grafo va persa: le intestazioni riconosciute e
gli indici passano in rubriche e preambolo. `15_ricostruisci_articoli.py
--atti` ne ha ricaricati 169; 4 hanno testo coordinato e restano com'erano.
Le L-200-2011, L-106-1993 e L-100-1982 (bilanci) e i decreti del 1995 con lo
statuto allegato sono i guadagni maggiori.

I `:Comma` erano 180.932 fino alla riparazione del parser: i **316 in più** sono
il testo che si perdeva su 312 articoli, dove il buffer della rubrica non si
chiudeva su `)` seguito da punteggiatura. Il conteggio dei nodi per etichetta
somma a 279.186 e non a 267.903 perché quasi ogni `:Norma` ne porta due — quella
generica e quella del tipo (`:Legge`, `:DecretoDelegato`, e così via).

**I nodi `:Allegato` non ci sono più.** Erano 519 su 27 norme e portavano solo
`id`, nome del file e dimensione: nessun testo, nessun embedding, e nessuno
strumento dell'agente li leggeva. Non contribuivano ad alcuna risposta, e il
contenuto degli allegati resta raggiungibile dal PDF originale via
`/documenti/<id>`. L'elenco di cosa è stato rimosso è in
`out/allegati_rimossi.json`.

### Il testo coordinato: un atto che il grafo tiene aggiornato

L'archivio pubblica ogni atto **nella forma in cui è nato** e non lo riscrive
mai. Per il Codice Penale questo significava tenerne la versione del 1974 —
408 articoli, 408 commi tutti impliciti, **due** rubriche, quattro archi di
novella entranti — mentre cinquant'anni di modifiche non comparivano.

`src/10_codice_penale.py` integra il **testo coordinato** pubblicato dal
Consiglio Grande e Generale (`data/coordinati/codice-penale.pdf`, aggiornato al
27 febbraio 2026). Il Codice ha ora **480 articoli**, **916 commi** con i
capoversi al loro posto, **478 rubriche** e **214 archi di novella** entranti.

Come si legge il PDF, in breve:

  - **corpo e note si separano per dimensione del carattere** (11-12pt contro
    8pt), non per posizione nella pagina. Il richiamo di nota è uno span di
    sole cifre più piccolo *sulla stessa riga*, e va staccato: senza,
    `Art. 153` con la nota 43 diventa `Art. 15343`;
  - **i capoversi si riconoscono dal rientro** (x≈92 contro x≈57), corretto
    dalla punteggiatura di chi precede — negli articoli recenti anche le voci
    di un elenco rientrano, e l'elenco appartiene al comma che lo introduce;
  - le note portano, sotto *«Modifiche legislative»*, **l'atto e l'articolo**
    di ogni novella: è il dato che il parser dal testo degli atti modificanti
    non sa ricavare.

Il testo del 1974 resta in **`Articolo.testoOriginario`** per i 408 articoli
che lo avevano; `Articolo.fonteTesto` e `Articolo.testoAggiornatoAl` dicono da
dove viene il testo vigente e a quando è aggiornato.

Due vincoli di proprietà, entrambi per non rompere l'idempotenza altrui:

  - **le marcature di vigenza non si scrivono qui.** `08_abrogazioni.py` le
    azzera e riscrive a ogni esecuzione; questo script deposita le evidenze in
    `data/derivato/abrogazioni_*.json` e `08` le legge insieme alle proprie;
  - **gli archi di novella portano `origine`** e vengono cancellati e riscritti
    a ogni giro, così una modifica che smette di essere riconosciuta non lascia
    dietro di sé l'arco della volta prima. Gli archi che il parser ricava dal
    testo degli atti non hanno quella marca e restano dove sono.

Il portale ha **due schede** per il Codice Penale e il caricamento le tiene
entrambe, qualificando la seconda con il proprio `schedaId`: sono lo stesso
atto, e lo script scrive su tutte, altrimenti l'agente ne trova due versioni in
disaccordo.

Gli archi di novella comprendono anche **l'atto che ha introdotto** ciascun
articolo, non solo quelli che l'hanno modificato. Non e' un dettaglio: l'atto
introduttivo riporta il testo dell'articolo per intero, quindi la ricerca lo
trova li', e senza quell'arco non c'e' modo di risalire all'articolo del Codice
dove sta la marcatura di abrogazione. E' il caso dell'art. 282-bis, introdotto
dalla `L-101/2003` e abrogato dalla `L-59/2025`: `_bersagli_abrogati()` in
`strumenti.py` segue l'arco e lo dichiara.

Vale per **un atto su 7.800**: i commi impliciti scendono da 46.800 a 46.392.
Il metodo però è riusabile su qualunque altro testo coordinato.

### Le raccolte coordinate: più atti nello stesso PDF

`src/12_raccolta_coordinata.py` porta il metodo alle **raccolte**, che tengono
più atti coordinati nello stesso PDF e, sotto *«ALTRE NORME»*, articoli di atti
collegati. Riusa la lettura delle note di `10` e le espressioni delle citazioni
del parser e di `09`, importandole. La prima raccolta integrata è quella
sull'**Edilizia Sovvenzionata** (`data/coordinati/edilizia-sovvenzionata.pdf`,
aggiornata al 30 marzo 2026): `L-110/1994`, `L-44/2015`, `L-64/2025` e
`R-5/2026`, più estratti di altri tredici atti.

Cosa ha cambiato: **94 articoli e 298 commi** riscritti; **7 articoli** che il
grafo non aveva (L-44/2015 artt. 3-bis e 22-bis, DL-30/2018 artt. 5-bis, 6-bis
e 6-ter, R-8/2015 art. 2-bis, L-200/2011 art. 52); la `L-110/1994` passa da 85
commi impliciti a 203 commi veri; **14 articoli e un comma** della `L-110/1994`
ora risultano abrogati, ciascuno con il suo atto abrogante. Prima l'agente dava
per vigente l'art. 29, abrogato dal `DL-30/2018`, e non trovava l'art. 3-bis
della `L-44/2015`, che fissa le percentuali del contributo in conto interessi.

Si riscrive **solo ciò che il coordinato cambia**, perché ogni comma riscritto
perde vettore e citazioni:

  - gli articoli con una nota *«Testo originario»* o *«Modifiche legislative»*,
    quelli nuovi e quelli abrogati. Le note *«Si veda…»* non contano;
  - tutti gli articoli di un atto che il caricamento aveva ridotto a commi
    impliciti, ma solo se il coordinato riporta l'atto intero: un estratto in
    appendice non dice nulla degli articoli che non contiene;
  - **non** gli articoli che introducono una novella in un altro atto (*«è
    aggiunto il seguente articolo»*): il coordinato ne riporta il testo
    aggiornato dalle modifiche successive, che però riguardano l'atto
    bersaglio. Per la stessa ragione le loro note non producono archi di
    novella;
  - l'articolo che nel grafo aveva **inghiottito un "-bis"** si riscrive
    insieme a lui: il parser non riconosceva `Art. 6 - bis`, e l'art. 6 del
    `DL-30/2018` aveva 22 commi con dentro il 6-bis e il 6-ter.

Rispetto al Codice Penale la lettura del PDF ha quattro regole in più:

  - **atti e articoli si aprono solo sulle intestazioni in grassetto.** L'art.
    84 della `L-110/1994` elenca le leggi abrogate una per riga, e un a capo
    su *«articolo 31.»* faceva risorgere l'art. 31;
  - i commi possono essere **numerati** (`1.`, `1 bis.`) oltre che distinti dal
    rientro;
  - un **Titolo abrogato per intero** (`TITOLO II [ABROGATO]`) non riporta i
    suoi articoli: si ritrovano nel grafo da `Articolo.titolo`, e la fonte si
    cerca nella nota col nome del Titolo, non col numero dell'articolo;
  - i **rinvii fra note** (*«vedere nota n. 4»*) si risolvono prima sulla nota
    indicata, se nomina lo stesso atto per lo stesso articolo, poi per atto e
    articolo, perché il numero può essere sbagliato: qui era la 5.

Sui commi riscritti le citazioni ricavate dal testo vecchio si staccano e si
ricalcolano sul nuovo; gli archi che portano un'`origine` restano.

Dei 65 atti linkati dalla raccolta, 63 avevano già il testo nel grafo. La
`L-85/1981` è entrata dopo (sezione seguente); la `L-17/1917` resta fuori: è
una scansione senza testo, e senza OCR non si legge.

### La raccolta sul Lavoro, ferma al 2018

La seconda raccolta è quella **sul Lavoro** (`data/coordinati/lavoro.pdf`, 302
pagine, **aggiornata al 24 dicembre 2018**): 26 atti coordinati nel corpo, dalla
`L-7/1961` alla `L-173/2018`, e sotto *«ALTRE NORME IN MATERIA DI LAVORO»*
estratti di altri cinque. Dei **144 atti linkati**, 142 avevano già il testo nel
grafo. La `L-41/1972` c'era ma era rifiutata da `03` ed è entrata con `13`
(sezione seguente). La Legge Ipotecaria del 16 marzo 1854 è una scansione,
come la `L-17/1917`.

Cosa ha cambiato: **207 articoli e 564 commi** riscritti, **90 archi di
novella**, e **43 articoli abrogati** su sette atti, 41 dei quali col proprio
atto abrogante. Ci sono anche otto articoli che il grafo non aveva:
- `L-137/2003`: artt. 5-bis, 6-bis, 6-ter e 6-quater;
- `DD-14/2018`: art. 15-bis;
- `DL-156/2011`: art. 8-bis;
- `DL-148/2015`: art. 6-bis;
- `L-115/2017`: art. 25-bis.

L'art. 25-bis del `DL-156/2011` risultava nuovo per numero, ma il suo id
esisteva già e la scrittura lo ha aggiornato senza crearne un secondo.

**Il testo e' vecchio di otto anni, e lo si dice.** Nessuno di quegli articoli
aveva gia' un testo coordinato: nel grafo c'era quello promulgato, piu' vecchio
ancora, quindi la riscrittura resta un passo avanti. Ma un testo del 2018
presentato come vigente sarebbe una risposta sbagliata detta con sicurezza:
`leggi_articolo` restituisce ora `testoCoordinatoAl`, e il prompt chiede
all'agente di aprire gli atti posteriori a quella data quando l'articolo ne
porta, e di dichiarare la data quando non ne trova.

Il PDF ha rotto sette regole scritte per l'Edilizia:

  - **le note sono a 10pt**, non a 9: la soglia fissa le leggeva come testo.
    Ora è mezzo punto sotto il corpo più frequente del documento, misurato
    senza i numeri di nota (il numero della nota 95 è a 12pt);
  - intestazioni **senza trattino** (*«DECRETO LEGGE 5 ottobre 2011 n.156»*) o
    **col punto finale**, e articoli come `Art. 8/bis` e `Articolo Unico`
    (numerato `Unico`, come nel resto del grafo): senza, due atti finivano
    dentro quello che li precede;
  - un **Allegato** in maiuscolo o centrato chiude l'articolo. L'organico
    dell'Ufficio del Lavoro in coda alla `L-131/2005` sono undici pagine di
    *«POSTI N. 1»* che finivano nell'art. 24;
  - un articolo **`[ABROGATO]` finisce lì**. Dopo l'art. 5 della `L-71/2014` la
    nota col testo originario prosegue per due pagine al corpo del testo;
  - un **Titolo in mezzo a un elenco** (*«articoli 8, 9, 10, 11 del Titolo
    III, 26 e 27»*) lo spezzava, e gli artt. 26 e 27 della `L-7/1961` restavano
    senza fonte. Stessa sorte per la nota *«Articoli abrogati dalla Legge…»*,
    che non ha l'intestazione *«Modifiche legislative»*;
  - **Decreto-Legge e Decreto Delegato sono affini**: la numerazione dei decreti
    è unica, e il portale registra da `DD-118-2014` una ratifica che la
    raccolta chiama Decreto-Legge;
  - un atto si **rinumera** solo se il coordinato ne riporta tutti gli
    articoli. La `L-7/1961` non riporta il Titolo I abrogato, e gli artt. 6-60
    rinumerati da 1 avrebbero preso l'ordine degli artt. 1-5.

Anche un estratto **nel corpo** (due articoli dei quindici del `DD-14/2018`)
non autorizza più a riscrivere l'atto intero: serve che il coordinato copra
almeno il 90% degli articoli del grafo. Dopo le modifiche la raccolta
sull'Edilizia produce lo stesso esito di prima. Nel suo dump cambiano solo due
tabelle di Allegati, che erano già rimaste fuori dal grafo.

Resta non risolta una nota che chiama *«Legge»* il `DL-156/2011`.

### L'articolo inserito e l'articolo che lo inserisce

Alla domanda *«per i giovani come funziona»* l'agente ha risposto dall'art.
3-bis della `L-44/2015`, e alla successiva *«la L-64/2025 non dice niente?»* ha
dovuto ricostruire a mano che l'art. 5 della `L-64/2025` è lo stesso testo
(coincidono al 97,9%: cambia solo *«è aggiunto il seguente articolo 3-bis»*).
Prima aveva cercato un art. 3-bis dentro la L-64. Ogni *«L. 64/2025»* della
risposta, poi, era seguito da *«[art. 1]»*.

Quell'etichetta non l'aveva scritta il modello. `_ancora_gli_atti` rende
cliccabile ogni atto nominato in prosa, e sceglie come bersaglio la fonte
dell'atto intero. Se non ce n'era una ripiegava sulla prima fonte di
quell'atto:
- con `struttura_norma` era l'art. 1, da cui *«[art. 1]»*;
- con `leggi_articolo` era il comma 1 dell'articolo letto, da cui *«[3-bis.1]»*
  anche per requisiti del comma 18.

Ora `rispondi()` aggiunge una fonte d'atto intero per ogni atto consultato, e
l'atto nominato si etichetta *«[atto]»*.

La nota del coordinato dice *«Testo originario (Legge n.64/2025)»* senza
l'articolo, e `12` agganciava le novelle solo con l'articolo. Ora lo cerca
nell'atto d'origine: rubrica e primo comma devono nominare l'articolo inserito,
la legge che lo riceve e il verbo dell'inserimento, e il candidato dev'essere
uno solo. Sulle due raccolte il caso è unico: le altre 100 note senza articolo
nominano l'atto stesso.

Lato agente:
- sull'articolo inserito, l'arco fa comparire la L-64/2025 in
  `citatoDaAttiSuccessivi`;
- sull'articolo che lo inserisce, `testoAggiornatoIn` indica dove sta oggi il
  testo;
- il prompt vieta di usare l'art. 1 come marcatore di un'intera legge.

I commi dell'art. 5 numerati `1`, `1`, `2`… (la frase introduttiva, poi il
comma 1 del 3-bis citato) erano uno dei 4.188 articoli con numeri di comma
ripetuti: se ne occupa la sezione seguente.

### Commi, capoversi, punti, allegati: la numerazione dentro l'articolo

Un articolo su diciassette aveva due commi con lo stesso numero. Il numero
doppio era il sintomo di cinque difetti diversi, misurati sul grafo prima di
toccarlo. `src/commi.py` li corregge dopo la lettura del parser:

| Difetto | Nel grafo, dopo | Cosa diventa |
|---|---|---|
| Rubrica senza parentesi né punto (*«Denuncia»*, *«Entrata in vigore»*) letta come comma implicito `1`, seguito dal vero comma 1 | 1.252 rubriche recuperate | torna `Articolo.rubrica`, il comma si cancella |
| Numero di pagina o frammento numerico rimasto solo su una riga | 712 commi tolti | si cancella |
| Testo citato da una novella (*«è così sostituito: “1. … 2. …”»*), i cui commi ripartono da 1 | 7.194 capoversi | **capoversi** del comma che li introduce: `1.cap2` |
| Elenco numerato dentro un comma (*«in modo da essere: 1. … 2. …»*) | 1.496 punti | **punti**: `1.p2` |
| Allegato stampato dopo la formula di promulgazione, con la sua numerazione (quasi sempre il trattato ratificato) | 14.497 parti, in 380 articoli | **parti d'allegato**: `all3` |

Gli articoli con commi a numero doppio sono passati da **4.188 a zero**, gli
articoli con rubrica da 33.534 a 35.271. I numeri della tabella sono quelli del
primo giro; il secondo e il terzo hanno aggiunto capoversi, punti e allegati, e
il conto finale è 7.597 capoversi, 1.758 punti, 14.888 parti d'allegato e
1.858 ripetizioni.

Quando nessuna forma si riconosce - il refuso della legge stessa, sette commi
e poi di nuovo un comma 1 - il secondo diventa `1.rip2` (`parte:
ripetizione`): non si inventa un numero che il testo non ha, ma il comma ha un
nome suo.

Le forme nuove portano `Comma.parte` (`capoverso`, `punto`, `allegato`, `ripetizione`) e
`Comma.numeroOriginale`, il numero che avevano nel testo. Il testo non cambia:
cambiano numero e id.

**Come si riconosce il testo citato.** Il blocco comincia dopo un comma che
annuncia la novella (*«così sostituito»*, *«come segue»*, *«è aggiunto il
seguente»*) e lascia aperte le virgolette. Finisce sul comma che le richiude
tutte: le virgolette si contano lungo i commi, così *«…”; “Art. 54»* non
interrompe il blocco. Il blocco comincia anche quando l'annuncio è finito nella
rubrica e il primo comma apre direttamente le virgolette (*«“Art. 120 bis
(Norme di coordinamento)»*). Senza virgolette di chiusura vale la numerazione:
il blocco è la sequenza 1, 2, 3… che segue, ma solo se arriva in fondo
all'articolo o se subito dopo riprendono i commi veri. In ogni caso la
numerazione del blocco deve ripartire: un numero doppio è meglio di un comma
vero scambiato per testo citato. Un elenco segue un comma chiuso dai due punti,
parte da 1 e va di uno in uno.

**Frammenti di tabella.** *«sanzione da L.10»* / *«00 0 a L.50»*: l'estrazione
ha spezzato un importo, e la riga *«00 0»* è diventata un comma `0`, che
nessuna legge numera. Il frammento torna in coda al comma da cui viene. È
l'unico caso in cui il testo di un comma cambia, e il suo vettore e le sue
citazioni si ricalcolano.

La funzione è **idempotente**: riapplicata a commi già riordinati riparte dai
numeri del testo (`numeroOriginale`), e le regole aggiunte in un secondo
momento si sono applicate così, sopra la prima migrazione.

**Perché i capoversi.** È la forma con cui il diritto cita il testo inserito da
una novella: *art. 5, comma 1, capoverso 2*. Tenerli come nodi separati
conserva la ricerca precisa, e il numero univoco ha un effetto oltre
l'etichetta: `08` segna un comma abrogato cercandone il numero, e *«il comma 2
dell'art. 5 è abrogato»* poteva colpire il comma 2 dell'articolo citato.

**Testo perso.** Nove articoli di tre atti (otto del `D-122/1985` e del
`D-123/1982`, uno di un'errata corrige) venivano dalla struttura dedotta del
parser, che dava lo stesso id a commi diversi: il caricamento li aveva fusi, e
il testo di 70 commi era sparito dal grafo. Sono stati ricostruiti dal JSON.

`02_parse.py` applica il riordino ai caricamenti nuovi. `src/14_rinumera_commi.py`
l'ha applicato al grafo partendo da `data/parsed`, con alcune regole:
- nel grafo i nodi restano quelli: si rinominano, e vettori, citazioni e
  marcature restano con loro;
- tocca un articolo solo se nel grafo ha ancora gli stessi commi del JSON;
- lascia fuori i testi coordinati, la cui numerazione viene dal coordinato;
- prima di scrivere salva un backup: nodi cancellati con vettori e archi,
  rinomine, rubriche e JSON originali.

Rilanciato su dieci atti, il parser produce gli stessi id della migrazione.

I refusi, le novelle senza virgolette riconoscibili e i trattati senza formula
sono stati coperti in un secondo e un terzo giro: altre virgolette (`―` `‖`
dei PDF mal codificati, `''`), elenchi aperti da una voce o seguiti dal numero
di pagina, *«Allegato …»* in coda al comma o *«Article 1»* inglese come inizio
dell'allegato, e infine `.ripN`.

### Articoli fusi: due articoli, un nodo

Il numero doppio c'era anche un livello sopra, e faceva più danni. **Nel
JSON di 381 atti caricati due articoli avevano lo stesso id**, e 03 fa MERGE
sull'id: finivano nello stesso nodo, con la rubrica e il testo del secondo
sopra quelli del primo e i commi dei due mescolati. Dove anche gli id dei commi
coincidevano, il testo del primo era perso. `src/articoli.py` lo corregge dopo
la lettura del parser:

  - **allegato dopo la firma** con numerazione propria (il regolamento della
    `L-84/1981`, i trattati dopo il decreto di ratifica): gli articoli dopo la
    formula prendono il prefisso `all-`, oppure `all2-`, `all3-` quando gli
    allegati che ripartono sono più d'uno, come nelle reiterazioni che tengono
    più decreti nello stesso PDF. È l'idea di `13_atto_composto.py`, senza il
    nome della sezione;
  - **intestazione incollata in coda a un comma** (*«Comma soppresso. Art.
    2-bis (Procedura attivazione posti)»*, e poi 1, 2, 3): diventa un articolo.
    Serve che stia dopo la fine di una frase, abbia la rubrica fra parentesi,
    sia fuori da una citazione e che il comma dopo riparta da 1: *«…all'art.
    12»* in coda a una frase è un rinvio;
  - **refuso**, due *«Art. 9»*: il secondo è `9-rip2`.

Il numero del testo resta in `Articolo.numeroOriginale`, e 03 conta le
ripetizioni su quello: un atto rifiutato per numerazione patologica resta
rifiutato anche se i prefissi lo rendono univoco.

`src/15_ricostruisci_articoli.py` ha ricaricato questi atti **dal PDF**, con il
parser attuale, e non dal JSON: 137 di quei JSON venivano da versioni
precedenti del parser, che li leggevano peggio. Il `D-11-2000`, per esempio,
aveva come art. 1 una riga della tabella di sanzioni. Per ogni atto 15:
- cancella articoli e commi, lasciando il nodo della norma e le citazioni del
  preambolo;
- li ricrea con le query di 03;
- rimette i vettori dove il testo è identico;
- ricalcola le citazioni e ricollega gli archi di novella dei testi coordinati;
- riscrive il JSON.

Restano fuori sei atti con testo coordinato e i dieci Statuti antichi: la
regola è saltare ogni atto che la lettura nuova impoverisce oltre il 10%. Il
backup tiene gli articoli di prima con tutti gli archi, e il vettore dei soli
commi il cui testo non torna.

**Gli Statuti erano caricati due volte.** Non vengono dal parser, e dieci di
loro portano ogni rubrica due volte, con due forme di id (`S-1-1600_artI` e
`S-1-1600_I`) e lo stesso numero di commi. Da qui il testo *«dimezzato»* della
lettura nuova, che era il testo giusto. Le due copie non sono identiche: una
estrazione salta righe. Sul PDF, con le coppie di parole consecutive, la copia
`_art` ne ritrova il 98-100% e l'altra il 97-98%. `src/16_statuti_doppi.py`
toglie la seconda: 383 articoli e 7.882 commi, nessuno con archi.

**L'articolo d'allegato ha il suo titolo.** Il parser gli dava il contesto
dell'ultimo Titolo della legge, e l'art. 1 del regolamento della `L-84/1981`
risultava *«Titolo II»*. Leggendo quegli articoli l'agente ha contato *«undici
allegati»* dove c'era un regolamento di undici articoli. Ora `Articolo.titolo`
è *«Allegato»*, oppure *«Allegato 2»* quando gli allegati sono più d'uno.

**Le citazioni sanno dell'allegato.** *«Il comma 3 dell'articolo 58
dell'Allegato A alla Legge n.188/2011 è abrogato»* va all'articolo `all-58`,
non all'art. 58 della legge. Finché i due articoli erano fusi il comma si
trovava per caso, e separandoli tre marcature d'abrogazione erano rimaste senza
bersaglio. `RE_BERSAGLIO` accetta ora *«dell'Allegato A»* fra l'articolo e
l'atto, e il numero diventa `all-N`: nel parser, in `09` e in `08`. Vale per
gli atti con un solo allegato numerato; con più allegati il bersaglio resta
scartato.

### Il PDF di un articolo coordinato

Il riferimento a un articolo apriva il PDF della norma. Per il Codice Penale il
documento della `L-17-1974` è la legge di emanazione: due pagine e un rimando
agli allegati. I 480 articoli del Codice nel grafo vengono invece dal testo
coordinato, che sul portale è un altro documento. Chi cliccava sull'art. 150
non lo trovava.

`src/17_documenti_coordinati.py` legge i testi coordinati elencati in
`data/coordinati/documenti.json`. Per ogni articolo trova la pagina dove
comincia (l'intestazione in grassetto al corpo del testo, sotto l'ultima
intestazione d'atto) e scrive sull'articolo `urlDocumento` e
`paginaDocumento`: 480 articoli del Codice (478 con la pagina), 94
dell'Edilizia (93) e 207 del Lavoro (tutti).

La catena fino al browser:
- gli strumenti restituiscono l'URL dell'articolo quando c'è, e la pagina;
- il server lo usa in `/documenti/{norma}?articolo=N`;
- il sito apre il PDF a `#page=N`.

Il Codice e l'Edilizia il portale li serve come ZIP con due PDF, *«SENZA NOTE»*
e completo. Per un articolo il server estrae il più grande, su cui sono contate
le pagine, e lo apre nel visualizzatore. Lo ZIP di una norma resta un
download. `17` va rieseguito dopo `10` e `12`.

### Il Codice di Procedura Penale

Il Codice di Procedura Penale (2 gennaio 1878) non era nell'archivio: è
anteriore al portale. Lo nominavano 61 atti in 111 commi, 55 dei quali lo
modificano, ma non c'era nulla a cui agganciarli. L'agente ricostruiva un
articolo dalla legge che l'aveva riscritto, quando la ricerca la trovava; un
articolo mai modificato non poteva leggerlo.

`src/23_codice_procedura_penale.py` integra il testo coordinato del Consiglio
(`data/coordinati/codice procedura penale.pdf`, aggiornato al 28 gennaio
2026) con le funzioni di `10`: crea il nodo `L-0-1878` (come `L-0-1865`, il
Codice Penale del 1865), 262 articoli e 473 commi, aggancia 107 novelle dalle
note e deposita le 5 abrogazioni per `08`. Due differenze dal Codice Penale: il
corpo è composto a 9,96pt (la soglia fra testo e note di `righe_pdf` è ora un
parametro) e i capoversi non rientrano, quindi il comma si chiude dove la riga,
finita con un punto, si ferma prima del margine destro, o si apre dove il testo
numera i commi. Va seguito da `09`, `08`, `22` e `07`.

### Atti gemelli: il testo coordinato e la ratifica

La stessa disciplina sta in due nodi in due casi. Il Codice, l'Edilizia e il
Lavoro scrivono il testo coordinato sugli articoli delle leggi che coordinano,
ma due atti *sono* un testo coordinato pubblicato come norma propria: il
`DD-46-2011` («Testo coordinato della Legge 23 febbraio 2006 n. 47», la Legge
sulle società) e il `D-79-2002` (la Dichiarazione dei diritti, coordinato della
`L-59-1974`). E un decreto e la sua ratifica, che ne ripubblica il testo a
volte con modifiche: `08` ne riconosce 534 coppie, e finora le usava solo per
le abrogazioni dell'atto intero.

Chi modifica dopo ne nomina uno solo, e l'arco `CITA_ARTICOLO` va lì. Al
07/10: **345 citazioni posteriori verso la `L-47-2006`, 2 verso il
coordinato**; nelle coppie di ratifica **3.154 citazioni posteriori a entrambi
che ne raggiungono uno solo**, quasi tutte la ratifica. Chi leggeva l'altro
gemello non vedeva nessuna modifica: in una consultazione vera del 06/10
l'agente ha dato la soglia del collegio sindacale del 2011 (7,3 milioni)
invece di quella della `L-30/2025` (9). E i commi 5, 7, 8 e 9 dell'art. 6
della Legge sulle società, abrogati nel 2019, nel coordinato risultavano vivi.

Le coppie di ratifica sono quelle di `08`, che le cerca fra gli atti con
«ratifica» nel titolo, più quelle dichiarate solo nel preambolo: il `DD-81-2008`
si intitola «CODICE DELLA STRADA» e si apre con «(Ratifica Decreto Delegato 28
aprile 2008 n.67)», e 196 modifiche posteriori raggiungevano uno solo dei due.
Di queste se ne tengono 12 su 18, quelle con articoli davvero in comune: le
altre erano abbinamenti sbagliati o ratifiche che non ripubblicano il testo.

`src/22_atti_gemelli.py` scrive:
- `(coordinato)-[:COORDINA]->(legge)` e `(ratifica)-[:RATIFICA]->(decreto)`;
- per ogni comma di un atto posteriore a entrambi che cita un articolo di un
  gemello, lo stesso arco verso l'articolo omologo dell'altro
  (`CITA_ARTICOLO` con `origine` `'coordinato'` o `'ratifica'`, più
  `attoCitato` e `articoloCitato`: ciò che il comma nomina davvero; quelli del
  parser restano suoi);
- le abrogazioni posteriori a entrambi, sull'omologo, solo se il testo è lo
  stesso. Quelle anteriori sono già nel testo del gemello più recente.

L'omologo nel coordinato è l'articolo con lo stesso numero. Nella ratifica no:
può aggiungere articoli e spostare i numeri (il `DD-26-2015` ne ha 53, il
`DD-226-2014` 35) o essere un altro testo (`DD-12-2017` contro `DD-149-2016`).
Lì l'omologo è lo stesso numero se il testo somiglia (≥ 0,6) o la rubrica è la
stessa, altrimenti l'articolo quasi uguale (≥ 0,8) sotto un altro numero;
altrimenti nessun arco. Sui 949 articoli citati al 07/10: 908 allo stesso
numero, 6 sotto un altro, 35 senza omologo.

Gli strumenti dell'agente leggono `COORDINA` e `RATIFICA` (e il titolo, per un
coordinato senza arco), e per riconoscere una riscrittura usano l'atto
nominato dall'arco: la novella dice «n. 51/2017», non «n. 126/2016».
`_testo_aggiornato_in` ignora questi archi. `22` va rieseguito **dopo `08`**,
che azzera le marcature di abrogazione, e dopo `09`.

### Un atto con più numerazioni: la legge di registro

La `L-85/1981` era **uno stub citato da 104 commi**. Il suo PDF tiene la legge
(artt. 1-76), la Tabella A delle tariffe, la Tabella B (artt. 1-4), la Tabella
C (art. 1) e il Regolamento di applicazione (artt. 1-19): i numeri 1-4
ricorrono quattro volte, e `03_load.py` la rifiutava come *«numerazione
patologica»* — il presidio giusto contro gli Allegati letti come corpo, che qui
scartava un atto sano. Il parser, per giunta, metteva firme e tabelle in un
comma dell'art. 76 di 11.000 caratteri.

`src/13_atto_composto.py` divide il PDF nelle sue sezioni, le fa leggere al
parser di `02` una per una e ne **qualifica i numeri**: `reg-15` è l'art. 15 del
Regolamento, `tabB-1` l'art. 1 della Tabella B, e la sezione va in
`Articolo.titolo` (*«Regolamento di applicazione»*, *«Tabella B»*). Poi carica la
sola norma con le query di `03`. Risultato: **99 articoli**, 37 citazioni
puntuali in più (tutte e 35 quelle entranti verificate a mano: agganciano
l'articolo della legge che il testo nomina), e l'agente legge il Regolamento.

La **Tabella A resta fuori**: è a quattro colonne, e il testo estratto le
alterna riga per riga. Nell'indice sarebbe testo senza senso ma cercabile.
L'art. 7 non manca per errore: il PDF passa dall'art. 6 all'art. 8.

`data/parsed/L-85-1981.json` è ora prodotto da `13` (lo dice `fonteParsing`):
rilanciare `02_parse.py` in forzatura su quella norma la riporterebbe allo stato
rifiutato, e andrebbe rieseguito `13`.

La stessa strada ha preso la **`L-41/1972`**, legge organica per i dipendenti
dello Stato e **citata da 160 commi**: artt. 1-108, poi gli Allegati B
(fascicolo personale), C (concorsi), E (orario di servizio) e H (diritti
sindacali), ciascuno da "Art. 1" (`allB-1`, `allH-9`). Restano fuori l'Allegato
A, che il PDF stesso dichiara *«non inserito»*, e l'F, tabella a colonne. Due
dettagli:
- una seconda formula di promulgazione chiude l'Allegato H, e `13` taglia ogni
  sezione su di essa;
- `Art. 94 (*)` non era un'intestazione per il parser, e l'art. 94 spariva
  nel 93. L'asterisco rimanda a un'errata sul secondo comma, stampata dopo le
  firme, che non è integrata nel testo.

### Gli allegati che sono tabelle: le violazioni amministrative

Fino al 17/09 **58 atti restavano fuori** dal grafo per *«numerazione
patologica»*, cioè con un numero d'articolo ripetuto più di tre volte. Riletti
col parser attuale, erano due famiglie:

- **31 atti con allegati veri**, ciascuno numerato da 1: convenzioni, testi
  unici, reiterazioni. `articoli.py` li rendeva già univoci con `allN-`, ma il
  controllo conta le ripetizioni sul numero del testo. Fra questi:
  - il Codice Ambientale (`DD-44-2012`), citato da 356 commi;
  - il Testo unico urbanistico (`L-140-2017`), citato da 228;
  - la disciplina del commercio (`L-130-2010`), citata da 190;
  - il `DD-162-2021`, citato da 166;
  - la convenzione del `DC-61-2024`, con 440 articoli.
- **25 decreti annuali sulle violazioni amministrative** (1996-2016). Hanno sei
  articoli e poi le tabelle delle infrazioni, che il riconoscitore leggeva come
  articoli ("art. 166", "artt. 2, 3"). Il `DD-149-2016` risultava di 524
  articoli.

**Il controllo** sta ora in `src/allegati.py` (`numerazione_patologica`). Un
atto oltre le tre ripetizioni passa solo a due condizioni:
- il corpo resta entro le tre ripetizioni;
- gli allegati sono in sequenza: ognuno parte da 1, ogni numero segue il
  precedente, e i passi fuori sequenza non superano il 25%.

Le convenzioni e i testi unici stanno sotto il 7%, le tabelle delle violazioni
sopra il 60%. Il controllo si è solo allargato: un atto che prima passava passa
ancora.

**Le tabelle.** Il parser chiama `allegati_tabellari` dopo `articoli.py`.
Si attiva quando gli allegati di un atto hanno la numerazione di una tabella di
rimandi: almeno tre articoli d'allegato e più del 25% di passi fuori sequenza.
Non conta quante volte un numero si ripete: otto decreti sulle violazioni del
1991-2001 restavano sotto le tre ripetizioni ed erano già nel grafo, con
articoli come `all1-3` e `all2-6`. Serve anche che almeno un allegato abbia
l'intestazione riconosciuta; senza, la tabella era un falso positivo (la
reiterazione `D-84-1990`, il protocollo `DC-207-2014`). Sull'intero archivio si
attiva sui soli **33 decreti sulle violazioni**.

`allegati_tabellari` rilegge le righe dopo la formula di promulgazione:

- **Allegato.** "Allegato A" seguito da *«Costituiscono violazioni
  amministrative, di competenza del …»* diventa l'articolo `all-A`:
  - la rubrica è la frase intera, perché dice anche cosa non è di competenza
    (*«…del Direttore del Dipartimento Prevenzione (…), salvo quelle attribuite
    all'Ufficio Prevenzione e Ambiente…»*);
  - `Articolo.titolo` è *«Allegato A»*.
- **Voce.** "N)" o "N." in sequenza diventa il comma N; un numero fuori
  sequenza resta testo.
- **Atto di riferimento.** La voce che non nomina l'atto vale per l'ultimo
  nominato, e il comma lo porta davanti fra quadre: *«[Legge 25 febbraio 1974,
  n. 17 (Codice Penale)] art. 184, 2° comma sanzione da € 20,00 a €
  51,00»*. È l'unica aggiunta al testo, e serve alla ricerca e alle citazioni:
  nel solo `DD-149-2016` le voci citano gli atti 921 volte.
- **Impaginazione.** Dal 2006 le pagine sono a colonne, e l'intestazione
  dell'allegato esce dopo le prime voci ("1) 2) 3) Allegato C … 4)"):
  - se dopo l'intestazione la numerazione continua, l'intestazione è
    dell'allegato in corso;
  - se riparte da 1, apre il successivo;
  - quando due intestazioni reclamano le stesse voci, vince quella che continua
    la numerazione.
- **Allegato senza voci numerate.** L'Allegato I del `DD-149-2016` ha una voce
  sola, senza numero: tiene il testo che segue l'intestazione, come comma
  implicito. Se non c'è nemmeno quello, il comma è l'intestazione stessa.
- **Elenchi interni.** "1) 2)" senza intestazione, con numeri già usati
  dall'allegato, sono un elenco dentro la voce e restano nel suo testo.
- **Testate.** L'intestazione di pagina (*«Allegati al Decreto Delegato …
  n.149»*) e il numero di pagina accanto si tolgono.
- **Firma.** Il comma con la formula finisce sui firmatari, invece di portarsi
  dietro l'inizio della tabella.

Il risultato sui 33 decreti:
- 862 allegati e 5.692 voci;
- il `DD-149-2016` ha 6 articoli e 42 allegati, dalla A alla Z18;
- 62 voci oltre i 6.000 caratteri hanno i loro frammenti (4.6).

**Cosa resta fuori o incompleto.**
- Due atti hanno il corpo davvero confuso e restano rifiutati: `D-57-2000`,
  con l'art. 4 sei volte, e `R-0-1883`.
- Nella tabella "art. 184" segue il nome dell'atto invece di precederlo: le
  citazioni arrivano all'atto, non all'articolo.

`02_parse.py --atti <file>` rilegge solo gli atti della lista e
`03_load.py --atti <file>` carica solo quelli. I 33 decreti sono stati poi
ricaricati tutti con `15_ricostruisci_articoli.py --atti`, che conta come testo
anche il titolo d'allegato: l'intestazione, che prima era nel testo di un
comma, ora sta in titolo e rubrica.

**Il decreto in vigore non ha le tabelle.** Dal 2017 il documento del portale è
uno ZIP, con il decreto e ogni allegato in un PDF a parte, e `01` ne conserva
uno solo:
- il `DD-1-2018`, che abroga la ratifica del `DD-149-2016`, ha i suoi 6
  articoli e nessuna tabella;
- per il `DD-12-2017` è stato conservato il PDF dell'Allegato A invece del
  decreto, e le sue voci sono caricate come 30 articoli (`art-166`,
  `art-222`…).

Gli ZIP con più PDF sono 25 in tutto l'archivio, quasi tutti leggi di bilancio.

### Lo stesso atto sotto due schede

Il portale pubblica alcuni atti **due volte**, con due pagine di scheda e due
URL di documento. Il caricamento non puo' saperlo e li tiene entrambi,
qualificando il secondo col proprio `schedaId` (`L-17-1974~17011720`): l'atto
finisce nel grafo in duplice copia, compete con se stesso nel recupero e le
risposte ne nominano l'id qualificato invece di quello canonico.

`src/11_doppioni.py` li toglie. Ne ha rimossi **23** (808 articoli, 1.517
commi, 2.348 nodi), tutti privi di citazioni in entrata: le citazioni
risolvono sempre all'id canonico, ed e' quello che si tiene.

**Il separatore `~` non significa doppione.** Segnala una collisione su
(tipo, numero, anno), e le 135 famiglie rimaste sono atti davvero distinti:
i decreti ottocenteschi senza numero (`D-0-1910` sono 21 decreti diversi del
1910), le errata corrige che numero non ne hanno (`EC-None-2024` sono 19
correzioni ad atti diversi). Cancellarle sarebbe perdere normativa, e il
riconoscimento pretende percio' testo identico di almeno 400 caratteri, stesso
numero di articoli e titoli conciliabili.

**I testi scambiati.** 35 gruppi erano peggio di un doppione: stesso testo e
titoli inconciliabili. `L-0-1910` si intitola "dei cadaveri" e aveva i 97
articoli di "sulle scuole elementari". Il guasto era nostro, non del portale:
due schede con lo stesso id canonico avevano scritto nella stessa cartella, e
il PDF della seconda aveva preso il posto di quello della prima. Riaperto il
portale, ogni scheda serve il proprio documento.

`src/21_testi_scambiati.py` riscarica il documento di ogni scheda dei gruppi
segnalati e lo confronta con quello in `data/raw`: il 17/09 **33 erano
diversi** e sono stati sostituiti (il vecchio resta accanto come
`testo.scambiato.pdf`), 38 erano già giusti. Poi
`15_ricostruisci_articoli.py --atti <elenco> --testo-nuovo` ricarica quegli
atti dal PDF nuovo. Con `--testo-nuovo` 15 non confronta il testo con quello del
grafo, che era di un altro atto, e riscrive anche il preambolo e le sue
citazioni.

Restano **3 coppie con lo stesso testo, e sono giuste**: il decreto di ratifica
e il decreto di esecuzione della stessa convenzione (1903, 1906, 1907). I due
PDF sono diversi e riportano gli stessi articoli, ognuno sotto il proprio
preambolo. `11` ora confronta anche il preambolo, perché un PDF scambiato ha
anche quello identico, e non le segnala più.

### Marcature di vigenza

Non sono relazioni ma proprietà sui nodi, ed è una scelta: la lettura le trova
sul nodo che ha già in mano, senza un `MATCH` in più su ogni ricerca.

| Proprietà | Su | Quantità | Significato |
|---|---|---:|---|
| `Norma.abrogata` / `abrogataDa` | `:Norma` | **528** | L'atto è caduto per intero |
| `Articolo.abrogato` / `abrogatoDa` | `:Articolo` | **242** | Articolo soppresso dentro un atto vivo |
| `Comma.abrogato` / `abrogatoDa` | `:Comma` | **72** | Comma soppresso dentro un atto vivo |

Le si ricalcola da zero a ogni esecuzione di `src/08_abrogazioni.py --scrivi`,
archi `ABROGA` compresi: senza cancellarli prima, un arco che smette di essere
riconosciuto sopravvive alla correzione del filtro che lo escludeva.

#### Il decreto e la sua ratifica cadono insieme

Un decreto e la sua ratifica portano lo stesso testo, e l'atto che abroga la
disciplina di solito ne nomina uno solo. Il 17/09 le coppie con una sola delle
due abrogata erano 30, e sempre la caduta era la ratifica. Il caso che l'ha
fatto vedere:
- il DD-1-2018 abroga il DD-12-2017;
- il DD-12-2017 è la ratifica del DD-149-2016;
- il DD-149-2016, le violazioni amministrative del 2016, risultava quindi in
  vigore.

`ratifiche()` trova le coppie fra gli atti caricati: **534** il 17/09.
- **Riferimento.** Il decreto ratificato è il primo atto nominato dopo
  "Ratifica" nell'intestazione del preambolo, o nel titolo della scheda se lì
  manca. L'intestazione è il testo ufficiale: il titolo di DD-15-2008 dice
  "28-12-2008 n.137", il preambolo "28 dicembre 2007 n.137".
- **Controlli.** Sono quelli delle abrogazioni: il tipo sceglie fra gli
  omonimi, la data dev'essere quella dell'atto, la ratifica non precede il
  decreto.
- **Esclusioni.** Le errata corrige, che nominano la ratifica nel titolo senza
  esserlo.

`per_ratifica()` passa la marcatura al gemello:
- l'arco `ABROGA` porta `perRatifica`, l'atto da cui è passata;
- un atto non ne abroga mai uno posteriore;
- se il caduto era marcato solo dal titolo, passa la marcatura senza arco.

Risultato: **32 norme** in più abrogate, con 45 archi. `08` le elenca a ogni
esecuzione.

#### Questo indice ha una scadenza

Una clausola può differire la propria abrogazione a una data: *«è abrogata la
Legge n.26/1960 **a partire dal 1° gennaio 1983**»*. Il filtro le scartava
tutte, futura o passata, e costava 43 abrogazioni già pienamente efficaci — il
1983 è venuto da quarant'anni. Ora la data **si confronta con oggi**.

Ne discende una proprietà che va conosciuta: **lo stesso testo produce
marcature diverse in momenti diversi.** È corretto — la vigenza è una proprietà
del tempo, non del testo — ma significa che l'indice invecchia da solo, e
un'abrogazione che matura non compare finché `08` non viene rieseguito.

Perché la cosa non viva solo in un commento, lo script scrive sul grafo un nodo
singleton:

```cypher
(:StatoVigenza {id: 'abrogazioni', calcolatoIl: date, clausoleInAttesa: int,
                prossimaMaturazione: date, normeMarcate: int, archi: int})
```

Chi interroga il grafo può così sapere **quanto è vecchio** l'indice di vigenza
e se c'è qualcosa in attesa, senza leggere il codice. A oggi la coda è di **una
sola** clausola (`L-141/2025`, che matura col periodo d'imposta 2026), ma il
meccanismo è permanente: `08_abrogazioni.py --scrivi` va rieseguito
**periodicamente**, non solo dopo un caricamento.

#### `ABROGA`, e perché copre meno di quanto sembri

Nel corpus ci sono **1.728 commi** che contengono «è abrogato», «sono abrogati»
o «e' abrogato», e se ne modellano 522. Non è una svista: la forma più comune
abroga una **parte** — *«All'articolo 2 della Legge n.55/1994, il punto 8.0 è
abrogato»* — e leggerla come abrogazione dell'articolo 2 dichiarerebbe morta
una norma viva. In un archivio che deve dire a un cittadino se ha diritto a
qualcosa, quello è l'errore peggiore disponibile: gli errori di omissione
lasciano l'utente dov'era, questo gli nega un diritto che ha.

Da qui il principio che governa tutto il riconoscimento: **la certezza vale più
della copertura**. Ogni forma ambigua si scarta, e ogni forma nuova si rilegge a
mano prima di scrivere — è così che sono stati trovati tutti i falsi positivi
elencati più sotto, nessuno dei quali era stato colto dalle prove automatiche.

Si riconoscono perciò le sole forme che colpiscono un **atto intero** — `È
abrogata la Legge 27 ottobre 2004 n. 146`, `La Legge n.146/2004 è abrogata`,
`Sono abrogate la Legge n.97/1989 e la Legge n.99/1991` — scartando parti
d'atto, decorrenze differite a date future e clausole di salvezza. Il
riconoscimento porta le proprie prove in `src/08_abrogazioni.py`: se una
fallisce, lo script esce senza scrivere.

La marcatura effettiva non viene solo da lì. L'archivio di Stato segna da sé
gli atti caduti premettendo `ABROGATO - ` al titolo — **125 norme** — e i due
segnali si sovrappongono per **88 norme** — ed è una conferma reciproca, non una
ridondanza: il titolo dice *che* un atto è caduto, i commi dicono *da chi*.
L'unione marca **424 norme** con `Norma.abrogata`, e le 405 con attribuzione
nota portano anche `Norma.abrogataDa`.

#### Le trappole, in ordine di quanto sono costate

Nessuna di queste e' stata trovata dalle prove automatiche: le ha trovate tutte
la rilettura a mano di cio' che ogni forma nuova aggiungeva. E' la ragione per
cui quel passo non si salta.

| Trappola | Costo | Cosa insegna |
|---|---|---|
| **La salvezza degli effetti** — *«e' abrogato il DD n.199/2024. Sono fatti salvi gli atti e gli effetti»* | 117 clausole scartate a torto | Non tutte le salvezze sono uguali: preservare gli **effetti gia' prodotti** non tiene in vita l'atto, preservare una **disposizione** si'. Le trattavo allo stesso modo |
| **L'apostrofo tipografico** — `E' ` e `E’ ` accanto a `E` | 412 commi su 1.728 mai esaminati | Fra i perduti c'era la L-145/2022 che abroga la L-106/2009: l'agente indicava come successore la L-107/2009, un atto **anteriore** su altra materia |
| **L'arco come punto di partenza** | 124 articoli su 173 | `CITA_ARTICOLO` esiste per i riferimenti puntuali, non per ogni voce di un elenco |
| **La partizione in testa a un elenco** — *«le disposizioni della Legge n.9/1960, della Legge n.24/1972»* | falsi positivi su leggi vive | La parola che delimita il bersaglio compare una volta e governa tutto il seguito: la seconda legge ha davanti un innocuo `, della ` |
| **La clausola di esclusione** — *«ad esclusione dell'articolo 6»* | 5 leggi vive dichiarate morte | Segue il bersaglio invece di precederlo, e in un elenco appartiene alla sola voce che la porta |
| **L'accento combinante** — `e`+U+0300 invece di `è` | candidati da 1.728 a 1.114 | Un dettaglio di codifica puo' dimezzare il recall **senza che nulla segnali un errore** |
| **L'atto modificante** — *«la Legge n.76/1976 — modificata con Legge n.14/1982 — e' abrogata»* | 1 legge viva | L'atto nominato per dire *come* il bersaglio era stato modificato non e' esso stesso un bersaglio |
| **La riscrittura sul posto** — *«e' abrogato e cosi' sostituito: "…"»* | 1 | L'atto non muore, cambia contenuto. Diverso da *«abrogato e sostituito dal presente Decreto»*, dove a sostituirlo e' un altro atto |
| **L'ultrattivita'** — *«e' abrogato … le disposizioni continuano ad avere applicazione»* | 1 | Abrogato ma ancora applicabile: dirlo morto e basta inganna |
| **Il confine di frase** — *«…e successive modifiche. 3 bis. E' abrogato…»* | 1 | Il divario fra bersaglio e verbo non deve scavalcare un punto seguito da maiuscola o da un capoverso numerato |
| **Il tipo dell'atto** | 1 | Va confrontato col **prefisso dell'id**, non con `Norma.tipo`, che e' scritto a mano e contiene *Decreto Delagato*, *Decreto Delega5to*, *Decreto Conisliare* |
| **L'abbreviazione** — `art.` e `artt.` | alcuni | Gli atti abbreviano piu' spesso di quanto scrivano per esteso |

Un falso allarme merita di stare nell'elenco quanto le trappole vere: quattro
coppie sembravano sbagliate perche' la finestra di stampa mostrava la clausola
**sbagliata** di un comma che ne conteneva due. Il campione va sempre letto
sulla porzione che ha prodotto l'aggancio, non sull'inizio del testo.

#### Il livello parziale: `Articolo.abrogato` e `Comma.abrogato`

Un articolo o un comma soppressi dentro una legge che per il resto vige sono il
caso più frequente e il più insidioso: l'atto risulta in vigore, il testo del
passo si legge intero e sensato, e **nulla in esso avverte che non vale più**.
L'archivio di Stato conserva gli atti come furono pubblicati e non li riscrive —
non è un testo consolidato — quindi in un testo vigente quell'articolo direbbe
«(Abrogato)», qui invece resta scritto per esteso. Verificato: su 74.742
articoli, **uno solo** ha la rubrica `(Abrogato)`.

Il bersaglio si risolve dal testo. Il primo tentativo si appoggiava all'arco
`CITA_ARTICOLO` già presente nel grafo, ma quello esiste per i riferimenti
puntuali e **non per ogni voce di un elenco**: *«sono abrogati gli articoli 1,
3, 11, 12 e 13 della Legge n.97/1997»* non ne produce uno per voce, e
dipenderne costava **124 articoli su 173**.

Ciò che l'arco garantiva lo garantiscono quattro controlli in fila: tipo
concorde col prefisso dell'id, atto che risolve a **una** sola norma, bersaglio
non posteriore alla fonte, e partizione che esiste davvero dentro quell'atto —
se il testo dice «comma 7» e l'articolo ne ha sei, il riferimento è stato letto
male. Si marcano così **186 articoli** e **68 commi**, con `abrogato` e
`abrogatoDa`, esposti al modello come `passoAbrogato`.

Il numero resta limitato perché la maggioranza delle clausole scende ancora più
in basso, sotto il livello che il grafo modella. Due trappole specifiche di
questo livello: *«è abrogato **e sostituito** dal seguente»* non è
un'abrogazione ma una novella — l'articolo resta, riscritto — e il divario fra
«articolo N» e «è abrogato» non deve **scavalcare un confine di frase**, perché
in *«…della Legge n.40/2014 e successive modifiche. 3 bis. E' abrogato…»*
l'espressione agganciava un verbo che apparteneva alla frase seguente.

**Il rischio non è l'arco sbagliato, è l'arco assente.** Il marchio copre il
**2,9%** delle norme, e il **43,1%** delle clausole di abrogazione produce una
marcatura: l'assenza non dimostra nulla, ma un indice rado invita a leggerla
come conferma di vigenza. Perciò il campo entra nel prompt come avviso
esclusivamente positivo: la presenza autorizza «è stata abrogata», l'assenza
non autorizza «risulta vigente», e le istruzioni lo vietano espressamente.

Il limite residuo è noto e non risolto: la regola si allenta quando l'agente
trova prove indirette. Richiesto se la L. 47/2006 sia in vigore, ha risposto
«sì» appoggiandosi al fatto di averne trovato novelle fino al 2023 — prova che
l'atto era vivo nel 2023, non che non sia caduto dopo.

#### Cosa `ABROGA` non copre, che è la parte più grande

Non si scandagliano le 12.248 norme chiedendosi per ciascuna se sia caduta:
l'informazione non sta nella norma morta, sta nell'atto che l'ha uccisa. Restano
fuori, in ordine di frequenza:

| Non coperto | Perché |
|---|---|
| **Forme illeggibili** — 408 commi su 1.728 | Bersagli impliciti, rinvii a «norme in contrasto», elenchi non strutturati |
| **Partizioni sotto il comma** — «la lettera d), comma 1, dell'articolo 3» | Il grafo non modella lettere e punti: non c'è nodo da marcare |
| **Abrogazione tacita** — una legge posteriore incompatibile con una anteriore, senza dirlo | Nessun metodo testuale può trovarla |

I **commi ordinali** meritano una riga a parte, perché sembrano recuperabili e
non lo sono. La famiglia più grande fra le clausole non lette — 116 casi —
scrive il comma in lettere: *«il **secondo** ed il **terzo** comma dell'art.
13»*. Riconoscerla è facile, ed è stato provato. Ha prodotto **zero copertura**:
per le leggi antiche il parser mette l'intero articolo in **un solo comma
implicito** numerato «1» — 46.800 commi impliciti su 181.248 — quindi il
«secondo comma» non esiste come nodo e non c'è nulla da marcare. Su 16
riferimenti estratti, uno solo risolveva. **Il muro è il parser, non il
riconoscimento**, e finché non divide i commi delle leggi antiche qualunque
lavoro su questa famiglia è sprecato.

---

## 3. Pipeline di Acquisizione e Caricamento

```mermaid
flowchart TD
    subgraph S["1. Web Scraping Multi-Worker"]
        A["Portale Consiglio Grande e Generale"] --> B["01_scrape.py (4 Worker Paralleli)"]
        B --> C["data/raw/&lt;id&gt; (scheda.json + testo.pdf)"]
        B --> D["Atomic Index Merge (_indice.json)"]
    end

    subgraph P["2. Parsing Strutturale Deterministico"]
        C --> E["02_parse.py (PyMuPDF / regex)"]
        E --> E1["articoli.py: allegati e refusi; allegati.py: tabelle"]
        E1 --> E2["commi.py: rubriche, capoversi, punti, allegati"]
        E2 --> F["data/parsed/&lt;id&gt;.json"]
        F --> G["Articoli, Commi, Rubriche, Citazioni puntuali"]
    end

    subgraph L["3. Knowledge Graph Loading"]
        F --> H["03_load.py"]
        H --> I["Vincoli e Indici di Unicità"]
        H --> J["MERGE Nodi Norma, Articolo, Comma"]
        H --> K["Chunked Ingestion Relazioni CITA / CITA_ARTICOLO"]
        H --> M[("Neo4j Aura Graph Database")]
    end

    subgraph EMD["4. Semantic Indexing"]
        M --> N["07_embeddings.py"]
        M --> N2["07b_embeddings_rubriche.py"]
        N --> O["Voyage AI (voyage-4 1024d)"]
        N2 --> O
        O --> P2["c.embedding sui :Comma"]
        O --> P3["a.embedding sui :Articolo (rubrica)"]
        P2 --> M
        P3 --> M
    end

    subgraph CA["5. Riallineamento citazioni"]
        M --> U["09_riallinea_citazioni.py"]
        U --> V["CITA_ARTICOLO mancanti dai testi gia' caricati"]
        V --> M
    end

    subgraph AB["6. Marcature di vigenza"]
        M --> Q["08_abrogazioni.py"]
        Q --> R["Clausole di abrogazione nei commi"]
        Q --> S["Titoli marcati ABROGATO dall'archivio"]
        R --> T["Archi ABROGA + abrogata/abrogato sui nodi"]
        S --> T
        T --> M
    end

    subgraph CO["7. Testi coordinati"]
        X["data/coordinati/*.pdf"] --> Y["10_codice_penale.py / 12_raccolta_coordinata.py"]
        Y --> Z["Testo vigente, commi, novelle con origine"]
        Y --> W["data/derivato/abrogazioni_*.json"]
        Z --> M
        W --> Q
    end
```

I passi 4, 5 e 6 sono **idempotenti e rieseguibili**: il 07 e il 07b calcolano
solo ciò che manca, il 09 usa `MERGE` e non duplica, l'08 azzera e riscrive da
capo le proprie marcature. Il 7 va eseguito **prima** del 6 e del 4: deposita
le evidenze che l'08 legge e lascia commi e rubriche senza vettore. Vanno
rilanciati dopo ogni caricamento — un comma senza embedding è quasi invisibile
alla ricerca (§4.5), e un atto abrogato non marcato è indistinguibile da uno
vigente.

---

## 4. Gli Embedding: dove stanno e a cosa servono

### 4.1 Il problema che risolvono

L'indice full-text pesa le **parole**, non il **significato**. Un cittadino non
scrive «soggiorno culturale per giovani cittadini sammarinesi residenti
all'estero»: scrive «vacanza studio per figli di emigrati che vogliono imparare
la lingua». Le due frasi non condividono quasi nessuna parola, e per Lucene sono
estranee.

Gli embedding trasformano ogni testo in **1024 numeri**, disposti in modo che
frasi con lo stesso significato finiscano vicine nello spazio. Misurato sulle
frasi qui sopra:

| Confronto | Somiglianza coseno |
|---|---:|
| «soggiorno culturale... residenti all'estero» ⟷ «vacanza studio... figli di emigrati» | **0,778** |
| «soggiorno culturale... residenti all'estero» ⟷ «aliquote IGR e detrazioni» | 0,494 |

Nessuna parola in comune, ma i numeri sanno che parlano della stessa cosa.

### 4.2 Chi fa cosa

Tre componenti distinti, che non si parlano mai fra loro:

| Componente | Compito | Cosa NON fa |
|---|---|---|
| **Voyage AI** (`voyage-4`) | trasforma testo in 1024 numeri | non capisce di diritto, non scrive nulla, non vede mai la risposta |
| **Neo4j** | conserva quei numeri e trova i più vicini | non genera testo |
| **Claude** | legge i commi ripescati e scrive la risposta con le citazioni | non vede mai un vettore |

Anthropic non offre un'API di embedding, e non è una lacuna: comprimere un
significato in un punto dello spazio e ragionare su un testo sono due mestieri
diversi.

### 4.3 Dove risiedono fisicamente

**Dentro Neo4j, come proprietà dei nodi stessi.** Non esiste un archivio
vettoriale separato:

```
Comma.embedding      1024 float per comma      es. L-101-2025/art-1/c-1
181.248 commi        ~0,69 GB nell'istanza Aura

Articolo.embedding   1024 float per rubrica     es. L-101-2025/art-1
35.422 articoli      ~0,14 GB, vedi 5.1
```

`07_embeddings.py` usa `from_existing_graph`: aggiunge la proprietà ai nodi
`:Comma` che già esistono, invece di duplicare i testi altrove. **Il grafo resta
uno solo.**

È questa scelta a rendere possibile la `retrieval_query` di `strumenti.py`, che
gira *dopo* il match vettoriale con `node` e `score` già disponibili e da lì
risale comma → articolo → norma. Ricerca semantica e navigazione del grafo
diventano **una query sola**. Con un database vettoriale separato servirebbero
due sistemi da tenere allineati, e ogni ricerca sarebbe due viaggi di rete.

### 4.4 Quando Voyage viene chiamato

Due momenti, di costo incomparabile:

| Momento | Volume | Costo | Frequenza |
|---|---|---|---|
| **Indicizzazione del corpus** | 17,8 M token per 181.248 commi | ~1,07 $ | una volta, poi solo per gli atti nuovi |
| **Ogni interrogazione** | ~20 token (la domanda) | frazioni di millesimo | a ogni `cerca_testo` |

L'ultima indicizzazione completa ha richiesto **97 minuti** per 128.613 commi.
L'account dispone di 200 milioni di token gratuiti sulla generazione 4, quindi
in pratica il costo è nullo.

### 4.5 Due trappole

**`voyage-law-2` non va usato.** Il nome promette il dominio giuridico, ma il
modello non è multilingue e su testi italiani rende meno di `voyage-4`, che è
generalista. È annotato anche in `07_embeddings.py`.

**Un comma senza embedding è quasi invisibile.** Non è semplicemente «meno
trovabile»: competendo solo sul ramo lessicale contro 181.000 altri commi, perde
sistematicamente contro documenti più lunghi che ripetono le stesse parole.
Verificato sul campo: prima dell'indicizzazione il Regolamento 10/2026 non usciva
nei primi risultati **nemmeno interrogandolo con le sue stesse parole**. Dopo,
compare in terza posizione. Per questo `07_embeddings.py` va rieseguito dopo ogni
caricamento: è idempotente e calcola solo i commi che non ce l'hanno.

---

### 4.6 I commi lunghissimi e i loro frammenti

**Un vettore solo non basta per un allegato.** Il comma mediano è di 297
caratteri, ma 887 superano i 6.000 e alcuni contengono un allegato intero: i
profili di ruolo del DD 165/2014 (338.513 caratteri), lo schema XBRL dei
bilanci nel DD 19/2019 (1.018.781), le tabelle delle leggi di bilancio.
Misurato il 17/09:

- `voyage-4` legge al massimo 32.000 token e la libreria taglia in silenzio.
  43 commi li superano, e 2,3 milioni di token non erano rappresentati. Il
  vettore dell'art. 8 del DD 19/2019 ha somiglianza 0,975 con quello dei suoi
  primi 100.000 caratteri;
- anche sotto il limite, il vettore di un testo così lungo è una media, e
  l'indice full-text penalizza la lunghezza. "OPSPAMMI", che compare nei
  profili di ruolo del DD 165/2014, non trovava quel decreto.

`19_frammenti.py` spezza ogni comma oltre 6.000 caratteri in frammenti di al
più 1.700 caratteri (fino a 2.000 con la coda), tagliati a fine frase o a fine
riga, con 200 caratteri di sovrapposizione: **16.707 frammenti** per 887 commi,
circa 8,6 M token.

```
(:Comma)-[:HA_FRAMMENTO]->(:Frammento {id, ordine, da, a, testo, improntaComma, embedding})
```

- `id` è l'id del comma seguito da `#fN`.
- `da` e `a` sono posizioni nel testo del comma, le stesse che usa
  `leggi_articolo(comma=..., da_carattere=...)`.
- `testo` è il passo puro. Il vettore invece si calcola sul passo preceduto da
  titolo della norma, articolo e rubrica: una riga di tabella da sola non dice
  di che cosa parla.
- `improntaComma` è l'impronta del testo del comma. Se il comma cambia, lo
  script rifà i frammenti; se il comma sparisce o si accorcia, li toglie. Va
  rieseguito dopo 07 e dopo ogni script che tocca i commi.

`cerca_testo` interroga i frammenti accanto ai commi, nei due rami. Le due
liste si uniscono **per punteggio** e non a ranghi reciproci: la lista dei
frammenti ha sempre un primo classificato, e fonderla alla pari avrebbe messo
un pezzo di tabella in cima a ogni ricerca. Di ogni comma resta una voce sola;
se è stato trovato per un suo passo, la voce mostra quel passo e porta
`daCarattere` e `lunghezzaComma`, e con `altriPassi` fino a tre altri punti
dello stesso comma che corrispondono alla domanda. 07_embeddings.py avvisa
quando ci sono commi oltre i 90.000 caratteri.

**Quanto funziona.** 60 frammenti a caso, ciascuno con una domanda in
linguaggio naturale scritta da un modello a partire dal passo, e una di otto
parole prese dal passo:

| | Senza frammenti | Con frammenti |
|---|---|---|
| Domanda naturale: il passo giusto fra i primi 8 | 10/60 | 46/60, 53/60 contando `altriPassi` |
| Domanda naturale: il comma giusto fra i primi 8 | 23/60 | 55/60 |
| Parole chiave: il passo giusto fra i primi 8 | 7/60 | 31/60, 38/60 contando `altriPassi` |

Le domande mancate riguardano soprattutto convenzioni scritte in inglese, che
l'indice full-text analizza come italiano, e intestazioni di tabella fatte di
parole presenti ovunque ("Totale", "Variazioni").

**Quanto pesano.** Circa 137 MB di vettori e 26 MB di testo: un decimo dei
vettori dei commi. Le interrogazioni di una ricerca girano in parallelo, e una
ricerca richiede 353 ms mediani, contro i 776 di prima dei frammenti.

---

## 5. Indici e Vincoli di Integrità

```cypher
-- Vincoli di unicità (idempotenza assoluta del caricamento)
CREATE CONSTRAINT norma_id    FOR (n:Norma)    REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT articolo_id FOR (a:Articolo) REQUIRE a.id IS UNIQUE;
CREATE CONSTRAINT comma_id    FOR (c:Comma)    REQUIRE c.id IS UNIQUE;
CREATE CONSTRAINT frammento_id FOR (f:Frammento) REQUIRE f.id IS UNIQUE;

-- Indici Full-Text per ricerca lessicale italiana
CREATE FULLTEXT INDEX testo_normativo FOR (n:Comma|Articolo) ON EACH [n.testo, n.rubrica]
  OPTIONS {indexConfig: {`fulltext.analyzer`: 'italian'}};
CREATE FULLTEXT INDEX titoli_norme FOR (n:Norma) ON EACH [n.titolo];

-- Indici Vettoriali per la ricerca semantica: uno sui commi, uno sulle
-- rubriche degli articoli. Sono due perche' rispondono a domande diverse -
-- vedi 5.1 - e la ricerca li interroga entrambi con UN SOLO embedding della
-- domanda, per non pagare Voyage due volte.
VECTOR INDEX commi_vettoriale     FOR (c:Comma)     ON c.embedding
VECTOR INDEX rubriche_vettoriale  FOR (a:Articolo)  ON a.embedding
VECTOR INDEX frammenti_vettoriale FOR (f:Frammento) ON f.embedding   -- vedi 4.6
CREATE FULLTEXT INDEX testo_frammenti FOR (f:Frammento) ON EACH [f.testo]
  OPTIONS {indexConfig: {`fulltext.analyzer`: 'italian'}};
-- configurazione effettiva in esercizio:
--   vector.dimensions           1024
--   vector.similarity_function  COSINE
--   vector.hnsw.m               16
--   vector.hnsw.ef_construction 100
--   vector.quantization.type    BINARY sui commi, SCALAR su rubriche e
--                               frammenti: comprime i vettori in memoria,
--                               ricerca piu' leggera
```

### 5.1 I tre indici non coprono le stesse cose

E' un'asimmetria voluta, ma va conosciuta perche' condiziona chi legge i
risultati. Il primo e' lessicale, gli altri due semantici:

| | `testo_normativo` (Lucene) | `commi_vettoriale` | `rubriche_vettoriale` |
|---|---|---|---|
| etichette | `Comma` **e** `Articolo` | `Comma` | `Articolo` |
| proprieta' | `testo` e `rubrica` | `embedding` | `embedding` |
| cosa vettorializza | - | il testo del comma | titolo della norma + rubrica |
| trova per | parole esatte, flesse dall'analizzatore italiano | significato del contenuto | significato dell'argomento |

Un `:Articolo` ha un embedding **della propria rubrica**, non dei suoi commi: la
rubrica dice di cosa tratta l'articolo, i commi dicono cosa dispone.

Si vettorializza `titolo della norma + rubrica`, non la rubrica nuda: le rubriche
sono spesso una parola sola - «Destinatari», «Sanzioni», «Definizioni» - e da
sole darebbero un vettore ambiguo. Con il titolo davanti si collocano, che e'
anche il modo in cui un giurista le legge. Il testo dell'articolo non entra: e'
gia' coperto dagli embedding dei suoi commi.

Costo: 35.713 rubriche, ~425.000 token, **$0,025** con voyage-4, e ~140 MB in
piu' su Aura. Lo calcola `07b_embeddings_rubriche.py`, idempotente come il 07 e
da rieseguire insieme a quello dopo ogni caricamento.

**Prima che esistesse il terzo indice**, un `:Articolo` poteva entrare nei
risultati solo dal ramo lessicale, e questo imponeva un compromesso nella
fusione: alzando il peso lessicale si trovavano le rubriche ma tornavano i
risultati fuori tema agganciati da una parola comune. Il terzo indice ha tolto
il compromesso - vedi §4.2 dell'architettura dell'agente.

Le rubriche restano indicizzate perche' sono la riga piu' densa di senso di un
articolo (`(Incompatibilita' con altre cariche)`, `(Morte dell'assegnatario)`):
spesso dicono in cinque parole cio' che il comma dice in trecento.

Questa asimmetria ha prodotto il difetto di recupero piu' costoso del sistema.
La query di risalita apriva con `MATCH (art:Articolo)-[:HA_COMMA]->(node)`
obbligatorio: corretto per un `Comma`, ma su un nodo `:Articolo` non ha alcun
risultato, e quel nodo spariva dai risultati **senza errore**, proprio mentre
l'indice l'aveva classificato per primo. Corretto con `OPTIONAL MATCH` e
`coalesce` — vedi §4.1 dell'architettura dell'agente.

**Regola per chi scrive query su `testo_normativo`: non dare per scontato che
`node` sia un `Comma`.** Vale anche per le query diagnostiche in
`04_verify.cypher`.

---

## 6. Riconciliazione delle Anomalie Giuridiche Reali

1. **Gestione Duplicate/Novelle (`numerazioneAnomala`):**
   * Il testo citato dalle novelle, gli elenchi numerati e gli allegati dopo la firma non sono più commi con numeri ripetuti: diventano capoversi (`1.cap2`), punti (`1.p2`) e parti d'allegato (`all3`), vedi *«Commi, capoversi, punti, allegati»*. Quando due commi hanno davvero lo stesso numero (es. due commi 2 nella legge stessa) il testo non si perde: l'id prende un suffisso deterministico (`/c-2`, `/c-2-2`) e il comma il flag `numerazioneAnomala = true`.
2. **Commi Impliciti (`commaImplicito`):**
   * Per le leggi storiche antecedenti al 2000 prive di commi numerati, il testo dell'articolo viene conservato in un comma implicito marcato con `commaImplicito = true`.
3. **Gestione Multi-Label Idempotente:**
   * L'assegnazione delle etichette specializzate (`:LeggeQualificata`, `:LeggeCostituzionale`, `:DecretoLegge`) avviene dopo la creazione del nodo base `(:Norma {id: $id})` tramite istruzioni `SET`, evitando `ConstraintError` su nodi precedentemente creati come stub.
4. **Decreti e loro ratifiche:**
   * Un decreto viene ratificato entro tre mesi da un decreto di ratifica che ne riproduce il testo. In archivio sono due norme distinte con lo stesso contenuto, e la stessa clausola di abrogazione compare quindi due volte: gli archi sono corretti in entrambi e puntano allo stesso bersaglio. Non è duplicazione del corpus, è il funzionamento dell'ordinamento.
5. **Id qualificati per collisione (`~`):**
   * Alcune norme portano un id con suffisso, es. `L-42-2010~17017141`. Sono atti distinti che collidevano sulla chiave naturale; vanno trattati come qualsiasi altra norma.
6. **Sotto-commi fusi:**
   * Le partizioni «1 bis», «1 ter», «1 quater» finiscono in un solo nodo `:Comma` insieme al comma 1. È la ragione per cui una clausola che abroga «il comma 7» può non trovare il comma corrispondente, e in quel caso non si marca nulla.
