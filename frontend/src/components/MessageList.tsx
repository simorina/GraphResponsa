import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowDown } from 'lucide-react';
import type { Message, Fonte } from '../types';
import { MessageItem } from './MessageItem';
import { EmptyState } from './EmptyState';
import { inVoloOra } from '../volo';

interface MessageListProps {
  messages: Message[];
  onSelectPrompt: (prompt: string) => void;
  onSelectSource: (source: Fonte, origine?: HTMLElement) => void;
  loading: boolean;
  conversazione: string | null;
  /** Il nome di chi consulta, per il saluto della pagina vuota. */
  nomeUtente?: string | null;
  /** Cresce a ogni consultazione aperta o cominciata. */
  vista: number;
  /** Una consultazione dello storico si sta scaricando. */
  attesa?: boolean;
}

type PropsVista = Pick<
  MessageListProps,
  'messages' | 'onSelectPrompt' | 'onSelectSource' | 'conversazione' | 'nomeUtente'
>;

/**
 * Una consultazione sullo schermo, da quando si apre a quando se ne apre
 * un'altra: si rimonta a ogni cambio, con la vista come chiave.
 *
 * Rimontare serve anche a non portarsi dietro niente. I messaggi hanno come
 * chiave la posizione, e prima, passando a un'altra consultazione, la
 * risposta nella stessa posizione ereditava lo stato di quella di prima: il
 * "Copiato", il giudizio gia' dato.
 *
 * I messaggi presenti all'apertura entrano tutti insieme con la vista; quelli
 * arrivati dopo salgono uno per uno. La pagina vuota ha la sua entrata.
 */
const Vista: React.FC<PropsVista> = ({
  messages,
  onSelectPrompt,
  onSelectSource,
  conversazione,
  nomeUtente,
}) => {
  const [presenti] = useState(messages.length);
  // Le domande arrivate in volo dalla pagina vuota (vedi volo.ts): il volo e'
  // gia' la loro entrata. La scelta si ricorda, perche' la classe aggiunta a
  // un rendering successivo farebbe partire l'animazione in ritardo.
  const volate = useRef<Set<number>>(new Set());
  if (messages.length === 0) {
    return <EmptyState onSelectPrompt={onSelectPrompt} nomeUtente={nomeUtente} />;
  }
  return (
    <div className={`space-y-3 ${presenti > 0 ? 'vista-in' : ''}`}>
      {messages.map((msg, index) => {
        if (index >= presenti && msg.role === 'user' && inVoloOra()) volate.current.add(index);
        return (
          <div
            key={index}
            className={
              index >= presenti && !volate.current.has(index)
                ? `messaggio-in ${msg.role === 'assistant' ? 'risposta' : ''}`
                : undefined
            }
          >
            <MessageItem
              message={msg}
              indice={index}
              domandaPrecedente={messages[index - 1]?.content ?? ''}
              conversazione={conversazione}
              onSelectSource={onSelectSource}
            />
          </div>
        );
      })}
    </div>
  );
};

/**
 * Quanto si puo' stare staccati dal fondo continuando a considerarsi "in
 * fondo". Un margine serve: mentre la risposta cresce, il fondo si sposta di
 * qualche pixel per conto suo.
 */
const A_FONDO = 130;

export const MessageList: React.FC<MessageListProps> = ({
  messages,
  onSelectPrompt,
  onSelectSource,
  loading,
  conversazione,
  nomeUtente,
  vista,
  attesa = false,
}) => {
  const scatolaRef = useRef<HTMLDivElement>(null);
  const [aFondo, setAFondo] = useState(true);
  const vuoto = messages.length === 0;

  /**
   * Una consultazione appena aperta si mostra gia' in fondo, una nuova
   * dall'inizio, prima che il browser disegni. Prima si restava alla
   * posizione della consultazione di prima: lo scorrimento morbido partiva
   * da un punto a caso, oppure non partiva affatto se li' si era risaliti.
   */
  useLayoutEffect(() => {
    const el = scatolaRef.current;
    if (!el) return;
    el.scrollTop = vuoto ? 0 : el.scrollHeight;
    setAFondo(true);
    // Solo al cambio di vista: dentro una consultazione decide l'effetto
    // qui sotto, che segue l'occhio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [vista]);

  /**
   * In fondo davvero, compreso il vuoto lasciato per l'area di scrittura.
   * Prima si scorreva fino a un'ancora messa prima di quel vuoto: l'ultima
   * riga si fermava sul bordo dell'area che scorre, cioe' sotto il riquadro
   * della domanda, e sul desktop la fine della risposta restava coperta per
   * un centinaio di pixel, anche mentre si scriveva.
   */
  const scendi = useCallback((liscio = true) => {
    const el = scatolaRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: liscio ? 'smooth' : 'auto' });
  }, []);

  // Si guarda dove sta l'occhio, non dove sta il testo. Il listener e'
  // passivo: dichiarare che non si chiama preventDefault lascia al browser lo
  // scorrimento sul filo del dito, senza aspettare noi.
  //
  // Lontano dal fondo si esce solo risalendo. Mentre la risposta si scrive il
  // testo cresce ogni pochi centesimi di secondo: fra la discesa automatica e
  // l'evento di scorrimento ne arriva un altro pezzo, la distanza dal fondo
  // torna grande, e chi non aveva toccato nulla risultava "risalito" - la
  // pagina smetteva di seguire il testo a meta' risposta.
  useEffect(() => {
    const el = scatolaRef.current;
    if (!el) return;
    let primaDi = el.scrollTop;
    const guarda = () => {
      const distanza = el.scrollHeight - el.scrollTop - el.clientHeight;
      const risalito = el.scrollTop < primaDi - 1;
      primaDi = el.scrollTop;
      if (distanza < A_FONDO) setAFondo(true);
      else if (risalito) setAFondo(false);
    };
    guarda();
    el.addEventListener('scroll', guarda, { passive: true });
    return () => el.removeEventListener('scroll', guarda);
  }, [vuoto]);

  /**
   * Si scende da soli solo se l'occhio era gia' in fondo.
   *
   * Prima si scendeva a ogni evento, sempre. Su telefono era la cosa peggiore
   * dell'interfaccia: mentre la risposta si scriveva, chi tornava indietro a
   * rileggere un comma veniva strappato in fondo dopo un istante, e non c'era
   * modo di leggere fino alla fine. L'eccezione e' la domanda appena inviata:
   * quella va vista, e chi l'ha scritta si aspetta di finire in fondo.
   */
  useEffect(() => {
    if (vuoto) return;
    const ultimo = messages[messages.length - 1];
    const miaDomanda = ultimo?.role === 'user';
    // Mentre la risposta si scrive arriva un pezzo ogni pochi centesimi di
    // secondo: uno scorrimento morbido a ogni pezzo ripartirebbe di continuo e
    // resterebbe indietro. Si segue il testo con il salto secco.
    const scrive = ultimo?.role === 'assistant' && ultimo.isStreaming && !!ultimo.content;
    if (miaDomanda || aFondo) scendi(!miaDomanda && !scrive);
    // `aFondo` di proposito NON e' fra le dipendenze: deve decidere al momento
    // dell'evento, non far scattare una discesa quando cambia da solo.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages, loading, vuoto, scendi]);

  /**
   * Quando la tastiera sale, la finestra si accorcia sotto ai piedi della
   * lista: l'ultimo messaggio finisce dietro ai tasti, e chi scrive perde di
   * vista proprio la riga a cui sta rispondendo. `interactive-widget` nel
   * viewport fa accorciare la pagina invece di farla scorrere sotto, ma non
   * riporta nessuno in fondo: quello tocca a noi, e solo se in fondo ci si
   * era. Il salto e' secco, non liscio: la tastiera e' gia' un movimento, e
   * due movimenti insieme si leggono come uno scatto.
   */
  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv || vuoto) return;
    const risali = () => {
      const el = scatolaRef.current;
      if (!el) return;
      if (el.scrollHeight - el.scrollTop - el.clientHeight < A_FONDO) scendi(false);
    };
    vv.addEventListener('resize', risali);
    return () => vv.removeEventListener('resize', risali);
  }, [vuoto, scendi]);

  return (
    <div className="relative min-h-0 flex-1">
      {/* Lo spazio della barra di scorrimento e' sempre riservato, e da
          entrambi i lati. Dove la barra occupa posto (Windows, col mouse),
          passando da una consultazione corta a una lunga la colonna si
          spostava di lato di mezza barra; riservandolo da un lato solo
          sarebbe rimasta spostata rispetto all'area di scrittura, che e'
          centrata sulla pagina. */}
      <div
        ref={scatolaRef}
        className="colonna-messaggi h-full overflow-y-auto overscroll-contain pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] [scrollbar-gutter:stable_both-edges] md:px-6"
      >
        {/* Il vuoto dal fondo e' l'altezza vera dell'area di scrittura, che la
            pubblica lei (--altezza-compositore): un valore fisso andava bene
            per un segnaposto su una riga e troppo poco per uno su due, e
            l'ultima riga della risposta finiva sotto il riquadro. Sul
            desktop resta il valore di prima. A pagina vuota la colonna occupa
            tutta l'altezza: sul telefono il saluto sta in mezzo e le pillole
            appoggiate sopra l'area di scrittura, sul desktop l'indice delle
            domande d'esempio sta sopra il riquadro, fuori dalla sfumatura
            che lo precede (i 3rem in piu').
            Mentre arriva una consultazione dallo storico, quella di prima si
            fa da parte; il ritardo evita il lampo quando arriva subito. */}
        <div
          className={`transition-opacity duration-200 ease-out ${
            attesa ? 'opacity-45 delay-[120ms]' : ''
          } ${
            vuoto
              ? 'mx-auto flex min-h-full max-w-3xl flex-col pb-[calc(var(--altezza-compositore,8rem)+0.75rem)] pt-4 md:pb-[calc(var(--altezza-compositore,10rem)+3rem)] md:pt-10'
              : 'mx-auto max-w-3xl pb-[calc(var(--altezza-compositore,14rem)+1.5rem)] pt-4 md:pb-44'
          }`}
        >
          <Vista
            key={vista}
            messages={messages}
            onSelectPrompt={onSelectPrompt}
            onSelectSource={onSelectSource}
            conversazione={conversazione}
            nomeUtente={nomeUtente}
          />
        </div>
      </div>

      {/* Il ritorno in fondo, solo quando si e' risaliti. Appoggiato sopra
          l'area di scrittura, qualunque altezza abbia: prima stava a 7,5rem
          fissi dal fondo, e quando il segnaposto andava su due righe la
          pillola finiva sopra il riquadro, coprendo il testo. Sul telefono e'
          un cerchio con la freccia, come nell'app di Claude; sul desktop
          resta la pillola con la scritta. */}
      {!vuoto && !aFondo && (
        <button
          onClick={() => scendi()}
          className="frase-in absolute bottom-[calc(var(--altezza-compositore,8rem)+0.75rem)] left-1/2 z-20 flex h-10 w-10 -translate-x-1/2 items-center justify-center gap-1.5 rounded-full border border-line-2 bg-foglio text-[13px] font-medium text-ink shadow-[0_10px_28px_-12px_rgba(12,27,38,0.4)] transition-transform duration-200 active:scale-[0.96] md:w-auto md:px-4"
          aria-label="Torna in fondo alla conversazione"
        >
          <ArrowDown className="h-4 w-4" strokeWidth={2} />
          <span className="max-md:sr-only">{loading ? 'Sta rispondendo' : 'Torna in fondo'}</span>
        </button>
      )}
    </div>
  );
};
