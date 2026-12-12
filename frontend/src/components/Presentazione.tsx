import React, { memo, useEffect, useRef, useState } from 'react';
import {
  LazyMotion, MotionConfig, domAnimation, m, useMotionTemplate, useReducedMotion, useScroll, useTransform,
  type MotionValue,
} from 'motion/react';
import {
  ArrowDown, ArrowRight, ArrowUpRight, BellRing, Briefcase, Building2, CalendarDays, FileText, Gavel,
  HeartPulse, House, Link2, MessageSquareText, Receipt, ScrollText, ShieldCheck, Store, UserRound,
} from 'lucide-react';
import { Sigillo } from './Sigillo';
import { PrismGradient } from './PrismGradient';
import { PrenotaDemo } from './PrenotaDemo';
import { ESPO, Etichetta, Parole, sale, useSchermo } from './presentazione/comuni';
import { Comma, DOMANDA, LETTURE, Risposta } from './presentazione/esempio';
import { Barra } from './presentazione/Barra';
import { Manifesto } from './presentazione/Manifesto';
import { Racconto } from './presentazione/Racconto';
import { Posa, useInclinazione } from './presentazione/Posa';

/**
 * La pagina di presentazione: cosa e' Responsa, per chi non ha ancora fatto
 * l'accesso. Stessa lingua visiva dell'accesso - il prisma blu notte, il
 * sigillo, il corsivo editoriale - perche' i due schermi si passano la mano
 * con "Accedi".
 *
 * La pagina parla a chi deve decidere se usarlo, non a chi l'ha costruito:
 * niente conteggi di atti e commi, ma cosa si puo' chiedere e cosa si ottiene.
 * Gli esempi sono veri - l'art. 204-bis del Codice penale, le leggi citate
 * nelle domande - perche' uno strumento che cita le fonti non puo' inventarne.
 *
 * Il movimento risponde allo scorrimento di chi legge: la frase che si
 * accende, il racconto che si ferma e va avanti un passo alla volta, le
 * figure che si raddrizzano, il filo della cronologia che si disegna. Un solo
 * momento parte da se', l'apertura. Con il movimento ridotto tutto e' gia' al
 * suo posto (MotionConfig e useReducedMotion).
 */

const PRISMA = ['#061f2f', '#3f9fd2', '#e3f1fa'] as const;

/** Sotto l'apertura: quello che si ottiene, in tre righe. */
const VANTAGGI = [
  { icona: MessageSquareText, titolo: 'Parli come a un collega', testo: 'In italiano, senza gergo né numeri di legge' },
  { icona: ScrollText, titolo: 'Ogni risposta ha la sua fonte', testo: 'Articolo e comma, e il testo a un clic' },
  { icona: BellRing, titolo: 'Ti avvisa se una norma è cambiata', testo: 'E ti dice cosa vale oggi' },
];

/**
 * Cosa si puo' chiedere: le domande di tutti i giorni, per materia. Le
 * materie sono quelle su cui l'archivio ha davvero le norme (edilizia
 * sovvenzionata, pensioni, malattia, Codice penale...).
 */
const DOMANDE = [
  { icona: House, materia: 'Casa', domanda: 'Chi ha diritto ai contributi per l’edilizia sovvenzionata?', ampia: true },
  { icona: Briefcase, materia: 'Lavoro e pensione', domanda: 'Con quanti anni di contributi si va in pensione di vecchiaia?' },
  { icona: HeartPulse, materia: 'Salute', domanda: 'Quanto viene pagata l’indennità di malattia, e per quanto tempo?' },
  { icona: Gavel, materia: 'Penale', domanda: 'Cosa rischia chi usa la carta di pagamento di un altro?', ampia: true },
  { icona: Store, materia: 'Imprese', domanda: 'Cosa serve per aprire un’attività e ottenere la licenza?' },
  { icona: Receipt, materia: 'Fisco', domanda: 'Come si tassano i redditi prodotti all’estero?' },
];

const LIMITI = [
  {
    titolo: 'Non è un parere legale',
    testo: 'Le risposte orientano e citano le fonti. Per una decisione, leggi i testi citati e rivolgiti a un professionista.',
  },
  {
    titolo: 'Non è un testo consolidato',
    testo: 'L’archivio conserva gli atti come furono pubblicati. Le modifiche si segnalano quando risultano dagli atti: l’assenza di un segnale non prova che una norma sia in vigore.',
  },
  {
    titolo: 'Non è aperto a tutti',
    testo: 'L’accesso è riservato: le credenziali sono personali e le rilascia l’amministratore.',
  },
];

const PUBBLICO = [
  { icona: Gavel, titolo: 'Professionisti', testo: 'Avvocati, notai, commercialisti: il riferimento esatto, e il testo per controllarlo.' },
  { icona: Building2, titolo: 'Uffici pubblici', testo: 'Chi applica le norme ogni giorno e deve sapere quale versione vale.' },
  { icona: UserRound, titolo: 'Chi ha una domanda precisa', testo: 'Un termine, un requisito, un obbligo: detto in chiaro, con la fonte accanto.' },
];

/** Porta in vista una sezione senza sporcare l'indirizzo: il frammento
 *  dell'URL serve gia' a distinguere la presentazione dall'accesso. */
function vaiA(id: string) {
  return (e: React.MouseEvent) => {
    e.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
}

/** Gli elementi con data-rivela entrano quando arrivano in vista, una volta. */
function useRivela(radice: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = radice.current;
    if (!el) return;
    const voci = el.querySelectorAll<HTMLElement>('[data-rivela]');
    if (!('IntersectionObserver' in window)) {
      voci.forEach((v) => v.classList.add('visibile'));
      return;
    }
    const osservatore = new IntersectionObserver((righe) => {
      for (const r of righe) {
        if (r.isIntersecting) {
          r.target.classList.add('visibile');
          osservatore.unobserve(r.target);
        }
      }
    }, { rootMargin: '0px 0px -12% 0px', threshold: 0.12 });
    voci.forEach((v) => osservatore.observe(v));
    return () => osservatore.disconnect();
  }, [radice]);
}

/** Il bordo delle schede .faro si accende dove passa il puntatore: un solo
 *  ascolto per tutta la pagina, e le coordinate vanno a due variabili CSS. */
function segui(e: React.PointerEvent) {
  const el = (e.target as Element).closest<HTMLElement>('.faro');
  if (!el) return;
  const r = el.getBoundingClientRect();
  el.style.setProperty('--x', `${e.clientX - r.left}px`);
  el.style.setProperty('--y', `${e.clientY - r.top}px`);
}

const Accedi: React.FC<{ onAccedi: () => void; chiaro?: boolean; grande?: boolean }> = ({ onAccedi, chiaro, grande }) => (
  <button
    type="button"
    onClick={onAccedi}
    className={`lucido group inline-flex items-center justify-center gap-2 overflow-hidden rounded-full font-semibold transition-all duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] focus-visible:outline-none focus-visible:ring-4 active:scale-[0.97] ${
      grande ? 'h-[52px] px-7 text-[15px]' : 'h-10 px-4.5 text-[14px]'
    } ${
      chiaro
        ? 'bg-canvas text-ink shadow-[0_10px_30px_-14px_rgba(6,31,47,0.9)] hover:-translate-y-px focus-visible:ring-white/40'
        : 'bg-azzurro text-canvas shadow-[0_6px_18px_-10px_rgba(10,107,159,0.9)] hover:-translate-y-px hover:bg-azzurro-scuro focus-visible:ring-azzurro-3'
    }`}
  >
    Accedi
    <ArrowRight className="h-4 w-4 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:translate-x-0.5" strokeWidth={1.75} />
  </button>
);

/** Porta al modulo della demo e mette il cursore sul primo campo, dopo lo
 *  scorrimento: col fuoco subito, il browser salterebbe invece di scorrere. */
function versoDemo() {
  document.getElementById('demo')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  setTimeout(() => document.getElementById('demo-nome')?.focus({ preventScroll: true }), 700);
}

const Demo: React.FC = () => (
  <button
    type="button"
    onClick={versoDemo}
    className="lucido group inline-flex h-[52px] items-center justify-center gap-2 overflow-hidden rounded-full bg-azzurro px-7 text-[15px] font-semibold text-canvas shadow-[0_6px_18px_-10px_rgba(10,107,159,0.9)] transition-all duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-px hover:bg-azzurro-scuro focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-azzurro-3 active:scale-[0.97]"
  >
    Prenota una demo
    <CalendarDays className="h-4 w-4" strokeWidth={1.75} />
  </button>
);

// ─── La consultazione dimostrativa ──────────────────────────────────────────
// Gira da sola in un componente suo, cosi' i suoi aggiornamenti non
// ridisegnano il resto della pagina.

const Consultazione = memo(function Consultazione() {
  const ferma = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // 0: si scrive la domanda; 1-3: le letture; 4: la risposta.
  const [passo, setPasso] = useState(ferma ? 4 : 0);
  const [lettere, setLettere] = useState(ferma ? DOMANDA.length : 0);

  useEffect(() => {
    if (ferma) return;
    let timer: ReturnType<typeof setTimeout>;
    if (passo === 0) {
      // Prima lettera dopo una pausa: la scheda deve finire di arrivare, e al
      // giro successivo la scheda vuota resta un attimo prima di riempirsi.
      timer = lettere === 0
        ? setTimeout(() => setLettere(1), 1100)
        : lettere < DOMANDA.length
          ? setTimeout(() => setLettere((n) => n + 1), 34)
          : setTimeout(() => setPasso(1), 650);
    } else if (passo < 4) {
      timer = setTimeout(() => setPasso((p) => p + 1), 1150);
    } else {
      // La risposta resta il tempo di leggerla, poi si ricomincia.
      timer = setTimeout(() => { setLettere(0); setPasso(0); }, 9000);
    }
    return () => clearTimeout(timer);
  }, [passo, lettere, ferma]);

  return (
    <div className="relative w-full max-w-[30rem] rounded-[24px] border border-white/50 bg-canvas/95 p-5 shadow-[0_40px_90px_-40px_rgba(2,12,20,0.95),inset_0_1px_0_rgba(255,255,255,0.8)] backdrop-blur sm:p-6">
      <div className="flex items-center justify-between border-b border-line pb-3.5">
        <div className="flex items-center gap-2">
          <Sigillo className="h-4 w-4" />
          <span className="text-[13px] font-semibold tracking-[-0.01em] text-ink">Responsa</span>
        </div>
        <span className="flex items-center gap-2 text-[12px] font-medium text-ink-3">
          <span className="battito" style={{ ['--dim' as string]: '6px' }} />
          {passo < 4 ? 'In consultazione' : 'Risposta pronta'}
        </span>
      </div>

      {/* La domanda */}
      <div className="mt-4 flex justify-end">
        <p className="max-w-[88%] rounded-2xl rounded-br-md bg-panel px-3.5 py-2.5 text-[14px] leading-snug text-ink">
          <span className={passo === 0 ? 'cursore' : undefined}>{DOMANDA.slice(0, lettere)}</span>
          {/* Lo spazio della domanda intera c'e' da subito: la scheda non
              cambia altezza mentre si scrive. */}
          <span aria-hidden className="invisible">{DOMANDA.slice(lettere)}</span>
        </p>
      </div>

      {/* Le letture: compaiono una dopo l'altra, restano spuntate */}
      <ul className="mt-4 space-y-2" aria-label="Cosa sta facendo Responsa">
        {LETTURE.map((l, i) => {
          const Icona = l.icona;
          const fatto = passo > i + 1 || passo === 4;
          const inCorso = passo === i + 1;
          return (
            <li
              key={l.testo}
              className={`flex items-center gap-2.5 text-[12.5px] transition-[opacity,translate] duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                passo > i ? 'translate-y-0 opacity-100' : 'translate-y-1 opacity-0'
              }`}
            >
              <span className={`flex h-5 w-5 items-center justify-center rounded-full border ${fatto ? 'border-azzurro/30 bg-azzurro-3/50 text-azzurro' : 'border-line-2 text-ink-3'}`}>
                <Icona className="h-3 w-3" strokeWidth={1.75} />
              </span>
              <span className={inCorso ? 'testo-vivo text-ink-2' : 'text-ink-2'}>{l.testo}</span>
            </li>
          );
        })}
      </ul>

      {/* La risposta */}
      <div
        className={`mt-4 border-t border-line pt-4 transition-[opacity,translate] duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
          passo === 4 ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-2 opacity-0'
        }`}
        aria-live="polite"
      >
        <Risposta />
      </div>
    </div>
  );
});

// ─── Le figure delle tre sezioni ───────────────────────────────────────────

/** Un punto della cronologia: si accende quando il filo lo raggiunge. */
const Punto: React.FC<{ filo: MotionValue<number>; a: number; ora?: boolean; ferma: boolean }> = ({ filo, a, ora, ferma }) => {
  const acceso = useTransform(filo, [a - 0.06, a], [0, 1]);
  return (
    <span aria-hidden className="absolute -left-[30px] top-1 h-3 w-3">
      <span className="absolute inset-0 rounded-full border-2 border-line-2 bg-canvas" />
      <m.span
        style={ferma ? undefined : { opacity: acceso }}
        className={`absolute inset-0 rounded-full border-2 border-azzurro ${ora ? 'bg-azzurro shadow-[0_0_0_4px_var(--color-azzurro-3)]' : 'bg-canvas'}`}
      />
    </span>
  );
};

/** La vita di un articolo: chi l'ha toccato, e quale testo si cita oggi. Il
 *  filo si disegna mentre si scende, e accende gli anni che attraversa. */
const Cronologia: React.FC = () => {
  const lista = useRef<HTMLOListElement>(null);
  const ferma = useReducedMotion() ?? false;
  const { scrollYProgress: filo } = useScroll({ target: lista, offset: ['start 0.8', 'end 0.5'] });
  const voci = [
    { anno: '2013', atto: 'L. 102/2013, art. 2', cosa: 'sostituisce l’articolo', a: 0.04 },
    { anno: '2021', atto: 'D.D. 193/2021, art. 3', cosa: 'lo modifica', a: 0.46 },
    { anno: '2026', atto: 'Testo coordinato', cosa: 'al 27 febbraio 2026: è quello che Responsa cita', a: 0.84, ora: true },
  ];
  return (
    <div className="faro rounded-[24px] border border-line bg-canvas p-6 shadow-[0_32px_64px_-36px_rgba(6,31,47,0.38)] sm:p-7">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-[12.5px] font-medium text-ink-3">Codice penale</div>
          <div className="mt-1 text-[17px] font-semibold tracking-[-0.02em] text-ink">Art. 204-bis</div>
          <div className="mt-0.5 text-[13px] leading-snug text-ink-2">
            Uso indebito di strumenti di pagamento diversi dai contanti
          </div>
        </div>
        <FileText className="mt-1 h-5 w-5 shrink-0 text-azzurro" strokeWidth={1.5} />
      </div>
      <ol ref={lista} className="relative mt-6 space-y-5 pl-6">
        <span aria-hidden className="absolute bottom-2 left-0 top-2 w-px bg-line-2" />
        <m.span aria-hidden className="absolute bottom-2 left-0 top-2 w-px origin-top bg-azzurro" style={{ scaleY: ferma ? 1 : filo }} />
        {voci.map((v) => (
          <li key={v.anno} className="relative">
            <Punto filo={filo} a={v.a} ora={v.ora} ferma={ferma} />
            <div className="font-mono text-[11px] text-ink-3">{v.anno}</div>
            <div className="text-[14px] text-ink">
              <span className="font-semibold">{v.atto}</span> <span className="text-ink-2">{v.cosa}</span>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
};

/** La fonte, come si apre nell'applicazione. Il passo citato si evidenzia
 *  mentre la scheda sale: e' quello che risponde alla domanda. */
const Fonte: React.FC = () => {
  const scheda = useRef<HTMLDivElement>(null);
  const ferma = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: scheda, offset: ['start 0.75', 'center 0.45'] });
  const tratto = useTransform(scrollYProgress, [0.35, 1], [0, 100]);
  const evidenza = useMotionTemplate`${tratto}% 100%`;
  return (
    <div ref={scheda} className="faro overflow-hidden rounded-[24px] border border-line bg-canvas shadow-[0_32px_64px_-36px_rgba(6,31,47,0.38)]">
      <div className="flex items-center justify-between border-b border-line bg-panel px-5 py-3.5">
        <div className="min-w-0">
          <div className="text-[12.5px] font-medium text-ink-3">Codice penale</div>
          <div className="text-[14px] font-semibold text-ink">Art. 204-bis, comma 1</div>
        </div>
        <span className="rounded-md border border-alloro/30 bg-alloro-3 px-2 py-0.5 font-mono text-[10.5px] text-alloro">
          coordinato 27/02/2026
        </span>
      </div>
      <div className="px-5 py-5">
        <Comma evidenza={ferma ? undefined : evidenza} className="text-[16.5px] leading-[1.6]" />
        <div className="mt-5 flex items-center justify-between border-t border-line pt-4 text-[12.5px]">
          <span className="text-ink-3">Commi 1–4 nell’articolo</span>
          <span className="inline-flex items-center gap-1 font-medium text-azzurro">
            Documento ufficiale <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={1.75} />
          </span>
        </div>
      </div>
    </div>
  );
};

/**
 * La rete attorno alla L. 44/2015 sull'edilizia sovvenzionata, com'e' nel
 * grafo: tre leggi l'hanno modificata, due atti del 2026 vi rinviano, e lei
 * richiama la L. 110/1994.
 */
const Rete: React.FC = () => {
  const centro = { x: 200, y: 150 };
  const nodi = [
    { x: 70, y: 52, nome: 'L. 64/2025', tipo: 'modifica' },
    { x: 330, y: 50, nome: 'L. 132/2023', tipo: 'modifica' },
    { x: 355, y: 170, nome: 'L. 171/2022', tipo: 'modifica' },
    { x: 290, y: 262, nome: 'L. 87/2026', tipo: 'rinvio' },
    { x: 92, y: 262, nome: 'R. 5/2026', tipo: 'rinvio' },
    { x: 40, y: 160, nome: 'L. 110/1994', tipo: 'richiamata' },
  ];
  return (
    <div className="faro rounded-[24px] border border-line bg-canvas p-5 shadow-[0_32px_64px_-36px_rgba(6,31,47,0.38)] sm:p-6" data-rivela>
      <svg viewBox="0 0 400 300" className="rete h-auto w-full" role="img"
        aria-label="La Legge 44 del 2015 al centro: la modificano le leggi 64/2025, 132/2023 e 171/2022; vi rinviano la legge 87/2026 e il regolamento 5/2026; richiama la legge 110/1994.">
        {nodi.map((n, i) => (
          <line
            key={n.nome}
            x1={centro.x} y1={centro.y} x2={n.x} y2={n.y}
            // Il disegno tratto per tratto usa stroke-dasharray, e cancellerebbe
            // il tratteggio dei rinvii: quelli entrano in dissolvenza.
            className={n.tipo === 'modifica' ? 'rete-tratto' : 'rete-dissolvi'}
            style={{ ['--i' as string]: i, ['--lung' as string]: 200 }}
            stroke={n.tipo === 'modifica' ? 'var(--color-azzurro)' : 'var(--color-line-2)'}
            strokeWidth={n.tipo === 'modifica' ? 1.75 : 1.25}
            strokeDasharray={n.tipo === 'modifica' ? undefined : '4 5'}
          />
        ))}
        {nodi.map((n, i) => (
          <g key={`${n.nome}-nodo`} className="rete-nodo" style={{ ['--i' as string]: i }}>
            <circle cx={n.x} cy={n.y} r={5} fill={n.tipo === 'modifica' ? 'var(--color-azzurro)' : 'var(--color-canvas)'}
              stroke={n.tipo === 'modifica' ? 'var(--color-azzurro)' : 'var(--color-ink-3)'} strokeWidth={1.5} />
            <text x={n.x} y={n.y + (n.y < centro.y ? -12 : 20)} textAnchor="middle"
              className="fill-ink font-mono text-[11px]">{n.nome}</text>
          </g>
        ))}
        <circle cx={centro.x} cy={centro.y} r={30} fill="#061f2f" />
        <circle cx={centro.x} cy={centro.y} r={38} fill="none" stroke="var(--color-azzurro-3)" strokeWidth={6} className="respira-anello" />
        <text x={centro.x} y={centro.y - 2} textAnchor="middle" className="fill-white font-mono text-[11px] font-medium">L. 44</text>
        <text x={centro.x} y={centro.y + 12} textAnchor="middle" className="fill-white/70 font-mono text-[9.5px]">2015</text>
      </svg>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 border-t border-line pt-3.5 text-[12px] text-ink-2">
        <span className="flex items-center gap-2"><span className="h-[2px] w-5 bg-azzurro" />la modifica</span>
        <span className="flex items-center gap-2"><span className="h-0 w-5 border-t border-dashed border-ink-3" />vi rinvia o è richiamata</span>
      </div>
    </div>
  );
};

const TRE_COSE = [
  {
    etichetta: 'Vigenza',
    titolo: 'Il testo che vale oggi.',
    testo: 'L’archivio conserva gli atti come furono pubblicati, e una norma può essere stata riscritta più volte. Responsa collega ogni articolo agli atti successivi che lo toccano: quando rispondi su una norma modificata lo dice e cita la modifica, e un atto abrogato lo segnala prima di tutto.',
    figura: <Cronologia />,
  },
  {
    etichetta: 'Fonti',
    titolo: 'Ogni citazione si apre.',
    testo: 'Accanto a ogni affermazione c’è il suo riferimento. Un clic apre il comma citato, con l’articolo intero intorno e il documento ufficiale a un passo. Se un atto non è in archivio, Responsa lo dice invece di citarlo a memoria.',
    figura: <Fonte />,
  },
  {
    etichetta: 'Rinvii',
    titolo: 'Segue le norme che si richiamano.',
    testo: 'Un decreto applica una legge, un articolo rimanda a un altro, una definizione vale per tutto l’atto. Responsa segue questi collegamenti quando la risposta dipende da una norma richiamata: il pezzo che manca non ti sfugge.',
    figura: <Rete />,
  },
];

// ─── La pagina ─────────────────────────────────────────────────────────────

export const Presentazione: React.FC<{ onAccedi: () => void }> = ({ onAccedi }) => {
  const radice = useRef<HTMLDivElement>(null);
  const apertura = useRef<HTMLElement>(null);
  const chiusura = useRef<HTMLElement>(null);
  useRivela(radice);

  const largo = useSchermo('(min-width: 1024px)');
  const ferma = useReducedMotion() ?? false;
  // L'apertura che se ne va mentre si scende: il testo sale e si spegne, la
  // scheda resta un po' indietro e si allontana, il prisma si avvicina. Solo
  // sul largo: sul telefono testo e scheda stanno uno sotto l'altro, e
  // spegnere il testo vorrebbe dire spegnerlo mentre lo si legge.
  const scorre = largo && !ferma;
  const { scrollYProgress: uscita } = useScroll({ target: apertura, offset: ['start start', 'end start'] });
  const testoY = useTransform(uscita, [0, 1], [0, -90]);
  const testoO = useTransform(uscita, [0, 0.85], [1, 0.2]);
  const schedaY = useTransform(uscita, [0, 1], [0, 120]);
  const schedaS = useTransform(uscita, [0, 1], [1, 0.93]);
  const prismaS = useTransform(uscita, [0, 1], [1, 1.12]);
  const { zona, stile } = useInclinazione();

  // La chiusura: il prisma arriva da vicino e si posa mentre la sezione entra.
  const { scrollYProgress: arrivo } = useScroll({ target: chiusura, offset: ['start end', 'end end'] });
  const chiusuraS = useTransform(arrivo, [0, 1], [1.22, 1]);

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
        <div ref={radice} onPointerMove={segui} className="min-h-[100dvh] bg-canvas text-ink">
          <Barra apertura={apertura} onAccedi={onAccedi} onDemo={versoDemo} vaiA={vaiA} />

          {/* ═══ Apertura: testo a sinistra, il prisma con la consultazione a destra ═══ */}
          <section ref={apertura} className="grid min-h-[100dvh] grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.92fr)]">
            <m.div
              className="flex flex-col px-5 pb-10 pt-6 sm:px-10 lg:px-16 lg:pb-12 lg:pt-10"
              // Col movimento ridotto si parte gia' arrivati: niente sfocatura
              // ne' dissolvenza, che MotionConfig lascerebbe passare.
              initial={ferma ? false : 'via'}
              animate="qui"
              style={scorre ? { y: testoY, opacity: testoO } : undefined}
            >
              <m.header variants={sale(0)} className="flex items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-line-2 bg-canvas shadow-[0_2px_8px_-4px_rgba(12,27,38,0.18)]">
                    <Sigillo className="h-5 w-5" animato />
                  </div>
                  <div>
                    <div className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Responsa</div>
                    <div className="whitespace-nowrap text-[12.5px] font-medium text-ink-2">Repubblica di San Marino</div>
                  </div>
                </div>
                <div className="lg:hidden"><Accedi onAccedi={onAccedi} /></div>
              </m.header>

              <div className="flex flex-1 flex-col justify-center py-12 lg:py-16">
                <m.div variants={sale(0.1)}>
                  <Etichetta>Diritto sammarinese e intelligenza artificiale</Etichetta>
                </m.div>
                <h1 className="mt-5 max-w-[15ch] text-[42px] font-semibold leading-[1.03] tracking-[-0.045em] text-ink sm:text-[56px] xl:text-[66px]">
                  <Parole testo="La legge di San Marino, articolo per articolo." ritardo={0.18} passo={0.06} />
                </h1>
                <m.p variants={sale(0.62)} className="mt-6 max-w-[50ch] text-[17px] leading-relaxed text-ink-2">
                  Responsa consulta leggi, decreti e regolamenti della Repubblica e risponde
                  alle tue domande citando articolo e comma. Ogni citazione si apre sul testo
                  dell’atto: quello che leggi, lo puoi controllare.
                </m.p>
                {/* Chi arriva qui senza account e' un possibile cliente: la demo e'
                    il pulsante principale. Chi le credenziali le ha trova "Accedi"
                    accanto, e in alto a destra. */}
                <m.div variants={sale(0.76)} className="mt-9 flex flex-wrap items-center gap-3">
                  <Demo />
                  <button
                    type="button"
                    onClick={onAccedi}
                    className="group inline-flex h-[52px] items-center gap-2 rounded-full border border-campo bg-canvas px-6 text-[15px] font-semibold text-ink transition-all duration-200 hover:-translate-y-px hover:border-ink-3 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-azzurro-3 active:scale-[0.97]"
                  >
                    Accedi
                    <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-0.5" strokeWidth={1.75} />
                  </button>
                  <a
                    href="#come"
                    onClick={vaiA('come')}
                    className="group hidden h-[52px] items-center gap-2 rounded-full px-3 text-[15px] font-medium text-ink-2 transition-colors duration-200 hover:text-ink sm:inline-flex"
                  >
                    Come funziona
                    <ArrowDown className="h-4 w-4 transition-transform duration-300 group-hover:translate-y-0.5" strokeWidth={1.75} />
                  </a>
                </m.div>
              </div>

              <m.ul variants={sale(0.92)} className="grid grid-cols-1 gap-4 border-t border-line pt-6 sm:grid-cols-3 sm:gap-6">
                {VANTAGGI.map((v) => {
                  const Icona = v.icona;
                  return (
                    <li key={v.titolo} className="flex items-start gap-3 sm:block">
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-panel text-azzurro sm:mb-3">
                        <Icona className="h-4 w-4" strokeWidth={1.75} />
                      </span>
                      <span>
                        <span className="block text-[14px] font-semibold leading-snug text-ink">{v.titolo}</span>
                        <span className="mt-0.5 block text-[13px] leading-snug text-ink-3">{v.testo}</span>
                      </span>
                    </li>
                  );
                })}
              </m.ul>
            </m.div>

            {/* data-prisma: e' il prisma che resta fermo passando all'accesso
                e ritorno (passaggio.ts), nella stessa colonna e alla stessa misura. */}
            <aside data-prisma className="relative overflow-hidden" {...zona}>
              {/* Il prisma si avvicina all'apertura e si posa; poi, scendendo,
                  torna ad avvicinarsi. Due livelli, perche' le due scale non si
                  pestino: una e' un'animazione, l'altra segue lo scorrimento. */}
              <m.div
                className="absolute inset-0"
                initial={{ opacity: 0, scale: 1.16 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ duration: 1.8, ease: ESPO }}
              >
                <m.div className="absolute inset-0" style={scorre ? { scale: prismaS } : undefined}>
                  <PrismGradient colori={PRISMA} speed={0.6} noise={{ opacity: 0.18, scale: 0.8 }} />
                </m.div>
              </m.div>
              <div aria-hidden className="absolute inset-0 bg-[linear-gradient(160deg,rgba(6,31,47,0.25)_0%,rgba(6,31,47,0.55)_55%,rgba(6,31,47,0.85)_100%)]" />
              <div className="relative flex h-full flex-col px-5 py-10 sm:px-10 lg:px-12 lg:py-10">
                <m.nav
                  className="hidden items-center justify-end gap-7 lg:flex"
                  aria-label="Sezioni"
                  initial={{ opacity: 0, y: -8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.8, ease: ESPO, delay: 0.3 }}
                >
                  {[['come', 'Come funziona'], ['domande', 'Cosa chiedere'], ['demo', 'Prenota una demo']].map(([id, t]) => (
                    <a key={id} href={`#${id}`} onClick={vaiA(id)}
                      className="text-[13.5px] font-medium text-white/80 transition-colors duration-200 hover:text-white">
                      {t}
                    </a>
                  ))}
                  <Accedi onAccedi={onAccedi} chiaro />
                </m.nav>
                <div className="flex flex-1 items-center justify-center py-4 lg:py-10">
                  <m.div className="w-full max-w-[30rem] lg:-ml-16 xl:-ml-24" style={scorre ? { y: schedaY, scale: schedaS } : undefined}>
                    {/* La scheda arriva dal basso, inclinata all'indietro, e si
                        raddrizza su una molla lenta. Dentro, l'inclinazione che
                        segue il puntatore. */}
                    <m.div
                      initial={{ opacity: 0, y: 90, rotateX: 22, scale: 0.92 }}
                      animate={{ opacity: 1, y: 0, rotateX: 0, scale: 1 }}
                      transition={{ type: 'spring', stiffness: 55, damping: 15, mass: 1, delay: 0.45, opacity: { duration: 0.6, delay: 0.45 } }}
                      style={{ transformPerspective: 1400 }}
                    >
                      <m.div style={stile}>
                        <Consultazione />
                      </m.div>
                    </m.div>
                  </m.div>
                </div>
                <m.div
                  className="hidden items-center gap-3 lg:flex"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 1, ease: ESPO, delay: 1.1 }}
                >
                  <span className="font-mono text-[10.5px] uppercase tracking-[0.42em] text-white/70">Libertas</span>
                  <span className="h-px w-16 bg-white/40" />
                </m.div>
              </div>
            </aside>
          </section>

          <Manifesto />

          <Racconto />

          {/* ═══ Tre cose che fa diversamente, a zig-zag ═══ */}
          <section className="bg-panel/60">
            <div className="mx-auto max-w-[1240px] space-y-24 px-5 py-20 sm:px-10 md:space-y-36 md:py-32 lg:px-16">
              {TRE_COSE.map((s, i) => (
                <div key={s.etichetta}
                  className={`grid grid-cols-1 items-center gap-10 md:grid-cols-2 lg:gap-20 ${i % 2 ? 'md:[&>*:first-child]:order-2' : ''}`}>
                  <div data-rivela>
                    <Etichetta>{s.etichetta}</Etichetta>
                    <h3 className="mt-4 max-w-[16ch] text-[32px] font-semibold leading-[1.06] tracking-[-0.04em] text-ink sm:text-[40px] lg:text-[46px]">
                      {s.titolo}
                    </h3>
                    <p className="mt-5 max-w-[48ch] text-[16.5px] leading-relaxed text-ink-2">{s.testo}</p>
                  </div>
                  <Posa className={i % 2 ? 'md:mr-6' : 'md:ml-6'}>{s.figura}</Posa>
                </div>
              ))}
            </div>
          </section>

          {/* ═══ Cosa puoi chiedere ═══ */}
          <section id="domande" className="scroll-mt-16 border-t border-line">
            <div className="mx-auto max-w-[1240px] px-5 py-20 sm:px-10 md:py-32 lg:px-16">
              <div className="grid grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-end" data-rivela>
                <div>
                  <Etichetta>Cosa puoi chiedere</Etichetta>
                  <h2 className="mt-4 max-w-[17ch] text-[34px] font-semibold leading-[1.06] tracking-[-0.04em] sm:text-[44px] lg:text-[50px]">
                    Le domande di tutti i giorni, con la risposta giusta.
                  </h2>
                </div>
                <p className="max-w-[46ch] text-[16.5px] leading-relaxed text-ink-2 lg:justify-self-end">
                  Casa, lavoro, impresa, tasse: le norme della Repubblica toccano tutto, e
                  trovare quella giusta fra leggi, decreti e modifiche porta via ore.
                  Con Responsa basta chiedere.
                </p>
              </div>

              {/* Una griglia a spazi diversi, non file di schede uguali: sul largo
                  4+2, 2+4, 3+3; su tablet due colonne; su telefono una. */}
              <ul className="mt-14 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-6">
                {DOMANDE.map((d, i) => {
                  const Icona = d.icona;
                  const larga = ['lg:col-span-4', 'lg:col-span-2', 'lg:col-span-2', 'lg:col-span-4', 'lg:col-span-3', 'lg:col-span-3'][i];
                  return (
                    // L'entrata sta sull'elemento della lista, il movimento al
                    // passaggio del mouse sulla scheda: sulla stessa regola le due
                    // transizioni si pesterebbero i piedi.
                    <m.li
                      key={d.materia}
                      className={larga}
                      initial={{ opacity: 0, y: 48, scale: 0.96 }}
                      whileInView={{ opacity: 1, y: 0, scale: 1 }}
                      viewport={{ once: true, amount: 0.35 }}
                      transition={{ duration: 0.95, ease: ESPO, delay: (i % 2) * 0.09 }}
                    >
                      <div className="faro flex h-full flex-col justify-between gap-8 rounded-[24px] border border-line bg-canvas p-6 transition-[translate,box-shadow] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-1 hover:shadow-[0_28px_56px_-32px_rgba(6,31,47,0.5)] sm:p-7">
                        <div className="flex items-center gap-3">
                          <span className="flex h-9 w-9 items-center justify-center rounded-xl border border-line bg-panel text-azzurro">
                            <Icona className="h-[18px] w-[18px]" strokeWidth={1.5} />
                          </span>
                          <span className="text-[13.5px] font-medium text-ink-3">{d.materia}</span>
                        </div>
                        <p className={`font-editorial leading-[1.3] tracking-[-0.01em] text-ink ${d.ampia ? 'text-[22px] sm:text-[28px]' : 'text-[20px] sm:text-[23px]'}`}>
                          «{d.domanda}»
                        </p>
                      </div>
                    </m.li>
                  );
                })}
              </ul>

              <div className="mt-10 flex flex-col items-start gap-4 border-t border-line pt-8 sm:flex-row sm:items-center sm:justify-between" data-rivela>
                <p className="max-w-[52ch] text-[15.5px] leading-relaxed text-ink-2">
                  Sono solo esempi: chiedi quello che ti serve, con parole tue.
                  Vuoi vederlo sulle domande del tuo lavoro? Te lo mostriamo.
                </p>
                <Demo />
              </div>
            </div>
          </section>

          {/* ═══ Per chi, e i limiti ═══ */}
          <section id="limiti" className="scroll-mt-16 border-t border-line bg-panel/60">
            <div className="mx-auto grid max-w-[1240px] grid-cols-1 gap-16 px-5 py-20 sm:px-10 md:py-32 lg:grid-cols-2 lg:gap-24 lg:px-16">
              <div data-rivela>
                <Etichetta>Per chi</Etichetta>
                <h2 className="mt-4 text-[32px] font-semibold leading-[1.06] tracking-[-0.04em] sm:text-[40px]">
                  Per chi lavora con le norme.
                </h2>
                <ul className="mt-8 divide-y divide-line border-y border-line">
                  {PUBBLICO.map((p) => {
                    const Icona = p.icona;
                    return (
                      <li key={p.titolo} className="flex gap-4 py-5">
                        <Icona className="mt-0.5 h-5 w-5 shrink-0 text-azzurro" strokeWidth={1.5} />
                        <div>
                          <div className="text-[16px] font-semibold text-ink">{p.titolo}</div>
                          <p className="mt-1 text-[15px] leading-relaxed text-ink-2">{p.testo}</p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
              <div data-rivela style={{ ['--i' as string]: 1 }}>
                <Etichetta>Limiti</Etichetta>
                <h2 className="mt-4 text-[32px] font-semibold leading-[1.06] tracking-[-0.04em] sm:text-[40px]">
                  Quello che Responsa non è.
                </h2>
                <ul className="mt-8 divide-y divide-line border-y border-line">
                  {LIMITI.map((l) => (
                    <li key={l.titolo} className="flex gap-4 py-5">
                      <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-ink-3" strokeWidth={1.5} />
                      <div>
                        <div className="text-[16px] font-semibold text-ink">{l.titolo}</div>
                        <p className="mt-1 text-[15px] leading-relaxed text-ink-2">{l.testo}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </section>

          <PrenotaDemo />

          {/* ═══ Chiusura: il prisma, e l'accesso ═══ */}
          <section ref={chiusura} className="relative overflow-hidden">
            <m.div className="absolute inset-0" style={ferma ? undefined : { scale: chiusuraS }}>
              <PrismGradient colori={PRISMA} speed={0.45} noise={{ opacity: 0.18, scale: 0.8 }} />
            </m.div>
            <div aria-hidden className="absolute inset-0 bg-[linear-gradient(100deg,#061f2f_0%,rgba(6,31,47,0.9)_45%,rgba(6,31,47,0.35)_100%)]" />
            <div className="relative mx-auto grid max-w-[1240px] grid-cols-1 gap-10 px-5 py-24 sm:px-10 md:py-36 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,0.7fr)] lg:items-end lg:px-16">
              <m.div initial={ferma ? false : 'via'} whileInView="qui" viewport={{ once: true, amount: 0.6 }}>
                <m.div variants={sale(0)}><Etichetta chiara>Area riservata</Etichetta></m.div>
                <p className="mt-6 max-w-[20ch] font-editorial text-[38px] italic leading-[1.12] tracking-[-0.01em] text-white sm:text-[54px]">
                  <Parole testo="Le norme della Repubblica, a una domanda di distanza." ritardo={0.1} passo={0.05} />
                </p>
              </m.div>
              <div data-rivela style={{ ['--i' as string]: 2 }} className="lg:justify-self-end">
                <Accedi onAccedi={onAccedi} chiaro grande />
                <p className="mt-4 flex max-w-[30ch] items-start gap-2 text-[13px] leading-relaxed text-white/75">
                  <Link2 className="mt-[3px] h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
                  Le credenziali sono personali e le rilascia l’amministratore.
                </p>
                <button type="button" onClick={versoDemo}
                  className="mt-3 text-[13px] font-medium text-white underline-offset-4 hover:underline">
                  Non le hai ancora? Prenota una demo
                </button>
              </div>
            </div>
          </section>

          <footer className="border-t border-line">
            <div className="mx-auto flex max-w-[1240px] flex-col gap-4 px-5 py-8 text-[12.5px] text-ink-3 sm:flex-row sm:items-center sm:justify-between sm:px-10 lg:px-16">
              <div className="flex items-center gap-2.5">
                <Sigillo className="h-4 w-4" />
                <span className="font-medium text-ink-2">Responsa</span>
                <span>Repubblica di San Marino</span>
              </div>
              <span className="font-mono text-[10.5px] uppercase tracking-[0.42em]">Libertas</span>
            </div>
          </footer>
        </div>
      </MotionConfig>
    </LazyMotion>
  );
};
