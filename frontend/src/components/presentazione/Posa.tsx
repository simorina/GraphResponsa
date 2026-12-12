import React, { useRef } from 'react';
import { m, useMotionValue, useReducedMotion, useScroll, useSpring, useTransform } from 'motion/react';
import { useSchermo } from './comuni';

/**
 * Una figura che arriva inclinata, come un foglio appoggiato sul tavolo, e si
 * raddrizza mentre sale verso il centro dello schermo. Il movimento segue lo
 * scorrimento: a meta' strada, la figura e' a meta' strada.
 *
 * Si misura il contenitore, che resta fermo, e si muove il figlio: misurare
 * l'elemento che si muove farebbe inseguire alla misura il suo stesso effetto.
 */
export const Posa: React.FC<{ children: React.ReactNode; className?: string }> = ({ children, className }) => {
  const ref = useRef<HTMLDivElement>(null);
  const ferma = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start end', 'center 0.62'] });
  const rotateX = useTransform(scrollYProgress, [0, 1], [18, 0]);
  const scale = useTransform(scrollYProgress, [0, 1], [0.9, 1]);
  const y = useTransform(scrollYProgress, [0, 1], [70, 0]);
  const opacity = useTransform(scrollYProgress, [0, 0.45], [0.25, 1]);
  return (
    <div ref={ref} className={className} style={{ perspective: 1600 }}>
      <m.div style={ferma ? undefined : { rotateX, scale, y, opacity, transformOrigin: '50% 100%' }}>{children}</m.div>
    </div>
  );
};

/**
 * La scheda dell'apertura si inclina verso il puntatore, di pochi gradi, su
 * una molla: sembra un oggetto, non un'immagine. Solo con un mouse vero e col
 * movimento consentito; sul touch non c'e' un puntatore da seguire.
 *
 * Le coordinate vanno a due motion value, fuori dal ciclo di React: a ogni
 * movimento del mouse non si ridisegna niente.
 */
export function useInclinazione() {
  const mouse = useSchermo('(hover: hover) and (pointer: fine)');
  const ferma = useReducedMotion();
  const attiva = mouse && !ferma;
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const molla = { stiffness: 140, damping: 20, mass: 0.6 };
  const rotateX = useSpring(useTransform(y, [-0.5, 0.5], [6, -6]), molla);
  const rotateY = useSpring(useTransform(x, [-0.5, 0.5], [-8, 8]), molla);

  const zona = attiva
    ? {
        onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
          const r = e.currentTarget.getBoundingClientRect();
          x.set((e.clientX - r.left) / r.width - 0.5);
          y.set((e.clientY - r.top) / r.height - 0.5);
        },
        onPointerLeave: () => { x.set(0); y.set(0); },
      }
    : {};
  const stile = attiva ? { rotateX, rotateY, transformPerspective: 1400 } : undefined;
  return { zona, stile };
}
