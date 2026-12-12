import React, { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { X, FileText } from 'lucide-react';
import type { Fonte } from '../types';
import { useChiusuraIndietro } from '../hooks/useMobile';
import { apri, chiudi, type Parti } from '../finestra';

interface SourceDrawerProps {
  source: Fonte | null;
  /** Il riferimento cliccato nella risposta: la finestra nasce da li' e ci torna. */
  origine?: HTMLElement | null;
  onClose: () => void;
}

/**
 * La fonte citata: il comma, il suo atto e il PDF.
 *
 * Da 640 pixel in su e' una finestra al centro dello schermo, che nasce dal
 * riferimento cliccato e ci rientra (src/finestra.ts). Fino al 10/12/2026 era
 * un pannello che entrava da destra: il testo di legge stava stretto in una
 * colonna laterale, lontano dalla frase che lo citava. Sul telefono resta il
 * foglio che sale dal basso, come quelli di sistema: la mano sta in basso, e
 * da li' lo si chiude trascinandolo.
 */

/**
 * Il PDF dove la fonte si legge davvero. Con l'articolo il server sceglie il
 * documento dell'articolo - per il Codice Penale il testo coordinato, non la
 * legge di emanazione - e con la pagina il visualizzatore si apre li'.
 */
function urlDocumento(source: Fonte): string {
  const articolo = String(source.articolo ?? '-');
  // L'articolo nel percorso, non in ?articolo=: la cache di CloudFront su
  // /documenti/* ignora i parametri e confonderebbe l'articolo con l'atto.
  const percorso = articolo && articolo !== '-' ? `/${encodeURIComponent(articolo)}` : '';
  const pagina = source.pagina ? `#page=${source.pagina}` : '';
  return `/documenti/${encodeURIComponent(source.norma)}${percorso}${pagina}`;
}

/** Oltre questo trascinamento il foglio si chiude invece di tornare su. */
const SOGLIA_CHIUSURA = 104;
/** Oltre questa velocita' (px al millisecondo) basta il gesto, non la distanza. */
const SCATTO = 0.55;
/** Quanto dura l'uscita del foglio: .fonte-esce e .veil-out in index.css. */
const USCITA = 340;

/** Da qui in su la fonte si apre al centro; sotto, il foglio dal basso. */
const LARGO = '(min-width: 640px)';

function useLargo(): boolean {
  const [largo, setLargo] = useState(() => window.matchMedia(LARGO).matches);
  useEffect(() => {
    const m = window.matchMedia(LARGO);
    const cambia = (e: MediaQueryListEvent) => setLargo(e.matches);
    m.addEventListener('change', cambia);
    return () => m.removeEventListener('change', cambia);
  }, []);
  return largo;
}

/** Il Tab gira dentro la finestra finche' e' aperta, come in un dialogo vero. */
function trattieniFuoco(e: React.KeyboardEvent<HTMLElement>) {
  if (e.key !== 'Tab') return;
  const fuochi = e.currentTarget.querySelectorAll<HTMLElement>(
    'button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])');
  if (!fuochi.length) return;
  const primo = fuochi[0];
  const ultimo = fuochi[fuochi.length - 1];
  const qui = document.activeElement;
  if (e.shiftKey && (qui === primo || qui === e.currentTarget)) {
    e.preventDefault();
    ultimo.focus();
  } else if (!e.shiftKey && qui === ultimo) {
    e.preventDefault();
    primo.focus();
  }
}

export const SourceDrawer: React.FC<SourceDrawerProps> = ({ source: aperta, origine = null, onClose }) => {
  const largo = useLargo();
  const titoloId = useId();

  // La fonte sullo schermo, che resta montata anche mentre esce: chiudere la
  // smontava subito, e la finestra spariva in un fotogramma. `aperta` e'
  // quella che la pagina vuole aperta; `daDove` il riferimento da cui e' nata.
  const [mostrata, setMostrata] = useState<Fonte | null>(aperta);
  const [daDove, setDaDove] = useState<HTMLElement | null>(origine);
  // Quanto il foglio e' stato tirato giu'. null = nessuno lo sta toccando.
  const [tirato, setTirato] = useState<number | null>(null);
  // Dove il dito ha lasciato il foglio: l'uscita riparte da li'.
  const [lasciato, setLasciato] = useState(0);
  if (aperta && aperta !== mostrata) {
    setMostrata(aperta);
    setDaDove(origine);
    setLasciato(0);
  }
  const esce = !aperta && mostrata !== null;

  const presa = useRef({ da: 0, quando: 0 });
  const veloRef = useRef<HTMLButtonElement>(null);
  const guscioRef = useRef<HTMLDivElement>(null);
  const schedaRef = useRef<HTMLDivElement>(null);
  const apertura = useRef<Animation[]>([]);

  const parti = (): Parti | null => {
    const [velo, guscio, scheda] = [veloRef.current, guscioRef.current, schedaRef.current];
    if (!velo || !guscio || !scheda) return null;
    return { velo, guscio, scheda, pezzi: [...scheda.querySelectorAll<HTMLElement>('[data-pezzo]')] };
  };

  // Entrata: prima che il browser disegni, cosi' il primo fotogramma e' gia'
  // il riferimento e non la finestra aperta. Il fuoco va nella finestra.
  useLayoutEffect(() => {
    if (!mostrata || esce) return;
    if (largo) {
      const p = parti();
      if (p) apertura.current = apri(p, daDove);
    }
    schedaRef.current?.focus({ preventScroll: true });
    // Solo all'arrivo di una fonte nuova: non a ogni passaggio di stato.
  }, [mostrata]);

  // Uscita: la finestra rientra nel riferimento, il foglio scende. Il fuoco
  // torna al riferimento, per chi naviga da tastiera.
  useEffect(() => {
    if (!esce) return;
    let vivo = true;
    const fine = () => { if (vivo) setMostrata(null); };
    if (daDove?.isConnected) daDove.focus({ preventScroll: true });
    const p = largo ? parti() : null;
    if (p) {
      chiudi(p, daDove, apertura.current).then(fine);
      return () => { vivo = false; };
    }
    const t = window.setTimeout(fine, USCITA);
    return () => { vivo = false; window.clearTimeout(t); };
  }, [esce]);

  const inizia = useCallback((e: React.PointerEvent) => {
    presa.current = { da: e.clientY, quando: e.timeStamp };
    setTirato(0);
    e.currentTarget.setPointerCapture(e.pointerId);
  }, []);

  const muovi = useCallback((e: React.PointerEvent) => {
    if (tirato === null) return;
    const dy = e.clientY - presa.current.da;
    // Verso l'alto il foglio non sale: resiste, come un cassetto a fine corsa.
    setTirato(dy > 0 ? dy : dy / 6);
  }, [tirato]);

  const lascia = useCallback((e: React.PointerEvent) => {
    if (tirato === null) return;
    const dy = e.clientY - presa.current.da;
    const velocita = dy / Math.max(1, e.timeStamp - presa.current.quando);
    setTirato(null);
    // Sotto la soglia il foglio torna su con la transizione di .fonte-foglio;
    // oltre, esce verso il basso partendo da dove e' stato lasciato.
    if (dy > SOGLIA_CHIUSURA || velocita > SCATTO) {
      setLasciato(Math.max(0, dy));
      onClose();
    }
  }, [tirato, onClose]);

  useChiusuraIndietro(!!aperta, onClose);

  useEffect(() => {
    if (!aperta) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [aperta, onClose]);

  if (!mostrata) return null;
  const source = mostrata;

  // Il velo resta cliccabile anche mentre la finestra esce: un clic su un
  // altro riferimento, in quei 400 ms, la riaprirebbe a meta' della chiusura.
  if (largo) {
    return (
      <>
        <button
          ref={veloRef}
          aria-label="Chiudi la fonte"
          onClick={onClose}
          tabIndex={-1}
          className="fixed inset-0 z-40 cursor-default bg-velo/30 backdrop-blur-[3px]"
        />
        <div className="pointer-events-none fixed inset-0 z-50 grid place-items-center p-6 md:p-10">
          <div ref={guscioRef} className="finestra-fonte pointer-events-auto w-full max-w-[680px]">
            <div
              ref={schedaRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby={titoloId}
              tabIndex={-1}
              onKeyDown={trattieniFuoco}
              className="scheda-fonte flex max-h-[min(86dvh,880px)] flex-col overflow-hidden rounded-[22px] border border-line-2 bg-canvas outline-none"
            >
              <Contenuto source={source} titoloId={titoloId} onClose={onClose} finestra />
            </div>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <button
        aria-label="Chiudi la fonte"
        onClick={onClose}
        tabIndex={esce ? -1 : undefined}
        className={`${esce ? 'veil-out pointer-events-none' : 'veil-in'} fixed inset-0 z-40 bg-velo/45`}
      />

      <div
        ref={schedaRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titoloId}
        tabIndex={-1}
        onKeyDown={trattieniFuoco}
        style={esce
          ? { ['--lasciato' as string]: `${lasciato}px` }
          : tirato === null
            ? undefined
            // Solo transform: e' l'unica proprieta' che il browser sposta sulla
            // scheda grafica senza ridisegnare il foglio a ogni pixel.
            : { transform: `translate3d(0, ${Math.max(0, tirato)}px, 0)`, transition: 'none' }}
        className={`${esce ? 'fonte-esce pointer-events-none' : 'fonte-entra'} fonte-foglio fixed inset-x-0 bottom-0 z-50 flex max-h-[88dvh] flex-col rounded-t-[26px] border-t border-line-2 bg-canvas shadow-[0_-18px_50px_-28px_rgba(16,33,45,0.35)] outline-none`}
      >
        {/* La presa e' la fascia, non il cordoncino: un bersaglio da 4px non
            si prende col pollice. touch-action: none dice al browser di non
            scorrere mentre trasciniamo noi. */}
        <div
          onPointerDown={inizia}
          onPointerMove={muovi}
          onPointerUp={lascia}
          onPointerCancel={lascia}
          className="flex h-8 shrink-0 cursor-grab touch-none items-center justify-center active:cursor-grabbing"
          aria-hidden
        >
          <div className={`h-1 w-10 rounded-full transition-colors duration-200 ${
            tirato === null ? 'bg-line-2' : 'bg-ink-3'
          }`} />
        </div>

        <Contenuto source={source} titoloId={titoloId} onClose={onClose} />
      </div>
    </>
  );
};

/** Testata, testo e piede: gli stessi nella finestra e nel foglio. */
const Contenuto: React.FC<{
  source: Fonte;
  titoloId: string;
  onClose: () => void;
  /** Nella finestra al centro: piu' aria, e il PDF a destra nel piede. */
  finestra?: boolean;
}> = ({ source, titoloId, onClose, finestra = false }) => {
  const margine = finestra ? 'px-7' : 'px-5';
  return (
    <>
      <div data-pezzo className={`flex shrink-0 items-start justify-between gap-4 border-b border-line ${margine} ${finestra ? 'pb-4 pt-6' : 'py-4'}`}>
        <div className="min-w-0">
          {/* Come la finestra della presentazione: sopra, piccolo, l'atto;
              sotto, pieno, il punto citato. Fino al 12/12/2026 sopra c'era
              "TESTO UFFICIALE" in maiuscoletto, e tutto stava in monospazio. */}
          <div className="mb-0.5 truncate font-mono text-[11.5px] text-ink-3">{source.norma}</div>
          <div id={titoloId} className="text-[17px] font-semibold tracking-[-0.02em] text-ink">
            {/* Citato l'atto intero, articolo e comma sono "-": si mostrava
                "art. - · comma -", che non dice niente e sembra un guasto. */}
            {String(source.articolo) === '-'
              ? 'Atto intero'
              : <>Art. {source.articolo}{String(source.comma) !== '-' && <>, comma {source.comma}</>}</>}
          </div>
        </div>
        <button
          onClick={onClose}
          className={`-mr-2 -mt-2 flex shrink-0 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-raise hover:text-ink active:translate-y-px ${finestra ? 'h-9 w-9' : 'h-11 w-11'}`}
          title="Chiudi (Esc)"
          aria-label="Chiudi la fonte"
        >
          <X className="h-5 w-5" strokeWidth={1.75} />
        </button>
      </div>

      <div data-pezzo className={`min-h-0 flex-1 overflow-y-auto overscroll-contain ${margine} ${finestra ? 'py-7' : 'py-6'}`}>
        {(source.abrogata || source.passoAbrogato || source.novellataDa?.length || source.ancheIn?.length || source.abrogazioneSegnalata?.length) ? (
          <div className="mb-5 flex flex-col gap-2">
            {source.passoAbrogato ? (
              <div className="rounded-md border border-rosso bg-rosso-2 px-3.5 py-2.5">
                <div className="mb-1 text-[12.5px] font-semibold text-rosso">
                  Questo passo è stato abrogato
                </div>
                <div className="text-[13px] leading-relaxed text-ink">
                  {source.passoAbrogatoDa?.length
                    ? <>Soppresso da <span className="font-mono">{source.passoAbrogatoDa.join(' · ')}</span>. L'atto che lo contiene resta in vigore, questo passo no.</>
                    : <>L'atto che lo contiene resta in vigore, questo passo no.</>}
                </div>
              </div>
            ) : null}
            {source.abrogata ? (
              <div className="rounded-md border border-rosso bg-rosso-2 px-3.5 py-2.5">
                <div className="mb-1 text-[12.5px] font-semibold text-rosso">
                  Atto abrogato — non è diritto vigente
                </div>
                <div className="text-[13px] leading-relaxed text-ink">
                  {source.abrogataDa?.length
                    ? <>Abrogato da <span className="font-mono">{source.abrogataDa.join(' · ')}</span>. Il testo resta consultabile a fini storici.</>
                    : <>Il testo resta consultabile a fini storici.</>}
                </div>
              </div>
            ) : null}
            {source.novellataDa?.length ? (
              <div className="rounded-md border border-rosso/50 bg-rosso-2 px-3.5 py-2.5">
                <div className="mb-1 text-[12.5px] font-semibold text-rosso">
                  Modificato da un atto successivo
                </div>
                <div className="font-mono text-[12.5px] text-ink">
                  {source.novellataDa.join(' · ')}
                </div>
              </div>
            ) : null}
            {source.ancheIn?.length ? (
              <div className="rounded-md border border-line bg-raise px-3.5 py-2.5">
                <div className="mb-1 text-[12.5px] font-semibold text-ink-2">
                  Stesso testo anche in
                </div>
                <div className="font-mono text-[12.5px] text-ink">
                  {source.ancheIn.join(' · ')}
                </div>
              </div>
            ) : null}
            {source.abrogazioneSegnalata?.length ? (
              <div className="rounded-md border border-dorato/60 bg-raise px-3.5 py-2.5">
                <div className="mb-1 text-[12.5px] font-semibold text-dorato">
                  Abrogazione segnalata — da verificare
                </div>
                <div className="flex flex-col gap-2.5">
                  {source.abrogazioneSegnalata.map((voce, i) => {
                    const parti = voce.split(' | ');
                    const clausola = parti[0];
                    const trova = (p: string) =>
                      parti.slice(1).find((x) => x.startsWith(p))?.slice(p.length);
                    const fonte = trova('segnalata da ');
                    const decorrenza = trova('decorrenza: ');
                    const salvo = trova('salvo: ');
                    return (
                      <div key={i} className="text-[13px] leading-relaxed text-ink">
                        <span className="italic">«{clausola}»</span>
                        {fonte ? <> — <span className="font-mono">{fonte}</span></> : null}
                        {decorrenza ? (
                          <div className="mt-1 text-[12.5px] text-ink-2">
                            Decorrenza: {decorrenza}
                          </div>
                        ) : null}
                        {salvo ? (
                          <div className="mt-0.5 text-[12.5px] text-ink-2">
                            Resta salvo: {salvo}
                          </div>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
                <div className="mt-2 text-[12px] leading-relaxed text-ink-2">
                  Trovata leggendo il testo dell'atto che la dispone, confermata da
                  due letture indipendenti. Non è stata verificata da un giurista e
                  non compare fra le abrogazioni accertate dell'archivio.
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {source.titoloNorma && (
          <p className="mb-5 max-w-[52ch] border-l-2 border-line-2 py-0.5 pl-3.5 text-[13.5px] leading-relaxed text-ink-2">
            {source.titoloNorma}
          </p>
        )}

        {source.rubrica && (
          <h2 className="mb-4 text-[16px] font-semibold tracking-[-0.015em] text-ink">
            {source.rubrica}
          </h2>
        )}

        <div className="select-text whitespace-pre-wrap font-editorial text-[17px] leading-[1.72] text-ink">
          {source.testo}
        </div>
      </div>

      {finestra ? (
        <div data-pezzo className="flex shrink-0 items-center justify-between gap-6 border-t border-line px-7 py-4">
          <p className="text-[12px] text-ink-2">
            Estratto dall'archivio · verificare sul Bollettino Ufficiale
          </p>
          {source.haDocumento && (
            <button
              onClick={() => window.open(urlDocumento(source), '_blank', 'noopener,noreferrer')}
              className="flex shrink-0 items-center gap-2 rounded-full bg-azzurro px-4 py-2 text-[13px] font-semibold text-canvas transition-colors duration-200 hover:bg-azzurro-scuro active:translate-y-px"
            >
              <FileText className="h-4 w-4" strokeWidth={1.75} />
              Apri il PDF completo
            </button>
          )}
        </div>
      ) : (
        <div data-pezzo className="shrink-0 border-t border-line px-5 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3">
          {source.haDocumento && (
            <button
              onClick={() => window.open(urlDocumento(source), '_blank', 'noopener,noreferrer')}
              className="mb-2 flex items-center gap-1.5 rounded-full border border-line-2 px-4 py-2 text-[13px] font-semibold text-ink transition-colors duration-200 hover:border-azzurro hover:bg-azzurro-3/40"
            >
              <FileText className="h-4 w-4" strokeWidth={1.75} />
              Apri PDF completo
            </button>
          )}
          <p className="text-[12px] text-ink-2">
            Estratto dall'archivio · verificare sul Bollettino Ufficiale
          </p>
        </div>
      )}
    </>
  );
};
