import React, { useSyncExternalStore } from 'react';
import { m, type Variants } from 'motion/react';
import { ScrollText } from 'lucide-react';

/**
 * I pezzi che le parti della presentazione si passano: le curve del
 * movimento, l'etichetta delle sezioni, il riferimento in azzurro, il titolo
 * che entra parola per parola.
 *
 * Le curve sono quelle di index.css, scritte per motion: chi muove una
 * superficie con motion e chi la muove col CSS deve muoversi allo stesso modo.
 */

/** --ease-out-expo: parte decisa e si posa lunga. Per opacita' e piccoli passi. */
export const ESPO = [0.16, 1, 0.3, 1] as const;
/** --ease-cassetto: per le superfici grandi, che con l'expo farebbero uno scatto. */
export const CASSETTO = [0.32, 0.72, 0, 1] as const;
/** La molla delle superfici che viaggiano: un filo di peso, nessun rimbalzo. */
export const MOLLA = { type: 'spring', stiffness: 110, damping: 22, mass: 0.9 } as const;

/** Una media query come stato di React, aggiornata quando cambia. */
export function useSchermo(query: string): boolean {
  return useSyncExternalStore(
    (avvisa) => {
      const m = window.matchMedia(query);
      m.addEventListener('change', avvisa);
      return () => m.removeEventListener('change', avvisa);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}

/** Il nome della sezione, sopra il titolo: in tondo, nel colore della marca. */
export const Etichetta: React.FC<{ children: React.ReactNode; chiara?: boolean }> = ({ children, chiara }) => (
  <p className={`text-[15px] font-semibold tracking-[-0.01em] sm:text-[16px] ${chiara ? 'text-azzurro-3' : 'text-azzurro'}`}>
    {children}
  </p>
);

/** Il riferimento accanto a un'affermazione, come lo disegna l'app. */
export const Citazione: React.FC<{ children: React.ReactNode; premuta?: boolean }> = ({ children, premuta }) => (
  <span
    className={`mx-0.5 inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-[1px] align-[1px] font-mono text-[10.5px] font-medium text-azzurro-scuro transition-[background-color,border-color,box-shadow] duration-300 ${
      premuta
        ? 'border-azzurro/50 bg-azzurro-3 shadow-[0_0_0_3px_rgba(10,107,159,0.14)]'
        : 'border-azzurro/25 bg-azzurro-3/45'
    }`}
  >
    <ScrollText className="h-3 w-3" strokeWidth={1.75} />
    {children}
  </span>
);

/**
 * Il titolo che entra parola per parola: ogni parola sale di poco e passa da
 * sfocata a nitida, come una lente che mette a fuoco. Il genitore decide
 * quando (animate="qui" all'apertura, whileInView="qui" piu' in basso): qui
 * ci sono solo le parole e i loro ritardi.
 */
const PAROLA: Variants = {
  via: { opacity: 0, y: '0.42em', filter: 'blur(10px)' },
  qui: (ritardo: number) => ({
    opacity: 1,
    y: 0,
    filter: 'blur(0px)',
    transition: { duration: 1.05, ease: ESPO, delay: ritardo },
  }),
};

export const Parole: React.FC<{ testo: string; ritardo?: number; passo?: number }> = ({ testo, ritardo = 0, passo = 0.045 }) => {
  const parole = testo.split(' ');
  return (
    <>
      {parole.map((p, i) => (
        <React.Fragment key={`${p}-${i}`}>
          <m.span className="inline-block" variants={PAROLA} custom={ritardo + i * passo}>
            {p}
          </m.span>
          {i < parole.length - 1 && ' '}
        </React.Fragment>
      ))}
    </>
  );
};

/** Entra salendo, dopo il titolo: per sottotitoli, pulsanti, righe. */
export const sale = (ritardo: number): Variants => ({
  via: { opacity: 0, y: 18, filter: 'blur(6px)' },
  qui: { opacity: 1, y: 0, filter: 'blur(0px)', transition: { duration: 0.9, ease: ESPO, delay: ritardo } },
});
