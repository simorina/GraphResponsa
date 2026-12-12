import { flushSync } from 'react-dom';

/**
 * Il passaggio fra la presentazione e l'accesso. Le due pagine hanno lo stesso
 * prisma blu notte nella colonna di destra, alla stessa misura: invece di
 * sparire con una pagina e ricomparire con l'altra, il prisma resta dov'e' e
 * cambia solo quello che ci sta sopra, mentre la colonna di sinistra si
 * dissolve nell'altra. Lo disegna il browser (View Transitions), come il volo
 * della domanda in volo.ts; i tempi stanno in index.css, alla voce del
 * passaggio.
 *
 * Il prisma passa da una pagina all'altra solo se si vede: chi preme "Accedi"
 * dal fondo della presentazione lo ha fuori dallo schermo, e farlo scendere
 * dall'alto sembrerebbe un errore. Allora si dissolve tutto, e basta. Sul
 * telefono l'accesso ha la sua fascia al posto del pannello: lo stesso.
 *
 * Dove il browser non lo sa fare, o col movimento ridotto, si cambia pagina
 * e basta.
 */
const NOME = 'prisma';
const CLASSE = 'passaggio';

const prisma = () => document.querySelector<HTMLElement>('[data-prisma]');

export function passaggio(cambia: () => void): void {
  const fermo = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (fermo || !('startViewTransition' in document)) {
    cambia();
    return;
  }
  const prima = prisma();
  const r = prima?.getBoundingClientRect();
  const conPrisma = !!prima && !!r && window.matchMedia('(min-width: 1024px)').matches
    && r.bottom > window.innerHeight * 0.5 && r.top < window.innerHeight * 0.5;
  if (conPrisma) prima.style.viewTransitionName = NOME;
  document.documentElement.classList.add(CLASSE);

  const transizione = document.startViewTransition(() => {
    flushSync(cambia);
    // La pagina vecchia non c'e' piu': il prisma che si trova adesso e'
    // quello della nuova, e prende il nome per la foto d'arrivo.
    if (conPrisma) {
      const dopo = prisma();
      if (dopo) dopo.style.viewTransitionName = NOME;
    }
  });
  // Saltata (per esempio da un'altra transizione partita nel frattempo): la
  // pagina e' gia' aggiornata, e un errore in console non direbbe niente.
  transizione.ready.catch(() => {});
  transizione.finished.finally(() => {
    document.documentElement.classList.remove(CLASSE);
    const p = prisma();
    if (p) p.style.viewTransitionName = '';
  });
}
