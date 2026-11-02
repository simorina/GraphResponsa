export interface Fonte {
  norma: string;
  titoloNorma?: string;
  /** Atti che riportano lo stesso identico testo: citarne uno vale l'altro. */
  ancheIn?: string[];
  /** Atti successivi che modificano questo articolo. */
  novellataDa?: string[];
  /** L'atto e' stato abrogato per intero: il testo si legge, ma non e' vigente.
   *  Vale solo in positivo - l'assenza non dimostra che l'atto sia in vigore. */
  abrogata?: boolean;
  /** Gli atti che l'hanno abrogato, quando il grafo li conosce. */
  abrogataDa?: string[];
  /** Questo singolo articolo o comma e' stato soppresso, dentro un atto che
   *  per il resto resta in vigore. Il testo si legge intero: l'archivio non
   *  e' consolidato e non riscrive i passi caduti. */
  passoAbrogato?: boolean;
  passoAbrogatoDa?: string[];
  /** Abrogazioni trovate leggendo col modello il PDF dell'atto che le dispone,
   *  confermate da due letture indipendenti e NON verificate da un giurista.
   *  Ogni voce: "clausola | segnalata da <atto> | decorrenza: ... | salvo: ...".
   *  Vale solo in positivo, e meno di `abrogata`: si mostra come segnalazione,
   *  mai come accertamento. */
  abrogazioneSegnalata?: string[];
  articolo: string | number;
  rubrica?: string;
  comma: string | number;
  testo: string;
  haDocumento?: boolean;
  /** La pagina del PDF dove l'articolo comincia (testi coordinati). */
  pagina?: number | null;
}

export interface ThoughtStep {
  type: 'call' | 'result';
  name: string;
  args?: Record<string, any>;
  count?: number;
  error?: string | null;
  time?: Date;
}

export interface FineInfo {
  tokenIn: number;
  tokenOut: number;
  costo: number;
  conversazione: string;
}

export interface Message {
  role: 'user' | 'assistant';
  content: string;
  thoughts?: ThoughtStep[];
  fonti?: Fonte[];
  fine?: FineInfo | null;
  error?: string | null;
  isStreaming?: boolean;
  /** Il contenuto e' ancora la bozza: il testo rifinito non e' arrivato. */
  inBozza?: boolean;
  timestamp?: Date;
  /** Secondi dalla domanda alla risposta completa. */
  durata?: number;
}

export interface GraphStats {
  ok: boolean;
  conTesto: number;
  soloCitate: number;
  totaleNorme: number;
  articoli: number;
  commi: number;
  totaleNodi: number;
  totaleRelazioni: number;
}

/** Le tre fasi in cui la UI puo' trovarsi rispetto a /stato. */
export type StatsState =
  | { fase: 'attesa' }
  | { fase: 'pronto'; dati: GraphStats }
  | { fase: 'errore' };
