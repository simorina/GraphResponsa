import React, { useEffect, useRef, useState } from 'react';
import {
  animate, m, useInView, useMotionTemplate, useMotionValue, useMotionValueEvent, useReducedMotion,
  useScroll, useTransform, type MotionValue,
} from 'motion/react';
import { ArrowUp, ArrowUpRight, Check, X } from 'lucide-react';
import { Sigillo } from '../Sigillo';
import { CASSETTO, ESPO, Etichetta, MOLLA, useSchermo } from './comuni';
import { Comma, DOMANDA, LETTURE, Risposta } from './esempio';

/**
 * "Come funziona", raccontato dallo scorrimento.
 *
 * Sul largo la sezione si ferma a tutto schermo e lo scorrimento manda avanti
 * una consultazione vera, un passo alla volta: la domanda si scrive mentre si
 * scende, parte, Responsa legge, risponde, e il riferimento si apre sul comma
 * citato - la finestra della fonte, come la apre l'app. A sinistra i tre
 * passaggi si accendono quando tocca a loro, e il filo li percorre.
 *
 * Tornando su, il racconto torna indietro: e' lo scorrimento a decidere a che
 * punto e', non un orologio.
 *
 * Sul telefono la sezione non si ferma (un palco fermo a tutto schermo su
 * uno schermo stretto non lascerebbe leggere i passaggi): il palco si recita
 * da solo quando entra in vista. Senza movimento resta fermo sulla risposta.
 */

const PASSI = [
  {
    titolo: 'Chiedi come a un collega',
    testo: 'Scrivi la domanda in italiano, con parole tue. Non servono numeri di legge né parole chiave: se li conosci, aiutano.',
  },
  {
    titolo: 'Responsa consulta l’archivio',
    testo: 'Cerca negli atti, apre gli articoli pertinenti, segue i rinvii fra le norme e controlla se un atto successivo li ha modificati o abrogati.',
  },
  {
    titolo: 'Ricevi la risposta, con le fonti',
    testo: 'Ogni affermazione porta il suo riferimento, articolo e comma. Un clic apre il testo citato: la verifica resta tua.',
  },
];

/**
 * Le fasi del palco, e da che punto dello scorrimento comincia ciascuna:
 * 0 vuoto, 1 si scrive, 2 inviata, 3-5 le tre letture, 6 la risposta,
 * 7 la fonte aperta. La fase e' quante soglie il progresso ha superato.
 */
const SOGLIE = [0.03, 0.28, 0.35, 0.43, 0.51, 0.6, 0.78];
const faseDi = (v: number) => SOGLIE.filter((s) => v >= s).length;
const passoDi = (f: number) => (f <= 2 ? 0 : f <= 5 ? 1 : 2);
/** La domanda si scrive fra queste due soglie. */
const SCRITTURA = [0.03, 0.25];

export const Racconto: React.FC = () => {
  const largo = useSchermo('(min-width: 1024px)');
  const ferma = useReducedMotion() ?? false;
  const fissa = largo && !ferma;

  const sezione = useRef<HTMLElement>(null);
  const palco = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: sezione, offset: ['start start', 'end end'] });

  // Senza la sezione ferma, il progresso lo da' un orologio che parte quando
  // il palco entra in vista. Senza movimento sta sulla risposta.
  const orologio = useMotionValue(ferma ? 0.7 : 0);
  const inVista = useInView(palco, { once: true, amount: 0.5 });
  useEffect(() => {
    if (fissa || ferma || !inVista) return;
    const a = animate(orologio, 1, { duration: 9, ease: 'linear' });
    return () => a.stop();
  }, [fissa, ferma, inVista, orologio]);

  const progresso = fissa ? scrollYProgress : orologio;
  // La fase cambia sette volte in tutto il racconto: e' l'unico stato di
  // React, il resto (le lettere, il tratto, il filo) scorre sui motion value.
  const [fase, setFase] = useState(() => faseDi(progresso.get()));
  useMotionValueEvent(progresso, 'change', (v) => setFase(faseDi(v)));
  useEffect(() => setFase(faseDi(progresso.get())), [progresso]);

  const lettere = useTransform(progresso, SCRITTURA, [0, DOMANDA.length]);
  const scritto = useTransform(lettere, (n) => DOMANDA.slice(0, Math.round(n)));
  const resto = useTransform(lettere, (n) => DOMANDA.slice(Math.round(n)));
  const tratto = useTransform(progresso, [0.83, 0.95], [0, 100]);
  const evidenza = useMotionTemplate`${tratto}% 100%`;

  return (
    <section id="come" ref={sezione} className={`relative bg-notte text-white ${fissa ? 'h-[380vh]' : ''}`}>
      <div className={fissa ? 'sticky top-0 flex h-[100dvh] items-center overflow-hidden' : 'relative overflow-hidden'}>
        {/* La luce del prisma, ferma: un secondo campo in WebGL qui costerebbe
            e non si vedrebbe, coperto dal palco. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(56rem_36rem_at_84%_16%,rgba(63,159,210,0.26),transparent_62%),radial-gradient(40rem_28rem_at_6%_100%,rgba(63,159,210,0.13),transparent_60%)]"
        />
        <div className="relative mx-auto grid w-full max-w-[1240px] grid-cols-1 items-center gap-12 px-5 py-20 sm:px-10 md:py-28 lg:grid-cols-[minmax(0,0.84fr)_minmax(0,1.16fr)] lg:gap-16 lg:px-16 lg:py-0">
          <div>
            <Etichetta chiara>Come funziona</Etichetta>
            <h2 className="mt-4 max-w-[15ch] text-[34px] font-semibold leading-[1.06] tracking-[-0.04em] sm:text-[44px] xl:text-[52px]">
              Dalla domanda al comma, in tre passaggi.
            </h2>
            <Passi passo={fissa ? passoDi(fase) : null} progresso={progresso} />
          </div>
          <div ref={palco} className="lg:pl-2">
            <Palco fase={fase} scritto={scritto} resto={resto} evidenza={ferma ? undefined : evidenza} />
          </div>
        </div>
      </div>
    </section>
  );
};

/** I tre passaggi, col filo che si riempie. `passo` null: tutti accesi. */
const Passi: React.FC<{ passo: number | null; progresso: MotionValue<number> }> = ({ passo, progresso }) => (
  <ol className="relative mt-10 space-y-7 pl-7 lg:mt-12">
    <span aria-hidden className="absolute bottom-1.5 left-0 top-1.5 w-px bg-white/15" />
    <m.span aria-hidden className="absolute bottom-1.5 left-0 top-1.5 w-px origin-top bg-azzurro-3" style={{ scaleY: progresso }} />
    {PASSI.map((p, i) => {
      const acceso = passo === null || passo === i;
      return (
        <li
          key={p.titolo}
          aria-current={passo === i ? 'step' : undefined}
          className={`transition-opacity duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${acceso ? 'opacity-100' : 'opacity-55'}`}
        >
          <div className="flex items-baseline gap-3">
            <span className="font-mono text-[12px] text-azzurro-3">0{i + 1}</span>
            <h3 className="text-[19px] font-semibold tracking-[-0.02em] sm:text-[21px]">{p.titolo}</h3>
          </div>
          <p className="mt-2 max-w-[46ch] text-[15px] leading-relaxed text-white/75">{p.testo}</p>
        </li>
      );
    })}
  </ol>
);

const Stato: React.FC<{ fase: number }> = ({ fase }) => {
  if (fase >= 6) {
    return (
      <span className="flex items-center gap-1.5 text-[12px] font-medium text-alloro">
        <Check className="h-3.5 w-3.5" strokeWidth={2.25} /> Risposta pronta
      </span>
    );
  }
  if (fase >= 2) {
    return (
      <span className="flex items-center gap-2 text-[12px] font-medium text-ink-3">
        <span className="battito" style={{ ['--dim' as string]: '6px' }} /> In consultazione
      </span>
    );
  }
  return <span className="text-[12px] font-medium text-ink-3">Nuova domanda</span>;
};

/** L'app in piccolo, mossa dalla fase. */
const Palco: React.FC<{
  fase: number;
  scritto: MotionValue<string>;
  resto: MotionValue<string>;
  evidenza?: MotionValue<string>;
}> = ({ fase, scritto, resto, evidenza }) => {
  const inviata = fase >= 2;
  return (
    <div className="relative mx-auto flex w-full max-w-[36rem] flex-col overflow-hidden rounded-[28px] border border-white/20 bg-canvas text-ink shadow-[0_70px_120px_-60px_rgba(0,0,0,0.9)]">
      <div className="flex items-center justify-between border-b border-line px-5 py-3.5 sm:px-6">
        <div className="flex items-center gap-2">
          <Sigillo className="h-4 w-4" />
          <span className="text-[13px] font-semibold tracking-[-0.01em]">Responsa</span>
        </div>
        <Stato fase={fase} />
      </div>

      <div className="px-5 pt-5 sm:px-6">
        {/* La domanda parte da dove si scrive e sale al suo posto, come
            nell'app. Tornando indietro ridiscende e sparisce. */}
        <m.div
          className="flex justify-end"
          initial={false}
          animate={inviata ? { opacity: 1, y: 0, scale: 1 } : { opacity: 0, y: 300, scale: 0.96 }}
          transition={inviata ? { ...MOLLA, opacity: { duration: 0.18 } } : { duration: 0.26, ease: CASSETTO }}
        >
          <p className="max-w-[86%] rounded-2xl rounded-br-md bg-panel px-3.5 py-2.5 text-[14px] leading-snug">{DOMANDA}</p>
        </m.div>

        <ul className="mt-4 space-y-2" aria-label="Cosa sta facendo Responsa">
          {LETTURE.map((l, i) => {
            const Icona = l.icona;
            const qui = fase >= i + 3;
            const fatto = fase > i + 3;
            return (
              <li
                key={l.testo}
                className={`flex items-center gap-2.5 text-[13px] transition-[opacity,translate] duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                  qui ? 'translate-y-0 opacity-100' : 'translate-y-1.5 opacity-0'
                }`}
              >
                <span
                  className={`flex h-5 w-5 items-center justify-center rounded-full border transition-colors duration-300 ${
                    fatto ? 'border-azzurro/30 bg-azzurro-3/50 text-azzurro' : 'border-line-2 text-ink-3'
                  }`}
                >
                  {fatto ? <Check className="h-3 w-3" strokeWidth={2.25} /> : <Icona className="h-3 w-3" strokeWidth={1.75} />}
                </span>
                <span className={fase === i + 3 ? 'testo-vivo text-ink-2' : 'text-ink-2'}>{l.testo}</span>
              </li>
            );
          })}
        </ul>

        <div
          className={`mt-4 border-t border-line pt-4 transition-[opacity,translate] duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            fase >= 6 ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-3 opacity-0'
          }`}
        >
          <Risposta premuta={fase >= 7} />
        </div>
      </div>

      {/* Dove si scrive. Lo spazio della domanda intera c'e' da subito: il
          riquadro non cambia altezza mentre le lettere arrivano. */}
      <div className="p-4 sm:p-5">
        <div className="flex items-end gap-3 rounded-2xl border border-campo bg-foglio py-2 pl-4 pr-2 shadow-[0_8px_24px_-16px_rgba(12,27,38,0.35)]">
          <p className="min-w-0 flex-1 py-1.5 text-[14px] leading-snug">
            {inviata ? (
              <span className="text-ink-3">Fai un’altra domanda</span>
            ) : (
              <>
                <m.span className={fase === 1 ? 'cursore' : undefined}>{scritto}</m.span>
                <m.span aria-hidden className="invisible">{resto}</m.span>
              </>
            )}
          </p>
          <m.span
            aria-hidden
            animate={{ scale: fase === 2 ? [1, 0.82, 1] : 1 }}
            transition={{ duration: 0.38, ease: ESPO }}
            className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors duration-300 ${
              fase === 1 ? 'bg-azzurro text-canvas' : 'bg-raise text-ink-3'
            }`}
          >
            <ArrowUp className="h-4 w-4" strokeWidth={2} />
          </m.span>
        </div>
      </div>

      <Finestra aperta={fase >= 7} evidenza={evidenza} />
    </div>
  );
};

/** La fonte, aperta dal riferimento: nasce da dove sta la citazione. */
const Finestra: React.FC<{ aperta: boolean; evidenza?: MotionValue<string> }> = ({ aperta, evidenza }) => (
  <div aria-hidden={!aperta} className={`absolute inset-0 transition-opacity duration-500 ${aperta ? 'opacity-100' : 'pointer-events-none opacity-0'}`}>
    <div className="absolute inset-0 bg-velo/25 backdrop-blur-[3px]" />
    <m.div
      initial={false}
      animate={aperta ? { opacity: 1, scale: 1, y: 0 } : { opacity: 0, scale: 0.88, y: 28 }}
      transition={aperta ? MOLLA : { duration: 0.2, ease: CASSETTO }}
      style={{ transformOrigin: '42% 62%' }}
      className="absolute inset-x-4 bottom-4 flex flex-col overflow-hidden rounded-[22px] border border-line-2 bg-canvas shadow-[0_40px_80px_-36px_rgba(6,31,47,0.75)] sm:inset-x-6"
    >
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="min-w-0">
          <div className="text-[12px] font-medium text-ink-3">Codice penale</div>
          <div className="text-[15px] font-semibold tracking-[-0.01em] text-ink">Art. 204-bis, comma 1</div>
        </div>
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-panel text-ink-3">
          <X className="h-4 w-4" strokeWidth={1.75} />
        </span>
      </div>
      <div className="px-5 py-4">
        <span className="rounded-md border border-alloro/30 bg-alloro-3 px-2 py-0.5 font-mono text-[10.5px] text-alloro">
          coordinato 27/02/2026
        </span>
        <Comma evidenza={evidenza} className="mt-3 text-[15.5px] leading-[1.6]" />
      </div>
      <div className="flex items-center justify-between border-t border-line px-5 py-3">
        <span className="hidden text-[12px] text-ink-3 sm:inline">La verifica resta tua</span>
        <span className="ml-auto inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-full bg-azzurro px-3.5 text-[12.5px] font-semibold text-canvas">
          Apri il PDF completo <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={2} />
        </span>
      </div>
    </m.div>
  </div>
);
