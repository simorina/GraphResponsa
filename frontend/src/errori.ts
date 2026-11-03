/**
 * Il server manda l'eccezione cosi' com'e' - `f"{type(e).__name__}: {e}"` in
 * server.py e in agente.py - e il riquadro rosso la stampava alla lettera.
 * All'utente arrivava questo:
 *
 *   OpenAIInvalidRequestError: Error code: 400 - Input text data may contain
 *   inappropriate content.
 *
 * che non dice ne' cosa e' successo ne' cosa fare, ed e' anche fuorviante:
 * sembra un difetto del sito, mentre e' il filtro automatico del fornitore
 * del modello. Qui il messaggio grezzo diventa una frase utile.
 *
 * Il grezzo non si butta: resta in `tecnico`, sotto un pannello chiuso. Un
 * errore nuovo, che nessuna regola riconosce, deve restare leggibile per
 * intero - e' l'unica informazione che c'e'.
 *
 * Non si traduce invece lato server: nel registro il messaggio deve restare
 * l'eccezione vera, parola per parola, perche' e' con quella che si indaga.
 */

/** `avviso` quando il sito funziona e la richiesta non si poteva soddisfare
 *  cosi' com'era; `errore` quando qualcosa si e' rotto davvero. Il rosso qui
 *  significa guasto, e darlo a un filtro che ha fatto il suo lavoro mente. */
export type Tono = 'avviso' | 'errore';

export interface ErroreSpiegato {
  titolo: string;
  testo: string;
  tono: Tono;
  /** Il messaggio del server, presente solo quando `testo` non e' lui. */
  tecnico?: string;
}

interface Regola {
  quando: RegExp;
  titolo: string;
  testo: string;
  tono: Tono;
}

/**
 * Si prova in ordine e vince la prima, perche' le stringhe si sovrappongono:
 * il messaggio del filtro contiene "400", quindi il filtro va cercato prima di
 * qualunque regola sui codici di stato; l'archivio va prima del fornitore
 * muto, perche' un Neo4j irraggiungibile parla anch'esso di timeout.
 */
const REGOLE: Regola[] = [
  {
    // "Input text data may contain inappropriate content.", "Input data may
    // contain inappropriate content.", data_inspection_failed.
    quando: /\binput\b[\s\S]{0,60}inappropriate|data_inspection_failed|content_filter/i,
    titolo: 'Domanda respinta dal filtro del fornitore',
    testo:
      'Il fornitore del modello passa ogni richiesta a un filtro automatico sui ' +
      'contenuti, e questo l’ha respinta prima che venisse letta. Succede anche ' +
      'con domande del tutto legittime: assieme alla domanda viaggiano i brani di ' +
      'legge consultati, e materie come il penale bastano a farlo scattare. Prova ' +
      'a riformulare, o a chiedere direttamente l’articolo che ti interessa.',
    tono: 'avviso',
  },
  {
    quando: /\boutput\b[\s\S]{0,60}inappropriate/i,
    titolo: 'Risposta fermata dal filtro del fornitore',
    testo:
      'La risposta era in scrittura quando il filtro del fornitore l’ha fermata. ' +
      'Il pezzo già scritto non viene mostrato, perché non è stato rifinito né ' +
      'controllato: mezza risposta su una legge è peggio di nessuna. Riprova, ' +
      'circoscrivendo la domanda.',
    tono: 'avviso',
  },
  {
    quando: /inappropriate content/i,
    titolo: 'Contenuto bloccato dal filtro del fornitore',
    testo:
      'Il filtro automatico del fornitore del modello ha bloccato la ' +
      'consultazione. Non è un giudizio sulla tua domanda: il filtro guarda anche ' +
      'i testi di legge consultati. Prova a riformulare.',
    tono: 'avviso',
  },
  {
    quando: /context_length_exceeded|context length|maximum[\s\S]{0,20}tokens/i,
    titolo: 'Consultazione troppo lunga',
    testo:
      'Questa conversazione ha superato quanto il modello riesce a leggere in una ' +
      'volta. Aprine una nuova: quelle passate restano nell’elenco.',
    tono: 'avviso',
  },
  {
    quando: /\b429\b|rate.?limit|too many requests|insufficient_quota|\bquota\b|throttl/i,
    titolo: 'Fornitore del modello occupato',
    testo:
      'Troppe richieste in poco tempo, oppure la quota del periodo è esaurita. ' +
      'Aspetta qualche istante e riprova.',
    tono: 'avviso',
  },
  {
    quando:
      /\b401\b|\b403\b|invalid.?api.?key|incorrect api key|authenticationerror|unauthorized|permissiondenied/i,
    titolo: 'Il servizio non riesce ad accedere al modello',
    testo:
      'Non dipende dalla tua domanda: le credenziali verso il fornitore del ' +
      'modello non sono valide o sono scadute. Serve un intervento di chi ' +
      'amministra il servizio.',
    tono: 'errore',
  },
  {
    // Neo4j si riconosce dal nome dell'eccezione, o dalla porta nel messaggio
    // di connessione rifiutata.
    quando: /neo4j|sessionexpired|routing information|\bbolt\b|cypher|7687|^serviceunavailable:/i,
    titolo: 'L’archivio non risponde',
    testo:
      'La ricerca negli atti non è disponibile in questo momento. La ' +
      'consultazione si è fermata invece di proseguire: senza archivio la ' +
      'risposta non sarebbe fondata su niente. Riprova fra poco.',
    tono: 'errore',
  },
  {
    quando: /apiconnectionerror|apitimeouterror|\btimeout\b|timed out|connection error|bad gateway|\b50[0234]\b/i,
    titolo: 'Il fornitore del modello non ha risposto',
    testo:
      'La richiesta è partita e non è tornato niente entro il tempo massimo. ' +
      'La domanda non è andata persa: basta inviarla di nuovo.',
    tono: 'errore',
  },
];

export function spiegaErrore(grezzo: string): ErroreSpiegato {
  const testo = (grezzo || '').trim();
  if (!testo) {
    return {
      titolo: 'Consultazione interrotta',
      testo: 'Il server ha chiuso la consultazione senza dire altro. Riprova.',
      tono: 'errore',
    };
  }
  for (const r of REGOLE) {
    if (r.quando.test(testo)) {
      return { titolo: r.titolo, testo: r.testo, tono: r.tono, tecnico: testo };
    }
  }
  // Nessuna regola: si mostra il messaggio com'e'. Riscriverlo in generico
  // ("si e' verificato un errore") toglierebbe l'unico indizio che c'e'.
  return { titolo: 'Consultazione interrotta', testo, tono: 'errore' };
}
