import React, { useRef } from 'react';
import { m, useReducedMotion, useScroll, useTransform, type MotionValue } from 'motion/react';

/**
 * Una frase grande, che si accende mentre la si legge: le parole passano da
 * appena accennate a piene man mano che lo scorrimento le raggiunge. E' lo
 * scorrimento di chi legge a muoverle, non un orologio: chi si ferma, trova
 * la frase ferma dove l'ha lasciata.
 *
 * Il testo e' tutto nel documento fin dall'inizio, e chi usa un lettore di
 * schermo lo sente intero: cambia solo l'opacita'.
 *
 * E' nel carattere editoriale, la voce della pagina: le frasi che dicono
 * cosa e' Responsa (questa, la voce del nome, la chiusura) parlano con lui.
 */

const FRASE =
  'Non ti restituisce un elenco di atti da leggere. Legge gli articoli che servono, segue i rinvii, controlla le modifiche e ti risponde con la fonte accanto. Non cita mai a memoria: apre il testo, ogni volta.';

const Parola: React.FC<{ p: MotionValue<number>; da: number; a: number; children: string }> = ({ p, da, a, children }) => {
  // Sotto 0,2 una parola smette di leggersi come testo e sembra un buco.
  const opacity = useTransform(p, [da, a], [0.2, 1]);
  return <m.span style={{ opacity }}>{children}</m.span>;
};

export const Manifesto: React.FC = () => {
  const frase = useRef<HTMLParagraphElement>(null);
  const ferma = useReducedMotion();
  // Comincia quando la frase entra dal basso, finisce quando il suo fondo
  // arriva poco sotto la meta': l'ultima parola si accende mentre la si guarda.
  const { scrollYProgress } = useScroll({ target: frase, offset: ['start 0.85', 'end 0.45'] });
  const parole = FRASE.split(' ');
  const n = parole.length;

  return (
    <section className="border-t border-line">
      <div className="mx-auto max-w-[1240px] px-5 py-24 sm:px-10 md:py-36 lg:px-16 lg:py-44">
        <p
          ref={frase}
          className="max-w-[24ch] font-editorial text-[34px] leading-[1.14] tracking-[-0.015em] text-ink sm:text-[50px] lg:text-[64px]"
        >
          {parole.map((parola, i) => (
            <React.Fragment key={`${parola}-${i}`}>
              {ferma ? parola : <Parola p={scrollYProgress} da={i / n} a={Math.min(1, (i + 1.6) / n)}>{parola}</Parola>}
              {i < n - 1 && ' '}
            </React.Fragment>
          ))}
        </p>
      </div>
    </section>
  );
};
