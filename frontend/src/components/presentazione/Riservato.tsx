import React, { useRef } from 'react';
import { m, useInView, useReducedMotion } from 'motion/react';
import { Sigillo } from '../Sigillo';
import { ESPO, Etichetta, sale } from './comuni';

/**
 * Riservato: chi puo' entrare, e cosa resta di quello che chiede. E' la
 * ragione per cui Responsa si desidera e non si scarica, detta con i fatti
 * del servizio e nient'altro:
 *
 * - non c'e' iscrizione: le credenziali le rilascia l'amministratore;
 * - fra una conversazione e l'altra l'agente non ricorda niente (guide.md,
 *   "Memoria");
 * - le conversazioni scadono 90 giorni dopo l'ultima domanda (la riga
 *   nell'elenco; la memoria dell'agente un giorno dopo).
 *
 * Se uno di questi fatti cambia, questa pagina va corretta con lui.
 */

const PUNTI = [
  {
    titolo: 'Nessuna iscrizione aperta',
    testo: 'Non c’è un modulo per iscriversi: ogni accesso è concesso uno per uno, ed è personale.',
  },
  {
    titolo: 'Ogni conversazione comincia da zero',
    testo: 'Responsa non porta quello che chiedi da una conversazione all’altra.',
  },
  {
    titolo: 'Poi si cancella',
    testo: 'Le conversazioni spariscono da sole novanta giorni dopo l’ultima domanda.',
  },
];

/** Il giro dell'iscrizione: un cerchio di raggio 82 al centro del timbro. */
const GIRO = 'M100,100 m-82,0 a82,82 0 1,1 164,0 a82,82 0 1,1 -164,0';
const LUNGO_GIRO = Math.round(2 * Math.PI * 82);

/**
 * Il sigillo della marca, grande, come un timbro in rilievo: il disco, due
 * anelli e l'iscrizione che gira piano. Le torri si disegnano quando il
 * timbro arriva in vista: montate prima, il tratto si consumerebbe fuori
 * schermo, e nessuno lo vedrebbe.
 */
const Timbro: React.FC = () => {
  const zona = useRef<HTMLDivElement>(null);
  const visto = useInView(zona, { once: true, amount: 0.45 });
  const ferma = useReducedMotion() ?? false;
  return (
    <div ref={zona} className="relative mx-auto aspect-square w-full max-w-[17rem] sm:max-w-[22rem]">
      <m.div
        className="absolute inset-0"
        initial={ferma ? false : { opacity: 0, scale: 1.1, rotate: -8 }}
        animate={visto || ferma ? { opacity: 1, scale: 1, rotate: 0 } : undefined}
        transition={{ duration: 1.8, ease: ESPO }}
      >
        <svg viewBox="0 0 200 200" className="gira-piano h-full w-full" aria-hidden>
          <defs>
            <path id="riservato-giro" d={GIRO} />
          </defs>
          <circle cx="100" cy="100" r="97" fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="0.6" />
          <circle cx="100" cy="100" r="70" fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="0.6" />
          {/* L'iscrizione e' in maiuscolo perche' e' un'iscrizione: sui sigilli
              e sulle monete si incide cosi'. textLength la stende sul giro
              intero, senza un vuoto dove si chiude. */}
          <text className="fill-white/60 font-mono text-[10px] font-medium uppercase">
            <textPath href="#riservato-giro" textLength={LUNGO_GIRO - 4} lengthAdjust="spacing">
              Responsa • Repubblica di San Marino • Libertas •
            </textPath>
          </text>
        </svg>
      </m.div>

      {/* Il disco: luce in alto a sinistra e ombra dentro, come un rilievo. */}
      <m.div
        className="absolute inset-[22%] flex items-center justify-center rounded-full bg-[radial-gradient(circle_at_34%_28%,#16445f_0%,#0a2c42_46%,#061f2f_78%)] shadow-[inset_0_1px_0_rgba(255,255,255,0.14),inset_0_-14px_32px_rgba(0,0,0,0.38),0_40px_80px_-30px_rgba(0,0,0,0.75)] ring-1 ring-white/10"
        initial={ferma ? false : { opacity: 0, scale: 0.86 }}
        animate={visto || ferma ? { opacity: 1, scale: 1 } : undefined}
        transition={{ type: 'spring', stiffness: 70, damping: 16, mass: 1, delay: 0.15 }}
        // Il sigillo e' disegnato in azzurro di marca, che sul blu notte non si
        // vedrebbe: qui la stessa variabile vale l'azzurro chiaro del prisma.
        style={{ ['--color-azzurro' as string]: '#cfe8f6' }}
      >
        {(visto || ferma) && <Sigillo className="h-[56%] w-[56%]" animato={!ferma} />}
      </m.div>
    </div>
  );
};

export const Riservato: React.FC = () => {
  const ferma = useReducedMotion() ?? false;
  return (
    <section id="riservato" className="relative scroll-mt-16 overflow-hidden bg-notte text-white">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(48rem_32rem_at_78%_45%,rgba(63,159,210,0.2),transparent_65%),radial-gradient(36rem_24rem_at_0%_0%,rgba(63,159,210,0.1),transparent_60%)]"
      />
      <div className="relative mx-auto grid max-w-[1240px] grid-cols-1 items-center gap-14 px-5 py-24 sm:px-10 md:py-36 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,0.95fr)] lg:gap-20 lg:px-16">
        <m.div initial={ferma ? false : 'via'} whileInView="qui" viewport={{ once: true, amount: 0.35 }}>
          <m.div variants={sale(0)}><Etichetta chiara>Accesso riservato</Etichetta></m.div>
          <m.h2 variants={sale(0.08)} className="mt-4 max-w-[14ch] text-[36px] font-semibold leading-[1.04] tracking-[-0.045em] sm:text-[48px] lg:text-[56px]">
            Riservato, per scelta.
          </m.h2>
          <m.p variants={sale(0.18)} className="mt-6 max-w-[46ch] text-[16.5px] leading-relaxed text-white/75">
            Responsa non si apre con una registrazione: si entra con credenziali
            personali, rilasciate dall’amministratore. Per chi lavora con le norme,
            la discrezione fa parte del mestiere.
          </m.p>
          <ul className="mt-10 divide-y divide-white/12 border-y border-white/12">
            {PUNTI.map((p, i) => (
              <m.li key={p.titolo} variants={sale(0.3 + i * 0.1)} className="py-5">
                <div className="text-[16px] font-semibold tracking-[-0.01em] text-white">{p.titolo}</div>
                <p className="mt-1 text-[15px] leading-relaxed text-white/70">{p.testo}</p>
              </m.li>
            ))}
          </ul>
        </m.div>
        <Timbro />
      </div>
    </section>
  );
};
