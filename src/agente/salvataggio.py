"""
Il salvataggio delle conversazioni su DynamoDB: compresso, misurato, a scadenza.

La libreria `langgraph_checkpoint_dynamodb` (0.1.0) scrive a ogni passo del
grafo l'INTERO stato della conversazione - tutti i messaggi, i risultati degli
strumenti compresi - come un solo elemento DynamoDB, serializzato in msgpack e
non compresso. DynamoDB rifiuta gli elementi oltre i 400 KB: superata quella
soglia ogni passo successivo fallisce, e la conversazione resta bloccata per
sempre. Fino al 09/12/2026 niente lo impediva, e niente lo misurava.

Qui si fanno tre cose:

- **si comprime** con zlib tutto cio' che la libreria serializza, stato e
  scritture. Il testo della normativa si riduce di molte volte, e con lui le
  unita' di scrittura DynamoDB, che si pagano per kilobyte. Gli elementi
  scritti prima restano leggibili: il tipo di quelli compressi porta il
  prefisso `z:`, e senza prefisso si legge come prima.
- **si misura** ogni stato salvato, e si scrive nel log quando e' grande:
  quanti byte prima e dopo la compressione, per quale conversazione. Mai il
  contenuto. Sono i numeri che servono a decidere se e quando riassumere le
  conversazioni lunghe, che oggi non si possono leggere.
- **si mette una scadenza** a ogni elemento, stato e scritture: l'attributo
  `scadenza`, che il TTL di DynamoDB legge per cancellarlo da se'. Fino al
  09/12/2026 la libreria non lo scriveva, e il TTL acceso sulla tabella dei
  checkpoint non cancellava niente: le conversazioni restavano per sempre,
  anche dopo che la loro riga era scaduta dalla barra laterale.

Il formato compresso e' entrato in due tempi, perche' una versione che non
lo conosce non lo sa leggere ("Unknown serialization type: z:msgpack"):
durante il cambio di versione, o tornando a un'immagine precedente, le
conversazioni gia' scritte compresse si fermerebbero con un errore. Il
09/12/2026 e' andata prima in produzione bedb771, che legge entrambi i
formati e scrive quello vecchio; finito quel rollout, la versione successiva
ha acceso la scrittura compressa. Da allora NON si torna a un'immagine
precedente a bedb771: non saprebbe leggere le conversazioni.
"""

import logging
import os
import time
import zlib

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph_checkpoint_dynamodb.saver import DynamoDBSaver
from langgraph_checkpoint_dynamodb.write import Write

registro = logging.getLogger("graphresponsa.memoria")

# Scrivere compresso: acceso dal 09/12/2026, quando in produzione girava gia'
# una versione capace di leggerlo (vedi sopra). COMPRIMI_STATI=0 lo spegne;
# leggere, si legge sempre in entrambi i formati.
COMPRIMI = os.environ.get("COMPRIMI_STATI", "1") == "1"

# Quanto vive un elemento dall'ultima volta che e' stato scritto: un giorno in
# piu' della riga della conversazione (archivio.GIORNI_CONSERVAZIONE, che si
# rinnova a ogni domanda), cosi' una chat sparisce prima dalla barra laterale
# e poi dalla memoria, mai al contrario - una riga ancora in elenco che apre
# una conversazione vuota. Lo stato piu' recente si riscrive a ogni passo, e
# contiene tutti i messaggi: quelli vecchi della stessa conversazione possono
# scadere senza che manchi niente.
GIORNI_VITA = int(os.environ.get("GIORNI_CONSERVAZIONE_CHAT", "90")) + 1
ATTRIBUTO_SCADENZA = "scadenza"

# Il limite di DynamoDB per un elemento, chiavi e nomi degli attributi compresi.
LIMITE_ELEMENTO = 400 * 1024
# Da qui in su uno stato si annota nel log: sotto e' una conversazione normale,
# e una riga per ogni passo del grafo sarebbe solo rumore.
SOGLIA_ANNOTA = 64 * 1024
# Da qui in su l'annotazione diventa un avviso: compresso, lo stato e' a tre
# quarti del limite.
SOGLIA_AVVISO = 300 * 1024


class SerdeCompresso:
    """Il serializzatore di LangGraph, con zlib attorno.

    Quando comprime, comprime tutto, anche i pezzi piccoli: la libreria salva
    stato e metadati nello stesso elemento con un tipo solo, e rifiuta di
    scriverli se i due tipi sono diversi. Legge sempre entrambi i formati.
    """

    PREFISSO = "z:"

    def __init__(self, base=None, livello: int = 6, comprimi: bool = True):
        # Lo stesso serializzatore che LangGraph usa quando non gliene si da'
        # uno: i dati dentro restano byte per byte quelli di prima.
        self.base = base or JsonPlusSerializer()
        self.livello = livello
        self.scrive_compresso = comprimi

    def comprimi(self, obj):
        """(tipo, byte da salvare, byte prima della compressione)."""
        tipo, dati = self.base.dumps_typed(obj)
        if not self.scrive_compresso:
            return tipo, dati, len(dati)
        return self.PREFISSO + tipo, zlib.compress(dati, self.livello), len(dati)

    def dumps_typed(self, obj):
        tipo, dati, _ = self.comprimi(obj)
        return tipo, dati

    def loads_typed(self, data):
        tipo, dati = data
        if tipo.startswith(self.PREFISSO):
            return self.base.loads_typed((tipo[len(self.PREFISSO):], zlib.decompress(dati)))
        return self.base.loads_typed((tipo, dati))


class SalvataggioDynamo(DynamoDBSaver):
    """Il DynamoDBSaver della libreria, con compressione, misura e scadenza.

    `put` e `put_writes` sono quelli della libreria riga per riga, piu' la
    misura e la scadenza: la libreria non offre un punto in cui toccare
    l'elemento prima che parta.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("serde", SerdeCompresso(comprimi=COMPRIMI))
        super().__init__(**kwargs)

    def put(self, config, checkpoint, metadata, new_versions):
        configurable = self.validate_configurable(config.get("configurable"))
        thread_id = configurable["thread_id"]
        tipo1, stato, grezzo = self._comprimi(checkpoint)
        tipo2, metadati, _ = self._comprimi(metadata)
        if tipo1 != tipo2:
            raise ValueError("Failed to serialize checkpoint and metadata to the same type.")
        item = {
            "thread_id": thread_id,
            "checkpoint_ns": config.get("configurable", {}).get("checkpoint_ns", ""),
            "checkpoint_id": checkpoint.get("id"),
            "parent_checkpoint_id": config.get("configurable", {}).get("checkpoint_id"),
            "type": tipo1,
            "checkpoint": stato,
            "metadata": metadati,
            ATTRIBUTO_SCADENZA: _scadenza(),
        }
        _annota(thread_id, grezzo, len(stato) + len(metadati))
        self.checkpoints_table.put_item(Item=item)
        return {
            "configurable": {
                "thread_id": item["thread_id"],
                "checkpoint_ns": item["checkpoint_ns"],
                "checkpoint_id": item["checkpoint_id"],
            }
        }

    def put_writes(self, config, writes, task_id):
        configurable = self.validate_configurable(config.get("configurable"))
        thread_id = configurable["thread_id"]
        checkpoint_ns = configurable.get("checkpoint_ns", "")
        checkpoint_id = configurable.get("checkpoint_id")
        if checkpoint_id is None:
            raise ValueError("Missing checkpoint_id")
        scadenza = {"N": str(_scadenza())}
        richieste = []
        for idx, (canale, valore) in enumerate(writes):
            tipo, dati = self.serde.dumps_typed(valore)
            item = Write(thread_id=thread_id, checkpoint_ns=checkpoint_ns,
                         checkpoint_id=checkpoint_id, task_id=task_id, idx=idx,
                         channel=canale, type=tipo, value=dati).to_dynamodb_item()
            item[ATTRIBUTO_SCADENZA] = scadenza
            richieste.append({"PutRequest": {"Item": item}})
        # A gruppi di 25, il massimo di batch_write_item.
        for i in range(0, len(richieste), 25):
            self.client.batch_write_item(
                RequestItems={self.writes_table_name: richieste[i:i + 25]})

    def _comprimi(self, obj):
        if isinstance(self.serde, SerdeCompresso):
            return self.serde.comprimi(obj)
        tipo, dati = self.serde.dumps_typed(obj)
        return tipo, dati, len(dati)


def _scadenza() -> int:
    """Il momento, in secondi epoch, in cui il TTL di DynamoDB puo' cancellare."""
    return int(time.time()) + GIORNI_VITA * 86400


def _annota(conversazione: str, grezzo: int, salvato: int) -> None:
    """Una riga di log per gli stati grandi: misure, mai contenuto."""
    if salvato >= LIMITE_ELEMENTO:
        # DynamoDB lo rifiutera': che almeno il motivo resti scritto.
        registro.error("stato oltre il limite di DynamoDB: conversazione=%s grezzo=%d "
                       "compresso=%d limite=%d", conversazione, grezzo, salvato,
                       LIMITE_ELEMENTO)
    elif salvato >= SOGLIA_AVVISO:
        registro.warning("stato vicino al limite di DynamoDB: conversazione=%s grezzo=%d "
                         "compresso=%d limite=%d", conversazione, grezzo, salvato,
                         LIMITE_ELEMENTO)
    elif grezzo >= SOGLIA_ANNOTA:
        registro.info("stato grande: conversazione=%s grezzo=%d compresso=%d",
                      conversazione, grezzo, salvato)
