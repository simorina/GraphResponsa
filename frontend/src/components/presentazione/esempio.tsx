import React from 'react';
import { m, type MotionValue } from 'motion/react';
import { Landmark, ScrollText, Search } from 'lucide-react';
import { Citazione } from './comuni';

/**
 * L'esempio che la presentazione segue da un capo all'altro: l'art. 204-bis
 * del Codice penale, testo coordinato al 27 febbraio 2026, modificato dal
 * D.D. 193/2021. E' vero, e lo stesso in ogni figura: uno strumento che cita
 * le fonti non puo' mostrarsi con una fonte inventata.
 */

export const DOMANDA = 'Cosa rischia chi usa la carta di pagamento di un altro?';

export const LETTURE = [
  { icona: Search, testo: 'Cerco negli atti' },
  { icona: ScrollText, testo: 'Leggo il Codice penale, art. 204-bis' },
  { icona: Landmark, testo: 'Controllo le modifiche successive' },
];

/** La risposta, coi suoi due riferimenti. `premuta`: il primo e' stato aperto. */
export const Risposta: React.FC<{ premuta?: boolean }> = ({ premuta }) => (
  <>
    <p className="text-[14px] leading-[1.65] text-ink">
      Chi usa fraudolentemente uno strumento di pagamento diverso dai contanti
      «senza esserne legittimo titolare» è punito con la{' '}
      <strong className="font-semibold">prigionia di secondo grado</strong> e con la{' '}
      <strong className="font-semibold">multa a giorni di secondo grado</strong>
      <Citazione premuta={premuta}>C.p. art. 204-bis, c. 1</Citazione>.
    </p>
    <p className="mt-2.5 text-[13px] leading-[1.6] text-ink-2">
      L’articolo è stato modificato dal D.D. 193/2021
      <Citazione>D.D. 193/2021, art. 3</Citazione>: il testo citato è quello
      coordinato al 27 febbraio 2026.
    </p>
  </>
);

/**
 * Il comma citato, nel carattere dei testi di legge. Il passo che risponde
 * alla domanda e' evidenziato come a matita; `evidenza`, se c'e', e' la
 * larghezza del tratto ("40% 100%"), mossa da chi mostra il comma.
 */
export const Comma: React.FC<{ evidenza?: MotionValue<string>; className?: string }> = ({ evidenza, className = '' }) => (
  <p className={`font-editorial text-ink ${className}`}>
    1. Chiunque utilizza fraudolentemente strumenti di pagamento diversi dai contanti,
    di tipo materiale o immateriale, contraffatti o falsificati, o comunque{' '}
    <m.mark
      className="evidenzia rounded-sm bg-transparent px-0.5 text-ink"
      style={evidenza ? { backgroundSize: evidenza } : undefined}
    >
      senza esserne legittimo titolare
    </m.mark>,
    è punito con la prigionia di secondo grado e con la multa a giorni di secondo grado.
  </p>
);
