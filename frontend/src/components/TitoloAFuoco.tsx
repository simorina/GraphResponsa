import React from 'react';

/**
 * Un titolo che entra parola per parola: ogni parola sale di poco e passa da
 * sfocata a nitida, come i titoli della presentazione e dell'accesso. Qui e'
 * solo CSS (la classe .parola in index.css): la libreria del movimento resta
 * fuori dalla chat.
 *
 * Rientra ogni volta che il componente nasce: la pagina vuota si rimonta a
 * ogni nuova consultazione, e il titolo si rimette a fuoco con lei.
 */
export const TitoloAFuoco: React.FC<{
  testo: string;
  /** Millisecondi prima della prima parola. */
  ritardo?: number;
  /** Millisecondi fra una parola e la successiva. */
  passo?: number;
}> = ({ testo, ritardo = 0, passo = 55 }) => {
  const parole = testo.split(' ');
  return (
    <>
      {parole.map((p, i) => (
        <React.Fragment key={`${p}-${i}`}>
          <span className="parola" style={{ ['--d' as string]: ritardo + i * passo }}>{p}</span>
          {i < parole.length - 1 && ' '}
        </React.Fragment>
      ))}
    </>
  );
};
