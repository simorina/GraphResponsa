import type { Fonte } from './types';

/**
 * Il modello scrive la citazione in prosa e, subito dopo, questo marcatore
 * macchina con gli id esatti dello strumento (non quelli scritti in prosa):
 * {{cita:normaId:articolo:comma}}. Qui si traduce in un riferimento cliccabile,
 * o si scarta se non corrisponde a nessuna fonte davvero consultata - un
 * marcatore inventato non deve mai produrre un link.
 */
const MARCATORE = /\{\{cita:([^:{}]+):([^:{}]*):([^:{}]*)\}\}/g;

function normalizzaComma(c: unknown): string {
  return c === null || c === undefined || c === '' ? '-' : String(c);
}

/**
 * Il numero d'articolo si scrive in piu' modi: l'archivio memorizza "19 bis"
 * con lo spazio, il modello scrive volentieri "19-bis". Sono lo stesso
 * articolo, e confrontarli alla lettera faceva sparire una citazione buona.
 */
function normalizzaArticolo(a: unknown): string {
  if (a === null || a === undefined || a === '') return '-';
  return String(a).toLowerCase().replace(/[\s.\-–]+/g, '');
}

function escapeAttributo(s: string): string {
  return s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

/**
 * L'etichetta del riferimento deve dire A COSA punta, e i livelli sono tre.
 * Prima si scriveva "[-]" per un atto intero e "[9]" per un articolo: il primo
 * non significava nulla, il secondo si confondeva con "[9.1]".
 *
 *   atto intero   ->  atto
 *   articolo      ->  art. 9
 *   comma         ->  art. 9, c. 1
 *
 * Senza parentesi dal 12/12/2026: il riquadro della citazione le fa gia', e
 * cosi' la citazione si legge come nella presentazione ("art. 204-bis, c. 1").
 */
function etichettaCitazione(articolo: string, comma: string): string {
  const a = normalizzaComma(articolo);
  const c = normalizzaComma(comma);
  if (a === '-') return 'atto';
  if (c === '-') return `art. ${articolo}`;
  return `art. ${articolo}, c. ${comma}`;
}

export function inserisciCitazioniInline(testo: string, fonti: Fonte[]): string {
  return testo.replace(MARCATORE, (_m, norma: string, articolo: string, comma: string) => {
    const trovata = fonti.find(
      (f) =>
        String(f.norma) === norma &&
        normalizzaArticolo(f.articolo) === normalizzaArticolo(articolo) &&
        normalizzaComma(f.comma) === normalizzaComma(comma)
    );
    if (!trovata) return '';
    const etichetta = etichettaCitazione(articolo, comma);
    const titolo = trovata.titoloNorma
      ? `${norma} - ${trovata.titoloNorma}`
      : norma;
    // Nel carattere del testo, con le cifre a larghezza fissa: Geist Mono a
    // 11px sembrava battuto a macchina accanto al corpo della risposta.
    return (
      ` <button type="button" title="${escapeAttributo(titolo)}" ` +
      `class="cita-inline mx-0.5 inline-flex cursor-pointer items-baseline ` +
      `rounded-md border border-azzurro/25 bg-azzurro-3/45 px-1.5 align-baseline font-sans text-[12px] ` +
      `font-medium tabular-nums tracking-[-0.005em] text-azzurro-scuro no-underline transition-[background-color,border-color,box-shadow] duration-200 hover:border-azzurro/50 ` +
      `hover:shadow-[0_0_0_3px_rgba(10,107,159,0.14)] ` +
      `hover:bg-azzurro-3/70 max-md:rounded-full max-md:border-transparent max-md:bg-raise ` +
      `max-md:px-2 max-md:text-ink-2" data-norma="${escapeAttributo(norma)}" ` +
      `data-articolo="${escapeAttributo(articolo)}" data-comma="${escapeAttributo(comma)}">` +
      `${escapeAttributo(etichetta)}</button>`
    );
  });
}

/** Risolve il badge cliccato nella fonte corrispondente, per il click delegato sul contenitore. */
export function trovaFonteDaDataset(dataset: DOMStringMap, fonti: Fonte[]): Fonte | undefined {
  const { norma, articolo, comma } = dataset;
  if (!norma || articolo === undefined) return undefined;
  return fonti.find(
    (f) =>
      String(f.norma) === norma &&
      normalizzaArticolo(f.articolo) === normalizzaArticolo(articolo) &&
      normalizzaComma(f.comma) === normalizzaComma(comma)
  );
}

/**
 * Il testo di una bozza senza l'ultimo marcatore, se e' ancora aperto: la
 * risposta arriva a pezzi, e un pezzo puo' finire a meta' di "{{cita:...}}".
 * Si toglie da "{{" (o da una "{" finale) fino in fondo, purche' manchi la "}}"
 * di chiusura.
 */
export function senzaMarcatoreAperto(testo: string): string {
  return testo.replace(/\{\{(?:[^}]|\}(?!\}))*$|\{$/, '');
}

/** Testo semplice, per i riscontri e altri usi non interattivi: via i marcatori macchina. */
export function rimuoviMarcatori(testo: string): string {
  return testo.replace(MARCATORE, '');
}
