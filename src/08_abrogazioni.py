"""
Archi di abrogazione: quali atti ne hanno abrogato un altro per intero.

Nel corpus ci sono 1.728 commi che dicono "e' abrogato" o "sono abrogati", ma
quasi nessuno e' leggibile meccanicamente senza rischio. La forma piu' comune
abroga una PARTE - "All'articolo 2 della Legge n.55/1994, il punto 8.0 e'
abrogato" - e leggerla come abrogazione dell'articolo 2 direbbe che una norma
viva e' morta. E' l'errore peggiore che questo archivio possa commettere: far
negare un diritto che esiste.

Si riconoscono percio' le sole forme che colpiscono un atto INTERO:

    "E' abrogata la Legge 27 ottobre 2004 n. 146"       (avanti)
    "La Legge n.146/2004 e' abrogata"                   (indietro)
    "Sono abrogate la Legge n.97/1989 e la Legge n.99/1991"  (plurale)

e si scarta tutto il resto: parti d'atto, decorrenze differite a date future,
clausole di salvezza. Restano 405 norme.

L'abrogazione di singoli articoli e commi si scrive a parte, piu' sotto: e' un
bersaglio diverso e va marcata sul nodo Articolo o Comma, non sulla Norma.

## La seconda fonte, indipendente dalla prima

L'archivio di Stato marca da se' gli atti caduti, premettendo "ABROGATO - " al
titolo: 125 norme. E' una fonte redazionale, non una lettura nostra, e i due
segnali si sovrappongono per 88 norme. Il titolo dice CHE un
atto e' caduto, i commi dicono DA CHI: si tengono entrambi, il flag `abrogata`
dall'unione e l'attribuzione `abrogataDa` dai soli commi. In tutto 424 norme.

## La ratifica e il decreto ratificato

Un decreto e la sua ratifica ("Ratifica Decreto Delegato 29 dicembre 2016
n.149") portano lo stesso testo, e l'atto che abroga la disciplina ne nomina di
solito uno solo. Il 17/09 erano 30 coppie su 527 con una sola delle due
abrogata, sempre la ratifica: DD-1-2018 abroga DD-12-2017, ratifica del
DD-149-2016, e il DD-149-2016 risultava in vigore accanto al decreto che lo
sostituisce. Ora chi abroga l'uno abroga anche l'altro: l'arco ABROGA verso il
gemello porta `perRatifica`, l'atto da cui la marcatura e' passata (ratifiche).

## Il livello parziale: dentro atti che restano vivi

Un articolo o un comma soppressi dentro una legge che per il resto vige sono il
caso piu' frequente, e il piu' insidioso: l'atto risulta in vigore, il testo del
passo si legge intero e sensato, e nulla in esso avverte che non vale piu'.
L'archivio conserva gli atti come furono pubblicati e non li riscrive - non e'
un testo consolidato - quindi l'unico segnale possibile viene dalle clausole.

Il bersaglio si risolve dal testo. Il primo tentativo si appoggiava all'arco
CITA_ARTICOLO gia' presente nel grafo, ma quello esiste per i riferimenti
puntuali e non per gli elenchi: "sono abrogati gli articoli 1, 3, 11, 12 e 13
della Legge n.97/1997" non produce un arco per ogni voce, e dipenderne costava
124 articoli su 173.

Cio' che l'arco garantiva lo garantiscono quattro controlli in fila: il tipo
dichiarato deve concordare col prefisso dell'id, l'atto deve risolvere a UNA
sola norma, il bersaglio non puo' essere posteriore alla fonte, e la partizione
nominata deve esistere davvero dentro quell'atto - se il testo dice "comma 7" e
l'articolo ne ha sei, il riferimento e' stato letto male.

Si marcano 172 articoli e 67 commi: 161 dedotti dalle clausole degli atti,
11 letti dal testo coordinato del Codice Penale (vedi da_testi_coordinati).
Lo stato del calcolo finisce su un nodo (:StatoVigenza): vedi
in_attesa_di_maturare(), perche' da quando le decorrenze si confrontano con
oggi questo indice invecchia da solo.

## La decorrenza differita non e' un rifiuto in blocco

Il primo filtro scartava OGNI clausola con un termine differito, futuro o
passato. Il timore era giusto - "e' abrogata la Legge n.26/1960 a partire dal
1 gennaio 2030" non autorizza a marcarla morta oggi - ma la risposta non era
scartare anche le date venute: il 1 gennaio 1983 e' passato da quarant'anni,
l'abrogazione ha avuto effetto, e tacerlo era anch'esso un errore.

Ora la data si confronta (decorrenza_non_maturata). Dove il termine non si
legge - "dal sessantesimo giorno", "dalla data di cui al comma 1", che da qui
non si vede - la clausola resta scartata: vale l'asimmetria, nel dubbio si
tace. Sono 25 clausole recuperate a livello d'atto e 6 a livello di articolo.

Una conseguenza va detta: il riconoscimento dipende ora dalla data di oggi, e
lo stesso testo produce archi diversi in anni diversi. E' corretto - la vigenza
e' una proprieta' del tempo, non del testo - ed e' un'altra ragione per
cancellare e riscrivere invece di accumulare.

## Cosa NON copre

  - le forme che il riconoscimento non sa leggere, 335 commi su 1.485 misurati
    sui JSON del parser (erano 360 prima del recupero delle decorrenze);
  - le partizioni sotto il comma: lettere, punti, capoversi, che il grafo non
    modella e che percio' non si possono marcare;
  - l'abrogazione TACITA, una legge posteriore incompatibile con una anteriore
    senza dirlo, che nessun metodo testuale puo' trovare.

## I commi ordinali: il muro non e' il riconoscimento, e' il parser

La famiglia piu' grande fra le clausole non lette - 116 casi - scrive il comma
in lettere: "il SECONDO ed il TERZO comma dell'art. 13", "l'articolo 43, SECONDO
comma". Riconoscerla e' facile e si e' provato a farlo: quattro espressioni per
l'ordine rovesciato delle parole (l'ordinale precede "comma", non lo segue) e
una tabella primo..decimo.

Ha prodotto ZERO copertura, ed e' stato tolto. Il motivo sta a monte: per le
leggi antiche il parser mette l'intero articolo in UN SOLO comma implicito
numerato "1" - sono 46.800 commi impliciti su 181.248 - quindi il "secondo
comma" dell'articolo 13 della L-22/1974 non esiste come nodo, e non c'e' nulla
da marcare. Misurato: su 16 riferimenti estratti, uno solo risolveva.

Serve prima che il parser divida i commi delle leggi antiche. Finche' non lo fa,
qualunque lavoro su questa famiglia e' sprecato, e vale la pena saperlo per non
rifarlo.

## Il pericolo non e' l'arco sbagliato, e' l'arco assente

La copertura e' del 2,9% delle norme,
e il 43,1% dei commi abroganti produce una marcatura. Un indice cosi' rado induce a leggere il
silenzio come conferma - "nessun arco, quindi e' in vigore" - e quel silenzio
non dimostra niente. Per questo l'informazione entra nel prompt come avviso
esclusivamente POSITIVO: la presenza dell'arco autorizza a dire "abrogata",
l'assenza non autorizza a dire "vigente".

## Dal 09/10: elenchi, forme del verbo, parti

Misurato sui commi del grafo, prima e dopo, con le stesse verifiche di
risoluzione: atti abrogati dai testi 451 -> 649, articoli 177 -> 343, commi
73 -> 84; delle clausole che abrogano qualcosa se ne leggevano il 44%, ora il
60%, piu' un 10% di clausole generiche che per natura non nominano bersagli.

  - gli ELENCHI dopo i due punti ("Sono abrogati: a) ...; b) ...") e il tipo
    al plurale ("i Decreti Reggenziali ... n.10 e ... n.8"): si leggeva la
    prima voce di 752 (espandi);
  - le altre forme del verbo - "viene abrogato", "si intendono abrogati",
    "sono integralmente abrogati" - e la negazione (_prepara);
  - le abbreviazioni "l'art. 4", "dell'art. 24", "gli artt." e il comma
    ordinale, "il 4° comma", "il secondo comma dell'articolo 6";
  - "abrogato e sostituito DAL PRESENTE DECRETO." e' un'abrogazione; "abrogato
    e cosi' sostituito:" una riscrittura, e prima non si distinguevano;
  - le PARTI che non sono nodi - una lettera, un punto, il comma di un
    articolo antico che e' un comma solo, un titolo, l'atto tranne un articolo
    - si annotano sull'articolo o sulla norma (partiAbrogate, con l'atto in
    partiAbrogateDa): 351 su 198 nodi. Non si marcano abrogati, perche' il
    resto vive.

Con l'occasione tre difetti che marcavano il bersaglio sbagliato: gli articoli
di un elenco andavano a OGNI atto nominato dopo (ora al primo), un riferimento
poteva scavalcare un altro atto fino agli estremi del successivo, e "ad
eccezione", "limitatamente" nella frase non fermavano le marcature d'articolo
(L-140-1985 art. 6 risultava abrogato per intero, ma ne resta l'ultimo comma).

Restano fuori 552 clausole: 240 non nominano l'atto nel comma (lo nomina
l'articolo o il comma prima), 166 lo nominano senza estremi ("Legge 15 aprile
1926", "Codice Penale"), 146 rinviano all'atto stesso ("del presente decreto").

    .venv/Scripts/python.exe src/08_abrogazioni.py           # solo misura
    .venv/Scripts/python.exe src/08_abrogazioni.py --scrivi  # scrive nel grafo
"""

import collections
import datetime
import json
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

# "decreto" nudo va per ultimo: l'alternanza sceglie il primo ramo che aggancia,
# e messo prima ruberebbe la corrispondenza a "decreto delegato". Gli atti lo
# usano spesso senza qualificarlo - "il Decreto 12 maggio 1999 n.59" - e
# misurato sul corpus 73 di questi 87 riferimenti risolvono a un solo atto D-.
# "legge costituzionale" e "legge qualificata" vanno prima di "legge" nuda, per la
# stessa ragione di "decreto": altrimenti l'alternanza si ferma a "legge" e il
# tipo si perde. Non era un dettaglio. "E' abrogata la Legge Costituzionale 25
# febbraio 2004 n.27" veniva letta come Legge ordinaria n.27, e appena la
# risoluzione ha cominciato a usare il tipo per scegliere fra i candidati ha
# marcato abrogata L-27-2004 invece di LC-27-2004: prima i due omonimi la
# rendevano "ambigua" e la scartavano, cosi' l'errore restava nascosto.
TIPO = (r"(legge\s+costituzionale|legge\s+qualificata|legge|decreto\s+delegato|"
        r"decreto\s*[-–]?\s*legge|decreto\s+reggenziale|regolamento|"
        r"decreto\s+consil\w+|decreto\s+consigl\w+|decreto)")
# La virgola fra l'anno e il numero e' comune quanto la sua assenza - "Legge 18
# luglio 1979, n.46" accanto a "Legge 27 ottobre 2004 n. 146" - e pretendere la
# sola forma senza virgola faceva perdere l'atto per intero.
# Il terzo ramo e' l'ordine rovesciato, numero prima della data: "la legge per
# le societa' n.45 del 21 dicembre 1942 e' abrogata". Sono 14 clausole che i
# primi due rami non vedevano affatto, perche' pretendono l'anno accanto al
# numero e qui in mezzo c'e' il giorno e il mese.
_MESI_RE = ("gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto"
            "|settembre|ottobre|novembre|dicembre")
RIF = (r"(?:n\.?\s*(\d+)\s*/\s*(\d{4})"
       r"|(\d{4})\s*,?\s*n\.?\s*(\d+)"
       r"|n\.?\s*(\d+)\s+del\s+\d{1,2}\s*[°º]?\s+(?:" + _MESI_RE + r")\s+(\d{4}))")


def estremi(gruppi):
    """(numero, anno) dal ramo di RIF che ha agganciato.

    I rami sono tre e ognuno mette numero e anno in posizioni diverse: tenere
    lo smistamento in un posto solo evita che aggiungendone un quarto si
    debbano ritrovare tutti i punti che li leggono.
    """
    if gruppi[0]:
        return int(gruppi[0]), int(gruppi[1])
    if gruppi[3]:
        return int(gruppi[3]), int(gruppi[2])
    return int(gruppi[4]), int(gruppi[5])


AVANTI = re.compile(
    rf"(?:è|e')\s+abrogat[ao]\s+(?:il|la|lo)?\s*{TIPO}[^;]{{0,60}}?{RIF}", re.I)
INDIETRO = re.compile(
    rf"\b(?:il|la)\s+{TIPO}[^;]{{0,60}}?{RIF}[^;]{{0,40}}?(?:è|e')\s+abrogat[ao]", re.I)

# Il plurale: "Sono abrogate la Legge 20 settembre 1989 n.97 e la Legge 25
# luglio 1991 n.99". Le due espressioni sopra sono al singolare e questa forma
# sfuggiva del tutto. Si prende la coda dopo "sono abrogati" e vi si cercano
# tutti gli atti nominati per esteso: ognuno resta poi da verificare per conto
# suo su tipo, unicita' e verso, quindi elencarne piu' d'uno non allenta nulla.
PLURALE = re.compile(r"sono\s+abrogat[ei]\b([^;]{0,240})", re.I)
UNO = re.compile(rf"\b{TIPO}[^;,]{{0,40}}?{RIF}", re.I)

# Nel plurale il bersaglio parziale non si annuncia con una parola sola: si
# scrive "Sono abrogate le DISPOSIZIONI della Legge n.78", "Sono abrogati il
# TITOLO I della Legge n.37", "i CAPI I, II e VII del Decreto n.122". La legge
# nominata sopravvive, e marcarla morta negherebbe diritti che esistono. Si
# guarda percio' il tratto che precede ogni atto elencato: se vi compare una
# parola di partizione, quell'atto e' colpito solo in parte e si scarta.
# Le due forme singolari non ne hanno bisogno - pretendono il tipo dell'atto
# subito dopo "e' abrogata la", dove una partizione non entrerebbe.
# "art." e "artt." vanno elencate a parte: gli atti abbreviano piu' spesso di
# quanto scrivano "articolo" per esteso, e cercare la sola forma lunga lasciava
# passare "Sono abrogati gli artt. 32, 33, 34 della Legge n.76/1976", che abroga
# tre articoli e non la legge.
PARTITIVO = re.compile(r"(disposizion|norm[ae]|titol[oi]|cap[oi]\b|capitol|sezion|"
                       r"parte|part[ie]\b|tabell|allegat|articol|comm[ai]|"
                       r"letter[ae]|punt[oi]|capovers|\bartt?\b|modificat)", re.I)
LOOKBACK = 45

# La clausola di esclusione rende PARZIALE un'abrogazione che si annuncia
# totale, e segue il bersaglio invece di precederlo: "E' abrogata la Legge
# n.126/2001 AD ESCLUSIONE DELL'ARTICOLO 6". L'articolo 6 resta vivo, e
# marcare la legge come caduta lo ucciderebbe insieme al resto.
# Si guarda percio' il tratto che SEGUE ogni atto agganciato, fermandosi al
# primo punto e virgola: in un elenco l'esclusione appartiene alla sola voce
# che la porta - "la Legge n.147; il Decreto n.62 ad esclusione dell'articolo
# 7" lascia intatta la prima e colpisce in parte la seconda.
# "eccetto" mancava accanto a "eccettuato": "E' abrogato il Decreto-Legge 18
# febbraio 2022 n.20 eccetto l'articolo 33" veniva letta come abrogazione piena,
# e l'articolo 33 - che resta in vigore - sarebbe stato dato per morto.
ESCLUSIONE = re.compile(r"(ad?\s+esclusione|ad?\s+eccezione|fatta\s+eccezione|"
                        r"eccezione\s+fatta|eccett(?:o\b|uat)|tranne\s+)", re.I)
LOOKAHEAD = 70


# "e' abrogato E COSI' SOSTITUITO: <nuovo testo>" non uccide l'atto: lo
# riscrive sul posto, e continua a esistere col contenuto nuovo. Diverso da
# "e' abrogato e sostituito dal presente Decreto", dove a sostituirlo e' un
# altro atto e il vecchio muore davvero.
# Si cerca la sola coda "e cosi' sostituito", perche' la parola "abrogato" cade
# PRIMA del punto in cui il riconoscimento finisce e non entra nella finestra.
RISCRITTURA = re.compile(r"\be\s+cos[iì]\s+sostituit", re.I)


# La limitazione e' l'esclusione detta al contrario: "sono abrogati gli artt. 1
# e 3 della Legge n.16/1990, LIMITATAMENTE ALLE PARTI che prevedono il
# censimento" (L-118-1991) toglie un pezzo dei due articoli, non gli articoli.
LIMITAZIONE = re.compile(r"(limitatamente|nell[ae]\s+part[ei]\b|per\s+la\s+parte|per\s+le\s+parti|"
                         r"relativamente\s+a|per\s+quanto\s+(?:riguarda|concerne|attiene)|"
                         r"nei\s+limiti)", re.I)


# Negli elenchi la partizione segue l'atto invece di precederlo: "Legge 26
# settembre 1980 n. 73, ARTT. 1, 2, 3, 4, 5 commi 1°, 2°" (L-15-1983) abroga
# degli articoli, non la legge.
PARTE_DOPO = re.compile(r"^\s*,?\s*(?:e\s+succ\w*\s+modific\w*\s*,?\s*)?(?:limitatamente\b|artt?\.|articol|comm[ai]\b|"
                        r"letter[ae]\b|punt[oi]\b|capitol|titol[oi]\b|capo\b|capi\b|sezion|allegat|tabell)", re.I)
# "in relazione al quale L'EFFETTO ABROGATIVO SI PRODUCE CON L'AVVIO dell'UPA"
# (L-48-2014): la decorrenza e' un evento, e da qui non si sa se e' avvenuto.
EVENTO_DOPO = re.compile(r"effetto\s+abrogativo|si\s+produce\s+con|a\s+seguito\s+dell?'?\s*"
                         r"(?:avvio|istituzione|operativit)", re.I)


def _escluso(testo, fine):
    """Dopo l'atto agganciato c'e' qualcosa che nega l'abrogazione piena?"""
    coda = testo[fine:fine + LOOKAHEAD].split(";")[0]
    return bool(ESCLUSIONE.search(coda) or RISCRITTURA.search(coda) or LIMITAZIONE.search(coda)
                or PARTE_DOPO.search(coda) or EVENTO_DOPO.search(testo[fine:fine + 2 * LOOKAHEAD]))


def _frase_limitata(testo, inizio, fine):
    """La frase che contiene la clausola restringe o eccettua qualcosa?

    Per articoli e commi si guarda la frase intera, fino al punto e virgola o
    al punto che la chiude: la limitazione puo' stare dopo l'atto ("della Legge
    n.16/1990, limitatamente alle parti...") e la clausola agganciata finisce
    prima. Costa qualche marcatura buona dove l'eccezione riguarda un'altra
    voce dell'elenco; nel dubbio si tace.
    """
    prima = max(testo.rfind(";", 0, inizio), testo.rfind(". ", 0, inizio))
    dopo = [i for i in (testo.find(";", fine), testo.find(". ", fine)) if i >= 0]
    frase = testo[prima + 1:min(dopo) if dopo else len(testo)]
    return bool(LIMITAZIONE.search(frase) or ESCLUSIONE.search(frase))

# ------------------------------------------------------------ dentro l'atto
#
# L'abrogazione PARZIALE - un articolo o un comma soppressi dentro una legge
# che per il resto vive - e' il caso piu' frequente di tutti, e qui il bersaglio
# non va indovinato: l'arco CITA_ARTICOLO esiste gia' nel grafo e lo indica.
# Resta da verificare che il numero scritto nel testo sia quello a cui l'arco
# punta, e che sotto non ci sia un altro piano di partizione.

# "L'articolo 8 della Legge n.146/2004 e' abrogato" - e NON "All'articolo 8 ...
# il punto 3 e' abrogato", che modifica dentro. Il \b davanti a l' esclude gia'
# "all'articolo" e "dell'articolo": fra le due l non c'e' confine di parola.
# "l'art. 4", "l'Art.9", "l'art. n. 7": gli atti abbreviano quanto scrivono per
# esteso, e 24 clausole si perdevano solo per questo.
_ART = r"(?:articol[oi]\s+|art\.\s*)(?:n\.\s*)?"
ARTICOLO = re.compile(rf"\bl'{_ART}(\d+[^\s;,]*)[^;]{{0,90}}?\b(?:è|e')\s+abrogat", re.I)
# Per gli atti interi avevo costruito le due direzioni, per gli articoli una
# sola: "e' abrogato l'articolo 1-bis del Decreto Delegato n.97/2025" - il
# verbo prima e il bersaglio dopo - non veniva letta affatto, ed e' una forma
# comune quanto l'altra. Qui il tratto che segue il numero va guardato lo
# stesso, perche' "e' abrogato l'articolo 27 dell'ALLEGATO A alla Legge
# n.188/2011" colpisce un articolo dell'allegato, che il grafo non modella.
ARTICOLO_AVANTI = re.compile(
    rf"(?:è|e')\s+abrogat[ao]\s+l'{_ART}(\d+[^\s;,]*)([^;]{{0,60}})", re.I)
# "Il comma 3 dell'articolo 3 della Legge n.92/2008 e' abrogato"
COMMA = re.compile(r"\bi[l]?\s+comm[ai]\s+([\d\s,ebisterquan]{1,40}?)\s+"
                   rf"dell'{_ART}(\d+[^\s,;]*)[^;]{{0,90}}?(?:è|e'|sono)\s+abrogat", re.I)
# ...e la stessa cosa col verbo davanti, che e' altrettanto comune.
COMMA_AVANTI = re.compile(r"(?:è|e'|sono)\s+abrogat[aeio]\s+i[l]?\s+comm[ai]\s+"
                          rf"([\d\s,ebisterquan]{{1,40}}?)\s+dell'{_ART}"
                          r"(\d+[^\s,;]*)([^;]{0,70})", re.I)
# "L'articolo 86, comma 2, della Legge n.92/2008 e' abrogato": stesso bersaglio
# dei due sopra - un comma - ma nominato in ordine inverso, prima l'articolo.
# Il numero di comma non puo' fermarsi prima di un'altra cifra. Il gruppo e'
# pigro e quello che segue accetta qualsiasi carattere, quindi in "l'articolo 5,
# comma 14 del Decreto-Legge n. 68/2020" si fermava a "1" e lasciava "4" al
# gruppo successivo: marcava abrogato il comma 1, che e' vivo, invece del 14.
# Il difetto era nascosto dall'ambiguita' di "n. 68/2020", che prima scartava
# il bersaglio: risolto il tipo, e' venuto allo scoperto.
ART_COMMA = re.compile(rf"\bl'{_ART}(\d+[^\s,;]*)\s*,\s*comm[ai]\s+"
                       r"([\d\s,ebisterquan]{1,30}?)(?!\d)\s*,?\s*([^;]{0,70}?)"
                       r"(?:è|e'|sono)\s+abrogat", re.I)
# Il comma ordinale: "e' abrogato il 4° comma dell'articolo 22", "il secondo
# comma dell'articolo 6 ... e' abrogato", "l'articolo 43, terzo comma, ...".
# 103 clausole scrivono cosi'. Il numero diventa una cifra e il bersaglio si
# risolve come gli altri commi: dove l'articolo e' un comma implicito solo -
# le leggi antiche - il comma non esiste come nodo e non si marca nulla.
# "L'ultimo comma" resta fuori: quale sia lo dice l'articolo, non il testo.
ORDINALI_COMMA = {"primo": "1", "secondo": "2", "terzo": "3", "quarto": "4", "quinto": "5",
                  "sesto": "6", "settimo": "7", "ottavo": "8", "nono": "9", "decimo": "10"}
_ORD = r"(?:(\d{1,2})\s*[°º]|(" + "|".join(ORDINALI_COMMA) + r"))"
COMMA_ORD = re.compile(rf"\bil\s+{_ORD}\s+comma\s+dell'{_ART}(\d+[^\s,;]*)"
                       r"[^;]{0,90}?(?:è|e')\s+abrogat", re.I)
COMMA_ORD_AVANTI = re.compile(rf"(?:è|e')\s+abrogat[o]\s+il\s+{_ORD}\s+comma\s+dell'{_ART}"
                              r"(\d+[^\s,;]*)([^;]{0,70})", re.I)
ART_COMMA_ORD = re.compile(rf"\bl'{_ART}(\d+[^\s,;]*)\s*,\s*{_ORD}\s+comma\s*,?"
                           r"([^;]{0,70}?)(?:è|e')\s+abrogat", re.I)
ART_COMMA_ORD_AVANTI = re.compile(rf"(?:è|e')\s+abrogat[o]\s+l'{_ART}(\d+[^\s,;]*)\s*,\s*"
                                  rf"{_ORD}\s+comma([^;]{{0,70}})", re.I)


def _ordinale(m, cifra, parola):
    return m.group(cifra) or ORDINALI_COMMA[m.group(parola).lower()]


ART_COMMA_AVANTI = re.compile(rf"(?:è|e'|sono)\s+abrogat[aeio]\s+l'{_ART}"
                              r"(\d+[^\s,;]*)\s*,\s*comm[ai]\s+"
                              r"([\d\s,ebisterquan]{1,30}?)(?!\d)\s*,?\s*([^;]{0,70})", re.I)

# Gli ELENCHI di articoli, che prima lasciavo fuori del tutto perche' fra
# "articoli" e la fine del tratto si raccoglievano cifre nude - date, numeri
# d'atto, capitoli di bilancio. Ora la lista e' delimitata da "del/della/dell'",
# come per i commi, e soprattutto ogni bersaglio deve superare DUE controlli
# sull'arco gia' presente nel grafo: il numero d'articolo dev'essere fra quelli
# elencati, e l'atto a cui l'arco punta dev'essere fra quelli nominati nel
# tratto. Con entrambi, raccogliere una cifra di troppo non produce un arco.
LISTA = r"([\d\s,ebisterquan]{1,60}?)"
ARTICOLI = re.compile(rf"sono\s+abrogat[ei]\s+(?:gli\s+)?(?:articoli|artt\.)\s+{LISTA}"
                      r"\s+(?:del|della|dell')([^;]{0,70})", re.I)
ARTICOLI_INDIETRO = re.compile(rf"\bgli\s+(?:articoli|artt\.)\s+{LISTA}"
                               r"\s+(?:del|della|dell')([^;]{0,70}?)"
                               r"\s+sono\s+abrogat[ei]", re.I)
NUMERO = re.compile(r"\b(\d+(?:\s*(?:bis|ter|quater))?)\b", re.I)

# Sotto l'articolo c'e' il comma, sotto il comma la lettera e il punto. Ogni
# volta che il testo scende di un piano, il bersaglio non e' piu' quello che si
# sta leggendo, e il riconoscimento deve fermarsi.
SOTTO_ARTICOLO = re.compile(r"(comm[ai]|letter[ae]|punt[oi]|capovers|numer[oi]|"
                            r"period[oi]|tabell|allegat|parte)", re.I)
SOTTO_COMMA = re.compile(r"(letter[ae]|punt[oi]|capovers|period[oi])", re.I)
# "l'articolo 58 dell'Allegato A alla Legge n.188/2011": non un livello sotto
# l'articolo ma un altro articolo, quello dell'allegato, che articoli.py
# numera "all-58".
IN_ALLEGATO = re.compile(r"\bdell'\s*allegat", re.I)


def _nell_allegato(tratto):
    """Se il tratto nomina l'allegato e nient'altro sotto l'articolo."""
    return bool(IN_ALLEGATO.search(tratto)) and all(
        s.lower().startswith("allegat") for s in SOTTO_ARTICOLO.findall(tratto))


def _con_allegato(numero, tratto):
    return f"all-{numero}" if IN_ALLEGATO.search(tratto) else numero
# "abrogato E SOSTITUITO dal seguente" non abroga: l'articolo resta, riscritto.
# Marcarlo morto nasconderebbe la disciplina vigente invece di rivelarla.
# Anche "abrogato e COSI' sostituito": "l'articolo 33 della Legge n.15/1983
# viene abrogato e cosi' sostituito: 1. I superstiti..." (L-157-2022) e' una
# riscrittura, e letto come abrogazione toglieva dal vigente l'articolo
# riscritto. Non lo e' invece "abrogato e sostituito DAL PRESENTE DECRETO.":
# il testo nuovo e' un altro atto, e il vecchio cade davvero (D-89-1979).
SOSTITUZIONE = re.compile(
    r"abrogat\w*\s+e\s+(?:cos[iì]\s+)?sostituit"
    r"(?!\w*\s+(?:dal|dalla)\s+present\w*\s+(?:decreto|legge|regolamento)\w*\s*(?:[.;]|$))", re.I)
assert SOSTITUZIONE.search("l'articolo 33 della Legge n.15 è abrogato e così sostituito: 1. I")
assert SOSTITUZIONE.search("L'articolo 3 della Legge n.55/1994 è abrogato e sostituito dal seguente.")
assert SOSTITUZIONE.search("L'articolo 1 del Decreto n.39 è abrogato e sostituito dal presente: “Art.1")
assert not SOSTITUZIONE.search("L'art. n. 7 del Decreto 17 febbraio 1977 n. 8 è abrogato e sostituito dal presente Decreto.")
# "abrogato DALL'ENTRATA IN VIGORE del presente decreto": un differimento che
# DIFFERITA non vede, perche' pretende una cifra dopo "dal".
DIFFERITA_EVENTO = re.compile(r"abrogat\w+\s+dall'entrata", re.I)
# Il divario fra "articolo N" e "e' abrogato" non deve scavalcare una frase.
# Misurato: in "...della Legge n.40/2014 e successive modifiche. 3 bis. E'
# abrogato..." l'espressione agganciava un "e' abrogato" che apparteneva alla
# frase seguente. Il punto di "n. 165" non e' un confine, quello prima di una
# maiuscola o di un capoverso numerato si'.
SPEZZA = re.compile(r"\.\s+(?:[A-ZÈÉ]|\d+\s*(?:bis|ter|quater)?\s*\.)")


def _fermo(testo):
    """Vale per ogni livello: qui non si abroga, si differisce o si riscrive."""
    return bool(decorrenza_non_maturata(testo) or _salvezza_blocca(testo)
                or SOSTITUZIONE.search(testo) or DIFFERITA_EVENTO.search(testo))


def articoli_abrogati(testo):
    """I numeri d'articolo colpiti per intero, ognuno con gli atti nominati
    accanto. Quasi sempre vuoto."""
    testo = _prepara(testo)
    if _fermo(testo):
        return {}
    fuori = {}
    for m in ARTICOLO.finditer(testo):
        if _frase_limitata(testo, m.start(), m.end()) or _spezzato(m.group(0)) or (SOTTO_ARTICOLO.search(m.group(0))
                                         and not _nell_allegato(m.group(0))):
            continue
        fuori.setdefault(_con_allegato(m.group(1).strip(".,"), m.group(0)), set()).update(
            atti_con_tipo(_primo_atto(testo[m.end(1):m.end()])))
    for m in ARTICOLO_AVANTI.finditer(testo):
        # qui il verbo precede: il tratto da controllare e' quello DOPO il
        # numero, dove si annidano "dell'Allegato A" e ", comma 2,".
        if _frase_limitata(testo, m.start(), m.end()) or (
                SOTTO_ARTICOLO.search(m.group(2)) and not _nell_allegato(m.group(2))):
            continue
        fuori.setdefault(_con_allegato(m.group(1).strip(".,"), m.group(2)), set()).update(
            atti_con_tipo(_primo_atto(m.group(2))))
    # gli ELENCHI: la lista dei numeri sta fra "articoli" e "del/della", dove
    # date e importi non entrano, e l'atto sta nel tratto che segue.
    for espressione in (ARTICOLI, ARTICOLI_INDIETRO):
        for m in espressione.finditer(testo):
            if SOTTO_ARTICOLO.search(m.group(2)) or _frase_limitata(testo, m.start(), m.end()):
                continue
            atti = atti_con_tipo(_primo_atto(m.group(2)))
            for n in NUMERO.finditer(m.group(1)):
                fuori.setdefault(n.group(1), set()).update(atti)
    return fuori


def commi_abrogati(testo):
    """Le coppie (numero di comma, numero d'articolo) colpite per intero.

    Non si legge il plurale con elenchi di ARTICOLI - "sono abrogati gli
    articoli 4 e 5" - perche' li' si raccoglierebbero cifre nude e nel tratto
    che segue di cifre ce n'e' ovunque: date, numeri d'atto, capitoli di
    bilancio. Misurato, produceva un articolo 96 da "gli articoli 3, 7 e 8 del
    Decreto n.121/2001" e un articolo 38 da "600.000,00 sul capitolo 1-3-2409".
    Nemmeno gli intervalli - "gli articoli da 9 a 21" - sarebbero leggibili.
    Qui invece i numeri di comma stanno in un gruppo delimitato, fra "comma" e
    "dell'articolo", dove non entrano date ne' importi.
    """
    testo = _prepara(testo)
    if _fermo(testo):
        return []
    fuori = []
    # Quattro forme per lo stesso bersaglio, che cambiano solo l'ordine delle
    # parole: il comma prima o dopo il verbo, l'articolo prima o dopo il comma.
    #   0: il numero di comma   1: il numero d'articolo   2: dove cercare l'atto
    forme = [(COMMA, 1, 2, 0), (COMMA_AVANTI, 1, 2, 3),
             (ART_COMMA, 2, 1, 3), (ART_COMMA_AVANTI, 2, 1, 3)]
    for espressione, gc, ga, gatto in forme:
        for m in espressione.finditer(testo):
            if (SOTTO_COMMA.search(m.group(0)) or _spezzato(m.group(0))
                    or _frase_limitata(testo, m.start(), m.end())):
                continue
            articolo = _con_allegato(m.group(ga).strip(".,"), m.group(gatto))
            # l'atto e' il primo nominato dopo il numero d'articolo
            atti = atti_con_tipo(_primo_atto(testo[m.end(ga):m.end()]))
            for n in NUMERO.finditer(m.group(gc)):
                if (n.group(1), articolo, atti) not in fuori:
                    fuori.append((n.group(1), articolo, atti))
    # il comma ordinale: (cifra, parola) del numero, gruppo dell'articolo
    for espressione, cifra, parola, ga in ((COMMA_ORD, 1, 2, 3), (COMMA_ORD_AVANTI, 1, 2, 3),
                                           (ART_COMMA_ORD, 2, 3, 1), (ART_COMMA_ORD_AVANTI, 2, 3, 1)):
        for m in espressione.finditer(testo):
            if (SOTTO_COMMA.search(m.group(0)) or _spezzato(m.group(0))
                    or _frase_limitata(testo, m.start(), m.end())):
                continue
            articolo = _con_allegato(m.group(ga).strip(".,"), testo[m.end(ga):m.end()])
            atti = atti_con_tipo(_primo_atto(testo[m.end(ga):m.end()]))
            voce = (_ordinale(m, cifra, parola), articolo, atti)
            if voce not in fuori:
                fuori.append(voce)
    return fuori


# ------------------------------------------------- le parti che non sono nodi
#
# Piu' di un terzo delle clausole che abrogano qualcosa di preciso non colpisce
# un nodo del grafo: "la lettera d) del comma 1 dell'articolo 3", "il secondo
# comma dell'art. 13" di una legge antica, dove l'articolo e' un comma solo,
# "gli artt. 1 e 3 ... limitatamente alle parti che prevedono il censimento",
# "il Titolo II della Legge...". Fino al 09/10 non lasciavano traccia, e
# l'articolo risultava intero e vivo.
#
# Non si possono marcare abrogati - l'articolo vive, ne e' caduto un pezzo -
# ma si possono annotare: la parte abrogata, con le parole della clausola e
# l'atto che la abroga, sull'articolo se la clausola ne nomina uno, sulla
# norma se nomina una partizione piu' grande. L'agente legge l'annotazione e
# dice che quel pezzo non vale piu', senza dichiarare morto il resto.
#
# Le guardie sono quelle delle abrogazioni piene, piu' una: la clausola deve
# nominare UN atto solo. Un elenco che mescola atti diversi non si attribuisce.
PARTE_SOTTO = re.compile(r"\b(letter[ae]|punt[oi]|capovers\w*|period[oi]|parol[ae]|alinea|"
                         r"comm[ai]|titol[oi]|capo|capi|capitol[oi]|sezion[ei]|tabell[ae]|"
                         r"allegat[oi]|parte|parti|voce|voci)\b", re.I)
GENERICA = re.compile(r"\b(?:tutte|ogni|qualsiasi|qualunque)\s+(?:le\s+)?(?:altre\s+)?"
                      r"(?:precedenti\s+)?(?:norm|disposizion)|in\s+contrasto|incompatibil", re.I)
VERBO = re.compile(r"(?:è|e'|sono)\s+abrogat", re.I)
RIF_ARTICOLO = re.compile(r"\bart(?:icol[oi]|t?\.)\s*(?:n\.\s*)?(\d+(?:\s*-?\s*(?:" + "|".join(
    ("bis", "ter", "quater", "quinquies", "sexies", "septies", "octies")) + r"))?)\b", re.I)
_FINE_CLAUSOLA = re.compile(r";|\.\s+(?=[A-ZÈ])")
# "e' abrogato il punto 8) ... ED E' SOSTITUITO dal seguente": riscritto, non tolto.
PARTE_RISCRITTA = re.compile(r"\bed?\s+(?:è|e'|sono)\s+(?:cos[iì]\s+)?sostituit", re.I)
# L'atto nominato come fondamento non e' quello che perde la parte: "e'
# abrogato il Regolamento ... AI SENSI DEL Decreto n.46/1999" (R-2-2020).
ATTO_COME_BASE = re.compile(r"(?:ai\s+sensi|in\s+attuazione|in\s+esecuzione)\s+del(?:la|l')?\s*" + TIPO, re.I)
# "sono abrogati, DALLA DATA DELLA piena operativita' dell'Ufficio...": la
# decorrenza e' un evento, e da qui non si sa se e' avvenuto.
DECORRENZA_EVENTO = re.compile(r"dalla\s+data\s+(?:della|del|di)\s+(?!entrata\s+in\s+vigore\s+"
                               r"del(?:la)?\s+present)", re.I)
DESCRIZIONE_MAX = 320


def _clausole(testo):
    """Il comma diviso dove finisce una clausola: punto e virgola, o punto
    seguito da maiuscola. "n. 25" e "art. 4" non dividono."""
    return [c.strip() for c in _FINE_CLAUSOLA.split(testo) if c.strip()]


def numero_articolo(numero):
    """"13 bis" e "13bis" come il grafo li numera: "13-bis"."""
    return re.sub(r"\s*-?\s*(?=[a-z])", "-", numero.strip().lower(), count=1)


def parti_abrogate(testo):
    """Le parti abrogate che non sono un nodo: [{descrizione, articolo, atti}].

    `articolo` e' il numero dell'articolo se la clausola ne nomina uno solo
    (fuori dagli allegati), altrimenti None e la parte va sulla norma.
    """
    fuori = []
    for c in _clausole(_prepara(testo)):
        if not VERBO.search(c) or not PARTE_SOTTO.search(c) and not (
                LIMITAZIONE.search(c) or ESCLUSIONE.search(c)):
            continue
        if (GENERICA.search(c) or decorrenza_non_maturata(c) or _salvezza_blocca(c)
                or SOSTITUZIONE.search(c) or RISCRITTURA.search(c) or DIFFERITA_EVENTO.search(c)
                or PARTE_RISCRITTA.search(c) or ATTO_COME_BASE.search(c) or DECORRENZA_EVENTO.search(c)):
            continue
        # cio' che si legge come abrogazione piena non e' una parte
        if bersagli(c) or any(articoli_abrogati(c).values()) or any(a for _, _, a in commi_abrogati(c)):
            continue
        atti = atti_con_tipo(c)
        if len({(n, a) for n, a, _ in atti}) != 1:
            continue
        # l'articolo nominato DOPO un'eccezione e' quello che sopravvive: "e'
        # abrogata la Legge n.126/2001 ad esclusione dell'articolo 6"
        eccezione = ESCLUSIONE.search(c)
        confine = eccezione.start() if eccezione else len(c)
        articoli = {numero_articolo(m.group(1)) for m in RIF_ARTICOLO.finditer(c) if m.start() < confine}
        # "gli artt. 1 e 3": piu' articoli, la parte va sulla norma
        plurale = re.search(r"\b(?:artt\.|articoli)\s", c[:confine], re.I)
        articolo = (next(iter(articoli)) if len(articoli) == 1 and not plurale
                    and not IN_ALLEGATO.search(c) else None)
        fuori.append({"descrizione": c[:DESCRIZIONE_MAX], "articolo": articolo, "atti": atti})
    return fuori


# ------------------------------------------------------------- gli elenchi
#
# "Sono abrogati: a) la Legge n.82/1994; b) l'articolo 2 della Legge
# n.112/1994; c) la Sezione II del Capo I del Decreto n.162/2021". Il verbo
# compare una volta sola, le voci stanno dopo i due punti separate da punto e
# virgola, e ogni espressione si fermava al primo: 752 voci in 129 elenchi,
# di cui si leggeva la prima. Ogni voce diventa la frase che sarebbe se fosse
# scritta da sola - "e' abrogato" + voce - con davanti cio' che precede il
# verbo, cosi' una decorrenza ("dal 1° gennaio 2030 sono abrogati:") vale per
# tutte. Poi la leggono le espressioni di sempre, con le guardie di sempre.
ELENCO = re.compile(r"\b(?:è|e'|sono)\s+abrogat[aeio]\s*(?:i\s+seguenti|le\s+seguenti|gli\s+atti\s+seguenti"
                    r"|i\s+seguenti\s+atti)?[^:;.]{0,40}:", re.I)
_ENUMERATORE = re.compile(r"^\s*(?:[-–•·]|\(?[a-z]{1,2}\)|\d{1,2}\))\s*", re.I)
# Il tipo al plurale: "sono abrogati i Decreti Reggenziali 20 gennaio 1997 n.10
# e 16 gennaio 2001 n.8", "le leggi 1 dicembre 1967, n. 50, 1 dicembre 1967, n. 51".
PLURALI = {"leggi": "la Legge", "decreti reggenziali": "il Decreto Reggenziale",
           "decreti delegati": "il Decreto Delegato", "decreti consiliari": "il Decreto Consiliare",
           "decreti legge": "il Decreto Legge", "decreti": "il Decreto", "regolamenti": "il Regolamento"}
TIPO_PLURALE = re.compile(r"\bsono\s+abrogat[ei]\s+(?:i|le|gli)\s+(leggi|decreti\s+reggenziali|decreti\s+delegati|"
                          r"decreti\s+consiliari|decreti\s*[-–]?\s*legge|decreti|regolamenti)\b([^;]{0,300})", re.I)
_VOCE_DATA = re.compile(r"(\d{1,2}\s*[°º]?\s+(?:" + _MESI_RE + r")\s+\d{4})\s*,?\s*(n\.?\s*\d+)"
                        r"|(?:^|,|\be(?:d)?\b)\s*(n\.?\s*\d+)(?!\s*/)\b", re.I)


def espandi(testo):
    """Il comma e, dopo, ogni voce dei suoi elenchi scritta come frase sua."""
    t = _prepara(testo)
    fuori = [testo]
    for m in ELENCO.finditer(t):
        testa = t[max(0, t.rfind(".", 0, m.start()) + 1):m.start()]
        if SOSTITUZIONE.search(t[m.start():m.end() + 30]) or RISCRITTURA.search(t[m.start():m.end() + 30]):
            continue
        for voce in t[m.end():].split(";"):
            voce = _ENUMERATORE.sub("", voce.strip())
            if not voce:
                continue
            plurale = re.match(r"(?:i|le|gli)\s", voce, re.I)
            fuori.append(f"{testa} {'sono abrogati' if plurale else 'è abrogato'} {voce}")
    for m in TIPO_PLURALE.finditer(t):
        testa = t[max(0, t.rfind(".", 0, m.start()) + 1):m.start()]
        singolare = PLURALI[re.sub(r"\s*[-–]\s*|\s+", " ", m.group(1).lower())]
        coda = re.split(r"\b(?:legge|decreto|regolamento)\b", m.group(2), maxsplit=1, flags=re.I)[0]
        voci = list(_VOCE_DATA.finditer(coda))
        # cio' che segue l'ultima voce vale per tutte, se la frase finisce li':
        # "le leggi n.50, n.51 e n.52, LE QUALI CONTINUERANNO TUTTAVIA AD
        # APPLICARSI ai rapporti in corso". Se dopo viene un altro atto no.
        resto = ""
        if voci and coda == m.group(2):
            fine = t.find(". ", m.end())
            resto = coda[voci[-1].end():] + t[m.end():fine if fine >= 0 else len(t)]
        data = None
        for v in voci:
            if v.group(1):
                data, numero = v.group(1), v.group(2)
            elif data:
                numero = v.group(3)
            else:
                continue
            fuori.append(f"{testa} è abrogato {singolare} {data} {numero}{resto}.")
    return fuori


PROVE_ELENCHI = [
    ("Sono abrogati: a) la Legge 20 settembre 1994 n. 82; b) il Decreto 4 maggio 1990 n.5.",
     [" è abrogato la Legge 20 settembre 1994 n. 82", " è abrogato il Decreto 4 maggio 1990 n.5."]),
    ("A far data dal 1° gennaio 2030 sono abrogati: - la Legge n.5/1990",
     ["A far data dal 1° gennaio 2030  è abrogato la Legge n.5/1990"]),
    ("Sono abrogati i Decreti 27 novembre 1973 n. 41 e n. 43 nonchè il decreto 29 gennaio 1974 n. 6.",
     [" è abrogato il Decreto 27 novembre 1973 n. 41.", " è abrogato il Decreto 27 novembre 1973 n. 43."]),
    ("Gli articoli 17 e 18 sono abrogati e sostituiti coi seguenti: 17). Le contravvenzioni", []),
]


PROVE_VOCI = [
    ("Sono espressamente abrogati: a) il Decreto Delegato 9 dicembre 2015 n. 179; b) la Legge "
     "20 settembre 1994 n. 82 e successive modifiche; c) l'articolo 37 della Legge n. 188/2011.", [82, 179]),
    ("Sono abrogati: - la Legge 13 giugno 1990 n.68 ad esclusione del suo articolo 4; - la Legge "
     "29 settembre 2014 n.147.", [147]),
    ("A decorrere dal 1° gennaio 2099 sono abrogati: - la Legge 29 settembre 2014 n.147.", []),
    ("Abrogazione delle norme preesistenti. Sono abrogate: - Legge 26 settembre 1980 n. 73, artt. 1, 2, 3; "
     "- Legge 2 luglio 1969 n. 38.", [38]),
    ("In particolare sono abrogati: - Decreto Delegato 25 giugno 2009 n. 91 in relazione al quale "
     "l'effetto abrogativo si produce con l'avvio dell'UPA; - Decreto Delegato 21 settembre 2009 n. 129.",
     [129]),
    ("Sono abrogati i Decreti Reggenziali 20 gennaio 1997 n. 10 e 16 gennaio 2001 n. 8.", [8, 10]),
    ("Sono abrogate le leggi 1 dicembre 1967, n. 50, 1 dicembre 1967, n. 51, e 1 dicembre 1967, n. 52, "
     "le quali continueranno tuttavia ad applicarsi ai rapporti in corso.", []),
]


def _prova_elenchi():
    return [(t, str(atteso), str(espandi(t)[1:])) for t, atteso in PROVE_ELENCHI]


PROVE_PARTI = [
    # (testo, [(articolo, numero dell'atto)])
    ("La lettera d), comma 1, dell'articolo 3 del Decreto Delegato n.101/2019 è abrogata.", [("3", 101)]),
    ("Il punto 3) della tabella G di cui all'art. 5 del Decreto 16 giugno 1976 n. 30 è abrogato.",
     [("5", 30)]),
    ("Vengono abrogati gli artt. 1 e 3 della Legge 26 gennaio 1990, n.16, limitatamente alle parti "
     "che prevedono il censimento.", [(None, 16)]),
    ("L'articolo 6 della Legge 13 novembre 1985, n. 140 è abrogato, ad eccezione dell'ultimo comma.",
     [("6", 140)]),
    ("Sono abrogati il Titolo I della Legge 30 giugno 1964 n.37.", [(None, 37)]),
    ("È abrogata la Legge 10 dicembre 2001 n. 126 ad esclusione dell'articolo 6.", [(None, 126)]),
    # le abrogazioni piene restano piene, non diventano parti
    ("Il comma 3 dell'articolo 3 della Legge n.92/2008 è abrogato.", []),
    ("È abrogato l'articolo 8 della Legge n.146/2004.", []),
    # generiche, riscritture e atti diversi nella stessa clausola: niente
    ("Sono abrogate tutte le disposizioni della Legge 26 luglio 1989 n.78 in contrasto.", []),
    ("La lettera b) dell'articolo 2 della Legge n.55/1994 è abrogata e così sostituita: “b) x”.", []),
    ("Sono abrogati la lettera a) dell'articolo 2 della Legge n.5/1990 e il comma 3 "
     "dell'articolo 4 del Decreto n.7/1991.", []),
    ("E' abrogato il punto 8) al comma secondo dell'art.31 del Decreto 26 aprile 1995, n.56, "
     "ed è sostituito dal seguente: “8) x”.", []),
    ("E' abrogato il “Regolamento per le revisioni dei veicoli, ai sensi del Decreto Reggenziale "
     "21 aprile 1999 n.46”, approvato dal Congresso di Stato.", []),
    ("Sono abrogati, dalla data della piena operatività dell'Ufficio Marchi, gli articoli 5 "
     "lettera b) della Legge 25 gennaio 1991 n.8.", []),
]


def _prova_parti():
    esiti = []
    for t, atteso in PROVE_PARTI:
        letto = [(p["articolo"], next(iter(p["atti"]))[0]) for p in parti_abrogate(t)]
        esiti.append((t, str(atteso), str(letto)))
    return esiti


# Il tipo dichiarato nel testo, contro il prefisso dell'id del bersaglio.
# Si confronta col prefisso e non con Norma.tipo, che e' scritto a mano e pieno
# di refusi - "Decreto Delagato", "Decreto Delega5to", "Decreto Conisliare".
# Oggi questo controllo non respinge nulla (83 coppie su 83 concordano): serve
# a impedire che, crescendo l'archivio, "Legge n.88/2003" si agganci a un
# decreto con lo stesso numero e lo stesso anno.
PREFISSO = {"legge": {"L"}, "legge costituzionale": {"LC"},
            "legge qualificata": {"LQ"}, "decreto delegato": {"DD"},
            "decreto legge": {"DL", "EC"}, "decreto reggenziale": {"D"},
            "regolamento": {"R"}, "decreto consiliare": {"DC", "DD"},
            "decreto": {"D", "DR"}}


def atto_del_tipo(ids, tipo):
    """Fra le norme con quel numero e quell'anno, quella del tipo dichiarato.

    Restituisce (motivo, id): motivo e' None se la scelta e' univoca, altrimenti
    "assente", "ambiguo" o "tipo".

    La risoluzione cercava per numero e anno e pretendeva UN risultato, poi
    controllava il tipo. Ma ogni tipo d'atto ha la propria numerazione:
    "Decreto Delegato 24 gennaio 2024 n.11" collide con la Legge, il
    Decreto-Legge e il Regolamento n.11 del 2024, e il bersaglio veniva
    scartato come ambiguo prima ancora di guardare il tipo che lo avrebbe
    distinto. Misurato: 104 scarti a livello d'atto e 122 a livello
    d'articolo, e fra le 37 norme abrogate senza atto abrogante 18 lo erano
    solo per questo. Il tipo dichiarato deve SCEGLIERE fra i candidati, non
    soltanto respingere l'unico rimasto.
    """
    attesi = PREFISSO.get(tipo)
    compatibili = [i for i in ids if not attesi or i.split("-")[0] in attesi]
    if len(compatibili) == 1:
        return None, compatibili[0]
    if compatibili:
        return "ambiguo", None
    return ("tipo" if ids else "assente"), None


# Le prove girano all'import, come in 02_parse.py: una risoluzione che sbaglia
# qui marca abrogata la norma sbagliata.
assert atto_del_tipo(["DD-11-2024", "L-11-2024", "R-11-2024"], "decreto delegato") == (None, "DD-11-2024")
assert atto_del_tipo(["D-2-1990", "DD-2-1990"], "decreto") == (None, "D-2-1990")
assert atto_del_tipo(["DD-11-2024", "DD-11-2024~17170306"], "decreto delegato")[0] == "ambiguo"
assert atto_del_tipo(["L-11-2024"], "decreto delegato")[0] == "tipo"
assert atto_del_tipo([], "legge")[0] == "assente"

# Se compare una partizione, il bersaglio e' quella e non l'atto.
PARTE = re.compile(r"(?:articol|comm[ai]|punt[oi]|letter[ae]|capovers|allegat)", re.I)
# "Con l'entrata in vigore della presente legge" NON e' un differimento: e' la
# decorrenza ordinaria dell'atto che abroga. Lo e' una data esplicita.
# "Dalla data di cui al comma 1 e' abrogato il Regolamento..." e' un
# differimento come gli altri, e prima non veniva visto perche' DIFFERITA
# pretende "a decorrere" o una cifra dopo "dal". Il termine sta in un comma che
# da qui non si legge, quindi resta scartato: in un decreto del 2025 quel comma
# puo' fissare una data ancora da venire.
DIFFERITA = re.compile(r"(a\s+decorrere\s+dal|con\s+decorrenza\s+dal\s+\d|"
                       r"con\s+efficacia\s+dal|a\s+far\s+data|a\s+partire\s+dal|"
                       r"abrogat\w+\s+dal\s+\d|"
                       r"dalla\s+data\s+di\s+cui\s+al\s+comma)", re.I)

MESI = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5,
        "giugno": 6, "luglio": 7, "agosto": 8, "settembre": 9, "ottobre": 10,
        "novembre": 11, "dicembre": 12}
_DECORRE = (r"(?:a\s+decorrere\s+dal|con\s+decorrenza\s+dal|con\s+efficacia\s+dal"
            r"|a\s+far\s+data\s+dal|a\s+partire\s+dal|abrogat\w+\s+dal)")
DECORRENZA_DATA = re.compile(
    _DECORRE + r"\s*(\d{1,2})[°º]?\s+(" + "|".join(MESI) + r")\s+(\d{4})", re.I)
# La data non e' completa ma l'anno basta a dire se il termine e' passato.
# Il tratto deve fermarsi PRIMA che compaia un atto: "a decorrere dalla stessa
# data e' abrogato il Decreto 27 dicembre 1985 n.165" non dichiara il 1985 come
# decorrenza, quello e' l'anno del bersaglio, e leggerlo come termine faceva
# tornare il conto per puro caso.
DECORRENZA_ANNO = re.compile(
    _DECORRE + r"(?:(?!legge|decreto|regolamento)[^.;]){0,24}?\b(\d{4})\b", re.I)
# "a decorrere dalla stessa data", "dalla medesima data": il termine e' quello
# appena enunciato nello stesso comma, cioe' la decorrenza ordinaria dell'atto
# che abroga - e quell'atto e' pubblicato, sta in archivio, quindi la data e'
# venuta e l'abrogazione ha avuto effetto. Sono i decreti tariffari, che si
# sostituiscono l'uno all'altro con questa formula: 21 clausole.
#
# "dalla data di cui al comma 1" NON entra qui, pur essendo anch'esso un rinvio
# interno: e' un rimando in avanti a un comma che questa funzione non vede, e
# in un decreto del 2025 quel comma puo' fissare un termine ancora da venire.
# Costa tre clausole e toglie tre marcature possibilmente false. Vale la regola
# asimmetrica: nel dubbio si tace.
DECORRENZA_INTERNA = re.compile(
    r"(?:a\s+decorrere|con\s+decorrenza|con\s+efficacia|a\s+partire)\s+"
    r"dall[ao]?\s*(?:stessa|medesima)\s+data", re.I)


DATA_TOLLERANZA_GIORNI = 31


def data_discorde(testo, numero, anno, data_nodo):
    """Se la clausola cita per quell'atto una data lontana piu' di un mese dal nodo.

    La risoluzione guarda numero, anno e tipo, mai il giorno. Di solito basta,
    ma "E' abrogato il Regolamento 22 agosto 2025 n.15" risolveva verso il
    Regolamento del 30 settembre 2025 n.15, che parla di controllo di
    legittimita' mentre la clausola sta in un decreto sull'ICEE: un altro atto.

    L'uguaglianza stretta pero' sarebbe sbagliata. Misurato sui 425 archi gia'
    scritti, 4 hanno la data discorde di 1, 6, 10 e 27 giorni, e sono tutti
    corretti: refusi ("29 settembre" per il 19) e date di firma che non
    coincidono con quelle d'archivio. Un mese di tolleranza li tiene e scarta
    il caso sbagliato (39 giorni). La soglia poggia su pochi casi, e se ne
    comparissero altri vicini al confine va rivista, non ritoccata alla cieca.
    """
    if not data_nodo:
        return False
    try:
        nodo = datetime.date.fromisoformat(str(data_nodo)[:10])
    except ValueError:
        return False
    riferimento = (r"(\d{1,2})\s*[°º]?\s+(" + "|".join(MESI) + r")\s+(\d{4})\s*,?\s*n\.?\s*"
                   + str(numero) + r"\b")
    for m in re.finditer(riferimento, testo, re.I):
        if int(m.group(3)) != anno:
            continue
        try:
            citata = datetime.date(anno, MESI[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            return False
        return abs((citata - nodo).days) > DATA_TOLLERANZA_GIORNI
    return False


assert data_discorde("È abrogato il Regolamento 22 agosto 2025 n.15.", 15, 2025, "2025-09-30")
assert not data_discorde("Sono abrogati: - la Legge 29 settembre 2014 n. 147;", 147, 2014, "2014-09-19")
assert not data_discorde("È abrogato il Decreto Delegato 7 gennaio 2019 n.1.", 1, 2019, "2019-01-07")
assert not data_discorde("È abrogato il Decreto Delegato n.1/2019.", 1, 2019, "2019-01-07")
assert not data_discorde("È abrogato il Regolamento 22 agosto 2025 n.15.", 15, 2025, None)
assert data_discorde("È abrogata la Legge 1° marzo 2010 n.42.", 42, 2010, "2010-06-01")


def decorrenza_non_maturata(testo, oggi=None):
    """Se la clausola differisce l'abrogazione a un termine NON ancora venuto.

    Il primo filtro scartava ogni decorrenza differita, futura o passata, e
    questo costava 43 abrogazioni piene: "E' abrogata, a decorrere dal 1°
    gennaio 1985, la Legge n.12/1943" differisce a una data che e' passata da
    quarant'anni, quindi l'abrogazione ha avuto effetto e va detta.

    La data non si indovina: dove non si legge, la clausola resta scartata.
    Marcare morta una legge il cui termine non e' ancora venuto e' l'errore
    che questo archivio non puo' permettersi, e l'asimmetria vale anche qui -
    nel dubbio si tace.

    Dipende dalla data di oggi, e questo e' corretto: la vigenza e' una
    proprieta' del tempo, non del testo. Rieseguito l'anno prossimo, lo script
    marchera' cio' che nel frattempo e' maturato.
    """
    if not DIFFERITA.search(testo):
        return False
    oggi = oggi or datetime.date.today()
    m = DECORRENZA_DATA.search(testo)
    if m:
        try:
            quando = datetime.date(int(m.group(3)), MESI[m.group(2).lower()],
                                   int(m.group(1)))
        except ValueError:
            return True
        return quando > oggi
    if DECORRENZA_INTERNA.search(testo):
        return False
    m = DECORRENZA_ANNO.search(testo)
    if m:
        # Solo l'anno: si e' maturato se l'anno e' finito, cosi' un termine
        # dentro l'anno corrente non viene dato per venuto.
        return int(m.group(1)) >= oggi.year
    return True                       # differita, ma il termine non si legge
# "fatti salvi gli effetti prodotti" tiene in vita una parte dell'atto.
# Non tutte le clausole di salvezza impediscono la marcatura, e trattarle allo
# stesso modo era l'errore piu' costoso del riconoscimento: da solo teneva
# fuori 117 abrogazioni piene.
#
#   "E' abrogato il Decreto Delegato n.199/2024. SONO FATTI SALVI GLI ATTI E
#    GLI EFFETTI conformemente posti in essere."
#
# Qui il decreto e' morto, e restano validi soltanto gli atti gia' compiuti
# sotto la sua vigenza: la marcatura e' corretta. Misurato sul corpus, e' la
# forma dominante - "fatti salvi gli atti e gli effetti" 86 volte, "gli effetti
# ed atti" 33, "gli effetti e gli" 25, "gli effetti prodotti" 24.
#
# Blocca invece la salvezza che tiene in vita una DISPOSIZIONE - "fatto salvo
# quanto previsto all'articolo #" - perche' li' una parte dell'atto sopravvive
# davvero. Sono una ventina di casi.
SALVEZZA = re.compile(r"(fatt[oi]\s+salv[oi]|fatt[ae]\s+salv[ae]|salvo\s+quanto|"
                      r"salv[oi]\s+gli\s+effetti|continu(?:an?o?|eranno|er[aà])\s+(?:tuttavia\s+|pero'\s+)?ad?\s+"
                      r"(?:avere\s+applicazione|applicarsi|trovare\s+applicazione))", re.I)
# Cio' che viene fatto salvo: se sono atti, effetti o validita', l'atto e'
# comunque caduto. La distinzione si legge nelle parole subito dopo.
SALVA_EFFETTI = re.compile(r"^\W*(?:salv[oi]\s+)?(?:gli\s+|la\s+|le\s+|i\s+)?"
                           r"(?:atti|effetti|validit|efficacia|quanto\s+gia)", re.I)
CODA_SALVEZZA = 46


def _salvezza_blocca(testo):
    """C'e' una salvezza che tiene in vita una PARTE dell'atto?"""
    for m in SALVEZZA.finditer(testo):
        if not SALVA_EFFETTI.search(testo[m.end():m.end() + CODA_SALVEZZA]):
            return True
    return False


# Tutti gli atti nominati nel testo, senza le guardie dell'abrogazione: serve
# solo a sapere DI CHI parla la frase, per confrontarlo col bersaglio dell'arco.
# Fra il tipo e gli estremi non puo' comparire un altro atto: in "gli articoli
# 1, 2, 3 della Legge 15 Aprile 1926 nonche' la Legge 28 Febbraio 1942 n.5" la
# legge del 1926 non ha numero, e l'espressione larga la scavalcava fino agli
# estremi della seconda, attribuendole tre articoli che non sono suoi.
NOMINATO = re.compile(rf"\b{TIPO}(?:(?!\b(?:legge|decreto|regolamento)\b)[^;]){{0,50}}?{RIF}", re.I)
_TIPO_NUDO = re.compile(rf"\b{TIPO}", re.I)


def _primo_atto(tratto):
    """Il tratto fino al primo atto nominato, se quell'atto ha gli estremi.

    Negli elenchi d'articoli l'atto e' quello che segue i numeri, non ogni atto
    del tratto: "gli articoli 6 e 147 della Legge n.40/1969, la Legge n.40/1987"
    abroga due articoli della prima e la seconda per intero, e prendendo tutti
    gli atti l'art. 6 risultava abrogato anche nella seconda. Se il primo atto
    non ha estremi leggibili, non si attribuisce nulla.
    """
    t = tratto.translate(APOSTROFI)
    primo = _TIPO_NUDO.search(t)
    m = NOMINATO.search(t)
    if not primo or not m or m.start() != primo.start():
        return ""
    return t[:m.end()]


def atti_nominati(testo):
    """Le coppie (numero, anno) degli atti che la frase nomina per esteso."""
    return {(n, a) for n, a, _ in atti_con_tipo(testo)}


def atti_con_tipo(testo):
    """Come sopra, ma tenendo anche il tipo dichiarato: serve quando il
    bersaglio si risolve senza passare da un arco, e il tipo e' allora l'unica
    difesa contro un numero e un anno che collidono fra atti diversi."""
    fuori = set()
    for m in NOMINATO.finditer(testo.translate(APOSTROFI)):
        tipo, g = m.group(1), m.groups()[1:]
        numero, anno = estremi(g)
        tipo = re.sub(r"\s*[-–]\s*", " ", " ".join(tipo.lower().split()))
        fuori.add((int(numero), int(anno), tipo.replace("consigliare", "consiliare")))
    return fuori

# Le prove girano prima di ogni esecuzione. Tre di queste forme hanno superato
# versioni precedenti del filtro e sarebbero finite nel grafo.
PROVE = [
    ("È abrogata la Legge 27 ottobre 2004 n. 146.", 1),
    ("É abrogato il Decreto Delegato 5 marzo 2026 n.32.", 1),
    ("È abrogato il Decreto – Legge 18 febbraio 2022 n.20 eccetto l'articolo 33 del medesimo.", 0),
    ("La Legge n.146/2004 è abrogata.", 1),
    ("Con l'entrata in vigore della presente legge è abrogata la Legge 20 novembre 1990 n.137.", 1),
    ("È abrogato l'articolo 8 della Legge n.146/2004.", 0),
    ("All’articolo 2 della Legge n.55/1994, il punto 8.0 è abrogato.", 0),
    ("Sono abrogate tutte le norme incompatibili con il presente decreto.", 0),
    # La decorrenza differita non e' piu' un rifiuto in blocco: conta se il
    # termine e' venuto. Il 1° gennaio 2015 e' passato, quindi l'abrogazione
    # ha avuto effetto e va detta; il 2099 no, e tacere e' l'unica risposta
    # giusta. Scartarle entrambe costava 43 abrogazioni piene.
    ("È abrogata la Legge n.146/2004 a decorrere dal 1° gennaio 2015.", 1),
    ("È abrogata la Legge n.146/2004 a decorrere dal 1° gennaio 2099.", 0),
    # Termine illeggibile: resta scartata. Nel dubbio si tace, come sempre.
    ("È abrogata la Legge n.146/2004 a decorrere dal sessantesimo giorno.", 0),
    # Il rinvio a una data scritta altrove nello STESSO atto che abroga: quello
    # e' pubblicato, quindi il termine e' venuto. Qui il 1985 e' l'anno del
    # bersaglio, non della decorrenza, e leggerlo come termine faceva tornare
    # il conto per caso.
    ("A decorrere dalla stessa data è abrogato il Decreto 27 dicembre 1985 n. 165.", 1),
    # Il rimando in avanti a un comma che qui non si vede resta scartato: in un
    # atto recente quel comma puo' fissare un termine ancora da venire.
    ("Dalla data di cui al comma 1 è abrogato il Decreto 18 gennaio 2017 n.8.", 0),
    # Numero prima della data: il terzo ramo di RIF. Senza, la clausola non
    # veniva vista affatto.
    ("La legge sulle società n.45 del 21 dicembre 1942 è abrogata.", 1),
    ("È abrogato il decreto n.57 del 26 aprile 1995.", 1),
    # La salvezza degli EFFETTI non impedisce la marcatura: l'atto e' morto e
    # restano validi solo gli atti gia' compiuti sotto la sua vigenza. E' la
    # forma dominante nel corpus, e trattarla come le altre ne teneva fuori 117.
    ("È abrogato il Decreto Delegato 12 settembre 2019 n.139, fatti salvi gli "
     "effetti prodotti.", 1),
    ("È abrogato il Decreto Delegato 13 dicembre 2024 n.199. Sono fatti salvi "
     "gli atti e gli effetti conformemente posti in essere.", 1),
    # La salvezza di una DISPOSIZIONE invece si': una parte dell'atto sopravvive.
    ("È abrogata la Legge 27 ottobre 2004 n. 146, fatto salvo quanto previsto "
     "all'articolo 3.", 0),
    # L'italiano degli atti scrive "e' abrogata" tanto quanto "è abrogata", e
    # l'apostrofo e' spesso quello tipografico. Ignorarlo faceva perdere 412
    # commi su 1.728 - fra cui la L-145/2022, che abroga la L-106/2009: senza
    # questa riga l'agente indicava come vigente una disciplina sostituita.
    ("E’ abrogata la Legge 31 luglio 2009 n.106, senza reviviscenza.", 1),
    ("E' abrogato il Decreto Delegato 2 agosto 2012 n.106.", 1),
    # Il plurale, che elenca piu' atti in una volta sola.
    ("Sono abrogate la Legge 20 settembre 1989 n.97 e la Legge 25 luglio 1991 n.99.", 2),
    ("Sono abrogati il Decreto Delegato 29 marzo 2024 n.80 ed il Decreto Delegato "
     "22 agosto 2024 n.133.", 2),
    ("Sono abrogate le norme in contrasto con il presente decreto delegato.", 0),
    ("Sono abrogati i commi 1 bis e 2 dell'articolo 86-bis della Legge n.140/2017.", 0),
    # Bersagli PARZIALI in forma plurale: la legge nominata sopravvive.
    ("Sono abrogate tutte le disposizioni della Legge 26 luglio 1989 n.78 in contrasto.", 0),
    ("Sono abrogati il Titolo I della Legge 30 giugno 1964 n.37.", 0),
    ("Sono abrogate le disposizioni di cui alla Legge 21 novembre 1990 n.139.", 0),
    ("Sono abrogate le sottoelencate disposizioni a decorrere dal sessantesimo giorno: "
     "Legge 12 marzo 1943 n.19.", 0),
    # La partizione in testa governa l'elenco: qui il DD n.146 cade per intero,
    # ma "i Capi I e VII" apre la frase e non c'e' modo meccanico di sapere
    # dove finisca il suo raggio. Si scarta tutto, e si perde un bersaglio buono.
    ("Sono abrogati i Capi I e VII del Decreto 22 ottobre 1985 n.122 e il Decreto "
     "Delegato 6 agosto 2010 n.146.", 0),
    # Ma una partizione a META' elenco non tocca chi la precede.
    ("Sono abrogate la Legge 13 febbraio 1980 n.10, la Legge 29 settembre 1981 "
     "n.76, il capitolo VI del Titolo VII della Legge 20 novembre 1987 n.135.", 2),
    ("Sono abrogate le disposizioni della Legge 16 maggio 1960 n. 9, della Legge "
     "27 luglio 1972 n. 24.", 0),
    # Gli atti abbreviano: "art." e "artt." valgono "articolo" quanto la forma
    # lunga, e senza di esse questi due passavano per abrogazioni totali.
    ("Sono abrogati l'art. 54 della legge 12 agosto 1946 n. 43.", 0),
    ("Sono abrogati gli artt. 32, 33, 34 della Legge 16 dicembre 1976 n.76.", 0),
    # La virgola fra anno e numero e' comune quanto la sua assenza.
    ("È abrogata la Legge 18 luglio 1979, n.46.", 1),
    # L'esclusione rende parziale un'abrogazione che si annuncia totale, e
    # segue il bersaglio: senza guardarla, cinque leggi vive risultavano morte.
    ("È abrogata la Legge 10 dicembre 2001 n. 126 ad esclusione dell'articolo 6.", 0),
    ("È abrogato il Decreto 19 maggio 1998 n.69, ad eccezione dell'Allegato 1.", 0),
    # "decreto" senza qualificazione: 73 riferimenti su 87 risolvono a un solo D-
    ("È abrogato il Decreto 12 maggio 1999 n.59.", 1),
    # riscritto sul posto, non ucciso
    ("Il Decreto 4 febbraio 1998 n.20 è abrogato e così sostituito: “Non sono "
     "dovuti i pagamenti”.", 0),
    # ...ma sostituito da un ALTRO atto, il vecchio muore davvero
    ("Il Decreto 22 marzo 1976 n. 7 è abrogato e sostituito dal presente Decreto.", 1),
    ("Sono abrogati: la Legge 13 giugno 1990 n.68 e successive modifiche, "
     "ad esclusione del suo articolo 4.", 0),
    # ...ma in un elenco appartiene alla sola voce che la porta.
    ("Sono abrogati: la Legge 29 settembre 2014 n.147; il Decreto Delegato "
     "5 maggio 2015 n.62 ad esclusione dell'articolo 7.", 1),
    # l'atto nominato come MODIFICANTE non e' un bersaglio, e' lo strumento
    ("Sono abrogate la Legge 16 dicembre 1976, n.76 - modificata con Legge "
     "28 gennaio 1982, n.14 - e tutte le norme in contrasto.", 1),
    # PARTE va guardata sulla porzione agganciata, non su tutto il comma: qui
    # "articolo" compare per tutt'altro motivo e l'abrogazione e' piena.
    ("Resta ferma la disposizione transitoria dell'articolo 28, "
     "è abrogata la Legge 21 ottobre 1988 n. 105.", 1),
    # ...ma resta necessaria: qui il bersaglio vero e' il punto, non la legge.
    ("All'articolo 2 della Legge n.55/1994, il punto 8.0 è abrogato.", 0),
    # "a partire dal" e' un differimento, e il timore scritto qui prima era
    # giusto: un "a partire dal 2030" marcherebbe oggi come morta una legge
    # ancora viva. La risposta pero' non era scartare anche le date passate -
    # il 1° gennaio 1983 e' venuto da quarant'anni, l'abrogazione ha avuto
    # effetto, e tacerlo era anch'esso un errore. Ora si confronta la data.
    ("E' abrogata la Legge 17 settembre 1960 n. 26 a partire dal 1° gennaio 1983.", 1),
    ("E' abrogata la Legge 17 settembre 1960 n. 26 a partire dal 1° gennaio 2030.", 0),
]

# Le due grafie dell'apostrofo sono la stessa parola: si normalizzano prima di
# leggere, cosi' le espressioni restano scritte in un modo solo.
# La E acuta sta qui con gli apostrofi, e per la stessa ragione: e' una grafia
# del verbo che le espressioni non conoscevano. "É abrogato il Decreto
# Delegato 5 marzo 2026 n.32" non passava ne' il prefiltro Cypher, che cerca
# 'è abrogat' con l'accento grave, ne' AVANTI: tre abrogazioni piene perse.
# La traduzione e' globale ma innocua - nessuna espressione dipende dall'acuto.
APOSTROFI = str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "é": "è", "É": "È"})

# Il verbo ha piu' forme di "e' abrogato" / "sono abrogati", e le espressioni
# ne conoscevano solo quelle due: "viene abrogato il Decreto 23 febbraio 1982
# n.18", "gli articoli 16 e 17 della Legge n.18/1920 si intendono abrogati",
# "sono integralmente abrogati i Decreti Reggenziali...". Si riportano alla
# forma canonica prima di leggere, cosi' ogni espressione le riconosce senza
# doverle elencare. "e' stato abrogato" resta fuori: racconta un'abrogazione
# fatta da altri, e attribuirla all'atto che la racconta sarebbe falso.
# La negazione si neutralizza: "non e' abrogato" non deve diventare il suo
# contrario.
_VERBI = [
    (re.compile(r"\bnon\s+(?:è|e'|sono|viene|vengono|si\s+intend\w+)\s+(?:\w+mente\s+)?abrogat", re.I),
     "non_abrogat"),
    (re.compile(r"\b(?:viene|resta|rimane|risulta|si\s+intende)\s+(?:\w+mente\s+)?abrogat", re.I), "è abrogat"),
    (re.compile(r"\b(?:vengono|restano|rimangono|risultano|si\s+intendono)\s+(?:\w+mente\s+)?abrogat", re.I),
     "sono abrogat"),
    (re.compile(r"\b(è|e'|sono)\s+(?:altresì\s+|inoltre\s+|pertanto\s+)?(?:\w+mente\s+)abrogat", re.I),
     r"\1 abrogat"),
]


# "Sono abrogati il comma 4 e il comma 5 dell'art. 24" e' "i commi 4 e 5".
_DUE_COMMI = re.compile(r"\bil\s+comma\s+(\d+(?:\s*(?:bis|ter|quater))?)\s+e\s+il\s+comma\s+"
                        r"(\d+(?:\s*(?:bis|ter|quater))?)\b", re.I)


def _prepara(testo):
    """Apostrofi e verbo nella forma che le espressioni conoscono."""
    testo = testo.translate(APOSTROFI)
    for espressione, forma in _VERBI:
        testo = espressione.sub(forma, testo)
    return _DUE_COMMI.sub(r"i commi \1 e \2", testo)


def _spezzato(tratto):
    """Il tratto scavalca una frase? Il punto finale non conta: in "del
    decreto 26 febbraio 2002 n. 25." il punto chiude la clausola, e "n. 25."
    passava per un capoverso numerato."""
    return bool(SPEZZA.search(tratto.rstrip(" .")))


assert _prepara("A decorrere dalla pubblicazione viene abrogato il Decreto") == \
    "A decorrere dalla pubblicazione è abrogato il Decreto"
assert _prepara("gli articoli 16 e 17 si intendono abrogati.") == "gli articoli 16 e 17 sono abrogati."
assert _prepara("Sono integralmente abrogati i Decreti") == "Sono abrogati i Decreti"
assert _prepara("È espressamente abrogato il comma 8") == "È abrogato il comma 8"
assert "è abrogat" not in _prepara("Il Decreto n.4/1990 non è abrogato.")
assert "è stato abrogato" in _prepara("il Decreto, che è stato abrogato dalla Legge n.5/1991,")


def bersagli(testo):
    """Gli atti interi che questo comma abroga senza ambiguita'. Quasi sempre zero."""
    testo = _prepara(testo)
    if decorrenza_non_maturata(testo) or _salvezza_blocca(testo):
        return []
    trovate = []
    for espressione in (AVANTI, INDIETRO):
        for m in espressione.finditer(testo):
            # PARTE si guarda sulla PORZIONE agganciata, non su tutto il comma.
            # Serve ancora: INDIETRO abbraccia il tratto fra l'atto e il verbo,
            # e in "la Legge n.55/1994, il punto 8.0 e' abrogato" quel tratto
            # contiene il vero bersaglio, che e' il punto e non la legge.
            # Ma applicarla all'intero comma rifiutava anche le abrogazioni
            # piene che avevano la parola "articolo" altrove per tutt'altro
            # motivo: "la disposizione transitoria dell'articolo 28, e'
            # abrogata la Legge n.105/1988" e' un'abrogazione totale, e veniva
            # scartata perche' trenta caratteri prima compariva "articolo".
            if PARTE.search(m.group(0)) or _escluso(testo, m.end()):
                continue
            trovate.append(m)
    for coda in PLURALE.finditer(testo):
        elenco = coda.group(1)
        atti = list(UNO.finditer(elenco))
        if not atti:
            continue
        # La parola di partizione in TESTA governa tutto l'elenco che segue:
        # "le disposizioni della Legge n.9/1960, della Legge n.24/1972" colpisce
        # in parte entrambe, ma solo la prima se la vede accanto - la seconda ha
        # davanti un innocuo ", della ". Se compare prima del primo atto
        # nominato, quindi, si scarta l'elenco intero. Costa qualche bersaglio
        # buono - "i Capi I e VII del Decreto n.122 E IL Decreto Delegato
        # n.146", dove il secondo cade davvero per intero - e si paga
        # volentieri: qui un falso positivo dichiara morta una legge viva.
        if PARTITIVO.search(elenco[:atti[0].start()]):
            continue
        for m in atti:
            if PARTITIVO.search(elenco[max(0, m.start() - LOOKBACK):m.start()]):
                continue
            if _escluso(elenco, m.end()):
                continue
            trovate.append(m)

    fuori = []
    for m in trovate:
        tipo, g = m.group(1), m.groups()[1:]
        numero, anno = estremi(g)
        # Il tipo si normalizza qui: "Decreto - Legge" e "decreto legge" sono
        # la stessa cosa, e la grafia varia atto per atto.
        tipo = re.sub(r"\s*[-–]\s*", " ", " ".join(tipo.lower().split()))
        tipo = tipo.replace("consigliare", "consiliare")
        voce = (int(numero), int(anno), tipo)
        if voce not in fuori:
            fuori.append(voce)
    return fuori


# Le prove del livello parziale. Ognuna di queste forme ha superato una
# versione precedente del riconoscimento e sarebbe finita nel grafo.
PROVE_ARTICOLO = [
    ("L'articolo 8 della Legge 27 ottobre 2004 n. 146 è abrogato.", 1),
    ("L'articolo 35 della Legge n.118/2010 e successive modifiche è abrogato.", 1),
    ("Il comma 3 dell'articolo 3 della Legge n.92/2008 è abrogato.", 0),
    ("All'articolo 2 della Legge n.55/1994, il punto 8.0 è abrogato.", 0),
    ("La lettera d), comma 1, dell'articolo 3 del DD n.101/2019 è abrogata.", 0),
    # Il differimento vale anche al livello dell'articolo, e con lo stesso
    # criterio: il 2015 e' passato, il 2030 no.
    ("L'articolo 6 della Legge 30 marzo 1993 n. 53 è abrogato dal 1° gennaio 2015.", 1),
    ("L'articolo 6 della Legge 30 marzo 1993 n. 53 è abrogato dal 1° gennaio 2030.", 0),
    ("È abrogata la Legge 27 ottobre 2004 n. 146.", 0),
    ("L'articolo 3 della Legge n.55/1994 è abrogato e sostituito dal seguente.", 0),
    ("L'articolo 14 del DD n.111/2021 è abrogato dall'entrata in vigore del presente.", 0),
    # Gli elenchi ora si leggono: la lista e' delimitata, e ogni bersaglio deve
    # superare i due controlli sull'arco.
    ("Sono abrogati gli articoli 4 e 5 della Legge 19 aprile 2014 n.71.", 2),
    ("Gli articoli 87 e 88 della Legge 17 giugno 2008 n. 92 sono abrogati.", 2),
    ("Sono abrogati gli articoli 1, 3, 11, 12 e 13 della Legge 5 settembre "
     "1997 n.97 e tutte le altre norme in contrasto.", 5),
    # La direzione opposta, che prima non veniva letta affatto.
    ("È abrogato l'articolo 1-bis del Decreto Delegato 18 luglio 2025 n.97.", 1),
    ("È abrogato l'articolo 8 della Legge 24 novembre 1887.", 1),
    # L'articolo di un ALLEGATO non e' un articolo dell'atto: e' "all-27", che
    # articoli.py separa dall'art. 27 della legge. Prima si scartava, perche' i
    # due stavano nello stesso nodo.
    ("È abrogato l'articolo 27 dell'Allegato A alla Legge n.188/2011.", 1),
    ("È abrogato l'articolo 27, lettera b), dell'Allegato A alla Legge n.188/2011.", 0),
    ("È abrogato l'articolo 5, comma 2, della Legge n.188/2011.", 0),
    # le abbreviazioni e le altre forme del verbo
    ("L'Art. 4 del Decreto 18 febbraio 1993 n.28 è abrogato", 1),
    ("L'art.9 del Decreto 3 dicembre 1975 n.46 è abrogato.", 1),
    ("L'art. n. 7 del Decreto 17 febbraio 1977 n. 8 è abrogato e sostituito dal presente Decreto.", 1),
    ("L'articolo 1 del Decreto 15 marzo 2001 n. 39 è abrogato e sostituito dal presente: “Art.1 E'", 0),
    ("A decorrere dal 1° gennaio 2023 l'articolo 33 della Legge 11 febbraio 1983 n.15 viene "
     "abrogato e così sostituito: “1. I superstiti", 0),
    ("Viene abrogato l'articolo 6 della Legge 14 marzo 1991 n.42.", 1),
    ("Sono espressamente abrogati gli articoli 28, 29 e 30 della Legge 15 dicembre 1994 n.110.", 3),
    ("Sono abrogati gli artt. 32, 33, 34 della Legge 16 dicembre 1976 n.76.", 3),
    ("L'articolo 5 della Legge n.40/2014 non è abrogato.", 0),
]
PROVE_COMMA = [
    ("E' abrogato l'articolo 5, comma 14 del Decreto-Legge n. 68/2020.", [("14", "5")]),
    ("Il comma 3 dell'articolo 3 della Legge n.92/2008 è abrogato.", [("3", "3")]),
    ("Il comma 3 dell'articolo 58 dell'Allegato A alla Legge n.188/2011 è abrogato.",
     [("3", "all-58")]),
    ("I commi 1 e 2 dell'articolo 86 della Legge n.140/2017 sono abrogati.",
     [("1", "86"), ("2", "86")]),
    ("La lettera d), comma 1, dell'articolo 3 del DD n.101/2019 è abrogata.", []),
    ("L'articolo 8 della Legge n.146/2004 è abrogato.", []),
    ("Il comma 3 dell'articolo 3 della Legge n.92/2008 è abrogato e sostituito.", []),
    # il verbo davanti, e l'ordine articolo-comma: stesso bersaglio
    ("È abrogato il comma 3 dell'articolo 43 della Legge n.110/1994.", [("3", "43")]),
    ("L'articolo 86, comma 2, della Legge 17 giugno 2008 n. 92 è abrogato.", [("2", "86")]),
    ("È abrogato l'articolo 86, comma 2, della Legge n.92/2008.", [("2", "86")]),
    # il divario non deve scavalcare una frase
    ("il comma 3 dell'articolo 24 della Legge n.40/2014 e successive modifiche. "
     "3 bis. E' abrogato quanto segue.", []),
    # l'abbreviazione e il comma ordinale, in cifra e in lettere
    ("Sono abrogati il comma 4 e il comma 5 dell'art. 24 della Legge 30 luglio 1980 n.60.",
     [("4", "24"), ("5", "24")]),
    ("E' abrogato il 4° comma dell'articolo 22 del decreto 26 febbraio 2002 n. 25.", [("4", "22")]),
    ("Il secondo comma dell'articolo 6 della Legge n.108/1985 è abrogato.", [("2", "6")]),
    ("È abrogato il secondo comma dell'articolo unico del Decreto 23 aprile 2003 n. 47.", []),
    ("L'articolo 43, terzo comma, della Legge 23 luglio 2010 n.130 viene abrogato.", [("3", "43")]),
    ("Il secondo comma dell'articolo 6 della Legge n.108/1985 è abrogato e così sostituito: “x”.", []),
    # "l'ultimo comma" lo dice l'articolo, non il testo: si tace
    ("L'ultimo comma dell'articolo 6 della Legge n.108/1985 è abrogato.", []),
]


PROVE_ATTRIBUZIONE = [
    ("Restano abrogati gli articoli 1, 2, 3 della Legge 15 Aprile 1926 nonchè la Legge "
     "28 Febbraio 1942 n.5.", {"1": [], "2": [], "3": []}),
    ("Sono espressamente abrogati gli articoli 6 e 147 della Legge del 2 Luglio 1969 n.40, "
     "la Legge del 17 Marzo 1987 n.40 e l'articolo 11 della Legge 30 Marzo 1993 n.53.",
     {"6": [40], "147": [40]}),
]


def prova():
    esiti = [(t, str(atteso), str(len(bersagli(t)))) for t, atteso in PROVE]
    esiti += [(t, str(atteso), str(len(articoli_abrogati(t))))
              for t, atteso in PROVE_ARTICOLO]
    esiti += [(t, str(atteso), str([(c, a) for c, a, _ in commi_abrogati(t)]))
              for t, atteso in PROVE_COMMA]
    # A CHI vanno gli articoli: all'atto nominato subito dopo, e solo se ha
    # estremi. La legge del 1926 non ha numero, e la seconda non c'entra.
    for t, atteso in PROVE_ATTRIBUZIONE:
        letto = {k: sorted(n for n, _, _ in v) for k, v in articoli_abrogati(t).items()}
        esiti.append((t, str(atteso), str(letto)))
    esiti += _prova_parti() + _prova_elenchi()
    # e le voci degli elenchi lette dalle espressioni di sempre
    esiti += [(t, str(atteso), str(sorted({n for x in espandi(t) for n, _, _ in bersagli(x)})))
              for t, atteso in PROVE_VOCI]
    for t, atteso, letto in esiti:
        print(f"    {'ok  ' if letto == atteso else 'NO  '} atteso={atteso} "
              f"letto={letto}  {t[:60]}")
    if any(letto != atteso for _, atteso, letto in esiti):
        sys.exit("\n  Il riconoscimento non e' affidabile: non scrivo nulla.")


DOMANI_LONTANO = datetime.date(2999, 12, 31)


def in_attesa_di_maturare(righe):
    """Le clausole che oggi si scartano ma che col tempo diventeranno vere.

    Da quando la decorrenza differita si confronta con la data di oggi, il
    grafo di vigenza HA UNA SCADENZA: lo stesso testo produce marcature diverse
    in momenti diversi, e un'abrogazione che matura non compare finche' qualcuno
    non riesegue questo script. E' corretto - la vigenza e' una proprieta' del
    tempo, non del testo - ma e' un obbligo operativo nuovo, e un obbligo che
    vive solo in un commento e' un obbligo che verra' dimenticato.

    Si riconoscono confrontando la stessa clausola con oggi e con una data
    remota: se il termine non e' venuto adesso ma lo sarebbe allora, quella
    clausola sta aspettando.
    """
    oggi = datetime.date.today()
    fuori = []
    for r in righe:
        testo = " ".join((r["testo"] or "").split())
        if not decorrenza_non_maturata(testo, oggi):
            continue
        if decorrenza_non_maturata(testo, DOMANI_LONTANO):
            continue                  # il termine non si legge: non maturera' mai
        quando = None
        m = DECORRENZA_DATA.search(testo)
        if m:
            try:
                quando = datetime.date(int(m.group(3)), MESI[m.group(2).lower()],
                                       int(m.group(1)))
            except ValueError:
                pass
        elif DECORRENZA_ANNO.search(testo):
            quando = datetime.date(int(DECORRENZA_ANNO.search(testo).group(1)), 12, 31)
        fuori.append({"fonte": r["fonte"], "quando": quando, "testo": testo[:160]})
    return sorted(fuori, key=lambda x: (x["quando"] or DOMANI_LONTANO))


def candidati(g):
    righe = g.query("""
        MATCH (c:Comma)
        WHERE toLower(c.testo) CONTAINS 'sono abrogat'
           OR toLower(c.testo) CONTAINS 'è abrogat'
           OR toLower(c.testo) CONTAINS "e' abrogat"
           OR toLower(c.testo) CONTAINS 'e’ abrogat'
           OR toLower(c.testo) CONTAINS 'é abrogat'
        MATCH (c)<-[:HA_COMMA]-(:Articolo)<-[:HA_ARTICOLO]-(f:Norma)
        RETURN c.id AS comma, c.testo AS testo, f.id AS fonte, f.anno AS anno
    """)
    print(f"\n  commi abroganti nel corpus: {len(righe)}")

    trovati = []
    scarti = {"nessun bersaglio riconosciuto": 0, "bersaglio assente o ambiguo": 0,
              "abrogherebbe se stessa": 0, "bersaglio posteriore alla fonte": 0,
              "tipo dell'atto discordante": 0, "data citata discordante": 0}
    for r in righe:
        testo = " ".join((r["testo"] or "").split())
        # il comma e ogni voce dei suoi elenchi, letta come frase sua
        trovato = list(dict.fromkeys(v for x in espandi(testo) for v in bersagli(x)))
        if not trovato:
            scarti["nessun bersaglio riconosciuto"] += 1
            continue
        # Ogni bersaglio nominato si verifica per conto suo. Un comma che ne
        # abroga due - "Sono abrogate la Legge n.97/1989 e la Legge n.99/1991" -
        # ne produce due, e se uno solo supera i controlli si tiene quello.
        for numero, anno, tipo in trovato:
            norme = g.query("""
                MATCH (n:Norma) WHERE n.numero = $numero AND n.anno = $anno
                RETURN n.id AS id, n.titolo AS titolo, toString(n.data) AS data
            """, {"numero": numero, "anno": anno})
            motivo, scelto = atto_del_tipo([x["id"] for x in norme], tipo)
            if motivo == "tipo":
                scarti["tipo dell'atto discordante"] += 1
                continue
            if motivo:
                scarti["bersaglio assente o ambiguo"] += 1
                continue
            norma_scelta = next(x for x in norme if x["id"] == scelto)
            if scelto == r["fonte"]:
                scarti["abrogherebbe se stessa"] += 1
                continue
            if data_discorde(testo, numero, anno, norma_scelta.get("data")):
                scarti["data citata discordante"] += 1
                continue
            # Un atto non puo' abrogarne uno successivo: se il verso e'
            # invertito, il riferimento e' stato letto male e va scartato.
            if (anno or 0) > (r["anno"] or 0):
                scarti["bersaglio posteriore alla fonte"] += 1
                continue
            trovati.append({"fonte": r["fonte"], "bersaglio": scelto,
                            "comma": r["comma"], "testo": testo,
                            "titolo": norma_scelta["titolo"]})
    return trovati, scarti, in_attesa_di_maturare(righe)


RATIFICA = re.compile(r"\bratifica\s+(?:del\s+|al\s+)?(decret.{0,160})", re.I)


def ratifiche(g):
    """Le coppie (ratifica, decreto ratificato) fra gli atti caricati.

    Il decreto ratificato e' il primo atto nominato dopo "Ratifica",
    nell'intestazione del preambolo o, se li' manca, nel titolo della scheda.
    L'intestazione e' il testo ufficiale, il titolo una trascrizione del
    portale: per DD-15-2008 il titolo dice "Decreto Delegato 28-12-2008
    n.137", il preambolo "28 dicembre 2007 n.137". Il riferimento si risolve
    con gli stessi controlli delle abrogazioni: il tipo dichiarato sceglie fra
    gli omonimi, la data, se c'e', deve essere quella dell'atto, e la ratifica
    non precede il decreto (col titolo sbagliato il DD-137-2008 sulla custodia
    dei beni sarebbe caduto con le violazioni amministrative). Le errata
    corrige nominano la ratifica nel titolo ma non lo sono.
    """
    righe = g.query("""
        MATCH (r:Norma) WHERE r.caricata AND toLower(r.titolo) CONTAINS 'ratifica'
          AND NOT r.id STARTS WITH 'EC-' AND NOT toLower(r.titolo) CONTAINS 'errata'
        RETURN r.id AS id, r.titolo AS titolo, r.data AS data,
               substring(coalesce(r.preambolo, ''), 0, 600) AS intestazione
    """)
    fuori = []
    for r in righe:
        m = (RATIFICA.search(r["intestazione"].translate(APOSTROFI))
             or RATIFICA.search((r["titolo"] or "").translate(APOSTROFI)))
        nominato = m and NOMINATO.search(m.group(1))
        if not nominato:
            continue
        numero, anno = estremi(nominato.groups()[1:])
        tipo = re.sub(r"\s*[-–]\s*", " ", " ".join(nominato.group(1).lower().split()))
        norme = g.query("""
            MATCH (n:Norma) WHERE n.numero = $numero AND n.anno = $anno AND n.caricata
            RETURN n.id AS id, toString(n.data) AS data
        """, {"numero": numero, "anno": anno})
        motivo, scelto = atto_del_tipo([x["id"] for x in norme], tipo.replace("consigliare", "consiliare"))
        if motivo or scelto == r["id"]:
            continue
        data = next(x["data"] for x in norme if x["id"] == scelto)
        if data_discorde(nominato.group(0), numero, anno, data):
            continue
        if not data or not r["data"] or str(r["data"]) < data:
            continue
        fuori.append((r["id"], scelto))
    return fuori


def _anno(norma_id):
    try:
        return int(norma_id.split("~")[0].split("-")[2])
    except (IndexError, ValueError):
        return None


def per_ratifica(coppie, unici, abrogate):
    """Le abrogazioni che passano dal decreto alla sua ratifica e viceversa.

    Restituisce (archi nuovi {(fonte, bersaglio): arco}, atti marcati in
    piu'). Si ripete finche' qualcosa cambia; un atto non ne abroga mai uno
    posteriore, e nessuno abroga se stesso.
    """
    archi, marcati = {}, set()
    cambiato = True
    while cambiato:
        cambiato = False
        fonti = {}
        for t in list(unici.values()) + list(archi.values()):
            fonti.setdefault(t["bersaglio"], []).append(t)
        for ratifica, ratificato in coppie:
            for caduto, gemello in ((ratifica, ratificato), (ratificato, ratifica)):
                if caduto not in abrogate | marcati or gemello in abrogate | marcati:
                    continue
                nuovi = [t for t in fonti.get(caduto, [])
                         if t["fonte"] != gemello
                         and (_anno(gemello) or 0) <= (_anno(t["fonte"]) or 9999)]
                if caduto in fonti and not nuovi:
                    continue
                marcati.add(gemello)
                cambiato = True
                for t in nuovi:
                    archi.setdefault((t["fonte"], gemello), {**t, "bersaglio": gemello,
                                                              "perRatifica": caduto})
    return archi, marcati


# DD-1-2018 abroga la ratifica DD-12-2017: cade anche il DD-149-2016. Il
# decreto marcato solo dal titolo passa la marcatura senza arco.
_archi, _marcati = per_ratifica(
    [("DD-12-2017", "DD-149-2016"), ("DD-20-2013", "DD-158-2012"), ("D-7-2003", "D-114-2002")],
    {("DD-1-2018", "DD-12-2017"): {"fonte": "DD-1-2018", "bersaglio": "DD-12-2017"},
     ("DD-179-2013", "DD-158-2012"): {"fonte": "DD-179-2013", "bersaglio": "DD-158-2012"},
     ("DD-149-2016", "DD-196-2015"): {"fonte": "DD-149-2016", "bersaglio": "DD-196-2015"}},
    {"DD-12-2017", "DD-158-2012", "DD-196-2015", "D-7-2003"})
assert set(_archi) == {("DD-1-2018", "DD-149-2016"), ("DD-179-2013", "DD-20-2013")}
assert _archi[("DD-1-2018", "DD-149-2016")]["perRatifica"] == "DD-12-2017"
assert _marcati == {"DD-149-2016", "DD-20-2013", "D-114-2002"}
# Un atto non ne abroga uno posteriore: la ratifica del 2020 di un decreto
# abrogato nel 2019 resta com'e'.
assert per_ratifica([("DD-5-2020", "DD-90-2018")],
                    {("DD-1-2019", "DD-90-2018"): {"fonte": "DD-1-2019", "bersaglio": "DD-90-2018"}},
                    {"DD-90-2018"}) == ({}, set())


def parziali(g):
    """Articoli e commi soppressi dentro atti che per il resto restano vivi.

    Il bersaglio si risolve dal testo, non dall'arco CITA_ARTICOLO. Dipendere
    dall'arco costava 124 articoli su 173: gli archi esistono per i riferimenti
    puntuali, ma un elenco - "sono abrogati gli articoli 1, 3, 11, 12 e 13
    della Legge n.97/1997" - non ne produce uno per ogni voce.

    Cio' che l'arco garantiva lo garantiscono ora quattro controlli in fila, e
    ognuno deve passare: il tipo dichiarato deve concordare col prefisso
    dell'id, l'atto deve risolvere a UNA sola norma, il bersaglio non puo'
    essere posteriore alla fonte, e la partizione nominata deve esistere
    davvero dentro quell'atto. Se il testo dice "comma 7" e l'articolo ne ha
    sei, il riferimento e' stato letto male e non si scrive nulla.
    """
    righe = g.query("""
        MATCH (c:Comma)
        WHERE toLower(c.testo) CONTAINS 'sono abrogat'
           OR toLower(c.testo) CONTAINS '\u00e8 abrogat'
           OR toLower(c.testo) CONTAINS "e' abrogat"
           OR toLower(c.testo) CONTAINS 'e\u2019 abrogat'
        MATCH (c)<-[:HA_COMMA]-(:Articolo)<-[:HA_ARTICOLO]-(f:Norma)
        RETURN c.id AS comma, c.testo AS testo, f.id AS fonte, f.anno AS anno
    """)
    print(f"\n  commi abroganti nel corpus: {len(righe)}")

    art, com, parti = [], [], []
    scarti = collections.Counter({"tipo discordante": 0, "atto assente o ambiguo": 0,
                                  "verso invertito": 0, "articolo inesistente": 0,
                                  "comma inesistente": 0})
    cache = {}

    def norma(atto):
        """L'atto nominato, se risolve a una sola norma del tipo dichiarato."""
        numero, anno, tipo = atto
        if atto in cache:
            return cache[atto]
        trovate = g.query("""
            MATCH (n:Norma) WHERE n.numero = $n AND n.anno = $a
            RETURN n.id AS id
        """, {"n": numero, "a": anno})
        # Stesso difetto e stessa cura di candidati(): il tipo sceglie fra i
        # candidati omonimi invece di arrivare dopo a respingere l'unico.
        motivo, scelto = atto_del_tipo([x["id"] for x in trovate], tipo)
        if motivo == "tipo":
            esito = ("tipo discordante", None)
        elif motivo:
            esito = ("atto assente o ambiguo", None)
        else:
            esito = (None, scelto)
        cache[atto] = esito
        return esito

    for r in righe:
        testo = " ".join((r["testo"] or "").split())
        frasi = espandi(testo)
        numeri = {}
        for x in frasi:
            for k, v in articoli_abrogati(x).items():
                numeri.setdefault(k, set()).update(v)
        coppie = []
        for x in frasi:
            for v in commi_abrogati(x):
                if v not in coppie:
                    coppie.append(v)
        voci_parti = []
        for x in frasi:
            for p in parti_abrogate(x):
                if p not in voci_parti:
                    voci_parti.append(p)
        for p in voci_parti:
            for atto in p["atti"]:
                motivo, bersaglio = norma(atto)
                if motivo or (atto[1] or 0) > (r["anno"] or 0):
                    scarti["parte: " + (motivo or "verso invertito")] += 1
                    continue
                dove = bersaglio
                if p["articolo"]:
                    trovato = g.query("""
                        MATCH (n:Norma {id: $b})-[:HA_ARTICOLO]->(a:Articolo)
                        WHERE trim(coalesce(a.numero, '')) = $num
                        RETURN a.id AS id
                    """, {"b": bersaglio, "num": p["articolo"]})
                    if len(trovato) == 1:
                        dove = trovato[0]["id"]
                parti.append({"fonte": r["fonte"], "dove": dove, "descrizione": p["descrizione"]})
        if not numeri and not coppie:
            continue
        for numero, atti in numeri.items():
            for atto in atti:
                motivo, bersaglio = norma(atto)
                if motivo:
                    scarti[motivo] += 1
                    continue
                if (atto[1] or 0) > (r["anno"] or 0):
                    scarti["verso invertito"] += 1
                    continue
                trovato = g.query("""
                    MATCH (n:Norma {id: $b})-[:HA_ARTICOLO]->(a:Articolo)
                    WHERE trim(coalesce(a.numero, '')) = $num
                    RETURN a.id AS id
                """, {"b": bersaglio, "num": numero})
                if len(trovato) != 1:
                    scarti["articolo inesistente"] += 1
                    continue
                art.append({"fonte": r["fonte"], "bersaglio": bersaglio,
                            "artId": trovato[0]["id"], "art": numero,
                            "comma": r["comma"], "testo": testo})
        for numc, numa, atti in coppie:
            for atto in atti:
                motivo, bersaglio = norma(atto)
                if motivo:
                    scarti[motivo] += 1
                    continue
                if (atto[1] or 0) > (r["anno"] or 0):
                    scarti["verso invertito"] += 1
                    continue
                trovato = g.query("""
                    MATCH (n:Norma {id: $b})-[:HA_ARTICOLO]->(a:Articolo)
                    WHERE trim(coalesce(a.numero, '')) = $num
                    MATCH (a)-[:HA_COMMA]->(cm:Comma)
                    WHERE replace(trim(coalesce(cm.numero, '')), ' ', '')
                        = replace($c, ' ', '')
                      // il comma implicito e' l'articolo intero letto come un
                      // comma solo: "il comma 1" non e' tutto quel testo
                      AND NOT coalesce(cm.commaImplicito, false)
                    RETURN cm.id AS id
                """, {"b": bersaglio, "num": numa, "c": numc})
                if len(trovato) != 1:
                    scarti["comma inesistente"] += 1
                    # Il comma non e' un nodo - l'articolo di una legge antica e'
                    # un comma implicito solo: "il secondo comma dell'art. 13".
                    # L'articolo c'e', e la parte si annota su di lui.
                    articolo = g.query("""
                        MATCH (n:Norma {id: $b})-[:HA_ARTICOLO]->(a:Articolo)
                        WHERE trim(coalesce(a.numero, '')) = $num
                        RETURN a.id AS id
                    """, {"b": bersaglio, "num": numa})
                    if len(articolo) == 1:
                        clausola = next((x for x in _clausole(_prepara(testo)) if numa in x), testo)
                        parti.append({"fonte": r["fonte"], "dove": articolo[0]["id"],
                                      "descrizione": clausola[:DESCRIZIONE_MAX]})
                    continue
                com.append({"fonte": r["fonte"], "bersaglio": bersaglio,
                            "commaId": trovato[0]["id"], "art": numa,
                            "comma": numc, "testo": testo})
    for k, v in scarti.items():
        print(f"  scartati, {k:<32} {v:>5}")
    art += da_testi_coordinati(g)
    return art, com, parti


# I testi coordinati dicono quali articoli sono caduti senza che lo si debba
# dedurre dal testo degli atti abroganti: la marcatura [ABROGATO] e' esplicita.
# Le evidenze le estrae 10_codice_penale.py; qui si leggono soltanto, perche'
# le marcature di vigenza le scrive questo script e nessun altro - azzerandole
# a ogni esecuzione per restare idempotente, e cancellando quindi qualunque
# marcatura fosse stata scritta altrove.
COORDINATI = Path(__file__).resolve().parent.parent / "data" / "derivato"


def da_testi_coordinati(g):
    fuori = []
    for percorso in sorted(COORDINATI.glob("abrogazioni_*.json")):
        dati = json.loads(percorso.read_text(encoding="utf-8"))
        esistono = {r["id"] for r in g.query(
            "UNWIND $ids AS id MATCH (a:Articolo {id: id}) RETURN a.id AS id",
            {"ids": [x["articoloId"] for x in dati["articoli"]]})}
        senza, ignoti = 0, 0
        for x in dati["articoli"]:
            if x["articoloId"] not in esistono:
                ignoti += 1
                continue
            if not x["fonti"]:
                # L'articolo e' caduto ma il coordinato non dice per mano di
                # chi. Si marca lo stesso: l'abrogazione e' un fatto, la fonte
                # un dettaglio che si puo' non avere.
                senza += 1
            for fonte in x["fonti"] or [None]:
                fuori.append({"fonte": fonte, "bersaglio": dati["norma"],
                              "artId": x["articoloId"], "art": x["articolo"],
                              "comma": None,
                              "testo": f"[ABROGATO] nel {dati['fonte']}, "
                                       f"aggiornato al {dati['aggiornatoAl']}"})
        print(f"  dal testo coordinato di {dati['norma']}: "
              f"{len(dati['articoli']) - ignoti} articoli"
              f" ({senza} senza atto abrogante dichiarato)")
    return fuori


def main():
    from agente.strumenti import grafo

    scrivi = "--scrivi" in sys.argv
    print("  prova del riconoscimento:")
    prova()

    g = grafo()
    trovati, scarti, attesa = candidati(g)
    for k, v in scarti.items():
        print(f"  scartati, {k:<32} {v:>5}")

    unici = {}
    for t in trovati:
        unici.setdefault((t["fonte"], t["bersaglio"]), t)
    dai_commi = {t["bersaglio"] for t in trovati}

    # "ABROGATO - Decreto Delegato..." e' la marcatura redazionale dell'archivio
    # di Stato. STARTS WITH e non CONTAINS: "referendum abrogativo" ricorre in
    # una quarantina di titoli e non significa che l'atto sia caduto.
    #
    # Lo stesso archivio premette "DECADUTO - " ai decreti che hanno perso
    # efficacia: 38 atti, fino al 17/09 dati per vivi perche' qui
    # si cercava solo "ABROGAT". Anche loro sono caduti per intero; `decaduto`
    # dice come, e il titolo lo porta scritto. "ABGROGATO" e' un refuso del
    # portale (DD-37-2019). E fra parentesi: "(DECADUTO) Decreto Delegato 10
    # marzo 2017 n.28" - undici decreti del 2015-2019, dati per vivi fino
    # al 09/10 perche' qui si guardava solo l'inizio del titolo.
    dal_titolo, decaduti = set(), set()
    for r in g.query("""
        MATCH (n:Norma)
        WITH n, toUpper(trim(replace(coalesce(n.titolo, ''), '(', ''))) AS t
        WHERE t STARTS WITH 'ABROGAT' OR t STARTS WITH 'ABGROGAT' OR t STARTS WITH 'DECADUT'
        RETURN n.id AS id, t STARTS WITH 'DECADUT' AS decaduto
    """):
        dal_titolo.add(r["id"])
        if r["decaduto"]:
            decaduti.add(r["id"])
    tutte = dai_commi | dal_titolo

    # Decreto e ratifica portano lo stesso testo: chi abroga l'uno abroga
    # l'altro.
    coppie = ratifiche(g)
    archi_ratifica, marcati_ratifica = per_ratifica(coppie, unici, tutte)
    unici.update(archi_ratifica)
    tutte |= marcati_ratifica
    print(f"\n  coppie decreto-ratifica: {len(coppie)}; "
          f"abrogate per ratifica: {len(marcati_ratifica)} ({len(archi_ratifica)} archi)")
    for x in sorted(marcati_ratifica):
        via = sorted({t["perRatifica"] for t in archi_ratifica.values() if t["bersaglio"] == x})
        print(f"    {x:<14} per {', '.join(via) or '(abrogazione dal titolo)'}")

    print(f"\n  coppie fonte->bersaglio: {len(unici)}")
    print(f"  abrogate secondo i commi:  {len(dai_commi):>4}")
    print(f"  abrogate secondo il titolo:{len(dal_titolo):>4}  (di cui decadute {len(decaduti)})")
    print(f"  in comune:                 {len(dai_commi & dal_titolo):>4}")
    print(f"  per ratifica:              {len(marcati_ratifica):>4}")
    print(f"  ABROGATE IN TUTTO:         {len(tutte):>4}")

    art, com, parti = parziali(g)
    # le parti si annotano una volta per nodo, fonte e testo
    parti = list({(p["dove"], p["fonte"], p["descrizione"]): p for p in parti}.values())
    print(f"\n  PARTI abrogate che non sono nodi: {len(parti)} "
          f"(su {len({p['dove'] for p in parti if '/art-' in p['dove']})} articoli e "
          f"{len({p['dove'] for p in parti if '/art-' not in p['dove']})} norme)")
    art_unici = {(a["fonte"] or "", a["artId"]): a for a in art}
    com_unici = {(c["fonte"], c["commaId"]): c for c in com}
    print(f"\n  ARTICOLI soppressi dentro atti vivi: "
          f"{len({a['artId'] for a in art})} "
          f"(in {len({a['bersaglio'] for a in art})} norme)")
    print(f"  COMMI soppressi dentro atti vivi:    "
          f"{len({c['commaId'] for c in com})} "
          f"(in {len({c['bersaglio'] for c in com})} norme)\n")
    for (f, _), a in sorted(art_unici.items()):
        f = f or "(non dichiarato)"
        print(f"    art  {f:<14} -> {a['bersaglio']:<13} art.{a['art']:<8} {a['testo'][:70]}")
    for (f, _), c in sorted(com_unici.items()):
        print(f"    com  {f:<14} -> {c['bersaglio']:<13} art.{c['art']} c.{c['comma']:<5} {c['testo'][:66]}")
    print()
    for (fonte, bersaglio), t in sorted(unici.items()):
        print(f"    {fonte:<13} -> {bersaglio:<13} {(t['titolo'] or '')[:56]}")
        print(f"       {t['testo'][:110]}")

    if not scrivi:
        print("\n  Nulla scritto. Aggiungi --scrivi per applicare al grafo.")
        return

    # Si cancellano PRIMA tutti gli archi, poi si riscrivono. Con il solo MERGE
    # lo script non era idempotente: stringendo un filtro, l'arco che smetteva
    # di essere riconosciuto restava nel grafo dalla volta prima. E' successo -
    # L-32-1982 -> L-26-1960, allora scartato per la decorrenza differita al
    # 1983, sopravviveva e lasciava la norma con `abrogataDa` valorizzato e
    # `abrogata` no. Un indice di vigenza che non sa disfare le proprie
    # affermazioni e' peggio che non averlo.
    #
    # (Quell'arco oggi si riconosce: il 1983 e' passato. Ma la ragione per
    # cancellare prima di riscrivere vale ancora, e ora anche al contrario -
    # il confronto con la data di oggi fa MATURARE archi col tempo, quindi il
    # grafo cambia da un'esecuzione all'altra a testo invariato.)
    g.query("MATCH ()-[r:ABROGA]->() DELETE r")
    g.query("""
        UNWIND $archi AS a
        MATCH (f:Norma {id: a.fonte}), (b:Norma {id: a.bersaglio})
        MERGE (f)-[r:ABROGA]->(b)
        SET r.comma = a.comma, r.testo = a.testo, r.perRatifica = a.perRatifica
    """, {"archi": [{"fonte": t["fonte"], "bersaglio": t["bersaglio"],
                     "comma": t["comma"], "testo": t["testo"][:400],
                     "perRatifica": t.get("perRatifica")}
                    for t in unici.values()]})

    # Le proprieta' denormalizzate servono alla lettura: le query di risalita
    # hanno gia' il nodo Norma in mano e leggerle costa zero, mentre seguire
    # l'arco costerebbe un MATCH in piu' su ogni ricerca. Si ricalcolano da capo
    # a ogni esecuzione, cosi' lo script resta idempotente.
    g.query("""MATCH (n:Norma) WHERE n.abrogata IS NOT NULL OR n.abrogataDa IS NOT NULL
                                  OR n.decaduto IS NOT NULL
               REMOVE n.abrogata, n.abrogataDa, n.decaduto""")
    g.query("""
        UNWIND $ids AS id MATCH (n:Norma {id: id}) SET n.abrogata = true
    """, {"ids": sorted(tutte)})
    g.query("""
        UNWIND $ids AS id MATCH (n:Norma {id: id}) SET n.decaduto = true
    """, {"ids": sorted(decaduti)})
    g.query("""
        MATCH (f:Norma)-[:ABROGA]->(b:Norma)
        WITH b, collect(DISTINCT f.id) AS fonti
        SET b.abrogataDa = fonti
    """)
    # Il livello parziale, con la stessa disciplina: si azzera e si riscrive,
    # cosi' stringendo un filtro le marcature vecchie non sopravvivono.
    g.query("""MATCH (a:Articolo) WHERE a.abrogato IS NOT NULL
               REMOVE a.abrogato, a.abrogatoDa""")
    g.query("""MATCH (c:Comma) WHERE c.abrogato IS NOT NULL
               REMOVE c.abrogato, c.abrogatoDa""")
    g.query("""
        UNWIND $art AS x MATCH (a:Articolo {id: x.id})
        SET a.abrogato = true, a.abrogatoDa = x.fonti
    """, {"art": [{"id": i, "fonti": sorted({a["fonte"] for a in art
                                            if a["artId"] == i and a["fonte"]})}
                  for i in {a["artId"] for a in art}]})
    g.query("""
        UNWIND $com AS x MATCH (c:Comma {id: x.id})
        SET c.abrogato = true, c.abrogatoDa = x.fonti
    """, {"com": [{"id": i, "fonti": sorted({c["fonte"] for c in com if c["commaId"] == i})}
                  for i in {c["commaId"] for c in com}]})

    # Le parti abrogate che non sono nodi, annotate sull'articolo o sulla
    # norma: due liste parallele, la clausola e l'atto che la scrive.
    g.query("""MATCH (x) WHERE (x:Articolo OR x:Norma) AND x.partiAbrogate IS NOT NULL
               REMOVE x.partiAbrogate, x.partiAbrogateDa""")
    per_nodo = collections.defaultdict(list)
    for p in sorted(parti, key=lambda p: (p["dove"], p["fonte"])):
        per_nodo[p["dove"]].append(p)
    lotto = [{"id": k, "descrizioni": [p["descrizione"] for p in v], "fonti": [p["fonte"] for p in v]}
             for k, v in per_nodo.items()]
    g.query("""
        UNWIND $parti AS x MATCH (a:Articolo {id: x.id})
        SET a.partiAbrogate = x.descrizioni, a.partiAbrogateDa = x.fonti
    """, {"parti": [x for x in lotto if "/art-" in x["id"]]})
    g.query("""
        UNWIND $parti AS x MATCH (n:Norma {id: x.id})
        SET n.partiAbrogate = x.descrizioni, n.partiAbrogateDa = x.fonti
    """, {"parti": [x for x in lotto if "/art-" not in x["id"]]})

    conferma = g.query("""
        MATCH ()-[r:ABROGA]->() WITH count(r) AS archi
        MATCH (n:Norma) WHERE n.abrogata
        RETURN archi, count(n) AS marcate,
               size([x IN collect(n) WHERE x.abrogataDa IS NOT NULL]) AS conFonte
    """)[0]
    parz = g.query("""
        MATCH (a:Articolo) WHERE a.abrogato WITH count(a) AS articoli
        MATCH (c:Comma) WHERE c.abrogato RETURN articoli, count(c) AS commi
    """)[0]
    print(f"\n  scritto: {conferma['archi']} archi ABROGA, "
          f"{conferma['marcate']} norme marcate abrogata, "
          f"{conferma['conFonte']} con l'atto abrogante")
    print(f"           {parz['articoli']} articoli e {parz['commi']} commi "
          f"soppressi dentro atti vivi")

    # La data del calcolo va SUL GRAFO, non solo a schermo. Da quando la
    # decorrenza differita si confronta con oggi, questo indice invecchia da
    # solo: chi lo interroga fra sei mesi deve poter sapere quanto e' vecchio
    # e se c'e' qualcosa che nel frattempo e' maturato, senza dover leggere il
    # codice o ricordarsi una regola.
    prossima = next((a["quando"] for a in attesa if a["quando"]), None)
    g.query("""
        MERGE (s:StatoVigenza {id: 'abrogazioni'})
        SET s.calcolatoIl = date($oggi),
            s.clausoleInAttesa = $attesa,
            s.prossimaMaturazione = CASE WHEN $prossima IS NULL
                                         THEN null ELSE date($prossima) END,
            s.normeMarcate = $marcate, s.archi = $archi
    """, {"oggi": datetime.date.today().isoformat(),
          "attesa": len(attesa),
          "prossima": prossima.isoformat() if prossima else None,
          "marcate": conferma["marcate"], "archi": conferma["archi"]})
    print(f"\n  stato scritto sul grafo (:StatoVigenza) - calcolato il "
          f"{datetime.date.today()}")
    if attesa:
        print(f"  {len(attesa)} clausole aspettano di maturare; la prima il "
              f"{prossima or '(data non leggibile)'}:")
        for a in attesa[:5]:
            # str() prima dell'allineamento: un oggetto date non lo accetta e
            # la riga usciva con "<12" stampato al posto della data.
            print(f"    {str(a['quando'] or '?'):<12} {a['fonte']:<14} "
                  f"{a['testo'][:70]}")
        print("  Rieseguire questo script dopo quella data, altrimenti "
              "l'abrogazione non comparira' mai.")


if __name__ == "__main__":
    main()
