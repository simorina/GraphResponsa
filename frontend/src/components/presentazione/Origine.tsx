import React, { useRef } from 'react';
import { m, useReducedMotion, useScroll, useTransform } from 'motion/react';
import { sale } from './comuni';

/**
 * Il nome, come una voce di dizionario. "Responsa" erano le risposte dei
 * giuristi romani a chi chiedeva cosa dice la legge: e' la storia del
 * prodotto in una parola, e la pagina la racconta invece di lasciarla
 * indovinare.
 *
 * La parola grande arriva larga e chiara e si stringe mentre sale, come una
 * scritta che si mette a fuoco: la muove lo scorrimento di chi legge. Col
 * movimento ridotto e' gia' composta.
 */

export const Origine: React.FC = () => {
  const voce = useRef<HTMLDivElement>(null);
  const ferma = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: voce, offset: ['start 0.92', 'center 0.55'] });
  const spazio = useTransform(scrollYProgress, [0, 1], ['0.1em', '-0.03em']);
  const opacita = useTransform(scrollYProgress, [0, 0.75], [0.12, 1]);

  return (
    <section className="overflow-hidden border-t border-line">
      <div
        ref={voce}
        className="mx-auto grid max-w-[1240px] grid-cols-1 gap-10 px-5 py-24 sm:px-10 md:py-36 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)] lg:items-end lg:gap-16 lg:px-16 lg:py-44"
      >
        <m.h2
          lang="la"
          className="font-editorial text-[72px] italic leading-[0.9] text-ink sm:text-[120px] lg:text-[150px] xl:text-[172px]"
          style={ferma ? { letterSpacing: '-0.03em' } : { letterSpacing: spazio, opacity: opacita }}
        >
          respōnsa
        </m.h2>

        <m.div initial={ferma ? false : 'via'} whileInView="qui" viewport={{ once: true, amount: 0.5 }} className="lg:pb-4">
          <m.p variants={sale(0)} className="font-editorial text-[17px] italic text-ink-3">
            dal latino, plurale di <span lang="la">respōnsum</span>
          </m.p>
          <m.p variants={sale(0.12)} className="mt-4 max-w-[26ch] font-editorial text-[26px] leading-[1.28] text-ink sm:text-[30px]">
            Le risposte che i giuristi di Roma davano a chi chiedeva cosa dice la legge.
          </m.p>
          <m.p variants={sale(0.26)} className="mt-6 max-w-[44ch] border-t border-line pt-6 text-[16.5px] leading-relaxed text-ink-2">
            Il gesto non è cambiato: una domanda precisa, una risposta fondata sui
            testi. Responsa lo porta nel diritto della Repubblica più antica del
            mondo, con un impegno in più: ogni risposta mostra da quale testo viene.
          </m.p>
        </m.div>
      </div>
    </section>
  );
};
