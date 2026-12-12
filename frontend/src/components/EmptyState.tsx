import React from 'react';
import { ArrowUp, Briefcase, Landmark, Sprout, Vote } from 'lucide-react';
import { Sigillo } from './Sigillo';
import { TitoloAFuoco } from './TitoloAFuoco';
import { inVolo } from '../volo';

interface EmptyStateProps {
  onSelectPrompt: (prompt: string) => void;
  /** Il nome di chi consulta, per il saluto sul telefono. */
  nomeUtente?: string | null;
}

/**
 * Le domande d'esempio. `domanda` e' quella che si legge nell'indice, `fonte`
 * la legge da cui arrivera' la risposta (controllate nell'archivio
 * l'08/12/2026), `prompt` quella che parte davvero: piu' precisa, perche'
 * nomina la legge e gli aspetti da coprire. Il volo mostra il passaggio
 * dall'una all'altra. Sul telefono le pillole portano `titolo` e `icona`.
 */
const SUGGERIMENTI = [
  {
    titolo: 'Lavoro agile',
    icona: Briefcase,
    domanda: 'Quali tutele prevede la legge sul lavoro agile?',
    fonte: 'L. 202/2020',
    prompt:
      'Quali tutele, dotazioni tecnologiche e regole di recesso prevede la Legge 202/2020 per il lavoro agile a San Marino?',
  },
  {
    titolo: 'Capitani Reggenti',
    icona: Landmark,
    domanda: 'Chi può essere eletto Capitano Reggente?',
    fonte: 'LC 185/2005',
    prompt:
      'Quali sono i requisiti di eleggibilità e le incompatibilità con la carica di Capitano Reggente previsti dalla Legge Costituzionale 185/2005 e Qualificata 186/2005?',
  },
  {
    titolo: 'Giovani imprenditori',
    icona: Sprout,
    domanda: 'Quali agevolazioni hanno i giovani imprenditori?',
    fonte: 'L. 178/2015',
    prompt:
      "Quali agevolazioni, incentivi fiscali (IGR 4%) e prestiti d'onore prevede la Legge 178/2015 a sostegno dei giovani imprenditori a San Marino?",
  },
  {
    titolo: 'Elettorato femminile',
    icona: Vote,
    domanda: 'Quando le donne hanno ottenuto il diritto di voto?',
    fonte: 'L. 17/1959',
    prompt:
      "In quale anno e con quale legge le donne a San Marino hanno ottenuto per la prima volta l'estensione del diritto di voto?",
  },
];

/** Il saluto secondo l'ora, col nome se c'e': "Buonasera, Anna". */
function saluto(nome?: string | null): string {
  const ora = new Date().getHours();
  const parte = ora >= 5 && ora < 13 ? 'Buongiorno' : ora >= 13 && ora < 18 ? 'Buon pomeriggio' : 'Buonasera';
  const primo = (nome ?? '').trim().split(/\s+/)[0];
  return primo ? `${parte}, ${primo}` : `${parte}`;
}

/**
 * La pagina vuota.
 *
 * Sul telefono segue l'app di Claude: il sigillo e il saluto in mezzo allo
 * schermo, in serif, e i quesiti d'esempio come pillole che scorrono di lato
 * subito sopra l'area di scrittura - dove sta gia' il pollice. Un elenco
 * verticale di quattro righe, sul telefono, spingeva l'ultima sotto la
 * tastiera appena la si apriva.
 *
 * Sul desktop e' l'indice di un repertorio annotato, appoggiato sul riquadro
 * della domanda: a sinistra la domanda, a destra, come nota a margine, la
 * legge da cui arrivera' la risposta, in Newsreader come il testo di legge
 * nel pannello delle fonti. Prima della domanda si vede gia' cio' che la
 * risposta promette. Fino all'08/12/2026 le righe erano numerate 01-04 (ma
 * non sono una sequenza), portavano la materia in maiuscolo e una freccia
 * da link esterno, e nominavano un argomento invece della domanda che il clic
 * avrebbe mandato.
 *
 * Dal 12/12/2026 i titoli parlano come la presentazione e l'accesso: il
 * saluto e' l'etichetta azzurra sopra il titolo (sul telefono e' il titolo
 * stesso), e il titolo e' nel bastoni, pieno e stretto, e si mette a fuoco
 * parola per parola. Prima erano in serif: il serif resta alle leggi a
 * margine, che sono testo di legge.
 */
export const EmptyState: React.FC<EmptyStateProps> = ({ onSelectPrompt, nomeUtente }) => (
  <div className="flex flex-1 flex-col md:px-1">
    {/* ── Telefono ─────────────────────────────────────────────── */}
    <div className="flex flex-1 flex-col items-center justify-center px-2 pb-6 text-center md:hidden">
      <Sigillo className="rise h-11 w-11" />
      <h1 className="mt-5 text-[31px] font-semibold leading-[1.08] tracking-[-0.04em] text-ink">
        <TitoloAFuoco testo={`${saluto(nomeUtente)}.`} ritardo={120} passo={70} />
      </h1>
      <p
        className="rise mt-2.5 max-w-[30ch] text-[15px] leading-relaxed text-ink-2"
        style={{ ['--i' as string]: 2 }}
      >
        Chiedimi della normativa sammarinese: rispondo citando articolo e comma.
      </p>
    </div>

    {/* Le pillole scorrono di lato fino al bordo dello schermo: il margine
        negativo le porta oltre l'imbottitura della colonna, e lo scatto le
        ferma sempre allineate. Toccata, la pillola vola al posto del primo
        messaggio. */}
    <div
      className="rise -mx-4 flex snap-x snap-mandatory scroll-px-4 gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] md:hidden [&::-webkit-scrollbar]:hidden"
      style={{ ['--i' as string]: 3 }}
    >
      {SUGGERIMENTI.map((s) => {
        const Icona = s.icona;
        return (
          <button
            key={s.titolo}
            onClick={(e) => inVolo(e.currentTarget, () => onSelectPrompt(s.prompt))}
            className="flex h-11 shrink-0 snap-start items-center gap-2 rounded-full border border-line-2 bg-foglio pl-3.5 pr-4 text-[14.5px] font-medium text-ink transition-colors duration-200 active:bg-raise"
          >
            <Icona className="h-4 w-4 text-ink-3" strokeWidth={1.75} />
            {s.titolo}
          </button>
        );
      })}
    </div>

    {/* ── Desktop: l'indice annotato ───────────────────────────── */}
    <div className="hidden md:mt-auto md:block">
      <Sigillo className="rise h-9 w-9" />
      <p
        className="rise mt-7 text-[15px] font-semibold tracking-[-0.01em] text-azzurro"
        style={{ ['--i' as string]: 1 }}
      >
        {saluto(nomeUtente)}
      </p>
      <h1 className="mt-3 max-w-[20ch] text-balance text-[44px] font-semibold leading-[1.04] tracking-[-0.045em] text-ink 2xl:text-[50px]">
        <TitoloAFuoco testo="Cosa vuoi sapere della normativa sammarinese?" ritardo={140} />
      </h1>
      <p
        className="rise mt-5 max-w-[54ch] text-[15.5px] leading-relaxed text-ink-2"
        style={{ ['--i' as string]: 4 }}
      >
        Ogni risposta arriva dai testi ufficiali del Consiglio Grande e Generale,
        con articolo e comma allegati. Se l'archivio non ce l'ha, te lo dice.
      </p>

      <ul className="mt-11" aria-label="Domande d'esempio">
        {SUGGERIMENTI.map((s, i) => (
          <li key={s.titolo} className="rise border-t border-line" style={{ ['--i' as string]: 6 + i }}>
            <button
              onClick={(e) =>
                inVolo(e.currentTarget.querySelector<HTMLElement>('.voce-testo'), () => onSelectPrompt(s.prompt))
              }
              className="voce-indice group relative grid w-full grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-10 py-[15px] text-left active:translate-y-px"
            >
              <span className="min-w-0">
                <span className="voce-testo inline-block text-[16px] leading-snug text-ink">{s.domanda}</span>
              </span>
              <span className="voce-fonte font-editorial text-[15.5px] oldstyle-nums text-ink-3">
                <span className="sr-only">fonte: </span>
                {s.fonte}
              </span>
              <span
                aria-hidden
                className="voce-freccia absolute right-0 top-1/2 -mt-3 flex h-6 w-6 items-center justify-center rounded-full bg-azzurro text-canvas"
              >
                <ArrowUp className="h-3.5 w-3.5" strokeWidth={2.25} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  </div>
);
