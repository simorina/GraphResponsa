import React, { useMemo, useState } from 'react';
import { Copy, Check, AlertTriangle } from 'lucide-react';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import type { Message, Fonte } from '../types';
import {
  inserisciCitazioniInline,
  rimuoviMarcatori,
  senzaMarcatoreAperto,
  trovaFonteDaDataset,
} from '../citazioni';
import { spiegaErrore } from '../errori';
import { ThinkingTrail } from './ThinkingTrail';
import { Avanzamento } from './Avanzamento';
import { Sigillo } from './Sigillo';
import { Riscontro } from './Riscontro';

interface MessageItemProps {
  message: Message;
  indice: number;
  domandaPrecedente: string;
  conversazione: string | null;
  /** `origine` e' il riferimento cliccato: la finestra della fonte nasce da li'. */
  onSelectSource: (source: Fonte, origine?: HTMLElement) => void;
}

export const MessageItem: React.FC<MessageItemProps> = ({
  message,
  indice,
  domandaPrecedente,
  conversazione,
  onSelectSource,
}) => {
  const [copiato, setCopiato] = useState(false);

  // L'HTML della risposta, ricalcolato solo quando cambiano testo o fonti.
  // React 19 riscrive l'innerHTML ogni volta che riceve un oggetto
  // dangerouslySetInnerHTML nuovo, anche con lo stesso testo: fino al
  // 10/12/2026 ogni tasto premuto nel riquadro della domanda rileggeva il
  // markdown di tutte le risposte, le ripassava a DOMPurify e ne ricreava i
  // nodi. Una selezione nella risposta si perdeva, e il riferimento appena
  // cliccato spariva dalla pagina prima che la finestra della fonte potesse
  // nascerne.
  const html = useMemo(() => {
    if (message.role === 'user' || !message.content) return null;
    // Mentre si scrive, un marcatore puo' essere a meta' ("{{cita:L-30-19"):
    // si tiene fuori finche' non e' chiuso, invece di mostrarlo come testo.
    const testo = message.isStreaming ? senzaMarcatoreAperto(message.content) : message.content;
    return {
      __html: DOMPurify.sanitize(
        marked.parse(inserisciCitazioniInline(testo, message.fonti ?? [])) as string,
      ),
    };
  }, [message.role, message.content, message.isStreaming, message.fonti]);

  const copia = async () => {
    try {
      await navigator.clipboard.writeText(rimuoviMarcatori(message.content));
      setCopiato(true);
      setTimeout(() => setCopiato(false), 1800);
    } catch {
      /* clipboard negata: nessun riscontro, nessun crash */
    }
  };

  if (message.role === 'user') {
    return (
      <div className="flex justify-end py-3">
        <div className="bolla-domanda max-w-[85%] select-text whitespace-pre-wrap rounded-[22px] bg-raise px-4 py-2.5 text-[16px] leading-[1.5] text-ink md:rounded-3xl md:rounded-br-lg md:border md:border-line md:text-[15px] md:leading-relaxed">
          {message.content}
        </div>
      </div>
    );
  }

  const fonti = message.fonti ?? [];

  // Il server manda l'eccezione grezza: qui diventa una frase che dice cosa e'
  // successo e cosa fare, e il grezzo resta sotto "Dettaglio tecnico".
  const errore = message.error ? spiegaErrore(message.error) : null;

  const gestisciClickCitazione = (e: React.MouseEvent<HTMLDivElement>) => {
    const bottone = (e.target as HTMLElement).closest('.cita-inline') as HTMLElement | null;
    if (!bottone) return;
    const trovata = trovaFonteDaDataset(bottone.dataset, fonti);
    if (trovata) onSelectSource(trovata, bottone);
  };

  return (
    <div className="group/msg flex items-start gap-0 py-3 md:gap-4">
      <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line-2 bg-canvas shadow-[0_1px_2px_rgba(12,27,38,0.06)] max-md:hidden">
        <Sigillo className="h-[17px] w-[17px]" />
      </div>

      <div className="min-w-0 flex-1">
        {/* Durante l'attesa lo stato dal vivo; consegnata la risposta, il
            percorso si chiude e resta a disposizione di chi vuole verificarlo. */}
        {message.isStreaming && !message.content ? (
          <Avanzamento thoughts={message.thoughts ?? []} inizio={message.timestamp} />
        ) : message.thoughts && message.thoughts.length > 0 ? (
          <ThinkingTrail thoughts={message.thoughts} durata={message.durata} />
        ) : null}

        {/* La risposta la scrive il modello, e il modello si puo' convincere a
            scrivere HTML: un <img onerror=...> arrivato fin qui girerebbe nella
            pagina, che in localStorage tiene il token di accesso. DOMPurify
            toglie script, gestori di eventi e link javascript:, e lascia il
            resto com'era: il markdown e i bottoni delle citazioni, che usano
            solo class, title e data-*, ammessi di suo. */}
        {html ? (
          <div
            className="prose-legal select-text"
            onClick={gestisciClickCitazione}
            dangerouslySetInnerHTML={html}
          />
        ) : null}

        {/* Il testo cresce: un battito in coda dice che non e' ancora finito. */}
        {message.isStreaming && message.content ? (
          <span className="battito ml-0.5 mt-1 block" aria-label="La risposta si sta scrivendo" />
        ) : null}

        {/* Il rosso, in questo sito, significa guasto. Un filtro che ha fatto
            il suo lavoro e una consultazione troppo lunga non sono guasti: si
            dicono in dorato, come le altre segnalazioni. */}
        {errore && (
          <div
            role="alert"
            className={`mt-4 flex items-start gap-2.5 rounded-xl border px-3.5 py-3 ${
              errore.tono === 'avviso' ? 'border-dorato/60 bg-raise' : 'border-rosso/40 bg-rosso-2'
            }`}
          >
            <AlertTriangle
              className={`mt-0.5 h-4 w-4 shrink-0 ${
                errore.tono === 'avviso' ? 'text-dorato' : 'text-rosso'
              }`}
              strokeWidth={1.75}
            />
            <div className="min-w-0">
              <div
                className={`mb-0.5 text-[13px] font-semibold ${
                  errore.tono === 'avviso' ? 'text-dorato' : 'text-rosso'
                }`}
              >
                {errore.titolo}
              </div>
              <p className="break-words text-[13px] leading-relaxed text-ink">
                {errore.testo}
              </p>
              {/* Il messaggio vero del server resta a un clic: senza, un errore
                  che nessuna regola riconosce diventa impossibile da indagare. */}
              {errore.tecnico && (
                <details className="mt-2">
                  <summary className="cursor-pointer select-none text-[12px] text-ink-3 transition-colors duration-200 hover:text-ink">
                    Dettaglio tecnico
                  </summary>
                  <p className="mt-1.5 select-text break-words font-mono text-[11.5px] leading-relaxed text-ink-3">
                    {errore.tecnico}
                  </p>
                </details>
              )}
            </div>
          </div>
        )}

        {!message.isStreaming && message.content && (
          <div className="mt-3 flex flex-col items-start gap-1 max-md:-ml-2.5 max-md:mt-1">
            <div className="flex items-center gap-1">
            <button
              onClick={copia}
              aria-label={copiato ? 'Copiato' : 'Copia la risposta'}
              className="flex items-center gap-1.5 rounded-lg px-2 py-1 text-[12.5px] text-ink-3 transition-all duration-200 hover:bg-panel hover:text-ink active:translate-y-px max-md:h-11 max-md:w-11 max-md:justify-center max-md:p-0"
            >
              {copiato ? (
                <>
                  <Check className="h-3.5 w-3.5 text-azzurro max-md:h-[18px] max-md:w-[18px]" strokeWidth={1.75} />
                  <span className="text-azzurro max-md:sr-only">Copiato</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 max-md:h-[18px] max-md:w-[18px]" strokeWidth={1.75} />
                  <span className="max-md:sr-only">Copia</span>
                </>
              )}
            </button>

            <Riscontro
              conversazione={conversazione}
              indiceMessaggio={indice}
              domanda={domandaPrecedente}
              risposta={message.content}
              fonti={fonti}
            />
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
