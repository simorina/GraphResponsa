import React, { useEffect, useState } from 'react';
import { AnimatePresence, m } from 'motion/react';
import { Sigillo } from '../Sigillo';
import { CASSETTO } from './comuni';

/**
 * La barra che resta in alto quando l'apertura esce dallo schermo: il nome,
 * le sezioni, e i due pulsanti che servono a ogni altezza della pagina.
 * Vetro smerigliato sopra il contenuto, chiaro sulle sezioni chiare e scuro
 * sul racconto e sulla sezione riservata, che sono blu notte: una barra
 * chiara li' sembrerebbe un buco.
 *
 * Niente ascolto dello scorrimento: due IntersectionObserver, uno per sapere
 * se l'apertura e' ancora in vista, uno per sapere quale sezione passa a
 * meta' schermo. Lo stato cambia solo quando cambia la risposta.
 */

const SEZIONI = [
  ['come', 'Come funziona'],
  ['domande', 'Cosa chiedere'],
  ['limiti', 'Per chi'],
] as const;

const SCURE = new Set(['come', 'riservato']);

export const Barra: React.FC<{
  apertura: React.RefObject<HTMLElement | null>;
  onAccedi: () => void;
  onDemo: () => void;
  vaiA: (id: string) => (e: React.MouseEvent) => void;
}> = ({ apertura, onAccedi, onDemo, vaiA }) => {
  const [mostra, setMostra] = useState(false);
  const [attiva, setAttiva] = useState<string | null>(null);

  useEffect(() => {
    const el = apertura.current;
    if (!el || !('IntersectionObserver' in window)) return;
    // L'apertura e' "uscita" quando il suo fondo passa sotto l'altezza della
    // barra: prima, la barra coprirebbe il menu che l'apertura ha gia'.
    const o = new IntersectionObserver(([r]) => {
      setMostra(!r.isIntersecting && r.boundingClientRect.top < 0);
    }, { rootMargin: '-64px 0px 0px 0px' });
    o.observe(el);
    return () => o.disconnect();
  }, [apertura]);

  useEffect(() => {
    if (!('IntersectionObserver' in window)) return;
    const ids = [...SEZIONI.map(([id]) => id), 'riservato', 'demo'];
    const voci = ids.map((id) => document.getElementById(id)).filter(Boolean) as HTMLElement[];
    // Una riga sottile a meta' schermo: la sezione che la attraversa e'
    // quella che si sta leggendo. Fra due sezioni del menu - il manifesto, le
    // tre figure - non ce n'e' nessuna, e la barra torna chiara.
    const o = new IntersectionObserver((righe) => {
      for (const r of righe) {
        const id = r.target.id;
        if (r.isIntersecting) setAttiva(id);
        else setAttiva((a) => (a === id ? null : a));
      }
    }, { rootMargin: '-48% 0px -52% 0px' });
    voci.forEach((v) => o.observe(v));
    return () => o.disconnect();
  }, []);

  const scura = attiva !== null && SCURE.has(attiva);

  return (
    <AnimatePresence>
      {mostra && (
        <m.header
          key="barra"
          initial={{ y: '-100%' }}
          animate={{ y: 0, transition: { type: 'spring', stiffness: 420, damping: 38 } }}
          exit={{ y: '-100%', transition: { duration: 0.24, ease: CASSETTO } }}
          className={`fixed inset-x-0 top-0 z-30 border-b backdrop-blur-xl backdrop-saturate-150 transition-[background-color,border-color,color] duration-500 ${
            scura ? 'border-white/10 bg-notte/70 text-white' : 'border-line/80 bg-canvas/75 text-ink'
          }`}
        >
          <div className="mx-auto flex h-14 max-w-[1240px] items-center gap-6 px-5 sm:px-10 lg:px-16">
            <a
              href="#"
              onClick={(e) => { e.preventDefault(); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
              className="flex items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-azzurro-3"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-line bg-canvas">
                <Sigillo className="h-4 w-4" />
              </span>
              {/* Sui telefoni piu' stretti il nome lascia il posto ai due pulsanti:
                  il sigillo basta a dire dove si e'. */}
              <span className="hidden text-[15px] font-semibold tracking-[-0.02em] min-[400px]:inline">Responsa</span>
            </a>

            <nav className="ml-auto hidden items-center gap-7 md:flex" aria-label="Sezioni">
              {SEZIONI.map(([id, testo]) => (
                <a
                  key={id}
                  href={`#${id}`}
                  onClick={vaiA(id)}
                  aria-current={attiva === id ? 'location' : undefined}
                  className={`relative py-1 text-[13.5px] transition-[color,opacity] duration-300 ${
                    attiva === id ? 'font-semibold opacity-100' : 'font-medium opacity-70 hover:opacity-100'
                  }`}
                >
                  {testo}
                  <span
                    aria-hidden
                    className={`absolute inset-x-0 -bottom-[17px] h-[2px] origin-center rounded-full transition-transform duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                      scura ? 'bg-white' : 'bg-azzurro'
                    } ${attiva === id ? 'scale-x-100' : 'scale-x-0'}`}
                  />
                </a>
              ))}
            </nav>

            <div className="ml-auto flex items-center gap-1.5 md:ml-0 sm:gap-2">
              <button
                type="button"
                onClick={onAccedi}
                className={`h-9 whitespace-nowrap rounded-full px-3 text-[13.5px] font-semibold transition-colors sm:px-3.5 duration-200 focus-visible:outline-none focus-visible:ring-4 ${
                  scura ? 'hover:bg-white/10 focus-visible:ring-white/30' : 'hover:bg-panel focus-visible:ring-azzurro-3'
                }`}
              >
                Accedi
              </button>
              <button
                type="button"
                onClick={onDemo}
                className={`h-9 whitespace-nowrap rounded-full px-4 text-[13.5px] font-semibold transition-[background-color,transform] duration-200 focus-visible:outline-none focus-visible:ring-4 active:scale-[0.97] ${
                  scura
                    ? 'bg-canvas text-ink hover:bg-azzurro-3 focus-visible:ring-white/30'
                    : 'bg-azzurro text-canvas hover:bg-azzurro-scuro focus-visible:ring-azzurro-3'
                }`}
              >
                Richiedi l’accesso
              </button>
            </div>
          </div>
        </m.header>
      )}
    </AnimatePresence>
  );
};
