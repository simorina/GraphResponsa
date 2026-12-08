import React, { useId } from 'react';
import { Plus } from 'lucide-react';

/**
 * Le icone dei due comandi della barra, disegnate qui e non prese da lucide:
 * hanno parti che si muovono da sole, e un'icona di lucide e' un disegno
 * unico. La geometria e' la stessa (PanelLeft, SquarePen, Plus), cosi' a
 * riposo non si distinguono dalle altre. I movimenti stanno in index.css.
 */

type Props = { className?: string; strokeWidth?: number };

const tratto = (strokeWidth: number) => ({
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth,
  strokeLinecap: 'round' as const,
  strokeLinejoin: 'round' as const,
  'aria-hidden': true,
});

/**
 * Il pannello: la cornice, il divisorio e, appena tinta, la parte che sta a
 * sinistra del divisorio. Il pulsante che lo porta dice con `data-azione`
 * cosa fara' ("apri" o "chiudi"), e al passaggio il divisorio scorre verso
 * dove andra' la barra: l'icona mostra l'azione prima che avvenga.
 */
export const IconaPannello: React.FC<Props> = ({ className = '', strokeWidth = 1.75 }) => {
  // Due istanze nella pagina: l'id del ritaglio dev'essere loro.
  const cornice = `cornice-${useId().replace(/[^\w-]/g, '')}`;
  return (
    <svg {...tratto(strokeWidth)} className={`icona-pannello ${className}`}>
      <clipPath id={cornice}>
        <rect x="3" y="3" width="18" height="18" rx="2" />
      </clipPath>
      <rect
        className="riempimento"
        x="3"
        y="3"
        width="6"
        height="18"
        fill="currentColor"
        stroke="none"
        clipPath={`url(#${cornice})`}
      />
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <path className="divisorio" d="M9 3v18" />
    </svg>
  );
};

/**
 * La penna della nuova consultazione. Al passaggio si inclina sulla punta;
 * a ogni nuova consultazione (`battute` cresce) traccia un ricciolo
 * d'inchiostro, col disegno a tratto del sigillo. La chiave rimonta il
 * disegno, ed e' cosi' che l'animazione riparte a ogni clic.
 */
export const IconaPenna: React.FC<Props & { battute?: number }> = ({
  battute = 0,
  className = '',
  strokeWidth = 1.75,
}) => (
  <svg
    key={battute}
    {...tratto(strokeWidth)}
    className={`icona-penna ${battute ? 'scrive' : ''} ${className}`}
  >
    <path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
    <path className="ricciolo" pathLength={1} d="M8.6 18.4c1.2-1.5 2.4-1.5 3.3 0s2.2 1.5 3.4 0" />
    <path
      className="penna"
      d="M18.375 2.625a1 1 0 0 1 3 3l-9.013 9.014a2 2 0 0 1-.853.505l-2.873.84a.5.5 0 0 1-.62-.62l.84-2.873a2 2 0 0 1 .506-.852z"
    />
  </svg>
);

/** Il piu' del telefono: a ogni nuova consultazione entra ruotando. */
export const IconaPiu: React.FC<Props & { battute?: number }> = ({
  battute = 0,
  className = '',
  strokeWidth = 2.25,
}) => (
  <span key={battute} className={`inline-flex ${battute ? 'gira' : ''}`}>
    <Plus className={className} strokeWidth={strokeWidth} />
  </span>
);
