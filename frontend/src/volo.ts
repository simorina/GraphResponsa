import { flushSync } from 'react-dom';

/**
 * Il volo della domanda d'esempio: scelta dalla pagina vuota, la domanda si
 * stacca dal suo posto e diventa il primo messaggio, invece di sparire con
 * la pagina e ricomparire in alto. Il passaggio lo disegna il browser (View
 * Transitions): fotografa la domanda prima e la bolla dopo, e anima l'una
 * nell'altra. I tempi stanno in index.css, alla voce del volo.
 *
 * Dove il browser non lo sa fare, o col movimento ridotto, la domanda parte
 * e basta, come prima.
 */
const NOME = 'domanda-in-volo';

let inCorso = false;

/**
 * Vero solo mentre React disegna la pagina d'arrivo del volo. La lista dei
 * messaggi lo guarda per non far salire la bolla appena arrivata: il volo e'
 * gia' la sua entrata, e una seconda la farebbe scattare all'atterraggio.
 */
export const inVoloOra = () => inCorso;

export function inVolo(sorgente: HTMLElement | null, invia: () => void): void {
  const fermo = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!sorgente || fermo || !('startViewTransition' in document)) {
    invia();
    return;
  }
  // La sorgente porta il nome nella foto di partenza; la bolla lo prende da
  // index.css, finche' la pagina ha la classe.
  sorgente.style.viewTransitionName = NOME;
  document.documentElement.classList.add(NOME);
  const transizione = document.startViewTransition(() => {
    inCorso = true;
    try {
      flushSync(invia);
    } finally {
      inCorso = false;
    }
  });
  // Saltata (per esempio se nel frattempo e' partita un'altra transizione):
  // la pagina e' gia' aggiornata, e un errore in console non direbbe niente.
  transizione.ready.catch(() => {});
  transizione.finished.finally(() => {
    document.documentElement.classList.remove(NOME);
    sorgente.style.viewTransitionName = '';
  });
}
