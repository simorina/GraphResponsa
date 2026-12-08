"""
Gli strumenti che l'agente puo' usare sul grafo, come tool LangChain.

Scelta di fondo: strumenti tipizzati, non Cypher generato dal modello.
`langchain-neo4j` offre GraphCypherQAChain, che traduce la domanda in Cypher -
ma richiede allow_dangerous_requests=True e su materia giuridica una query
sbagliata non produce un errore: produce una risposta plausibile e falsa.
Qui le query sono scritte e verificate una volta sola; il modello puo' solo
comporle.

La connessione passa da Neo4jGraph, il wrapper dell'integrazione ufficiale.

La docstring di ogni funzione diventa la descrizione che il modello legge per
decidere se usarla: e' documentazione operativa, non commento.
"""

import difflib
import hashlib
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_neo4j import Neo4jGraph

ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(ROOT / ".env")

# Un comma puo' essere lunghissimo: negli elenchi si tronca per non saturare il
# contesto, ma l'agente ha sempre leggi_articolo() per il testo integrale.
#
# A 1200 caratteri si tagliava il 6,5% dei commi; a 2000 si scende al 2,6%, e
# il costo in contesto resta modesto perche' i risultati sono otto. Cio' che
# resta tagliato viene ora dichiarato con `troncato: true`: prima il modello
# vedeva un testo mutilo senza sapere che mancava qualcosa, e non aveva motivo
# di chiamare leggi_articolo().
# Lo snippet di un risultato. Provato a 1.200 il 22/09 per spendere meno:
# e' andata al contrario. Con i passi tagliati il modello non trova quello che
# gli serve e compensa con altre chiamate - sulla domanda sulla guida in stato
# di ebbrezza 15 chiamate invece di 12, con quattro letture di articoli interi
# in piu' - e la domanda e' passata da 0,2435 a 0,2851 dollari. Stessa cosa su
# edilizia (0,0383 -> 0,0454) e trust (0,0128 -> 0,0269). I caratteri
# risparmiati costano meno del giro in piu'.
MAX_TESTO = 2000

_grafo = None


# Aura avverte che db.index.vector.queryNodes e' deprecata a ogni singola
# ricerca. La chiamata la fa LangChain, non noi, e non possiamo cambiarla:
# ottanta righe di avviso identico per ogni domanda seppellivano i log veri.
# Si spegne il logger e non il driver, perche' la notifica esce anche dalla
# connessione separata del vector store, che non passa da grafo().
logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)


def grafo() -> Neo4jGraph:
    """Connessione condivisa, aperta alla prima richiesta."""
    global _grafo
    if _grafo is None:
        _grafo = Neo4jGraph(
            url=os.environ["NEO4J_URI"],
            username=os.environ["NEO4J_USERNAME"],
            password=os.environ["NEO4J_PASSWORD"],
            database=os.environ.get("NEO4J_DATABASE", "neo4j"),
            # Lo schema non serve: non generiamo Cypher dal modello, e
            # ricavarlo a ogni avvio costa un giro di query inutile.
            refresh_schema=False,
        )
    return _grafo


# Quanto testo chiedere a Neo4j per un risultato: un carattere oltre MAX_TESTO,
# quanto basta per sapere se e' tagliato. Si chiedeva il testo intero, e un
# comma o un articolo possono superare il milione di caratteri (337 articoli
# oltre i 20.000 al 17/09): megabyte trasferiti a ogni ricerca per mostrarne
# duemila.
LETTI = MAX_TESTO + 1


# Le interrogazioni di una ricerca sono indipendenti, e in fila costavano la
# loro somma: 776 ms mediani, misurati il 17/09, di cui 221 per il ramo
# lessicale che aspettava il semantico. Due gruppi di thread, non uno: in
# _RAMI gira il ramo lessicale, che a sua volta lancia le sue interrogazioni
# in _QUERY e le aspetta. Con un gruppo solo, piu' ricerche contemporanee
# potrebbero occupare tutti i posti con rami in attesa di interrogazioni che
# non trovano piu' un posto dove girare. Le interrogazioni in _QUERY non ne
# lanciano altre.
_RAMI = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ramo")
_QUERY = ThreadPoolExecutor(max_workers=24, thread_name_prefix="query")

# Quanti altri punti dello stesso comma segnalare, oltre a quello mostrato.
ALTRI_PASSI = 3
# Nelle liste di atti collegati basta riconoscere l'atto: il titolo per esteso
# ("Decreto Delegato 7 agosto 2020 n.133 - Modifica delle procedure e delle
# modalita' di presentazione delle pratiche di concessione edilizia in
# sanatoria straordinaria") si ripete a ogni risultato e vale 140 caratteri.
TITOLO_IN_ELENCO = 70
NOVELLE_MOSTRATE = 2
# Per ogni novella, quanti altri commi dello stesso atto che riscrivono l'articolo.
ALTRI_COMMI = 3
# Il tetto ai risultati: l'agente ne ha chiesti fino a 15, e una chiamata sola
# e' arrivata a 42.223 caratteri.
LIMITE_MASSIMO = 10


def _taglia(testo, limite=MAX_TESTO):
    testo = (testo or "").strip()
    return testo if len(testo) <= limite else testo[:limite] + " [...]"


def _lucene(query):
    """Neutralizza la sintassi Lucene: la query e' italiano, non un'espressione.

    `db.index.fulltext.queryNodes` passa la stringa al parser di Lucene, che su
    una parentesi non bilanciata solleva un errore invece di cercare. Misurato:
    "art. 47 lettera a) b) c) sosta" faceva fallire la consultazione, e l'agente
    scrive query cosi' ogni volta che riformula citando un elenco di lettere.
    Colpisce anche l'utente che digita "art. 47 (comma 2)".

    Si sfugge ogni carattere speciale perche' qui nessuno vuole davvero gli
    operatori: chi cerca "AND" intende la parola, non la congiunzione booleana.
    """
    speciali = set('+-&|!(){}[]^"~*?:' + '\\' + '/')
    fuori = "".join('\\' + c if c in speciali else c for c in (query or ""))
    return fuori.strip() or '""'


def _prefissi_titolo(testo):
    """La ricerca nei titoli per inizio di parola.

    L'indice dei titoli non riduce le parole alla radice: "trust" non trovava
    "Adesione alla Convenzione sulla Legge applicabile ai Trusts", cioe' la
    Convenzione dell'Aja, e un elenco "completo" delle norme sul trust la
    perdeva. Ogni parola di almeno quattro lettere diventa un prefisso.
    """
    parole = _lucene(testo).split()
    return " ".join(p + "*" if len(p) >= 4 and p.isalnum() else p for p in parole) or '""'


assert _prefissi_titolo("trust fiduciari (a)") == "trust* fiduciari* \\(a\\)"


def _firma(testo):
    """Impronta del testo, per riconoscere i passi identici.

    Lo stesso comma ricorre in archivio sotto piu' atti: un decreto che ne
    ripubblica un altro, una versione consolidata accanto all'originale, un
    id qualificato per collisione. Sono atti distinti e vanno tenuti distinti,
    ma mostrarne il testo due volte consuma i posti utili senza aggiungere
    nulla: misurato su dieci domande poste in lingua corrente, il 21% dei
    risultati era una ripetizione, e su una domanda 5 posti su 8.
    """
    return hashlib.md5(re.sub(r"\W+", "", (testo or "").lower())[:300].encode()).hexdigest()


def _troncato(testo, limite=MAX_TESTO):
    return len((testo or "").strip()) > limite


# --------------------------------------------------------------- strumenti

# --------------------------------------------------------------- ricerca ibrida

INDICE_VETTORIALE = "commi_vettoriale"
INDICE_KEYWORD = "testo_normativo"
MODELLO_EMBEDDING = "voyage-4"

# La retrieval_query gira DOPO il match vettoriale, con `node` e `score` gia'
# disponibili: e' il punto in cui si risale il grafo. Ricerca semantica e
# navigazione delle relazioni diventano cosi' una query sola.
RISALITA = """
// L'indice full-text copre Comma E Articolo, rubriche comprese. La versione
// precedente pretendeva (art)-[:HA_COMMA]->(node): un Articolo agganciato per
// la sua rubrica produceva zero righe e spariva senza errore, proprio mentre
// l'indice lo aveva trovato per primo. La rubrica e' la riga piu' densa di
// senso di un articolo - "(Incompatibilita' con altre cariche)" - e perderla
// era il difetto piu' costoso del recupero.
OPTIONAL MATCH (padre:Articolo)-[:HA_COMMA]->(node)
WITH node, score,
     coalesce(padre, CASE WHEN node:Articolo THEN node END) AS art
WHERE art IS NOT NULL
MATCH (norma:Norma)-[:HA_ARTICOLO]->(art)
RETURN node.testo AS text, score,
       {normaId: norma.id, normaTitolo: norma.titolo,
        anno: norma.anno,
        inVigoreDal: toString(norma.dataEntrataVigore),
        dataAtto: toString(norma.data),
        articolo: art.numero, rubrica: art.rubrica,
        partizioneTitolo: art.titolo, partizioneCapo: art.capoRubrica,
        comma: CASE WHEN node:Comma THEN node.numero ELSE null END} AS metadata
"""

_vettoriale = "non_provato"   # None = non disponibile, altrimenti lo store


def ricerca_vettoriale():
    """Il vector store ibrido, se gli embedding sono stati calcolati.

    Restituisce None finche' 07_embeddings.py non e' stato eseguito: cosi' la
    ricerca continua a funzionare in sola modalita' full-text.
    """
    global _vettoriale
    if _vettoriale != "non_provato":
        return _vettoriale
    try:
        from langchain_neo4j import Neo4jVector
        from langchain_voyageai import VoyageAIEmbeddings
        _vettoriale = Neo4jVector.from_existing_index(
            embedding=VoyageAIEmbeddings(
                model=MODELLO_EMBEDDING,
                api_key=os.environ["VOYAGE_API_KEY"],
            ),
            url=os.environ["NEO4J_URI"],
            username=os.environ["NEO4J_USERNAME"],
            password=os.environ["NEO4J_PASSWORD"],
            database=os.environ.get("NEO4J_DATABASE", "neo4j"),
            index_name=INDICE_VETTORIALE,
            # NON "hybrid": la fusione dell'integrazione normalizza ogni ramo
            # sul proprio massimo e poi prende il maggiore, cosi' il primo
            # risultato lessicale vale SEMPRE 1.000 e pareggia col primo
            # vettoriale, spazzatura compresa. Misurato: su "quanto costa
            # spedire una raccomandata" il ramo lessicale portava in cima la
            # convocazione di un consiglio d'amministrazione (aggancio su
            # "spedire") mentre quello semantico trovava il "Diritto di
            # raccomandazione" del D-37/1947. Qui si prende la sola semantica
            # e si fonde a valle con _fondi(), a ranghi reciproci.
            search_type="vector",
            retrieval_query=RISALITA,
        )
    except Exception:
        _vettoriale = None    # indice assente o chiave mancante
    return _vettoriale


def _full_text(query, limite, dal_anno=None, al_anno=None, prefissi=None,
               escludi_abrogati=False, norme=None):
    """Ricerca lessicale: la riserva quando il vettoriale non e' disponibile.

    Con `norme` resta dentro quegli atti. L'indice full-text non sa filtrare
    per atto, ma restituisce tutti i passi che corrispondono e il filtro viene
    dopo: dentro l'atto non se ne perde nessuno.
    """
    commi = _QUERY.submit(grafo().query, """
        CALL db.index.fulltext.queryNodes('testo_normativo', $query)
        YIELD node, score
        // Anche qui l'articolo agganciato per la rubrica va tenuto, non scartato.
        OPTIONAL MATCH (padre:Articolo)-[:HA_COMMA]->(node)
        WITH node, score,
             coalesce(padre, CASE WHEN node:Articolo THEN node END) AS art
        WHERE art IS NOT NULL
        MATCH (norma:Norma)-[:HA_ARTICOLO]->(art)
        // Stessa guardia: il ramo lessicale puo' agganciare quelle
        // intestazioni per la loro rubrica.
        WHERE node.testo IS NOT NULL AND trim(node.testo) <> ''
          AND ($dal_anno IS NULL OR norma.anno >= $dal_anno)
          AND ($al_anno IS NULL OR norma.anno <= $al_anno)
          AND ($prefissi IS NULL OR split(norma.id, '-')[0] IN $prefissi)
          AND ($norme IS NULL OR norma.id IN $norme)
          AND (NOT $escludi_abrogati OR NOT (coalesce(norma.abrogata, false)
               OR coalesce(node.abrogato, false) OR coalesce(art.abrogato, false)))
        RETURN norma.id AS normaId, norma.titolo AS normaTitolo,
               norma.anno AS anno,
               toString(norma.dataEntrataVigore) AS inVigoreDal,
               toString(norma.data) AS dataAtto,
               art.numero AS articolo, art.rubrica AS rubrica,
               art.titolo AS partizioneTitolo, art.capoRubrica AS partizioneCapo,
               CASE WHEN node:Comma THEN node.numero ELSE null END AS comma,
               left(node.testo, $letti) AS testo,
               coalesce(art.urlDocumento, norma.urlDocumento) AS urlDocumento,
               art.paginaDocumento AS paginaDocumento,
               norma.abrogata AS abrogata, norma.abrogataDa AS abrogataDa,
               coalesce(node.abrogato, art.abrogato) AS passoAbrogato,
               coalesce(node.abrogatoDa, art.abrogatoDa) AS passoAbrogatoDa,
               [i IN range(0, size(coalesce(art.partiAbrogate, [])) - 1) | art.partiAbrogate[i] + ' (abrogata da ' + art.partiAbrogateDa[i] + ')']
                 + [i IN range(0, size(coalesce(norma.partiAbrogate, [])) - 1) | norma.partiAbrogate[i] + ' (abrogata da ' + norma.partiAbrogateDa[i] + ')'] AS partiAbrogate,
               [(norma)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata,
               score AS punteggio
        ORDER BY score DESC, norma.anno DESC LIMIT $ampio
    """, {"query": _lucene(query), "limite": limite, "ampio": limite * 3,
          "dal_anno": dal_anno, "al_anno": al_anno, "prefissi": prefissi,
          "norme": norme, "escludi_abrogati": bool(escludi_abrogati), "letti": LETTI})
    filtri = {"dal_anno": dal_anno, "al_anno": al_anno, "prefissi": prefissi,
              "norme": norme, "escludi_abrogati": bool(escludi_abrogati)}
    frammenti = _QUERY.submit(_frammenti, query, limite * 3, True, **filtri)
    righe = _intreccia(commi.result(), frammenti.result())

    # Stessa potatura dei doppioni del ramo ibrido: due rami, una semantica.
    tenute, viste = [], {}
    for r in righe:
        impronta = r.get("impronta") or _firma(r["testo"])
        if impronta in viste:
            gia = viste[impronta]
            scelto = _accorpa(gia, r)
            if scelto is not gia:
                tenute[next(i for i, x in enumerate(tenute) if x is gia)] = scelto
                viste[impronta] = scelto
            continue
        viste[impronta] = r
        tenute.append(r)
        if len(tenute) >= limite:
            break
    for i, r in enumerate(tenute, 1):
        r["rango"] = i
        r["troncato"] = _troncato(r["testo"])
        r["testo"] = _taglia(r["testo"])
    return tenute


# Fusione a ranghi reciproci: punteggio = peso / (K + rango), sommato sui rami.
#
# I due parametri sono tarati, non scelti, e la taratura e' stata rifatta dopo
# aver vettorializzato le rubriche degli articoli (07b_embeddings_rubriche.py).
# Misurando il rango reciproco medio su tre famiglie di prove - domande in
# lingua corrente, trappole lessicali su parole comuni, ricerca per rubrica:
#
#     peso   colloquiali  trappole  rubriche   media
#     0.00       1.000      0.750     0.312    0.688   <- solo semantico
#     0.30       1.000      0.750     0.542    0.764
#     0.50       1.000      0.750     0.875    0.875
#     0.75       1.000      0.750     1.000    0.917   <- scelto
#     1.00       0.900      0.667     1.000    0.856
#
# Prima che gli articoli avessero un embedding il peso ottimale era 1.5, e
# c'era un compromesso obbligato: alzandolo si trovavano le rubriche ma
# tornavano le trappole, e viceversa. Vettorializzare le rubriche ha tolto il
# compromesso - ora 1.000 su entrambe insieme - e ha dimezzato il peso che
# serve al ramo lessicale.
#
# Il lessicale resta comunque acceso: a peso zero le rubriche scendono da
# 1.000 a 0.312, perche' l'embedding di una rubrica coglie il senso ma non la
# corrispondenza letterale, ed e' letteralmente che si cerca un articolo di
# cui si conosce il nome.
# Quanti candidati pescare per ramo, in multipli di `limite`. Piu' e' largo,
# piu' e' probabile che il passo giusto sia nel bacino - il riordino e la
# fusione possono solo ordinare cio' che ricevono, non ripescare cio' che
# manca - ma oltre un certo punto si aggiunge solo rumore.
AMPIEZZA = 3
K_RRF = 20
PESO_SEMANTICO = 1.0
PESO_LESSICALE = 0.75


# Due indici vettoriali, non uno. `commi_vettoriale` sta su Comma.embedding,
# `rubriche_vettoriale` su Articolo.embedding: un articolo non ha un embedding
# dei suoi commi, ha quello della propria rubrica, preceduta dal titolo della
# norma (vedi 07b_embeddings_rubriche.py). Senza il secondo, cercare per
# rubrica - come cerca un giurista - era possibile solo dal ramo lessicale.
INDICE_RUBRICHE = "rubriche_vettoriale"

# Le risalite partono da `node` e `score`, i candidati che danno _candidati():
# i vicini dall'indice o, dentro un atto, il confronto con tutti i suoi nodi.
RISALITA_COMMI = """
MATCH (art:Articolo)-[:HA_COMMA]->(node)
MATCH (norma:Norma)-[:HA_ARTICOLO]->(art)
// Un nodo senza testo non e' un risultato. 28 :Articolo esistono come sola
// intestazione: negli Allegati dei decreti sulle violazioni amministrative
// compaiono righe come "Art. 50 (Alterazione di marche)" che rimandano a un
// altro atto e non hanno un corpo. Uscivano fra i risultati col testo vuoto,
// misurato al secondo posto cercando la loro stessa rubrica.
WHERE node.testo IS NOT NULL AND trim(node.testo) <> ''
  AND ($dal_anno IS NULL OR norma.anno >= $dal_anno)
  AND ($al_anno IS NULL OR norma.anno <= $al_anno)
  AND ($prefissi IS NULL OR split(norma.id, '-')[0] IN $prefissi)
  AND ($norme IS NULL OR norma.id IN $norme)
  AND (NOT $escludi_abrogati OR NOT (coalesce(norma.abrogata, false)
       OR coalesce(node.abrogato, false) OR coalesce(art.abrogato, false)))
RETURN norma.id AS normaId, norma.titolo AS normaTitolo, norma.anno AS anno,
       toString(norma.dataEntrataVigore) AS inVigoreDal,
       toString(norma.data) AS dataAtto,
       art.numero AS articolo, art.rubrica AS rubrica,
       art.titolo AS partizioneTitolo, art.capoRubrica AS partizioneCapo,
       node.numero AS comma, left(node.testo, $letti) AS testo,
       coalesce(art.urlDocumento, norma.urlDocumento) AS urlDocumento,
       art.paginaDocumento AS paginaDocumento,
       norma.abrogata AS abrogata, norma.abrogataDa AS abrogataDa,
       coalesce(node.abrogato, art.abrogato) AS passoAbrogato,
       coalesce(node.abrogatoDa, art.abrogatoDa) AS passoAbrogatoDa,
       [i IN range(0, size(coalesce(art.partiAbrogate, [])) - 1) | art.partiAbrogate[i] + ' (abrogata da ' + art.partiAbrogateDa[i] + ')']
         + [i IN range(0, size(coalesce(norma.partiAbrogate, [])) - 1) | norma.partiAbrogate[i] + ' (abrogata da ' + norma.partiAbrogateDa[i] + ')'] AS partiAbrogate,
       [(norma)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata,
       score AS punteggio
ORDER BY score DESC
"""

RISALITA_RUBRICHE = """
WITH node AS art, score
MATCH (norma:Norma)-[:HA_ARTICOLO]->(art)
// Un nodo senza testo non e' un risultato. 28 :Articolo esistono come sola
// intestazione: negli Allegati dei decreti sulle violazioni amministrative
// compaiono righe come "Art. 50 (Alterazione di marche)" che rimandano a un
// altro atto e non hanno un corpo. Uscivano fra i risultati col testo vuoto,
// misurato al secondo posto cercando la loro stessa rubrica.
WHERE art.testo IS NOT NULL AND trim(art.testo) <> ''
  AND ($dal_anno IS NULL OR norma.anno >= $dal_anno)
  AND ($al_anno IS NULL OR norma.anno <= $al_anno)
  AND ($prefissi IS NULL OR split(norma.id, '-')[0] IN $prefissi)
  AND ($norme IS NULL OR norma.id IN $norme)
  AND (NOT $escludi_abrogati OR NOT (coalesce(norma.abrogata, false)
       OR coalesce(art.abrogato, false)))
RETURN norma.id AS normaId, norma.titolo AS normaTitolo, norma.anno AS anno,
       toString(norma.dataEntrataVigore) AS inVigoreDal,
       toString(norma.data) AS dataAtto,
       art.numero AS articolo, art.rubrica AS rubrica,
       art.titolo AS partizioneTitolo, art.capoRubrica AS partizioneCapo,
       null AS comma, left(art.testo, $letti) AS testo,
       coalesce(art.urlDocumento, norma.urlDocumento) AS urlDocumento,
       art.paginaDocumento AS paginaDocumento,
       norma.abrogata AS abrogata, norma.abrogataDa AS abrogataDa,
       art.abrogato AS passoAbrogato, art.abrogatoDa AS passoAbrogatoDa,
       [i IN range(0, size(coalesce(art.partiAbrogate, [])) - 1) | art.partiAbrogate[i] + ' (abrogata da ' + art.partiAbrogateDa[i] + ')']
         + [i IN range(0, size(coalesce(norma.partiAbrogate, [])) - 1) | norma.partiAbrogate[i] + ' (abrogata da ' + norma.partiAbrogateDa[i] + ')'] AS partiAbrogate,
       [(norma)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata
ORDER BY score DESC
"""


# I commi lunghissimi hanno anche i loro frammenti (19_frammenti.py), con un
# vettore e un indice full-text propri: un comma di 338.513 caratteri - i
# profili di ruolo del DD-165-2014 - aveva un vettore che non somigliava a
# nessuna domanda, e "OPSPAMMI", che vi compare, non lo trovava. Un frammento
# trovato si presenta come il suo comma, col passo al posto dell'inizio.
INDICE_FRAMMENTI = "frammenti_vettoriale"
INDICE_TESTO_FRAMMENTI = "testo_frammenti"

FRAMMENTO_AL_COMMA = """
MATCH (node:Comma)-[:HA_FRAMMENTO]->(fr)
MATCH (art:Articolo)-[:HA_COMMA]->(node)
MATCH (norma:Norma)-[:HA_ARTICOLO]->(art)
WHERE ($dal_anno IS NULL OR norma.anno >= $dal_anno)
  AND ($al_anno IS NULL OR norma.anno <= $al_anno)
  AND ($prefissi IS NULL OR split(norma.id, '-')[0] IN $prefissi)
  AND ($norme IS NULL OR norma.id IN $norme)
  AND (NOT $escludi_abrogati OR NOT (coalesce(norma.abrogata, false)
       OR coalesce(node.abrogato, false) OR coalesce(art.abrogato, false)))
RETURN norma.id AS normaId, norma.titolo AS normaTitolo, norma.anno AS anno,
       toString(norma.dataEntrataVigore) AS inVigoreDal,
       toString(norma.data) AS dataAtto,
       art.numero AS articolo, art.rubrica AS rubrica,
       art.titolo AS partizioneTitolo, art.capoRubrica AS partizioneCapo,
       node.numero AS comma, fr.testo AS testo,
       fr.da AS daCarattere, size(node.testo) AS lunghezzaComma,
       left(node.testo, 1000) AS inizioComma,
       coalesce(art.urlDocumento, norma.urlDocumento) AS urlDocumento,
       art.paginaDocumento AS paginaDocumento,
       norma.abrogata AS abrogata, norma.abrogataDa AS abrogataDa,
       coalesce(node.abrogato, art.abrogato) AS passoAbrogato,
       coalesce(node.abrogatoDa, art.abrogatoDa) AS passoAbrogatoDa,
       [i IN range(0, size(coalesce(art.partiAbrogate, [])) - 1) | art.partiAbrogate[i] + ' (abrogata da ' + art.partiAbrogateDa[i] + ')']
         + [i IN range(0, size(coalesce(norma.partiAbrogate, [])) - 1) | norma.partiAbrogate[i] + ' (abrogata da ' + norma.partiAbrogateDa[i] + ')'] AS partiAbrogate,
       [(norma)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata,
       score AS punteggio
ORDER BY score DESC
"""
RISALITA_FRAMMENTI = "WITH node AS fr, score" + FRAMMENTO_AL_COMMA
LESSICALE_FRAMMENTI = ("CALL db.index.fulltext.queryNodes('" + INDICE_TESTO_FRAMMENTI
                       + "', $query) YIELD node AS fr, score" + FRAMMENTO_AL_COMMA
                       + " LIMIT $ampio")


# Da dove vengono i candidati del ramo semantico: su tutto l'archivio
# dall'indice vettoriale; dentro un atto (cerca_testo con norma_id)
# confrontando la domanda con ciascuno dei suoi commi, rubriche e frammenti.
#
# Dentro un atto l'indice non serve. Restituisce i k vicini di tutto
# l'archivio PRIMA che il filtro scarti, e fra le poche decine di passi piu'
# simili alla domanda, su quasi 180.000 commi, quelli di un atto di dieci articoli
# non ci sono quasi mai: la ricerca nell'atto sarebbe uscita vuota proprio
# quando l'atto contiene la risposta. I commi di un atto sono al piu' qualche
# migliaio (1.957 il DC-61-2024, il piu' grosso; 916 il Codice Penale), e
# confrontarli tutti costava, misurato l'08/12/2026, fra 30 e 250 ms a cache
# calda e fino a due secondi la prima volta; i tre confronti girano in
# parallelo. In cambio il confronto e' esatto, dove l'indice e' approssimato,
# e il punteggio e' lo stesso dell'indice (il coseno, verificato sui primi
# vicini), quindi commi e frammenti restano confrontabili in _intreccia().
DALL_INDICE = "CALL db.index.vector.queryNodes($indice, $k, $vettore) YIELD node, score\n"


def _nell_atto(percorso):
    """I $k nodi di `percorso` piu' vicini alla domanda, negli atti di $norme."""
    return ("MATCH (atto:Norma) WHERE atto.id IN $norme\n"
            f"MATCH (atto)-[:HA_ARTICOLO]->{percorso}\n"
            "WHERE node.embedding IS NOT NULL\n"
            "WITH node, vector.similarity.cosine(node.embedding, $vettore) AS score\n"
            "ORDER BY score DESC LIMIT $k\n")


NELL_ATTO = {
    INDICE_VETTORIALE: _nell_atto("(:Articolo)-[:HA_COMMA]->(node:Comma)"),
    INDICE_RUBRICHE: _nell_atto("(node:Articolo)"),
    INDICE_FRAMMENTI: _nell_atto("(:Articolo)-[:HA_COMMA]->(:Comma)-[:HA_FRAMMENTO]->(node:Frammento)"),
}


def _candidati(indice, norme):
    return NELL_ATTO[indice] if norme else DALL_INDICE


def _intreccia(commi, frammenti):
    """Commi e frammenti in una lista sola, ordinata per punteggio.

    Non a ranghi reciproci: la lista dei frammenti ha sempre un primo
    classificato, anche quando non c'entra nulla, e fonderla alla pari avrebbe
    messo un pezzo di tabella in cima a ogni ricerca. I punteggi invece si
    confrontano: i vettori vengono dallo stesso modello, e i due indici
    full-text usano lo stesso analizzatore.

    Di ogni comma resta la voce migliore. Se il comma e' uscito intero e un
    suo frammento piu' in basso, si mostra il frammento: di un comma di
    300.000 caratteri l'inizio non dice perche' e' stato trovato.
    """
    for r in commi:
        r["impronta"] = _firma(r.get("testo"))
    for r in frammenti:
        r["impronta"] = _firma(r.pop("inizioComma", None) or r.get("testo"))
    tenute, per_comma = [], {}
    for r in sorted(commi + frammenti, key=lambda x: -(x.get("punteggio") or 0)):
        chiave = (r.get("normaId"), str(r.get("articolo")), str(r.get("comma")))
        gia = per_comma.get(chiave)
        if gia is None:
            per_comma[chiave] = r
            tenute.append(r)
        elif r.get("daCarattere") is not None:
            if gia.get("daCarattere") is None:
                gia.update(testo=r["testo"], daCarattere=r["daCarattere"],
                           lunghezzaComma=r.get("lunghezzaComma"))
            else:
                _aggiungi_passi(gia, [r["daCarattere"]])
    for r in tenute:
        r.pop("punteggio", None)
    return tenute


def _aggiungi_passi(riga, posizioni):
    """Annota altri punti dello stesso comma che corrispondono alla ricerca.

    Nei testi ripetitivi - lo schema XBRL dei bilanci, gli elenchi di
    prestazioni sanitarie - il passo migliore per punteggio non e' sempre
    quello che risponde: misurato su 60 domande, 9 volte il comma era giusto e
    il passo mostrato un altro. Con le posizioni degli altri, l'agente li apre
    con leggi_articolo(da_carattere=...) invece di scorrere il comma.
    """
    altri = riga.setdefault("altriPassi", [])
    for d in posizioni:
        if d is not None and d != riga.get("daCarattere") and d not in altri \
                and len(altri) < ALTRI_PASSI:
            altri.append(d)


def _frammenti(query_o_vettore, k, lessicale, **filtri):
    """I frammenti piu' vicini, gia' risaliti al comma. [] se l'indice manca."""
    try:
        if lessicale:
            return grafo().query(LESSICALE_FRAMMENTI, {
                "query": _lucene(query_o_vettore), "ampio": k, **filtri})
        return grafo().query(_candidati(INDICE_FRAMMENTI, filtri.get("norme")) + RISALITA_FRAMMENTI, {
            "indice": INDICE_FRAMMENTI, "k": k, "vettore": query_o_vettore, **filtri})
    except Exception:
        return []


def _vettore_domanda(query):
    """La domanda in 1024 numeri. None se gli embedding non sono disponibili.

    Si vettorializza UNA volta sola e si interrogano entrambi gli indici con lo
    stesso vettore: passando dallo store di LangChain, che vettorializza da se'
    a ogni ricerca, si pagherebbe Voyage due volte per la stessa domanda.
    """
    store = ricerca_vettoriale()
    if store is None:
        return None
    try:
        return store.embedding.embed_query(query)
    except Exception:
        return None


# Con un filtro attivo il ramo vettoriale pesca piu' largo. L'indice restituisce
# i k vicini PRIMA che il filtro scarti: per l'anno non e' servito - misurato,
# con dal_anno 2000, 2015 e 2022 i risultati restavano otto - ma un tipo raro e'
# un'altra cosa. Le leggi costituzionali sono 17 atti su 11.052, e fra i 24
# vicini piu' simili di una domanda qualunque possono non comparire mai.
AMPIEZZA_FILTRATA = 8


def _semantico(query, limite, dal_anno=None, al_anno=None, prefissi=None,
               escludi_abrogati=False, norme=None):
    """I due indici vettoriali fusi in una lista sola. None se non disponibili."""
    vettore = _vettore_domanda(query)
    if vettore is None:
        return None
    # `norme` non allarga: dentro un atto i candidati sono gia' tutti suoi
    # (vedi _candidati), e gli altri filtri scartano dopo, come con l'indice.
    filtrato = any(v is not None for v in (dal_anno, al_anno, prefissi)) or escludi_abrogati
    k = limite * AMPIEZZA_FILTRATA if filtrato else limite
    filtri = {"dal_anno": dal_anno, "al_anno": al_anno, "prefissi": prefissi,
              "norme": norme, "escludi_abrogati": bool(escludi_abrogati)}
    futuri = [_QUERY.submit(grafo().query, _candidati(indice, norme) + risalita, {
                  "indice": indice, "k": k, "vettore": vettore, "letti": LETTI, **filtri})
              for indice, risalita in ((INDICE_VETTORIALE, RISALITA_COMMI),
                                       (INDICE_RUBRICHE, RISALITA_RUBRICHE))]
    frammenti = _QUERY.submit(_frammenti, vettore, k, False, **filtri)
    liste = []
    for futuro in futuri:
        try:
            liste.append(futuro.result())
        except Exception:
            # L'indice delle rubriche puo' non esserci ancora: si prosegue con
            # quello dei commi invece di far fallire tutta la ricerca.
            continue
    if not liste:
        return None
    liste[0] = _intreccia(liste[0], frammenti.result())
    # I commi pesano piu' delle rubriche: una rubrica dice di cosa tratta
    # l'articolo, un comma contiene la disposizione. Ma una rubrica centrata
    # vale piu' di un comma alla lontana, quindi non si azzera.
    return _fondi([(liste[0], 1.0)] + [(l, 0.7) for l in liste[1:]],
                  limite, taglia=False)


MODELLO_RERANK = "rerank-2.5"
RERANK = os.environ.get("RERANK", "").lower() in ("1", "si", "true")
_riordinatore = "non_provato"


def _rerank(query, righe, limite):
    """Riordina i candidati con un cross-encoder, che legge domanda e testo insieme.

    Il bi-encoder confronta due vettori calcolati separatamente; il cross-encoder
    guarda la coppia, quindi coglie sfumature che la distanza fra vettori perde.
    Puo' solo riordinare cio' che riceve: se il passo giusto non e' fra i
    candidati, nessun riordino lo fa comparire.

    La rubrica entra nel testo dato al riordinatore: e' la riga piu' densa di
    senso dell'articolo, e senza di essa il modello non vedrebbe proprio il
    dato su cui si gioca la corrispondenza letterale.
    """
    global _riordinatore
    if _riordinatore == "non_provato":
        try:
            import voyageai
            _riordinatore = voyageai.Client(api_key=os.environ["VOYAGE_API_KEY"])
        except Exception:
            _riordinatore = None
    if _riordinatore is None or not righe:
        return righe[:limite]
    documenti = [((r.get("rubrica") or "") + " " + (r.get("testo") or ""))[:2000]
                 for r in righe]
    try:
        esito = _riordinatore.rerank(query=query, documents=documenti,
                                     model=MODELLO_RERANK, top_k=limite)
    except Exception:
        return righe[:limite]
    return [righe[x.index] for x in esito.results]


# Le formule con cui un atto riscrive un altro: "e' cosi' sostituito", "sono
# abrogati", "e' aggiunto il seguente articolo". Distinguono la novella vera
# dal semplice rimando - "i soggetti in possesso dei requisiti di cui
# all'articolo 3" cita l'articolo senza toccarlo - e l'apostrofo va in una
# classe di caratteri perche' gli atti usano ' e ’ indifferentemente.
#
# NON si usa \b davanti a "è": in Java - il motore che sta dietro a `=~` di
# Cypher - \w e' ASCII, quindi fra uno spazio e una vocale accentata NON c'e'
# confine di parola e l'espressione non agganciava mai nulla. Misurato: "e'
# cosi' sostituito" dava riscrive=false. Il confine si scrive a mano.
#
# L'avverbio in mezzo ("sono definitivamente abrogati", "e' integralmente
# sostituito") faceva perdere proprio le clausole piu' nette: l'art. 44 della
# L. 157/2022, riscritto da tre decreti nel 2024, abroga cosi'.
RISCRITTURA = (r"(?is).*(?:^|[\s,;:.(«\"])(?:è|e['’]|sono|viene|vengono)\s+"
               r"(?:cos[ìi]['’]?\s+)?(?:[a-z]+mente\s+)?"
               r"(?:sostituit|modificat|abrogat|aggiunt|inserit|soppress)\w*.*")

# La formula da sola dice che il comma riscrive QUALCOSA, non COSA. Una novella
# rimanda spesso ad altri atti nel testo che inserisce: "Il primo comma
# dell'articolo 42 della Legge 22 dicembre 1972 n.41 e' cosi' modificato: «...
# secondo le modalita' previste dagli articoli 2 e 3 della Legge 7 giugno 1977
# n.30»" riscrive l'art. 42 della L. 41/1972 e degli artt. 2 e 3 della L.
# 30/1977 parla soltanto. Misurato il 25/09: la L. 128/1997 risultava aver
# riscritto l'art. 2 della L. 30/1977, e l'agente, a chi chiedeva la storia di
# quell'articolo, contava una modifica mai avvenuta.
#
# Percio' la regex resta in Cypher solo come filtro, e il bersaglio si
# controlla qui: l'articolo citato deve essere nominato nella parte del comma
# che comanda, fuori dal testo nuovo fra virgolette. Misurato il 25/09 sulle
# 7.178 citazioni verso atti anteriori che la sola formula marcava: 969 cadono,
# e su novanta estratte a caso erano rimandi quasi tutte. Le forme che il
# primo tentativo perdeva sono in scripts/prova_riscritture.py.
FORMULA_RISCRITTURA = re.compile(
    r"(?:^|[\s,;:.(«\"])(?:è|e['’]|sono|viene|vengono)\s+(?:cos[ìi]['’]?\s+)?"
    r"(?:[a-z]+mente\s+)?(sostituit|modificat|abrogat|aggiunt|inserit|soppress)\w*", re.I)
# Una frase finisce al punto seguito da maiuscola: "n.41." e "art. 5" no. Ne'
# dopo un'abbreviazione ("Mod. IGR", "Cap. II"), che non chiude nulla.
FINE_FRASE = re.compile(r"\.\s+(?=[A-ZÀÈÉÌÒÙ])")
ABBREVIAZIONE = re.compile(r"(?:^|[\s(])(?:[A-Z][a-z]{0,3}|[A-Za-z])$")
# Un riferimento puntuale: "articolo 42", "art. 5", "n.41", "41/1972", un codice.
RIFERIMENTO = re.compile(r"\bart(?:icol[oi])?\.?\s*\d|\bn\.?\s*°?\s*\d|\d\s*/\s*\d{2,4}\b"
                         r"|\bcodice\b", re.I)
# Gli atti che i testi nominano per nome e non per numero.
CODICI = ("codice di procedura penale", "codice di procedura civile", "codice penale")
# L'intestazione di un elenco di modifiche, che puo' chiudersi col punto prima
# delle formule: "All'articolo 5 della Legge 27 marzo 1981 n.26 sono apportate
# le modifiche che seguono. Il primo comma e' abrogato e sostituito...".
INTESTAZIONE = re.compile(r"\bapportat\w*\s+(?:le\s+)?(?:seguenti\s+)?(?:modific|integrazion|variazion)"
                          r"|\ba\s+(?:parziale\s+)?modifica\s+d", re.I)
TESTO_NUOVO = re.compile(r"sostituit|modificat|aggiunt|inserit", re.I)
ARTICOLO_NUMERATO = re.compile(r"(\d+)(?:[\s-]*([a-z]+))?", re.I)
# Un numero che non e' quello di un articolo: "n.15", "15/1983", "11 febbraio",
# "5° comma", "comma 15".
PRIMA_NON_ARTICOLO = re.compile(r"(?:\bn(?:ro|um(?:ero)?)?\.?\s*°?|/|\b(?:comm[ai]|letter[ae]|punt[oi]"
                                r"|numer[oi]|capovers[oi])\s)\s*$", re.I)
DOPO_NON_ARTICOLO = re.compile(r"\s*(?:/\s*\d|[°º]|(?:gennaio|febbraio|marzo|aprile|maggio|giugno|luglio"
                               r"|agosto|settembre|ottobre|novembre|dicembre)\b)", re.I)


def _virgolette(testo, dentro=False):
    """Il comma diviso fra l'ordine e il testo che inserisce, quello fra
    virgolette dritte, tonde o caporali, anche annidate: con dentro=False resta
    l'ordine, con dentro=True il testo nuovo. Stessa lunghezza del comma, con
    spazi al posto delle parti tolte, perche' le posizioni valgano per tutti.

    La virgoletta dritta non dice se apre o chiude, e contarle non basta: un
    comma che comincia dentro una citazione ("... multipli". e. L'ultimo comma
    dell'articolo 7 ... e' sostituito dal seguente: "Il capitale ...") le
    rovescerebbe tutte. Lo dice il contesto: apre dopo uno spazio e davanti a
    una parola, chiude dopo una parola."""
    testo = testo or ""
    parti, aperte, dritte = [], 0, False
    for i, ch in enumerate(testo):
        if ch in "“«":
            aperte += 1
        elif ch in "”»":
            aperte = max(0, aperte - 1)
        elif ch == '"':
            prima = testo[i - 1] if i else " "
            dopo = testo[i + 1] if i + 1 < len(testo) else " "
            if prima in " \n\t:(" and not dopo.isspace():
                dritte = True
            elif not prima.isspace() and (dopo.isspace() or dopo in ".,;:)"):
                dritte = False
            else:
                dritte = not dritte
        elif bool(aperte or dritte) == dentro:
            parti.append(ch)
            continue
        parti.append(" ")
    return "".join(parti)


def _frasi(testo):
    inizi = [0] + [m.end() for m in FINE_FRASE.finditer(testo)
                   if not ABBREVIAZIONE.search(testo[max(0, m.start() - 5):m.start()])]
    return list(zip(inizi, inizi[1:] + [len(testo)]))


def _ordini(testo, ordine):
    """(passo, abroga) per ogni ordine di modifica del comma; `ordine` e' il
    testo in cui cercarli, della stessa lunghezza.

    Una frase con la formula. Se il bersaglio e' nominato prima ("L'articolo 5
    ... e' cosi' sostituito:"), quello che segue i due punti e' testo nuovo, e
    si taglia. Se viene dopo ("Sono abrogati: a) l'articolo 3 della Legge
    ..."), i due punti aprono proprio l'elenco dei bersagli.

    Un'abrogazione pura si legge sul comma intero, virgolette comprese, fino
    alla prossima frase che inserisce testo nuovo: le sue virgolette racchiudono
    titoli, non testo nuovo, e spesso si annidano male ("Legge 4 marzo 1993 n.36
    “Integrazioni e modifiche della Legge ... “Normativa ...”"), nascondendo il
    resto dell'elenco. E le voci dell'elenco possono aprirsi con la maiuscola
    e sembrare frasi nuove.
    """
    frasi = _frasi(ordine)
    for i, (s, e) in enumerate(frasi):
        frase = ordine[s:e]
        if INTESTAZIONE.search(frase):
            yield ordine[s:], False
            continue
        m = FORMULA_RISCRITTURA.search(frase)
        if not m:
            continue
        if (m.group(1).lower().startswith(("abrogat", "soppress"))
                and not TESTO_NUOVO.search(frase, m.end())):
            fine = next((a for a, b in frasi[i + 1:] if TESTO_NUOVO.search(ordine[a:b])
                         and FORMULA_RISCRITTURA.search(ordine[a:b])), len(testo))
            yield testo[s:fine], True
            continue
        due_punti = frase.find(":", m.end())
        if due_punti >= 0 and RIFERIMENTO.search(frase[:m.start()]):
            frase = frase[:due_punti]
        yield frase, False


def _comandi(testo):
    """I passi del comma che ordinano una modifica."""
    testo = testo or ""
    yield from (p for p, _ in _ordini(testo, _virgolette(testo)))
    # Il testo nuovo che abroga a sua volta: "Il comma 1 dell'articolo 44 della
    # Legge n.157/2022 e' cosi' sostituito: «1. ... sono definitivamente
    # abrogati: a) ... b) l'articolo 11 della Legge 20 novembre 1987 n.138»".
    # Chi riscrive un elenco di abrogazioni abroga, e le riscritture successive
    # dell'elenco - tre decreti in un anno, per l'art. 44 della L. 157/2022 -
    # sono proprio cio' che serve vedere per dire se un articolo vige.
    dentro = _virgolette(testo, dentro=True)
    yield from (p for p, abroga in _ordini(dentro, dentro) if abroga)


def _nomina(parte, numero_atto, titolo_atto, articolo):
    """Se il passo nomina quell'articolo di quell'atto."""
    minuscolo = parte.lower()
    if numero_atto:
        per_numero = re.search(rf"\bn(?:ro|um(?:ero)?)?\.?\s*°?\s*{numero_atto}\b"
                               rf"|(?<!\d){numero_atto}\s*/\s*\d{{2,4}}\b", parte, re.I)
        per_nome = any(c in minuscolo and c in (titolo_atto or "").lower() for c in CODICI)
        if not (per_numero or per_nome):
            return False
    m = ARTICOLO_NUMERATO.fullmatch(str(articolo or "").strip())
    if m:
        suffisso = rf"[\s-]*{m.group(2)}\b" if m.group(2) else r"(?!\d)"
        return any(not PRIMA_NON_ARTICOLO.search(parte, 0, x.start())
                   and not DOPO_NON_ARTICOLO.match(parte, x.end())
                   for x in re.finditer(rf"(?<!\d){m.group(1)}{suffisso}", parte, re.I))
    if str(articolo or "").lower() == "unico":
        return "unico" in minuscolo
    # Gli articoli degli allegati ("all-3") si scrivono in troppi modi: basta l'atto.
    return True


def _riscrive(testo, numero_atto, titolo_atto, articolo):
    """Se il comma riscrive proprio quell'articolo, e non lo nomina soltanto."""
    comandi = list(_comandi(testo))
    if any(_nomina(p, numero_atto, titolo_atto, articolo) for p in comandi):
        return True
    # L'articolo che la novella inserisce non e' nominato nell'ordine ma
    # intitolato nel testo nuovo: "Nel Codice Penale, dopo l'articolo 340 e'
    # inserito il seguente Capitolo I-bis: «... Art. 340-bis (Finalita' di
    # terrorismo) ...»". Basta allora che l'ordine nomini l'atto. La maiuscola
    # conta: "all'art. 2" dentro il testo nuovo e' un rimando, non un titolo.
    m = ARTICOLO_NUMERATO.fullmatch(str(articolo or "").strip())
    if not m:
        return False
    suffisso = rf"[\s-]*{m.group(2)}\b" if m.group(2) else r"(?![\d\w])"
    titolo = re.compile(rf"(?<![\w’'])Art(?:icolo)?\.?\s*{m.group(1)}{suffisso}")
    return (titolo.search(_virgolette(testo, dentro=True)) is not None
            and any(_nomina(p, numero_atto, titolo_atto, None) for p in comandi))


# Un testo coordinato e' un atto a se' nel grafo, ma chi lo modifica non lo
# cita: il DD-46-2011 e' il "Testo coordinato della Legge 23 febbraio 2006
# n. 47", e la L-30-2025 art. 48 dice "il comma 2 dell'articolo 58 della Legge
# n.47/2006 e' cosi' sostituito". L'arco CITA_ARTICOLO va all'art. 58 della
# L-47-2006, non a quello del coordinato: chi leggeva il coordinato non vedeva
# nessun marchio. Il 06/10 sulla soglia del collegio sindacale l'agente ha
# risposto 7.300.000 euro, il valore del 2011, invece di 9.000.000; e sull'art.
# 44 ha scritto che l'archivio non segnalava modifiche, che erano quattro.
RE_COORDINATO = re.compile(
    r"testo\s+coordinato\s+(?:della|del|dei|delle)\s+"
    r"(legge(?:\s+qualificata|\s+costituzionale)?|decreto(?:\s+delegato|\s+reggenziale|\s+consiliare)?)"
    r"\s+(?:\d{1,2}\s+\w+\s+)?(\d{4}),?\s+n\.?\s*(\d+)", re.I)

assert RE_COORDINATO.search("Decreto Delegato 24 febbraio 2011 n.46 - Testo coordinato "
                            "della Legge 23 febbraio 2006 n. 47 (Legge sulle societa') "
                            "e successive modifiche").groups() == ("Legge", "2006", "47")
assert RE_COORDINATO.search("DICHIARAZIONE DEI DIRITTI. TESTO COORDINATO DELLA LEGGE 8 "
                            "LUGLIO 1974, N.59, CON LE MODIFICHE").groups() == ("LEGGE", "1974", "59")
assert RE_COORDINATO.search("Aggiornamento di cui al testo unico e di riforma") is None

# Cosa coordina ogni atto gia' incontrato: id -> id della legge base, o None.
# I titoli non cambiano mentre il servizio e' acceso, quindi si chiede una volta.
_BASI = {}


def _basi(ids):
    """{id del testo coordinato: id dell'atto che coordina}, solo per i coordinati.

    Lo dice l'arco COORDINA, scritto da 22_atti_gemelli.py. Dove manca,
    l'atto base si riconosce dal titolo e si cerca per tipo, numero e anno: se
    non e' in archivio il coordinato resta com'e'. Un errore del grafo non si
    memorizza, cosi' alla chiamata dopo si riprova.
    """
    nuovi = [i for i in ids if i not in _BASI]
    if nuovi:
        try:
            archi = {r["id"]: r["base"] for r in grafo().query("""
                UNWIND $ids AS id
                MATCH (:Norma {id: id})-[:COORDINA]->(b:Norma)
                RETURN id, b.id AS base
            """, {"ids": nuovi})}
            titoli = grafo().query("""
                UNWIND $ids AS id
                MATCH (n:Norma {id: id})
                WHERE toLower(n.titolo) CONTAINS 'testo coordinato'
                RETURN n.id AS id, n.titolo AS titolo
            """, {"ids": [i for i in nuovi if i not in archi]})
            cerca = []
            for t in titoli:
                m = RE_COORDINATO.search(t["titolo"] or "")
                if m:
                    cerca.append({"id": t["id"], "tipo": re.sub(r"\s+", " ", m.group(1).lower()),
                                  "anno": int(m.group(2)), "numero": m.group(3)})
            trovate = {}
            if cerca:
                # L'id piu' corto: le schede doppie portano un suffisso
                # ("L-17-1917~17148777") e l'originale e' quella senza.
                trovate = {r["id"]: r["base"] for r in grafo().query("""
                    UNWIND $cerca AS k
                    MATCH (b:Norma)
                    WHERE toLower(trim(b.tipo)) = k.tipo AND toString(b.numero) = k.numero
                      AND b.anno = k.anno AND b.id <> k.id
                    WITH k, b ORDER BY size(b.id), b.id
                    RETURN k.id AS id, collect(b.id)[0] AS base
                """, {"cerca": cerca})}
        except Exception:
            return {}
        trovate.update(archi)
        for i in nuovi:
            _BASI[i] = trovate.get(i)
    return {i: _BASI[i] for i in ids if _BASI.get(i)}


# Le origini degli archi che 22_atti_gemelli.py copia da un gemello all'altro.
# Portano `attoCitato` e `articoloCitato`, cio' che il comma nomina davvero.
ORIGINI_GEMELLI = ("coordinato", "ratifica")
_GEMELLI = {}


def _gemelli(ids):
    """{id: [gemelli]}: il testo coordinato e la legge che coordina, il decreto e
    la sua ratifica, nei due sensi. Li dicono gli archi COORDINA e RATIFICA; per
    un coordinato senza arco, il titolo (vedi _basi)."""
    nuovi = [i for i in ids if i not in _GEMELLI]
    if nuovi:
        try:
            trovati = {r["id"]: set(r["gemelli"]) for r in grafo().query("""
                UNWIND $ids AS id
                MATCH (:Norma {id: id})-[:COORDINA|RATIFICA]-(g:Norma)
                RETURN id, collect(DISTINCT g.id) AS gemelli
            """, {"ids": nuovi})}
        except Exception:
            return {}
        for i, base in _basi(nuovi).items():
            trovati.setdefault(i, set()).add(base)
        for i in nuovi:
            _GEMELLI[i] = sorted(trovati.get(i, ()))
    return {i: _GEMELLI[i] for i in ids if _GEMELLI.get(i)}


def _novelle(righe):
    """Annota quali risultati sono citati da atti SUCCESSIVI.

    Il grafo tiene archi CITA_ARTICOLO fra il comma che cita e l'articolo
    citato. Quando una legge del 2025 dice "il comma 1 dell'articolo 6 della
    Legge 171/2022 e' cosi' modificato", quell'arco esiste: e' il segnale
    deterministico che l'articolo e' stato toccato dopo.

    Serve perche' accorgersene leggendo non e' affidabile. Misurato sulla stessa
    domanda posta due volte: una volta l'agente ha trovato la novella del 2025 e
    ha risposto con la disciplina vigente, l'altra ha citato la versione del
    2022 - 35 anni invece di 40, scadenza 2025 invece di 2026 - pur avendo la
    novella al terzo posto fra i risultati che aveva sotto gli occhi.

    Per un testo coordinato si guarda anche lo stesso articolo della legge che
    coordina (vedi RE_COORDINATO): le modifiche posteriori al coordinato citano
    quella.

    Si calcola sui soli risultati finali, non sui candidati: una query sola.
    """
    chiavi = [{"n": r["normaId"], "b": r["normaId"], "a": str(r.get("articolo"))}
              for r in righe if r.get("normaId") and r.get("articolo")]
    if not chiavi:
        return righe
    basi = _basi({k["n"] for k in chiavi})
    chiavi += [{**k, "b": basi[k["n"]]} for k in chiavi if k["n"] in basi]
    try:
        trovate = grafo().query("""
            UNWIND $chiavi AS k
            // n da' la data da superare, b l'atto di cui si cercano le novelle:
            // lo stesso, salvo che n sia un testo coordinato.
            MATCH (n:Norma {id: k.n})
            MATCH (b:Norma {id: k.b})-[:HA_ARTICOLO]->(a:Articolo {numero: k.a})
            MATCH (c:Comma)-[r:CITA_ARTICOLO]->(a)
            MATCH (dopo:Norma)-[:HA_ARTICOLO]->(artDopo:Articolo)-[:HA_COMMA]->(c)
            WHERE dopo.anno > n.anno AND dopo.id <> k.b
            // L'atto e l'articolo che il comma nomina: quelli dell'arco, se
            // l'ha copiato 22_atti_gemelli.py da un gemello, altrimenti b.
            OPTIONAL MATCH (nominato:Norma {id: r.attoCitato})
            // Gli spareggi servono: senza, fra due commi dello stesso atto
            // decideva l'ordine fisico dei dati, e lo stesso articolo portava
            // il comma 1 su Aura e il comma 2 sulla copia su EC2 (22/09).
            WITH k, b, dopo, artDopo, c,
                 coalesce(nominato.numero, b.numero) AS numeroAtto,
                 coalesce(nominato.titolo, b.titolo) AS titoloAtto,
                 coalesce(r.articoloCitato, k.a) AS articoloNominato
            ORDER BY coalesce(artDopo.ordine, 0), coalesce(c.ordine, 0), c.id
            WITH k, dopo, collect({articolo: artDopo.numero, comma: c.numero,
                                   testo: c.testo, numeroAtto: numeroAtto,
                                   titoloAtto: titoloAtto, articoloNominato: articoloNominato,
                                   formula: c.testo =~ $riscrittura}) AS commi
            // Il testo si spedisce solo per i commi con la formula, che vanno
            // controllati uno per uno (_riscrive), e per il primo, che fa da
            // voce se nessuno riscrive davvero.
            RETURN k.n AS norma, k.a AS articolo, dopo.id AS dopo, dopo.anno AS anno,
                   toString(dopo.data) AS data,
                   [x IN commi WHERE x.formula][..20] AS candidati, commi[0] AS primo
        """, {"chiavi": chiavi, "riscrittura": RISCRITTURA})
    except Exception:
        return righe
    # Un comma per ATTO, non i primi due commi in assoluto: un atto recente con
    # due rimandi si prendeva tutti i posti e l'atto che l'articolo lo aveva
    # riscritto restava fuori. Misurato sull'art. 3 della L-44/2015:
    # comparivano due commi della L-87/2026 che vi rimandano, e non la
    # L-64/2025 che ne ha sostituito le lettere. Un comma che RISCRIVE la
    # disposizione vale piu' di uno che la richiama di passaggio, e va detto al
    # modello.
    per_articolo = {}
    for t in trovate:
        riscrivono = [{**x, "riscrive": True} for x in t["candidati"]
                      if _riscrive(x["testo"], x["numeroAtto"], x["titoloAtto"], x["articoloNominato"])]
        voce = riscrivono[0] if riscrivono else {**t["primo"], "riscrive": False}
        # Gli altri commi dello STESSO atto che riscrivono quell'articolo.
        # L'art. 11 della L-80/2022 ne ha tre sull'art. 44: il comma 1 cambia la
        # convocazione, il comma 2 il n. 11) del comma 3 - toglie "con esclusione
        # dell'approvazione del bilancio" - e il 3 aggiunge il 3-bis. Si mostrava
        # solo il primo, e alla domanda sull'assemblea totalitaria l'agente ha
        # scritto che nessuna modifica toccava il n. 11): il 06/10 l'ha detto
        # tre volte di seguito, e nessuna era vera.
        altri = [{"articolo": x["articolo"], "comma": x["comma"], "testo": x["testo"]}
                 for x in riscrivono[1:1 + ALTRI_COMMI]]
        per_articolo.setdefault((t["norma"], t["articolo"]), []).append((
            # A parita' d'anno, l'atto piu' recente: DL-46 e DL-57 del 2021 si
            # scambiavano il terzo posto a seconda del database.
            (voce["riscrive"], t["anno"] or 0, t["data"] or "", t["dopo"]),
            {"norma": t["dopo"], "anno": t["anno"], "articolo": voce["articolo"],
             "comma": voce["comma"], "testo": voce["testo"], "riscrive": voce["riscrive"],
             "altri": altri}))
    # Un atto una volta sola: se cita sia il coordinato sia la legge che
    # coordina, le due voci direbbero la stessa cosa.
    mappa = {}
    for chiave, voci in per_articolo.items():
        viste, scelte = set(), []
        for _, v in sorted(voci, key=lambda x: x[0], reverse=True):
            if v["norma"] not in viste:
                viste.add(v["norma"])
                scelte.append(v)
        mappa[chiave] = scelte[:3]
    for r in righe:
        novelle = mappa.get((r.get("normaId"), str(r.get("articolo"))))
        if novelle:
            # Il TESTO della novella, non solo il suo identificativo. Chiedere
            # al modello di andarselo a leggere non funziona in modo affidabile:
            # misurato sulla stessa domanda, a volte apriva l'atto successivo e
            # a volte citava il testo scaduto pur avendone il riferimento
            # davanti. Se il testo nuovo arriva insieme, non c'e' piu' un passo
            # da ricordarsi di fare.
            # Al massimo due novelle e 600 caratteri l'una: su un risultato
            # solo questo campo pesava 2.369 caratteri. Il testo serve (senza,
            # il modello citava il passo scaduto pur avendo il riferimento),
            # ma non serve tutto, e non servono tutte.
            r["citatoDaAttiSuccessivi"] = [_voce_novella(n) for n in novelle[:NOVELLE_MOSTRATE]]
    return righe


# L'ultimo comma di un atto porta la formula di chiusura e le firme: "Dato
# dalla Nostra Residenza, addi' ... I CAPITANI REGGENTI ... IL SEGRETARIO DI
# STATO ...". Dentro il testo di una novella sono duecento caratteri che il
# modello rilegge a ogni giro senza che dicano nulla.
RE_FIRMA_ATTO = re.compile(r"\s*Dat[oa] dalla Nostra Residenza\b.*$", re.S)


def _senza_firma(testo):
    return RE_FIRMA_ATTO.sub("", testo or "")


def _voce_novella(n):
    """Una novella come la vede il modello: il comma principale e, accorciati, gli
    altri commi dello stesso atto che riscrivono quell'articolo."""
    voce = {k: v for k, v in n.items() if k != "altri"}
    voce["testo"] = _taglia(_senza_firma(n["testo"]), 600)
    if n.get("altri"):
        voce["altriCommiCheRiscrivono"] = [
            {**a, "testo": _taglia(_senza_firma(a["testo"]), 350)} for a in n["altri"]]
    return voce


def _compatta(righe):
    """I risultati di cerca_testo senza il peso che non informa.

    Misurato su una ricerca da otto risultati: 15.133 caratteri, di cui solo
    5.082 di testo normativo. Il resto erano campi vuoti, URL completi (al
    sito basta sapere che il documento c'e') e `attoNovellatoDa` ripetuto
    identico per ogni comma dello stesso atto. Tutto questo si rispedisce al
    modello a ogni giro successivo della consultazione.

    Sulle ripetizioni di `attoNovellatoDa` restano `norma` e
    `toccaQuestoArticolo`, che cambia da articolo ad articolo: titolo, anno e
    articoli toccati stanno sul primo risultato di quell'atto.
    """
    visti = {}
    for r in righe:
        for k in ("impronta", "punteggio", "inizioComma"):
            r.pop(k, None)
        for k in [k for k, v in r.items() if v is None or v == [] or (k == "troncato" and v is False)]:
            del r[k]
        if r.get("urlDocumento"):
            r["urlDocumento"] = True
        novellanti = r.get("attoNovellatoDa")
        if novellanti:
            if r.get("normaId") in visti:
                r["attoNovellatoDa"] = [
                    {"norma": n.get("norma"), "toccaQuestoArticolo": n.get("toccaQuestoArticolo"),
                     "comeNelRisultato": visti[r["normaId"]]} for n in novellanti]
            else:
                visti[r.get("normaId")] = r.get("rango")
    return righe


def _testo_aggiornato_in(righe):
    """Dove sta oggi il testo che questo articolo ha scritto in un altro atto.

    L'art. 5 della L-64/2025 aggiunge l'art. 3-bis alla L-44/2015: lo stesso
    testo, che il coordinato tiene aggiornato dentro la L-44. Senza il segnale
    l'agente cercava un "art. 3-bis" nella L-64, e alla domanda successiva
    doveva ricostruire a mano che i due articoli erano uno solo.

    Segue gli archi di novella scritti dai testi coordinati (quelli con
    un'origine) verso articoli che portano un testo coordinato.
    """
    chiavi = [{"n": r["normaId"], "a": str(r.get("articolo"))}
              for r in righe if r.get("normaId") and r.get("articolo")]
    if not chiavi:
        return righe
    try:
        trovate = grafo().query("""
            UNWIND $chiavi AS k
            MATCH (:Norma {id: k.n})-[:HA_ARTICOLO]->(:Articolo {numero: k.a})
                  -[:HA_COMMA]->(:Comma)-[r:CITA_ARTICOLO]->(b:Articolo)
            // Gli archi copiati fra atti gemelli non dicono dove sta il testo:
            // dicono che il comma modifica anche il gemello.
            WHERE r.origine IS NOT NULL AND NOT r.origine IN $gemelli
              AND b.fonteTesto IS NOT NULL
            MATCH (m:Norma)-[:HA_ARTICOLO]->(b)
            WHERE m.id <> k.n
            WITH k, collect(DISTINCT {normaId: m.id, articolo: b.numero,
                                      testoCoordinatoAl: b.testoAggiornatoAl})[..5] AS dove
            RETURN k.n AS norma, k.a AS articolo, dove
        """, {"chiavi": chiavi, "gemelli": list(ORIGINI_GEMELLI)})
    except Exception:
        return righe
    mappa = {(t["norma"], t["articolo"]): t["dove"] for t in trovate}
    for r in righe:
        dove = mappa.get((r.get("normaId"), str(r.get("articolo"))))
        if dove:
            r["testoAggiornatoIn"] = dove
    return righe


def _bersagli_abrogati(righe):
    """Annota i risultati che introducono o modificano un passo ABROGATO.

    Un atto che inserisce un articolo in un codice ne riporta il testo per
    intero: la L-101/2003 contiene tutto l'art. 282-bis del Codice Penale. La
    ricerca lo trova li', e da li' il testo si legge intero e sensato - ma
    quell'articolo e' stato abrogato dalla L-59/2025, e la marcatura sta sul
    nodo del Codice, non su quello dell'atto che lo introdusse.

    Misurato sul caso reale: alla domanda "il maltrattamento di animali e'
    ancora punito dall'art. 282-bis?" l'agente rispondeva di si', leggendo
    l'atto del 2003 e senza mai aprire l'articolo del Codice.

    L'arco CITA_ARTICOLO che collega i due esiste gia'. Si segue e si guarda
    se il bersaglio e' marcato: e' un segnale POSITIVO come tutti gli altri di
    vigenza - la sua presenza autorizza a dire "abrogato", la sua assenza non
    autorizza a dire "vigente".
    """
    chiavi = [{"n": r["normaId"], "a": str(r.get("articolo"))}
              for r in righe if r.get("normaId") and r.get("articolo")]
    if not chiavi:
        return righe
    try:
        trovate = grafo().query("""
            UNWIND $chiavi AS k
            MATCH (n:Norma {id: k.n})-[:HA_ARTICOLO]->(a:Articolo {numero: k.a})
            MATCH (a)-[:HA_COMMA]->(:Comma)-[:CITA_ARTICOLO]->(b:Articolo)
            WHERE b.abrogato
            MATCH (bn:Norma)-[:HA_ARTICOLO]->(b)
            WITH k, collect(DISTINCT {norma: bn.id, titolo: bn.titolo,
                                      articolo: b.numero,
                                      abrogatoDa: b.abrogatoDa})[..3] AS caduti
            RETURN k.n AS norma, k.a AS articolo, caduti
        """, {"chiavi": chiavi})
    except Exception:
        return righe
    mappa = {(t["norma"], t["articolo"]): t["caduti"] for t in trovate}
    for r in righe:
        caduti = mappa.get((r.get("normaId"), str(r.get("articolo"))))
        if caduti:
            r["passiIntrodottiOraAbrogati"] = caduti
    return righe


def _atti_novellati(righe):
    """Annota quali ATTI sono stati modificati da leggi successive.

    _novelle() guarda l'articolo, e serve quando l'utente chiede di quello.
    Su una domanda generica pero' - "come funziona l'edilizia sovvenzionata" -
    la ricerca porta gli articoli che parlano del tema, non quelli che sono
    stati toccati: misurato, restituiva l'art. 26 e l'art. 19 della L-44/2015,
    mentre la L-64/2025 ne aveva riscritto gli articoli 3, 5, 16 e 22. Nessun
    avviso compariva, e l'agente rispondeva con la disciplina del 2015 come se
    nulla fosse cambiato.

    Questo segnale sta un livello sopra: dice che l'ATTO che stai leggendo e'
    stato novellato, anche se l'articolo che hai in mano non lo e'. Non
    sostituisce la lettura - dice dove guardare - ed e' anch'esso solo
    positivo: la sua presenza avverte, la sua assenza non promette nulla.
    """
    ids = sorted({r["normaId"] for r in righe if r.get("normaId")})
    if not ids:
        return righe
    # Un testo coordinato risponde anche delle novelle della legge che coordina
    # (vedi RE_COORDINATO): la coppia (id, b) dice di chi si cercano.
    basi = _basi(ids)
    coppie = [{"id": i, "b": i} for i in ids] + [{"id": i, "b": b} for i, b in basi.items()]
    try:
        trovate = grafo().query("""
            UNWIND $coppie AS p
            MATCH (n:Norma {id: p.id})
            MATCH (b:Norma {id: p.b})-[:HA_ARTICOLO]->(a:Articolo)
            MATCH (c:Comma)-[r:CITA_ARTICOLO]->(a)
            WHERE c.testo =~ $riscrittura
            MATCH (dopo:Norma)-[:HA_ARTICOLO]->(:Articolo)-[:HA_COMMA]->(c)
            WHERE dopo.anno > n.anno AND dopo.id <> n.id AND dopo.id <> b.id
            // Come in _novelle: l'arco copiato da un gemello dice quale atto e
            // quale articolo il comma nomina davvero.
            OPTIONAL MATCH (nominato:Norma {id: r.attoCitato})
            WITH p, dopo, c, collect({numero: a.numero,
                                      numeroAtto: coalesce(nominato.numero, b.numero),
                                      titoloAtto: coalesce(nominato.titolo, b.titolo),
                                      articoloNominato: coalesce(r.articoloCitato, a.numero)}) AS citati
            RETURN p.id AS id, dopo.id AS dopo, dopo.anno AS anno, toString(dopo.data) AS data,
                   dopo.titolo AS titolo, c.testo AS testo, citati
        """, {"coppie": coppie, "riscrittura": RISCRITTURA})
    except Exception:
        return righe
    # Gli `articoli` sono quelli riscritti, non tutti quelli che il novellante
    # nomina: un rimando dentro il testo nuovo faceva risultare toccato un
    # articolo che nessuno aveva cambiato (vedi _riscrive).
    per_atto = {}
    for t in trovate:
        riscritti = list(dict.fromkeys(
            x["numero"] for x in t["citati"]
            if _riscrive(t["testo"], x["numeroAtto"], x["titoloAtto"], x["articoloNominato"])))
        if not riscritti:
            continue
        voce = per_atto.setdefault(t["id"], {}).setdefault(t["dopo"], {
            "chiave": (t["anno"] or 0, t["data"] or "", t["dopo"]),
            "norma": t["dopo"], "anno": t["anno"], "titolo": t["titolo"], "articoli": []})
        voce["articoli"] += [a for a in riscritti if a not in voce["articoli"]]
    mappa = {id: [{k: v for k, v in n.items() if k != "chiave"}
                  for n in sorted(novellanti.values(), key=lambda n: n["chiave"], reverse=True)[:3]]
             for id, novellanti in per_atto.items()}
    for r in righe:
        atti = mappa.get(r.get("normaId"))
        if not atti:
            continue
        # Il segnale riguarda l'atto, e senza dirlo esplicitamente l'agente lo
        # riferiva all'articolo che aveva in mano: leggendo l'art. reg-15 della
        # L-85/1981 scriveva che era stato modificato dalla L-132/2023, che
        # aveva riscritto invece gli artt. 25 e 29. L'appartenenza si calcola
        # sull'elenco intero, prima di tagliarlo per la risposta.
        mio = str(r.get("articolo") or "").strip()
        r["attoNovellatoDa"] = [
            {**a, "titolo": _taglia(a.get("titolo"), TITOLO_IN_ELENCO),
             "articoli": a["articoli"][:6],
             "toccaQuestoArticolo": bool(mio) and mio in a["articoli"]}
            for a in atti]
    return righe


def _piu_recenti(righe):
    """Marca i risultati che hanno un omologo piu' recente nella stessa lista.

    Il criterio e' la rubrica identica. Due atti con la stessa rubrica -
    "Disposizioni in materia di imposte per la prima casa" in L-158-2025 e in
    DD-52-2026 - sono quasi sempre la stessa disposizione riscritta, e quello
    con l'anno maggiore e' la versione da esporre.

    Serve dove gli archi non arrivano. _novelle() segue CITA_ARTICOLO, ma quei
    due commi non ce l'hanno: modificano entrambi una TABELLA della L. 85/1981,
    e il parser crea gli archi verso gli articoli, non verso le tabelle. Il
    risultato e' che due novelle parallele allo stesso bersaglio si ignorano.
    Misurato sul caso reale: l'agente citava la versione 2025 senza accorgersi
    che il 2026 la riscriveva.

    Non costa nulla: si confrontano le righe gia' in mano, senza interrogare.
    """
    gruppi = {}
    for r in righe:
        chiave = " ".join((r.get("rubrica") or "").lower().split())
        if len(chiave) > 12:          # le rubriche corte ("Definizioni",
            gruppi.setdefault(chiave, []).append(r)   # "Sanzioni") coincidono
                                                      # per caso, non per parentela
    for gruppo in gruppi.values():
        if len(gruppo) < 2:
            continue
        recente = max(gruppo, key=lambda r: r.get("anno") or 0)
        for r in gruppo:
            if r is not recente and (r.get("anno") or 0) < (recente.get("anno") or 0):
                # Il testo, non solo il rimando: col solo riferimento il
                # modello riconosceva la catena ma non la percorreva fino in
                # fondo. Il testo e' gia' in mano - quel risultato sta nella
                # stessa lista - quindi allegarlo non costa una query.
                r["versionePiuRecente"] = {
                    "norma": recente.get("normaId"), "anno": recente.get("anno"),
                    "articolo": recente.get("articolo"),
                    "comma": recente.get("comma"),
                    "testo": _taglia(recente.get("testo"), 400),
                }
    return righe


# Le disposizioni posteriori sulla stessa materia che nessun arco lega
# all'articolo. _novelle() vede chi nomina l'articolo; non vede la legge nuova
# che detta la regola di oggi senza nominarlo. Il caso del 06/10: la L-132/2023
# art. 37 fa esaminare dal giudice gli atti non registrati, richiama la
# L-99/2003 senza articolo, e l'agente ha scritto per tre turni che serviva
# registrarli, leggendo l'art. 59 della L-85/1981.
#
# Si cercano i commi di atti successivi vicini per significato ai commi
# dell'articolo, e si tengono:
#   - quelli che richiamano l'atto, la legge che coordina o un atto che ha
#     citato l'articolo dopo (chi l'ha modificato, abrogato, derogato), dal piu'
#     recente: e' la famiglia della disposizione. Per l'art. 59 la L-132/2023
#     richiama la L-99/2003, che l'aveva abrogato;
#   - fuori dalla famiglia, il solo piu' simile, e solo se lo e' molto.
# La sola somiglianza non bastava: misurato sull'art. 59, la L-132/2023 era
# settima fra i commi posteriori piu' vicini (0,895), sotto decreti sul
# registro e statuti di societa' pubbliche che ripetono le stesse clausole;
# fra quelli della famiglia era prima. Le soglie vengono dalle stesse misure:
# coppie vere fra 0,886 e 0,971, il rumore della famiglia sotto 0,872.
SOGLIA_POSTERIORI = 0.86
SOGLIA_SIMILE = 0.91
VICINI_POSTERIORI = 100
ANCORE_POSTERIORI = 12

Q_POSTERIORI = """
UNWIND $chiavi AS k
MATCH (n:Norma {id: k.n})-[:HA_ARTICOLO]->(a:Articolo {numero: k.a})
OPTIONAL MATCH (:Norma {id: k.b})-[:HA_ARTICOLO]->(ab:Articolo {numero: k.a})
CALL {
    WITH n, a, ab
    UNWIND [x IN [a, ab] WHERE x IS NOT NULL] AS art
    OPTIONAL MATCH (art)<-[:CITA_ARTICOLO]-(:Comma)<-[:HA_COMMA]-(:Articolo)<-[:HA_ARTICOLO]-(m:Norma)
    WHERE m.anno > n.anno
    RETURN collect(DISTINCT m.id) AS citanti
}
WITH k, n, a, [k.n, k.b] + k.gemelli + citanti AS famiglia
MATCH (a)-[:HA_COMMA]->(x:Comma)
WHERE x.embedding IS NOT NULL AND (k.c IS NULL OR x.numero = k.c)
WITH k, n, famiglia, collect(x)[..$ancore] AS ancore
UNWIND ancore AS x
CALL db.index.vector.queryNodes($indice, $vicini, x.embedding) YIELD node, score
WITH k, n, famiglia, node, score WHERE score >= $soglia
MATCH (dopo:Norma)-[:HA_ARTICOLO]->(ad:Articolo)-[:HA_COMMA]->(node)
WHERE dopo.anno > n.anno AND NOT dopo.id IN famiglia
WITH k, famiglia, dopo, ad, node, max(score) AS sim
// Un comma che rinvia a un ALTRO articolo dello stesso atto e' una modifica o
// un richiamo di quello, non la disciplina che prende il posto di questo.
WHERE NOT EXISTS { MATCH (node)-[:CITA_ARTICOLO]->(:Articolo)<-[:HA_ARTICOLO]-(t:Norma)
                   WHERE t.id IN [k.n, k.b] + k.gemelli }
WITH k, dopo, ad, node, sim,
     EXISTS { MATCH (node)-[:CITA]->(t:Norma) WHERE t.id IN famiglia } AS richiama
WHERE richiama OR sim >= $simile
RETURN k.i AS i, dopo.id AS norma, dopo.anno AS anno, toString(dopo.data) AS data,
       dopo.titolo AS titolo, ad.numero AS articolo, node.numero AS comma,
       left(node.testo, $letti) AS testo, sim, richiama
"""


def _posteriori(righe, per_riga=2, tetto=4, ancore=ANCORE_POSTERIORI):
    """Annota `disposizioniPosteriori`: gli atti successivi che con ogni
    probabilita' parlano della stessa disciplina (vedi Q_POSTERIORI).

    Al piu' `per_riga` voci per risultato e `tetto` in tutto, e un atto una
    volta sola: e' un avviso da aprire, non un secondo elenco di risultati.
    Gli atti gia' fra i risultati non si ripetono, li si vede comunque.
    """
    chiavi = [{"i": i, "n": r["normaId"], "b": r["normaId"], "a": str(r["articolo"]),
               "c": None if r.get("comma") is None else str(r["comma"])}
              for i, r in enumerate(righe) if r.get("normaId") and r.get("articolo")]
    if not chiavi:
        return righe
    basi = _basi({k["n"] for k in chiavi})
    gemelli = _gemelli({k["n"] for k in chiavi})
    for k in chiavi:
        k["b"] = basi.get(k["n"], k["n"])
        k["gemelli"] = gemelli.get(k["n"], [])
    try:
        trovate = grafo().query(Q_POSTERIORI, {
            "chiavi": chiavi, "indice": INDICE_VETTORIALE, "vicini": VICINI_POSTERIORI,
            "ancore": ancore, "soglia": SOGLIA_POSTERIORI, "simile": SOGLIA_SIMILE,
            "letti": LETTI})
    except Exception:
        return righe
    # Il testo coordinato di quest'atto non e' una disciplina posteriore: e'
    # lo stesso atto aggiornato. Leggendo la L-47-2006 compariva il DD-46-2011.
    coordinati = _basi({t["norma"] for t in trovate})
    proprio = {k["i"]: {k["n"], k["b"]} for k in chiavi}
    per_riga_trovate = {}
    for t in trovate:
        if coordinati.get(t["norma"]) in proprio[t["i"]]:
            continue
        per_riga_trovate.setdefault(t["i"], []).append(t)
    presenti = {r.get("normaId") for r in righe}
    mostrati = set()
    for i, r in enumerate(righe):
        if len(mostrati) >= tetto:
            break
        # Un comma per atto (il piu' vicino), e un testo una volta sola: il
        # DD-55-2017 ripubblica il DD-127-2016, e tenerli entrambi sprecava
        # un posto. Fra due testi uguali resta il piu' recente.
        migliori = {}
        for t in per_riga_trovate.get(i, []):
            if t["norma"] in presenti or t["norma"] in mostrati:
                continue
            gia = migliori.get(t["norma"])
            if gia is None or (t["richiama"], t["sim"]) > (gia["richiama"], gia["sim"]):
                migliori[t["norma"]] = t
        per_testo = {}
        for t in migliori.values():
            f = _firma(t["testo"])
            if f not in per_testo or (t["anno"] or 0, t["data"] or "") > (
                    per_testo[f]["anno"] or 0, per_testo[f]["data"] or ""):
                per_testo[f] = t
        candidati = list(per_testo.values())
        recenti = lambda t: (t["anno"] or 0, t["data"] or "", t["norma"])
        famiglia = sorted((t for t in candidati if t["richiama"]), key=recenti, reverse=True)
        simili = sorted((t for t in candidati if not t["richiama"]),
                        key=lambda t: t["sim"], reverse=True)
        scelte = (famiglia[:max(per_riga - 1, 1)] + simili[:1] + famiglia[max(per_riga - 1, 1):])
        scelte = sorted(scelte[:min(per_riga, tetto - len(mostrati))], key=recenti, reverse=True)
        if scelte:
            mostrati.update(t["norma"] for t in scelte)
            r["disposizioniPosteriori"] = [
                {"norma": t["norma"], "anno": t["anno"],
                 "titolo": _taglia(t["titolo"], TITOLO_IN_ELENCO),
                 "articolo": t["articolo"], "comma": t["comma"],
                 "testo": _taglia(_senza_firma(t["testo"]), 400),
                 "richiamaQuestaNorma": t["richiama"]}
                for t in scelte]
    return righe


def _accorpa(gia, r):
    """Fra due passi identici di atti diversi, quello da mostrare.

    L'altro atto finisce in `ancheIn`. Si mostra il piu' recente, e a parita'
    d'anno quello non abrogato: e' il criterio di _piu_recenti(), applicato
    qui al testo identico invece che alla rubrica uguale. Prima vinceva il
    primo trovato: le venticinque annate delle violazioni amministrative
    ripetono le stesse voci, e alla domanda sull'art. 184 del Codice Penale
    usciva il DD-209-2011 con il decreto del 2016 nascosto in `ancheIn`.

    Non si mette davanti l'atto non abrogato: la marcatura copre il 3% delle
    norme ed e' un segnale solo positivo (vedi 08_abrogazioni.py), quindi
    "non abrogato" vuol dire soltanto che nessuno l'ha dichiarato. Cosi' la
    voce dell'art. 184 usciva sotto una scheda del 1998 mai marcata, al posto
    del decreto del 2001 che la sostituisce.
    """
    def chiave(x):
        # A parita' di anno e di marcatura decidono l'id canonico (quello senza
        # `~`, che e' la scheda principale) e poi l'id stesso: senza un ultimo
        # criterio a vincere sarebbe il primo arrivato, e i rami girano in
        # parallelo - la stessa domanda dava risposte diverse.
        return (x.get("anno") or 0, not x.get("abrogata"),
                "~" not in (x.get("normaId") or ""), x.get("normaId") or "")

    altro = r.get("normaId")
    if not altro or altro == gia.get("normaId"):
        return gia
    if chiave(r) > chiave(gia):
        scelto = dict(r)
        if r.get("altriPassi"):
            scelto["altriPassi"] = list(r["altriPassi"])
        scelto["ancheIn"] = [gia["normaId"]] + [x for x in gia.get("ancheIn", []) if x != altro]
        return scelto
    if altro not in gia.get("ancheIn", []):
        gia.setdefault("ancheIn", []).append(altro)
    return gia


_vecchio = {"normaId": "DD-209-2011", "anno": 2011, "abrogata": True}
_nuovo = {"normaId": "DD-149-2016", "anno": 2016, "abrogata": True}
assert _accorpa(dict(_vecchio), _nuovo)["normaId"] == "DD-149-2016"
assert _accorpa(dict(_vecchio), _nuovo)["ancheIn"] == ["DD-209-2011"]
# Il piu' recente anche se e' l'unico marcato: l'altro non e' dichiarato vivo.
assert _accorpa({"normaId": "D-68-1998", "anno": 1998}, {"normaId": "DR-69-2001", "anno": 2001,
                                                        "abrogata": True})["normaId"] == "DR-69-2001"
# A parita' d'anno decide la marcatura.
assert _accorpa({"normaId": "D-1-2005", "anno": 2005, "abrogata": True},
                {"normaId": "D-2-2005", "anno": 2005})["normaId"] == "D-2-2005"
assert _accorpa({"normaId": "D-2-2005", "anno": 2005},
                {"normaId": "D-1-2005", "anno": 2005, "abrogata": True})["normaId"] == "D-2-2005"
assert _accorpa({"normaId": "L-1-2000", "anno": 2000, "ancheIn": ["L-2-2010"]},
                {"normaId": "L-2-2010", "anno": 2010})["ancheIn"] == ["L-1-2000"]
# L'id canonico prima della scheda doppia, e poi l'id: mai l'ordine d'arrivo.
assert _accorpa({"normaId": "D-68-1998~17014649", "anno": 1998},
                {"normaId": "D-68-1998", "anno": 1998})["normaId"] == "D-68-1998"
assert _accorpa({"normaId": "DD-67-2008", "anno": 2008},
                {"normaId": "DD-81-2008", "anno": 2008})["normaId"] == "DD-81-2008"
assert _accorpa({"normaId": "DD-81-2008", "anno": 2008},
                {"normaId": "DD-67-2008", "anno": 2008})["normaId"] == "DD-81-2008"


SOMIGLIANZA = 0.82
RUBRICA_MINIMA = 12


def _stessa_voce(a, b):
    """Lo stesso passo in due edizioni diverse dello stesso atto.

    Non basta l'impronta del testo: le annate delle violazioni amministrative
    ripetono la stessa voce cambiando gli importi ("da L.40.000 a L.100.000",
    poi "da € 20,00 a € 51,00"), quindi il testo non e' identico. Su dodici
    domande da avvocato il 59% dei posti utili era occupato da quelle tabelle,
    e la legge di merito finiva sesta.

    Si accorpa solo con tre indizi insieme: stessa rubrica (lunga, perche'
    "Definizioni" coincide per caso), stesso numero d'articolo e testo che si
    somiglia oltre l'82%. Due leggi diverse con lo stesso art. 5 "Disposizioni
    transitorie" restano due risultati, perche' il testo e' un altro.
    """
    if a.get("normaId") == b.get("normaId"):
        return False
    rubrica = " ".join((a.get("rubrica") or "").lower().split())
    if len(rubrica) < RUBRICA_MINIMA or rubrica != " ".join((b.get("rubrica") or "").lower().split()):
        return False
    if str(a.get("articolo")) != str(b.get("articolo")):
        return False
    uno, due = (a.get("testo") or "")[:400], (b.get("testo") or "")[:400]
    if not uno or not due:
        return False
    return difflib.SequenceMatcher(None, uno, due).quick_ratio() >= SOMIGLIANZA


assert _stessa_voce({"normaId": "DD-149-2016", "rubrica": "Costituiscono violazioni amministrative, di competenza del Commissario della Legge",
                     "articolo": "all-A", "testo": "[Codice Penale] art. 184, 2° comma sanzione da € 20,00 a € 51,00"},
                    {"normaId": "D-157-1996", "rubrica": "Costituiscono violazioni amministrative, di competenza del Commissario della Legge",
                     "articolo": "all-A", "testo": "[Codice Penale] art.184, 2° comma sanzione da L.40.000 a L.100.000"})
assert not _stessa_voce({"normaId": "L-1-2000", "rubrica": "Disposizioni transitorie", "articolo": "5",
                         "testo": "Le domande presentate prima dell'entrata in vigore restano disciplinate dalla legge anteriore."},
                        {"normaId": "L-2-2010", "rubrica": "Disposizioni transitorie", "articolo": "5",
                         "testo": "Il Congresso di Stato adotta i regolamenti attuativi entro sei mesi dalla pubblicazione."})
assert not _stessa_voce({"normaId": "L-1-2000", "rubrica": "Sanzioni", "articolo": "5", "testo": "uguale"},
                        {"normaId": "L-2-2010", "rubrica": "Sanzioni", "articolo": "5", "testo": "uguale"})


def _fondi(liste, limite, taglia=True):
    """Unisce piu' liste ordinate col metodo dei ranghi reciproci.

    Ogni risultato vale `peso / (K + rango)` in ciascuna lista dove compare, e
    i contributi si sommano. Cosi' nessun ramo puo' imporre il primo posto da
    solo - e' la comparsa in entrambi a spingere davvero un passo in cima, che
    e' il vero segnale di pertinenza. Sostituisce la fusione precedente, che
    normalizzava ogni ramo sul proprio massimo e prendeva il maggiore: li' il
    primo lessicale valeva sempre 1.000 anche quando era fuori tema.
    """
    punti, primo = {}, {}
    for righe, peso in liste:
        for rango, r in enumerate(righe, 1):
            impronta = r.get("impronta") or _firma(r["testo"])
            punti[impronta] = punti.get(impronta, 0.0) + peso / (K_RRF + rango)
            if impronta not in primo:
                primo[impronta] = dict(r)
                if r.get("altriPassi"):
                    primo[impronta]["altriPassi"] = list(r["altriPassi"])
            elif r.get("normaId") != primo[impronta].get("normaId"):
                # Stesso testo sotto un altro atto: si annota dove ricorre,
                # invece di spendere un posto utile per ripeterlo.
                primo[impronta] = _accorpa(primo[impronta], r)
            else:
                gia = primo[impronta]
                if r.get("daCarattere") is not None and gia.get("daCarattere") is None:
                    # Lo stesso comma trovato intero da un ramo e per un suo
                    # passo dall'altro: si mostra il passo.
                    gia.update(testo=r["testo"], daCarattere=r["daCarattere"],
                               lunghezzaComma=r.get("lunghezzaComma"),
                               altriPassi=list(r.get("altriPassi") or []))
                elif r.get("daCarattere") is not None:
                    _aggiungi_passi(gia, [r["daCarattere"]] + (r.get("altriPassi") or []))

    # Prima si accorpano le edizioni diverse dello stesso passo, poi si taglia:
    # tagliare per primo lascerebbe i posti liberati alle stesse tabelle.
    ordinate = sorted(punti, key=lambda f: punti[f], reverse=True)
    scelti = []
    for impronta in ordinate:
        r = primo[impronta]
        gemello = next((k for k, x in enumerate(scelti) if _stessa_voce(x, r)), None)
        if gemello is None:
            if len(scelti) >= limite:
                continue
            scelti.append(r)
        else:
            scelti[gemello] = _accorpa(scelti[gemello], r)
    finali = []
    for i, r in enumerate(scelti, 1):
        r["rango"] = i
        if taglia:
            r["troncato"] = _troncato(r["testo"])
            r["testo"] = _taglia(r["testo"])
        finali.append(r)
    return finali


# I prefissi d'id, e non Norma.tipo, perche' il campo tipo ha 43 grafie diverse
# per sedici tipi ("Decreto Delegato", "Decreto  Delegato", "Decreto delegato"
# ...) mentre il prefisso e' uno e controllato: e' quello che comune.norma_id
# assegna al caricamento.
PREFISSI_TIPO = {"L", "LC", "LQ", "LRC", "DD", "DL", "DC", "DR", "D", "R",
                 "N", "EC", "O", "S", "V", "X"}


def _prefissi(tipi):
    """(prefissi validati o None, errore o None) per il filtro sul tipo d'atto.

    Un prefisso sconosciuto non si ignora in silenzio: filtrare su un tipo che
    non esiste restituirebbe zero risultati, e l'agente ne concluderebbe che
    l'archivio non disciplina la materia. Meglio dirgli che ha sbagliato tipo.
    """
    if not tipi:
        return None, None
    richiesti = sorted({str(t).strip().upper() for t in tipi if str(t).strip()})
    ignoti = [t for t in richiesti if t not in PREFISSI_TIPO]
    if ignoti:
        return None, f"Tipi d'atto sconosciuti: {ignoti}. Validi: {sorted(PREFISSI_TIPO)}"
    return (richiesti or None), None


assert _prefissi(None) == (None, None)
assert _prefissi(["l", " DD "]) == (["DD", "L"], None)
assert _prefissi(["LEGGE"])[1] is not None


def _atti_della_ricerca(norma_id):
    """(gli id in cui cercare o None, errore o None) per cerca_testo(norma_id=...).

    L'atto e i suoi gemelli (vedi _gemelli): il testo coordinato e la legge che
    coordina, il decreto e la sua ratifica. Le modifiche posteriori ne toccano
    uno solo, e il testo di oggi sta spesso nell'altro: sulla L. 47/2006 il
    collegio sindacale si legge aggiornato nel DD-46-2011, che la coordina.

    Un id sbagliato, o un atto di cui l'archivio non ha il testo, non diventa
    una ricerca senza risultati: l'agente ne concluderebbe che l'atto non
    tratta la materia.
    """
    norma_id = (norma_id or "").strip()
    atti = [norma_id] + _gemelli([norma_id]).get(norma_id, [])
    righe = grafo().query("""
        UNWIND $ids AS id
        MATCH (n:Norma {id: id})
        RETURN n.id AS id, COUNT { (n)-[:HA_ARTICOLO]->() } AS articoli
    """, {"ids": atti})
    if not any(r["id"] == norma_id for r in righe):
        return None, (f"Norma '{norma_id}' non trovata. Usa trova_norma() per "
                      f"individuarla, o cerca senza norma_id.")
    if not sum(r["articoli"] for r in righe):
        return None, (f"L'archivio non ha il testo di '{norma_id}': l'atto compare "
                      f"solo perche' citato da altri. Cerca senza norma_id; chi lo "
                      f"richiama lo dice chi_cita().")
    return atti, None


# 4 risultati e non 8: ogni risultato resta nel contesto e si rilegge a ogni
# giro successivo, e i risultati di questo strumento sono la voce piu' grossa
# del costo di una domanda - il 71% su una consultazione reale del 22/09 (10
# chiamate, 97.000 caratteri di risultati). Il modello puo' alzarlo.
@tool
def cerca_testo(query: str, limite: int = 4, dal_anno: int | None = None,
                al_anno: int | None = None, tipi: list[str] | None = None,
                escludi_abrogati: bool = False, norma_id: str | None = None) -> dict:
    """Cerca nel testo della normativa in archivio.

    E' lo strumento da usare per primo su qualunque domanda di merito
    ("cosa prevede la legge su X"). Restituisce i passi piu' pertinenti, ognuno
    gia' corredato di norma, articolo, rubrica e collocazione nel testo.

    La ricerca e' ibrida: trova sia per corrispondenza di parole sia per
    significato, quindi puoi usare tanto i termini tecnici del linguaggio
    normativo quanto le parole con cui la domanda e' stata posta.

    Se un risultato ha `troncato: true` il testo mostrato e' tagliato: per il
    contenuto completo chiama leggi_articolo().

    Se porta `daCarattere`, il testo e' un passo di un comma molto lungo
    (`lunghezzaComma` caratteri: un allegato, una tabella): e' il punto che
    corrisponde alla ricerca. Si cita con il numero del comma; per leggerlo nel
    suo contesto chiama leggi_articolo(norma_id, numero, comma=...,
    da_carattere=...). `altriPassi` elenca altri punti dello stesso comma che
    corrispondono alla ricerca: se il passo mostrato non risponde, aprili.

    Ogni risultato porta due date, che non vanno confuse: `inVigoreDal` e' la
    data in cui l'atto ha cominciato ad applicarsi, `dataAtto` quella in cui e'
    stato emanato. Il portale pubblica la prima solo per un terzo degli atti;
    la seconda c'e' quasi sempre. Quando `inVigoreDal` manca, usa `dataAtto`
    per collocare l'atto nel tempo, ma non spacciarla per la data di entrata in
    vigore.

    Il campo `passoAbrogato` dice che PROPRIO QUESTO articolo o comma e' stato
    soppresso, dentro un atto che per il resto resta in vigore. E' il caso piu'
    insidioso: il testo si legge intero e sensato, e nulla in esso avverte che
    non vale piu', perche' questo archivio conserva gli atti come furono
    pubblicati e non li riscrive. Non citarlo come disciplina: di' che e' stato
    abrogato, indica `passoAbrogatoDa`, e cerca cosa si applica al suo posto.

    Il campo `abrogata` riguarda invece l'atto INTERO: se e' true, quell'atto
    e' stato abrogato tutto e non e' piu' diritto vigente, per quanto il
    testo si legga bene. Dillo in apertura, cita `abrogataDa` se c'e', e cerca
    la disciplina che l'ha sostituito. L'assenza del campo non prova nulla in
    senso contrario: il marchio copre 424 norme su oltre dodicimila.

    Il campo `citatoDaAttiSuccessivi` e' il piu' importante che leggi. Elenca
    gli atti POSTERIORI che citano proprio quell'articolo, e in questo
    ordinamento citarlo significa quasi sempre modificarlo: "il comma 1
    dell'articolo 6 della Legge 171/2022 e' cosi' modificato". Se compare, il
    testo che hai davanti puo' NON essere quello vigente: il campo porta con
    se' il TESTO della modifica, gia' pronto da leggere. Confrontalo con il
    passo principale ed esponi la versione vigente, dicendo cosa e' cambiato.

    Il campo `disposizioniPosteriori` elenca, dal piu' recente, commi di atti
    SUCCESSIVI vicini per contenuto a quel passo, anche quando non lo citano: la
    legge nuova che detta la regola di oggi senza nominare la vecchia. Con
    `richiamaQuestaNorma: true` richiamano l'atto o chi l'ha modificato, e quasi
    sempre lo integrano o lo superano; senza, il testo e' molto simile (una
    versione piu' recente della stessa regola, o una clausola ripetuta in uno
    statuto). Leggi quelli che riguardano la domanda prima di dire cosa vale oggi.

    Il campo `ancheIn` elenca altri atti che riportano lo stesso identico testo:
    tariffari riemessi ogni anno, decreti che ne ripubblicano altri, versioni
    consolidate. Compaiono una volta sola per non sprecare i posti utili, ma
    l'elenco e' un indizio di vigenza da non ignorare: se il passo che stai per
    citare ricorre anche in atti piu' recenti, la versione da esporre e' quella,
    e vale la pena aprirla con leggi_articolo() prima di rispondere.

    Se la prima ricerca rende poco, riformula con il lessico normativo prima di
    concludere che l'archivio non contiene la materia.

    ATTENZIONE: questa ricerca restituisce SEMPRE dei risultati, anche quando
    l'archivio non disciplina affatto la materia chiesta - in quel caso rende
    i passi meno lontani, che possono non entrarci nulla. Il `rango` dice solo
    l'ordine, non la pertinenza. L'unico modo di stabilire se un risultato
    risponde e' leggerne il testo. Se nessuno parla davvero della materia,
    la risposta giusta e' che l'archivio non la contiene.

    Args:
        query: cosa cercare, es. "vincoli alla edificazione in zona agricola"
        limite: quanti risultati restituire (default 4, alzalo se la materia e' ampia)
        norma_id: opzionale, cerca solo dentro quell'atto, es. "L-17-1974" (il
            Codice Penale). Usalo quando la domanda nomina l'atto o l'hai gia'
            individuato: trova il punto giusto anche in un codice di centinaia
            di articoli, e le definizioni di una legge ("cosa intende la L.
            42/2010 per Autorita' giudiziaria"). Comprende il testo coordinato
            e la legge che coordina, il decreto e la sua ratifica. Le modifiche
            venute dopo stanno in altri atti: le portano i campi di vigenza dei
            risultati, che vanno letti come sempre.
        dal_anno: opzionale, scarta le norme anteriori a quell'anno. Utile per
            cercare la disciplina piu' recente su una materia gia' individuata.
        al_anno: opzionale, scarta le norme posteriori a quell'anno. Serve per le
            domande storiche: "com'era regolato X prima del 2000" vuole
            al_anno=1999, NON dal_anno - dal_anno escluderebbe proprio il periodo
            chiesto.
        tipi: opzionale, limita a certi tipi d'atto, indicati per prefisso:
            L legge, LC legge costituzionale, LQ legge qualificata, DD decreto
            delegato, DL decreto-legge, DC decreto consiliare, DR decreto
            reggenziale, D decreto, R regolamento. Es. ["DD"] per "i decreti
            delegati su X", ["L", "LQ", "LC"] per "le leggi su X".
        escludi_abrogati: opzionale, toglie i passi di cui l'abrogazione e' NOTA -
            atto intero, articolo o comma. Usalo quando la domanda chiede la
            disciplina vigente. NON garantisce che cio' che resta sia vigente: il
            marchio copre solo una parte delle abrogazioni, quindi i campi di
            vigenza dei risultati vanno letti comunque.
    """
    prefissi, errore = _prefissi(tipi)
    if errore:
        return {"errore": errore}
    norme = None
    if norma_id:
        norme, errore = _atti_della_ricerca(norma_id)
        if errore:
            return {"errore": errore}
    limite = max(1, min(int(limite or 4), LIMITE_MASSIMO))
    filtri = {"dal_anno": dal_anno, "al_anno": al_anno, "prefissi": prefissi,
              "norme": norme, "escludi_abrogati": escludi_abrogati}
    ramo_lessicale = _RAMI.submit(_full_text, query, limite * AMPIEZZA, **filtri)
    semantici = _semantico(query, limite * AMPIEZZA, **filtri)
    lessicali = ramo_lessicale.result()
    if semantici is None:
        righe = lessicali[:limite]
        modo = "solo lessicale (semantica non disponibile)"
    else:
        if RERANK:
            # Si riordina sui CANDIDATI, non sui primi otto: riordinare solo il
            # risultato finale non potrebbe ripescare nulla da piu' in basso.
            larghi = _fondi([(semantici, PESO_SEMANTICO), (lessicali, PESO_LESSICALE)],
                            limite * AMPIEZZA, taglia=False)
            righe = _rerank(query, larghi, limite)
            for i, r in enumerate(righe, 1):
                r["rango"] = i
                r["troncato"] = _troncato(r["testo"])
                r["testo"] = _taglia(r["testo"])
            modo = "ibrida con riordino"
        else:
            righe = _fondi([(semantici, PESO_SEMANTICO), (lessicali, PESO_LESSICALE)], limite)
            modo = "ibrida"
    if righe:
        # Leggono atto e articolo e scrivono ciascuno un campo suo: possono
        # girare insieme. _piu_recenti confronta le righe gia' in mano, dopo.
        # _posteriori con meno ancore che in leggi_articolo: qui conta il
        # comma trovato, e una ricerca ha fino a dieci risultati da coprire.
        for futuro in [_QUERY.submit(f, righe) for f in
                       (_novelle, _testo_aggiornato_in, _bersagli_abrogati, _atti_novellati,
                        lambda righe: _posteriori(righe, ancore=4))]:
            futuro.result()
        righe = _piu_recenti(righe)

    if not righe:
        return {"risultati": [], "quanti": 0, "ricerca": modo,
                "nota": "Nessun comma trovato. Prova sinonimi o termini piu' generali."
                        + (" Con norma_id la ricerca resta dentro l'atto: gli altri "
                           "filtri, insieme, possono non lasciare nulla." if norme else "")}
    return {"risultati": _compatta(righe), "quanti": len(righe), "ricerca": modo}


@tool
def leggi_articolo(norma_id: str, numero: str, comma: str | None = None,
                   da_carattere: int = 0) -> dict:
    """Restituisce il testo di un articolo, comma per comma.

    Da usare quando cerca_testo ha individuato un articolo rilevante e serve il
    testo completo per rispondere con precisione.

    Quasi sempre il testo arriva intero. Gli articoli lunghissimi (allegati,
    tabelle, profili di ruolo) arrivano a porzioni: allora la risposta porta
    `parziale: true`, i commi tagliati hanno `troncato: true` e `continua` (il
    carattere da cui riprendere), quelli non mostrati `omesso: true`. Per il
    seguito richiama lo strumento con `comma` e `da_carattere`.

    Porta gli stessi marchi di vigenza di cerca_testo, e vanno letti prima di
    citare: `abrogata` (l'atto e' caduto per intero: non e' piu' vigente, e
    l'assenza del campo non dimostra che lo sia), `passoAbrogato` sull'articolo
    e `abrogato` sul singolo comma (quella partizione e' stata soppressa dentro
    un atto ancora vivo), `citatoDaAttiSuccessivi` (un atto posteriore cita questo articolo,
    e qui citare significa quasi sempre modificare) e `versionePiuRecente` (un
    atto posteriore ha un articolo con la stessa rubrica, cioe' quasi sempre la
    stessa disposizione riscritta). Se uno dei due compare, la catena non
    finisce qui: aprilo, perche' il testo che stai leggendo non e' l'ultimo.
    `disposizioniPosteriori` elenca atti successivi vicini per contenuto anche
    se non citano l'articolo (vedi cerca_testo): la disciplina nuova che lo
    supera senza nominarlo sta spesso li'.

    Args:
        norma_id: id della norma, es. "L-87-2026"
        numero: numero dell'articolo, es. "7" oppure "12 bis"
        comma: opzionale, legge solo quel comma (es. "3", "1.cap2", "all2")
        da_carattere: con `comma`, il carattere da cui riprendere la lettura
    """
    righe = grafo().query("""
        MATCH (n:Norma {id: $norma_id})-[:HA_ARTICOLO]->(a:Articolo)
        WHERE a.numero = $numero
        OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
        WITH n, a, c ORDER BY c.ordine
        RETURN n.id AS normaId, n.titolo AS normaTitolo,
               toString(n.dataEntrataVigore) AS inVigoreDal,
               toString(n.data) AS dataAtto,
               a.numero AS articolo, a.rubrica AS rubrica,
               a.titolo AS partizioneTitolo, a.capoRubrica AS partizioneCapo,
               coalesce(a.urlDocumento, n.urlDocumento) AS urlDocumento,
               a.paginaDocumento AS paginaDocumento,
               n.abrogata AS abrogata, n.abrogataDa AS abrogataDa,
               a.abrogato AS passoAbrogato, a.abrogatoDa AS passoAbrogatoDa,
               [i IN range(0, size(coalesce(a.partiAbrogate, [])) - 1) | a.partiAbrogate[i] + ' (abrogata da ' + a.partiAbrogateDa[i] + ')']
                 + [i IN range(0, size(coalesce(n.partiAbrogate, [])) - 1) | n.partiAbrogate[i] + ' (abrogata da ' + n.partiAbrogateDa[i] + ')'] AS partiAbrogate,
               [(n)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata,
               a.testoAggiornatoAl AS testoCoordinatoAl,
               collect({numero: c.numero, testo: c.testo, parte: c.parte,
                        abrogato: c.abrogato, abrogatoDa: c.abrogatoDa}) AS commi
    """, {"norma_id": norma_id, "numero": str(numero)})
    if not righe:
        # Un vicolo cieco costringe a indovinare, e indovinare costa un giro
        # intero. La numerazione vera ha forme che non si prevedono - "12 bis",
        # "3-ter", "1 (Definizioni)" - quindi si restituisce l'elenco: dallo
        # sbaglio si esce leggendo, non ritentando alla cieca.
        esistenti = grafo().query("""
            MATCH (n:Norma {id: $norma_id})-[:HA_ARTICOLO]->(a:Articolo)
            RETURN a.numero AS numero ORDER BY a.ordine
        """, {"norma_id": norma_id})
        if not esistenti:
            return {"errore": f"La norma '{norma_id}' non e' in archivio, oppure "
                              f"il suo testo non e' stato caricato. Individuala "
                              f"con trova_norma()."}
        numeri = [e["numero"] for e in esistenti]
        return {"errore": f"L'articolo {numero} non esiste in {norma_id}.",
                "articoliDisponibili": numeri if len(numeri) <= 60 else
                                       numeri[:60] + [f"... e altri {len(numeri) - 60}"],
                "quantiArticoli": len(numeri)}
    # Gli stessi marchi di vigenza che porta cerca_testo. Senza, la catena si
    # spezza proprio quando l'agente va a fondo: misurato sul caso reale,
    # apriva L-158-2025 con questo strumento e non vedeva piu' che DD-52-2026
    # la riscrive.
    riga = dict(righe[0])
    riga["testo"] = " ".join(c.get("testo") or "" for c in riga.get("commi") or [])
    riga["normaId"] = riga.get("normaId")
    righe[0] = dict(righe[0])
    porzione = _porziona(righe[0].get("commi") or [], comma, da_carattere)
    if "errore" in porzione:
        return porzione
    righe[0].update(porzione)
    riga["comma"] = comma
    posteriori = _QUERY.submit(_posteriori, [riga], 3, 3)
    _novelle([riga])
    _bersagli_abrogati([riga])
    _testo_aggiornato_in([riga])
    posteriori.result()
    for marchio in ("citatoDaAttiSuccessivi", "passiIntrodottiOraAbrogati", "testoAggiornatoIn",
                    "disposizioniPosteriori"):
        if riga.get(marchio):
            righe[0][marchio] = riga[marchio]

    rub = (righe[0].get("rubrica") or "").strip()
    if len(rub) > 12:
        try:
            piu = grafo().query("""
                MATCH (mia:Norma {id: $norma_id})
                MATCH (n:Norma)-[:HA_ARTICOLO]->(a:Articolo)
                WHERE n.anno > mia.anno AND a.rubrica IS NOT NULL
                  AND toLower(trim(a.rubrica)) = toLower($rub)
                OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
                WITH n, a, c ORDER BY c.ordine
                WITH n, a, collect(c.testo)[..3] AS testi
                RETURN n.id AS norma, n.anno AS anno, a.numero AS articolo,
                       reduce(t = "", x IN testi | t + " " + coalesce(x, "")) AS testo
                ORDER BY n.anno DESC LIMIT 2
            """, {"norma_id": norma_id, "rub": rub})
        except Exception:
            piu = []
        if piu:
            # Il testo, non solo il rimando. Col solo riferimento l'agente
            # riconosceva la catena ma la percorreva 1 volta su 4: misurato.
            righe[0]["versionePiuRecente"] = [
                {**x, "testo": _taglia(x.get("testo"), 1200)} for x in piu]

    return righe[0]


# Quanto testo restituisce una lettura. L'art. 8 del DD-19-2019 (bilanci degli
# operatori economici) ha un comma di 1.018.781 caratteri, con l'allegato
# tecnico stampato in coda, e leggi_articolo lo restituiva intero: circa
# 300.000 token, oltre quanto il modello puo' ricevere, e la consultazione
# falliva. Al 17/09 143 articoli superavano i 50.000 caratteri (allegati,
# tabelle, profili di ruolo). Il resto si legge a porzioni.
LETTURA_COMMA = 10000
# 15.000 e non 40.000: una lettura da 40.000 caratteri sono 10.000 token che
# poi viaggiano a ogni giro successivo del ciclo, ed erano i tre risultati piu'
# pesanti della chat sui teatri. Solo 525 articoli su 77.344 (lo 0,7%) superano
# questa soglia, e per loro c'e' `continua`: si paga la parte che serve.
LETTURA_ARTICOLO = 15000
ANTEPRIMA_OMESSO = 200


def _porziona(commi, comma=None, da_carattere=0):
    """I commi entro i limiti di lettura, con le indicazioni per il seguito."""
    if comma is not None:
        scelti = [c for c in commi if str(c.get("numero")) == str(comma)]
        if not scelti:
            return {"errore": f"Il comma {comma} non esiste in questo articolo.",
                    "commiDisponibili": [c.get("numero") for c in commi]}
        c = scelti[0]
        testo = c.get("testo") or ""
        inizio = max(0, int(da_carattere or 0))
        pezzo = {**c, "testo": testo[inizio:inizio + LETTURA_COMMA],
                 "daCarattere": inizio, "lunghezza": len(testo)}
        if inizio + LETTURA_COMMA < len(testo):
            pezzo.update(troncato=True, continua=inizio + LETTURA_COMMA)
        return {"commi": [pezzo], **({"parziale": True} if pezzo.get("troncato") or inizio else {})}

    fuori, usati, parziale = [], 0, False
    for c in commi:
        testo = c.get("testo") or ""
        spazio = min(LETTURA_COMMA, LETTURA_ARTICOLO - usati)
        if spazio <= 0:
            fuori.append({**c, "testo": testo[:ANTEPRIMA_OMESSO], "omesso": True,
                          "lunghezza": len(testo)})
            parziale = True
        elif len(testo) > spazio:
            fuori.append({**c, "testo": testo[:spazio], "troncato": True,
                          "lunghezza": len(testo), "continua": spazio})
            usati += spazio
            parziale = True
        else:
            fuori.append(c)
            usati += len(testo)
    if not parziale:
        return {"commi": fuori}
    return {"commi": fuori, "parziale": True,
            "comeContinuare": "leggi_articolo(norma_id, numero, comma=<numero del comma>, "
                              "da_carattere=<continua>) per il seguito di un comma tagliato "
                              "o per un comma omesso (da_carattere=0)"}


assert _porziona([{"numero": "1", "testo": "abc"}]) == {"commi": [{"numero": "1", "testo": "abc"}]}
assert _porziona([{"numero": "1", "testo": "x" * 25000}])["commi"][0]["continua"] == LETTURA_COMMA
assert _porziona([{"numero": str(i), "testo": "x" * 9000} for i in range(6)])["commi"][-1]["omesso"]
assert _porziona([{"numero": "1", "testo": "x" * 25000}], "1", 20000)["commi"][0]["testo"] == "x" * 5000
assert "errore" in _porziona([{"numero": "1", "testo": "x"}], "2")


def url_documento(norma_id: str, articolo: str | None = None) -> str | None:
    """URL del PDF originale sul portale, se la norma esiste e lo possiede.

    Non e' un tool per l'agente: serve al proxy del server web, che lo
    rinoltra al browser.

    Con l'articolo, il PDF dove quell'articolo si legge davvero: il documento
    della L-17-1974 e' la legge di emanazione, due pagine che rimandano agli
    allegati, mentre i 480 articoli del Codice Penale nel grafo vengono dal
    testo coordinato, che sul portale e' un altro documento.
    """
    if articolo and articolo != "-":
        righe = grafo().query("""
            MATCH (n:Norma {id: $id})-[:HA_ARTICOLO]->(a:Articolo {numero: $art})
            RETURN coalesce(a.urlDocumento, n.urlDocumento) AS url""",
            {"id": norma_id, "art": str(articolo)})
        if righe:
            return righe[0]["url"]
    righe = grafo().query(
        "MATCH (n:Norma {id: $id}) RETURN n.urlDocumento AS url", {"id": norma_id})
    return righe[0]["url"] if righe else None


@tool
def struttura_norma(norma_id: str) -> dict:
    """Restituisce l'indice di una norma: quanti articoli ha, con numero, rubrica,
    numero di commi e collocazione in Titolo/Capo.

    USA SEMPRE QUESTO per domande del tipo "quanti articoli ha", "com'e'
    strutturata", "di cosa tratta l'articolo N", o per orientarti prima di
    leggere. Non leggere mai gli articoli uno per uno per contarli: e' questo
    lo strumento che risponde in una sola chiamata.

    Args:
        norma_id: id della norma, es. "L-87-2026"
    """
    testa = grafo().query("""
        MATCH (n:Norma {id: $norma_id})
        RETURN n.id AS id, n.titolo AS titolo, n.tipo AS tipo,
               n.urlDocumento AS urlDocumento,
               n.caricata AS testoDisponibile,
               toString(n.dataEntrataVigore) AS inVigoreDal,
               toString(n.data) AS dataAtto
    """, {"norma_id": norma_id})
    if not testa:
        return {"errore": f"Norma '{norma_id}' non trovata. Usa trova_norma() per individuarla."}

    articoli = grafo().query("""
        MATCH (:Norma {id: $norma_id})-[:HA_ARTICOLO]->(a:Articolo)
        OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
        WITH a, count(c) AS commi
        RETURN a.numero AS numero, a.rubrica AS rubrica, commi,
               a.titolo AS titoloPartizione, a.capoRubrica AS capoPartizione
        ORDER BY a.ordine
    """, {"norma_id": norma_id})

    return {**testa[0], "totaleArticoli": len(articoli),
            "totaleCommi": sum(a["commi"] for a in articoli),
            "articoli": articoli}


@tool
def trova_norma(numero: int | None = None, anno: int | None = None,
                tipo: str | None = None, testo: str | None = None,
                limite: int = 10) -> dict:
    """Individua una norma per tipo/numero/anno (es. Legge 140 del 2017) oppure
    per parole contenute nel titolo.

    Il campo testoDisponibile dice se l'archivio ne possiede il testo integrale
    o se la norma compare solo perche' citata da altre.

    Args:
        numero: numero della norma
        anno: anno della norma
        tipo: es. "Legge", "Decreto Delegato"
        testo: parole del titolo, se non conosci numero e anno
        limite: quanti atti restituire per ricerca nel titolo (default 10,
            max 50): alzalo quando devi elencare tutte le norme di una materia
    """
    if numero is not None:
        righe = grafo().query("""
            MATCH (n:Norma)
            WHERE n.numero = $numero
              AND ($anno IS NULL OR n.anno = $anno)
              AND ($tipo IS NULL OR toLower(n.tipo) CONTAINS toLower($tipo))
            OPTIONAL MATCH (n)-[:HA_ARTICOLO]->(a:Articolo)
            WITH n, count(a) AS articoli
            RETURN n.id AS id, n.tipo AS tipo, n.numero AS numero, n.anno AS anno,
                   n.titolo AS titolo, n.caricata AS testoDisponibile,
                   toString(n.dataEntrataVigore) AS inVigoreDal,
                   toString(n.data) AS dataAtto,
                   n.urlScheda AS urlScheda, n.urlDocumento AS urlDocumento,
                   articoli,
                   n.abrogata AS abrogata, n.abrogataDa AS abrogataDa,
                   [i IN range(0, size(coalesce(n.partiAbrogate, [])) - 1) | n.partiAbrogate[i] + ' (abrogata da ' + n.partiAbrogateDa[i] + ')'] AS partiAbrogate,
                   [(n)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata
            ORDER BY n.anno DESC LIMIT 10
        """, {"numero": int(numero), "anno": int(anno) if anno else None, "tipo": tipo})
    elif testo:
        righe = grafo().query("""
            CALL db.index.fulltext.queryNodes('titoli_norme', $testo)
            YIELD node, score
            OPTIONAL MATCH (node)-[:HA_ARTICOLO]->(a:Articolo)
            WITH node, score, count(a) AS articoli
            RETURN node.id AS id, node.tipo AS tipo, node.numero AS numero,
                   node.anno AS anno, node.titolo AS titolo,
                   node.caricata AS testoDisponibile,
                   toString(node.dataEntrataVigore) AS inVigoreDal,
                   toString(node.data) AS dataAtto,
                   node.urlScheda AS urlScheda, node.urlDocumento AS urlDocumento,
                   articoli,
                   node.abrogata AS abrogata, node.abrogataDa AS abrogataDa,
                   [i IN range(0, size(coalesce(node.partiAbrogate, [])) - 1) | node.partiAbrogate[i] + ' (abrogata da ' + node.partiAbrogateDa[i] + ')'] AS partiAbrogate,
                   [(node)<-[s:ABROGA_PROPOSTO]-(f:Norma) | CASE WHEN size(coalesce(s.fraseSecondaLettura, '')) > size(coalesce(s.citazione, '')) THEN s.fraseSecondaLettura ELSE s.citazione END + ' | segnalata da ' + f.id + coalesce(' | decorrenza: ' + s.decorrenza, '') + coalesce(' | salvo: ' + s.salvezza, '') + ' | lettura automatica in doppio passaggio, non verificata da un giurista'] AS abrogazioneSegnalata
            ORDER BY score DESC LIMIT $limite
        """, {"testo": _prefissi_titolo(testo), "limite": min(max(1, int(limite)), 50)})
    else:
        return {"errore": "Serve almeno 'numero' oppure 'testo'."}

    if not righe and numero is not None:
        # Come per leggi_articolo: dal buco si esce con un dato, non con un
        # nuovo tentativo alla cieca. Quasi sempre il numero e' giusto e ballano
        # l'anno o la tipologia, quindi si mostra quel numero negli altri anni.
        altrove = grafo().query("""
            MATCH (n:Norma) WHERE n.numero = $numero
            RETURN n.id AS id, n.tipo AS tipo, n.anno AS anno,
                   n.caricata AS testoDisponibile, left(n.titolo, 90) AS titolo
            ORDER BY abs(n.anno - coalesce($anno, n.anno)), n.anno DESC LIMIT 8
        """, {"numero": int(numero), "anno": int(anno) if anno else None})
        if altrove:
            return {"risultati": [], "nota":
                    f"Nessun atto n. {numero}"
                    + (f" del {anno}" if anno else "")
                    + (f" di tipo '{tipo}'" if tipo else "")
                    + ". Con quel numero l'archivio ha pero' questi:",
                    "altriCandidati": altrove}
        return {"risultati": [], "nota":
                f"Nessun atto porta il numero {numero}. Se il numero viene da "
                f"una citazione puo' essere errato: cerca per materia con "
                f"cerca_testo(), o per parole del titolo con trova_norma(testo=...)."}
    if not righe:
        return {"risultati": [], "nota":
                "Nessun titolo corrisponde a queste parole. L'indice cerca nel "
                "titolo, non nel testo: per il merito usa cerca_testo()."}
    # Due URL completi per atto, fino a cinquanta atti: al modello non servono,
    # al sito basta sapere che il documento c'e'.
    for r in righe:
        r.pop("urlScheda", None)
        for k in [k for k, v in r.items() if v is None]:
            del r[k]
        if r.get("urlDocumento"):
            r["urlDocumento"] = True
    return {"risultati": righe}


@tool
def elenco_norme(tipo: str | None = None, anno: int | None = None, mese: int | None = None,
                 limite: int = 50) -> dict:
    """Restituisce il riepilogo complessivo delle norme presenti in archivio e un estratto.

    Da usare quando l'utente chiede cosa contiene la banca dati o per verificare
    la copertura normativa per anno/tipologia, e per individuare un atto noto
    solo per data ("la legge di giugno 1977": tipo='Legge', anno=1977, mese=6).
    Ogni norma porta `dataAtto`, la data di emanazione. Per cercare un atto di
    cui conosci numero o titolo usare trova_norma.

    Args:
        tipo: opzionale, filtra per tipologia (es. 'Legge', 'Legge Qualificata', 'Decreto Legge')
        anno: opzionale, filtra per anno di emanazione
        mese: opzionale, filtra per mese di emanazione (1-12), di solito insieme ad anno
        limite: numero massimo di norme da restituire in dettaglio (default 50, max 100)
    """
    limite = min(max(1, limite), 100)

    # Riepilogo per tipologia
    per_tipo = grafo().query("""
        MATCH (n:Norma)
        RETURN coalesce(n.tipo, 'Altro') AS tipo,
               sum(CASE WHEN n.caricata THEN 1 ELSE 0 END) AS conTesto,
               sum(CASE WHEN n.caricata THEN 0 ELSE 1 END) AS soloCitate,
               count(n) AS totale
        ORDER BY conTesto DESC
    """)

    totali = grafo().query("""
        MATCH (n:Norma)
        RETURN sum(CASE WHEN n.caricata THEN 1 ELSE 0 END) AS conTesto,
               sum(CASE WHEN n.caricata THEN 0 ELSE 1 END) AS soloCitate,
               count(n) AS totaleComplessivo
    """)[0]

    # Dettaglio norme filtrate
    filtri = ["($anno IS NULL OR n.anno = $anno)",
              "($mese IS NULL OR n.data.month = $mese)"]
    if tipo:
        filtri.append("toLower(n.tipo) CONTAINS toLower($tipo)")

    where_clause = " AND ".join(filtri)

    # La data e il numero servono a riconoscere un atto: senza, a "la legge di
    # giugno 1977" l'agente riceveva venti leggi del 1977 senza modo di dire
    # quale fosse di giugno, e doveva chiederlo all'utente (25/09). Era la
    # L. 30/1977, del 7 giugno, ed era fra le venti.
    righe = grafo().query(f"""
        MATCH (n:Norma)
        WHERE {where_clause}
        OPTIONAL MATCH (n)-[:HA_ARTICOLO]->(a:Articolo)
        WITH n, count(a) AS articoli
        RETURN n.id AS id, n.tipo AS tipo, n.numero AS numero, n.titolo AS titolo,
               n.anno AS anno, toString(n.data) AS dataAtto,
               n.caricata AS testoDisponibile, articoli,
               n.urlDocumento AS urlDocumento
        ORDER BY n.anno DESC, n.data DESC, n.numero DESC
        LIMIT $limite
    """, {"anno": anno, "mese": int(mese) if mese else None, "tipo": tipo, "limite": limite})

    return {
        "riepilogoTotale": totali,
        "distribuzionePerTipo": per_tipo,
        "normeEstratte": righe,
        "conteggioEstratte": len(righe),
        "limiteApplicato": limite
    }


@tool
def citazioni_da(norma_id: str) -> dict:
    """Restituisce le norme da cui dipende quella indicata, con i punti del testo
    in cui sono richiamate, piu' la base giuridica citata nel preambolo.

    Da usare per domande su presupposti, rinvii e dipendenze normative.

    Args:
        norma_id: id della norma, es. "L-87-2026"
    """
    righe = grafo().query("""
        MATCH (n:Norma {id: $norma_id})
        OPTIONAL MATCH (n)-[:HA_ARTICOLO]->(art:Articolo)-[:HA_COMMA]->(cm:Comma)-[r:CITA]->(t:Norma)
        WITH t, collect(DISTINCT 'art.' + art.numero + ' c.' + cm.numero) AS punti, count(r) AS volte
        WHERE t IS NOT NULL
        RETURN t.id AS norma, t.tipo AS tipo, t.titolo AS titolo,
               t.caricata AS testoDisponibile, volte, punti[..6] AS citataIn,
               t.urlDocumento AS urlDocumento
        ORDER BY volte DESC
    """, {"norma_id": norma_id})
    preambolo = grafo().query("""
        MATCH (n:Norma {id: $norma_id})-[r:CITA]->(t:Norma)
        WHERE r.origine = 'preambolo'
        RETURN t.id AS norma, t.titolo AS titolo, t.caricata AS testoDisponibile,
               r.articoloCitato AS articoloCitato
    """, {"norma_id": norma_id})
    return {"dipendenze": righe, "basePreambolo": preambolo}


@tool
def chi_cita(norma_id: str, dal_anno: int | None = None) -> dict:
    """Restituisce le norme dell'archivio che richiamano quella indicata.

    Serve per capire l'impatto di una norma o chi ne dipende, e per sapere
    CHI L'HA TOCCATA DOPO: i marchi dei risultati (citatoDaAttiSuccessivi)
    vedono solo i rinvii a un articolo preciso, e non vedono una clausola
    generale di abrogazione ne' una deroga che nomina l'atto senza l'articolo
    ("la Legge 99/2003 e successive modifiche"). Su una norma di qualche anno
    fa, per la disciplina di oggi, chiamalo con `dal_anno`: elenca gli atti
    posteriori dal piu' recente, ciascuno con gli articoli che la richiamano.
    Senza `dal_anno` l'elenco e' per numero di rinvii, e su un atto molto citato
    (un codice) i primi venti sono rinvii di ogni genere: quelli recenti restano
    fuori.

    Per un testo coordinato ("Testo coordinato della Legge ...") elenca anche
    gli atti che richiamano la legge coordinata, e per un decreto quelli che
    richiamano la sua ratifica (e viceversa): chi modifica dopo ne nomina uno
    solo.

    Args:
        norma_id: id della norma, es. "L-140-2017"
        dal_anno: opzionale, solo gli atti di quell'anno o successivi, dal piu'
            recente. Es. dal_anno=2012 su un testo del 2011.
    """
    gemelli = _gemelli([norma_id]).get(norma_id, [])
    righe = grafo().query("""
        MATCH (src:Norma)-[:HA_ARTICOLO]->(art:Articolo)-[:HA_COMMA]->(cm:Comma)-[r:CITA]->(bersaglio:Norma)
        WHERE bersaglio.id IN $bersagli AND ($dal_anno IS NULL OR src.anno >= $dal_anno)
        WITH src, collect(DISTINCT 'art.' + art.numero) AS articoli, count(r) AS volte
        RETURN src.id AS norma, src.titolo AS titolo, src.anno AS anno,
               articoli[..6] AS articoli, volte, src.urlDocumento AS urlDocumento
        ORDER BY CASE WHEN $dal_anno IS NULL THEN 0 ELSE coalesce(src.anno, 0) END DESC,
                 volte DESC LIMIT 20
    """, {"bersagli": [norma_id] + gemelli, "dal_anno": dal_anno})
    return {"citataDa": righe, "quante": len(righe)}


STRUMENTI = [cerca_testo, leggi_articolo, struttura_norma, trova_norma,
             elenco_norme, citazioni_da, chi_cita]
