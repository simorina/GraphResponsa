import { Suspense, use, useState, useEffect, useCallback, useRef } from 'react';
import type { ReactPromise } from 'react';
import { autenticato, configurato, token } from './auth/cognito';
import { Sidebar } from './components/Sidebar';
import { MessageList } from './components/MessageList';
import { InputBar } from './components/InputBar';
import { SourceDrawer } from './components/SourceDrawer';
import { useChat } from './hooks/useChat';
import { useChiusuraIndietro, useSchermoStretto } from './hooks/useMobile';
import { mostraTema, temaSalvato } from './tema';
import { passaggio } from './passaggio';
import { useConversazioni, caricaConversazione, precaricaConversazione } from './hooks/useConversazioni';
import { Sigillo } from './components/Sigillo';
import { IconaPannello, IconaPenna } from './components/Icone';
import type { Fonte } from './types';

type Sessione = 'verifica' | 'dentro' | 'fuori';

/**
 * Presentazione e accesso sono pezzi a parte, con la libreria del movimento
 * che serve solo a loro: chi e' gia' dentro non li scarica. Chi non ha una
 * sessione salvata vedra' di sicuro l'una e forse l'altro, e i due pezzi
 * partono subito, mentre si controlla la sessione.
 *
 * Non React.lazy: la promessa porta il suo stato (status, value), e use() la
 * legge. Arrivato il pezzo, la pagina si disegna nello stesso giro, senza
 * passare dall'attesa: il passaggio fra le due pagine (passaggio.ts) fotografa
 * la pagina d'arrivo subito dopo averla disegnata, e fotograferebbe l'attesa.
 */
function segnata<T>(p: Promise<T>): ReactPromise<T> {
  const s = p as unknown as { status: string; value?: T; reason?: unknown };
  s.status = 'pending';
  p.then((v) => { s.status = 'fulfilled'; s.value = v; }, (e) => { s.status = 'rejected'; s.reason = e; });
  return p as unknown as ReactPromise<T>;
}
let pezzoPresentazione: ReactPromise<typeof import('./components/Presentazione')> | null = null;
let pezzoAccesso: ReactPromise<typeof import('./components/Accesso')> | null = null;
const caricaPresentazione = () => (pezzoPresentazione ??= segnata(import('./components/Presentazione')));
const caricaAccesso = () => (pezzoAccesso ??= segnata(import('./components/Accesso')));
if (configurato() && !autenticato()) {
  void caricaPresentazione();
  void caricaAccesso();
}

const Presentazione = (props: { onAccedi: () => void }) => {
  const { Presentazione: Pagina } = use(caricaPresentazione());
  return <Pagina {...props} />;
};
const Accesso = (props: { onEntrato: () => void }) => {
  const { Accesso: Pagina } = use(caricaAccesso());
  return <Pagina {...props} />;
};

/** L'attesa col sigillo: mentre si controlla la sessione, o arriva la presentazione. */
const Attesa = () => (
  <div className="flex min-h-[100dvh] flex-col items-center justify-center gap-5 bg-canvas">
    <Sigillo className="h-9 w-9" animato />
    <div className="skeleton h-[5px] w-24 rounded-full" />
  </div>
);

// Il segno che in questa sessione del browser l'accesso e' gia' stato chiesto.
const ACCESSO_CHIESTO = 'gr_accesso_chiesto';

/**
 * Presentazione o accesso, per chi non e' dentro. L'accesso ha un indirizzo
 * suo (#accesso): il tasto indietro del browser riporta alla presentazione, e
 * un link all'accesso si puo' mandare a chi ha gia' le credenziali.
 */
const INDIRIZZO_ACCESSO = '#accesso';

function useAccessoAperto(): [boolean, (aperto: boolean) => void] {
  const [aperto, setAperto] = useState(() => window.location.hash === INDIRIZZO_ACCESSO);
  // Il valore di adesso, fuori dal ciclo di React: l'ascolto dell'indirizzo
  // deve sapere se la pagina e' gia' quella giusta, anche nel giro in cui
  // "Accedi" l'ha appena cambiata.
  const ora = useRef(aperto);
  const imposta = useCallback((v: boolean) => {
    ora.current = v;
    setAperto(v);
  }, []);

  // Il passaggio parte quando il pezzo della pagina d'arrivo c'e': se mancasse,
  // la foto d'arrivo sarebbe l'attesa. Se non arriva, si cambia senza.
  const passaA = useCallback((v: boolean, cambia: () => void) => {
    (v ? caricaAccesso() : caricaPresentazione()).then(() => passaggio(cambia), cambia);
  }, []);

  useEffect(() => {
    // Il tasto indietro e il marchio dell'accesso (href="#") cambiano solo
    // l'indirizzo: la pagina la cambia questo ascolto.
    const segui = () => {
      const v = window.location.hash === INDIRIZZO_ACCESSO;
      if (v !== ora.current) passaA(v, () => imposta(v));
    };
    window.addEventListener('hashchange', segui);
    return () => window.removeEventListener('hashchange', segui);
  }, [imposta, passaA]);

  const apri = useCallback((si: boolean) => {
    if (si) {
      passaA(true, () => {
        window.location.hash = INDIRIZZO_ACCESSO;
        imposta(true);
        // Subito, non con lo scorrimento morbido della pagina: la foto d'arrivo
        // va presa dall'alto.
        window.scrollTo({ top: 0, behavior: 'instant' });
      });
    } else {
      history.replaceState(null, '', window.location.pathname + window.location.search);
      imposta(false);
    }
  }, [imposta, passaA]);
  return [aperto, apri];
}

export function App() {
  const stretto = useSchermoStretto();
  // Su telefono la barra laterale copre la chat: si parte chiusi, e la si apre
  // quando serve. Prima si partiva aperti ovunque, e la prima cosa da fare
  // entrando da telefono era chiuderla.
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth >= 768);
  // La fonte aperta e il riferimento cliccato, da cui la finestra nasce.
  const [fonteAperta, setFonteAperta] =
    useState<{ fonte: Fonte; origine: HTMLElement | null } | null>(null);
  // Cresce a ogni consultazione aperta o cominciata: la lista dei messaggi si
  // rimonta ed entra (vedi MessageList).
  const [vista, setVista] = useState(0);
  // La consultazione dello storico che si sta scaricando: la barra la segna
  // gia' come aperta, e la pagina di prima si fa da parte.
  const [inApertura, setInApertura] = useState<string | null>(null);
  // Conta solo l'ultima apertura chiesta. Senza, con due clic in fila
  // compariva la consultazione arrivata per ultima dal server, non quella
  // scelta per ultima; e una lenta ad arrivare poteva prendere il posto di
  // una nuova appena cominciata.
  const ultimaRichiesta = useRef(0);
  const [sessione, setSessione] = useState<Sessione>('verifica');
  const [accessoAperto, apriAccesso] = useAccessoAperto();
  // Le nuove consultazioni partite dalla testata: fanno ripartire la penna.
  const [battute, setBattute] = useState(0);

  const { stato: storico, ricarica } = useConversazioni();

  const {
    apriConversazione,
    conversazione,
    messages,
    input,
    setInput,
    loading,
    sessionTitle,
    sendMessage,
    resetChat,
    stopGeneration,
  } = useChat();

  // Al caricamento si guarda solo se esiste gia' una sessione valida:
  // non c'e' nessun giro di ritorno da gestire, l'accesso avviene qui dentro.
  //
  // In sviluppo il cancello si vede comunque, una volta per sessione del
  // browser: altrimenti la sessione salvata viene rinnovata in silenzio e non
  // si prova mai il percorso d'accesso, che e' il primo che un utente
  // incontra. I ricaricamenti successivi non richiedono di nuovo le
  // credenziali, perche' sviluppare ricaricando ogni due minuti sarebbe una
  // tortura.
  useEffect(() => {
    let vivo = true;
    (async () => {
      if (!configurato()) {          // sviluppo senza Cognito: nessuna identita'
        if (vivo) setSessione('dentro');
        return;
      }
      if (import.meta.env.DEV && !sessionStorage.getItem(ACCESSO_CHIESTO)) {
        if (vivo) setSessione('fuori');
        return;
      }
      const t = await token();       // rinnova se sta per scadere
      // Senza rete il rinnovo non riesce ma la sessione resta salvata: si
      // entra lo stesso, e le richieste ripartono quando la rete torna.
      // Mostrare l'accesso sarebbe falso - si e' gia' dentro - e inutile,
      // perche' senza rete non si accede comunque.
      if (vivo) setSessione(t || autenticato() ? 'dentro' : 'fuori');
    })();
    return () => {
      vivo = false;
    };
  }, []);

  // La pagina d'accesso e' sempre chiara; dentro l'app vale il tema scelto.
  // Serve anche qui e non solo in index.html: la sessione salvata puo'
  // rivelarsi scaduta (rinnovo rifiutato) e si finisce sull'accesso dopo che
  // lo scuro era gia' stato messo.
  useEffect(() => {
    if (sessione === 'fuori') mostraTema('chiaro');
    else if (sessione === 'dentro') mostraTema(temaSalvato());
  }, [sessione]);

  // Lo storico si rilegge quando una consultazione finisce: e' l'unico momento
  // in cui puo' essere cambiato. Un aggiornamento a intervalli sarebbe traffico
  // per niente.
  useEffect(() => {
    if (sessione === 'dentro' && !loading) ricarica();
  }, [sessione, loading, ricarica]);

  const apri = useCallback(async (id: string) => {
    // Sul telefono il cassetto si chiude al tocco, non a consultazione
    // arrivata: il gesto ha subito una risposta, e la consultazione arriva
    // mentre il cassetto esce.
    if (stretto) setSidebarOpen(false);
    // Quella gia' sullo schermo non si ricarica: rimontarla la faceva solo
    // lampeggiare.
    if (id === conversazione && messages.length > 0) return;
    const mia = ++ultimaRichiesta.current;
    setInApertura(id);
    try {
      const messaggi = await caricaConversazione(id);
      if (mia !== ultimaRichiesta.current) return;
      apriConversazione(id, messaggi);
      setVista((v) => v + 1);
    } catch {
      /* una consultazione non ricostruibile non deve rompere la pagina */
    } finally {
      if (mia === ultimaRichiesta.current) setInApertura(null);
    }
  }, [apriConversazione, stretto, conversazione, messages.length]);

  // Al passaggio sulla voce dello storico la consultazione si scarica in
  // anticipo (vedi precaricaConversazione); quella aperta no.
  const precarica = useCallback((id: string) => {
    if (id !== conversazione) precaricaConversazione(id);
  }, [conversazione]);

  const chiudiSidebarSuMobile = useCallback(() => {
    if (stretto) setSidebarOpen(false);
  }, [stretto]);

  const ricomincia = useCallback(() => {
    ultimaRichiesta.current++; // un'apertura ancora in viaggio non deve arrivare
    setInApertura(null);
    resetChat();
    setVista((v) => v + 1);
  }, [resetChat]);

  // Sul telefono la nuova consultazione chiude anche il cassetto, come
  // l'apertura di una vecchia: prima il cassetto restava aperto sopra la
  // pagina vuota, e andava chiuso a mano per cominciare a scrivere.
  const nuovaConsultazione = useCallback(() => {
    ricomincia();
    chiudiSidebarSuMobile();
  }, [ricomincia, chiudiSidebarSuMobile]);

  // Il tasto indietro chiude il pannello che copre la chat, e solo quando la
  // copre davvero: da tablet in su sta accanto e non c'e' nulla da chiudere.
  useChiusuraIndietro(stretto && sidebarOpen, chiudiSidebarSuMobile);

  if (sessione === 'verifica') return <Attesa />;

  if (sessione === 'fuori') {
    if (!accessoAperto) {
      return (
        <Suspense fallback={<Attesa />}>
          <Presentazione onAccedi={() => apriAccesso(true)} />
        </Suspense>
      );
    }
    return (
      <Suspense fallback={<Attesa />}>
        <Accesso
          onEntrato={() => {
            sessionStorage.setItem(ACCESSO_CHIESTO, '1');
            // Dentro l'app l'indirizzo torna pulito: #accesso non vuol dire
            // piu' nulla, e ricaricando si resterebbe comunque dentro.
            apriAccesso(false);
            setSessione('dentro');
          }}
        />
      </Suspense>
    );
  }

  return (
    <div className="flex h-[100dvh] w-full overflow-hidden bg-canvas">
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen((v) => !v)}
        onNewChat={nuovaConsultazione}
        conversazioneAperta={conversazione || null}
        inApertura={inApertura}
        onApri={apri}
        onPrecarica={precarica}
        voci={storico.fase === 'pronto' ? storico.voci : []}
        consumi={storico.fase === 'pronto' ? storico.consumi : null}
        utente={storico.fase === 'pronto' ? storico.utente : null}
        caricando={storico.fase === 'attesa'}
      />

      {/* Il velo resta montato e sfuma nei due sensi, coi tempi del
          cassetto: smontato alla chiusura spariva di colpo mentre il
          cassetto stava ancora uscendo. Chiuso e' `invisible`, quindi non
          prende ne' clic ne' fuoco; `visibility` passa a nascosto solo alla
          fine della dissolvenza. */}
      <button
        aria-label="Chiudi il menu"
        onClick={() => setSidebarOpen(false)}
        className={`fixed inset-0 z-30 bg-velo/40 transition-[opacity,visibility] ease-cassetto md:hidden ${
          sidebarOpen ? 'visible opacity-100 duration-[460ms]' : 'invisible opacity-0 duration-[340ms]'
        }`}
      />

      <main className="relative flex h-full min-w-0 flex-1 flex-col">
        {/* Sul telefono, come nell'app di Claude: il menu a sinistra, al
            centro di cosa si sta parlando (il nome, a pagina vuota), a destra
            la nuova consultazione. Niente filetto: la testata sta fuori
            dall'area che scorre, e non c'e' niente da separare. I bordi di
            sicurezza valgono anche di lato: col telefono in orizzontale il
            notch sta a sinistra e si mangerebbe il primo pulsante. */}
        <header className="sticky top-0 z-20 grid h-14 shrink-0 grid-cols-[2.75rem_minmax(0,1fr)_2.75rem] items-center gap-2 bg-canvas pl-[max(1rem,env(safe-area-inset-left))] pr-[max(1rem,env(safe-area-inset-right))] md:flex md:justify-between md:gap-0 md:border-b md:border-line md:bg-canvas/85 md:px-6 md:backdrop-blur-md">
          <div className="flex min-w-0 items-center gap-3">
            {/* I comandi della testata, a sinistra: il pannello e, sul
                desktop, la penna.

                Il pannello. A barra aperta, sul desktop, il comando per
                chiuderla sta gia' nella barra stessa: qui ne compariva un
                secondo identico, a un palmo dal primo. Come in Claude, la
                testata lo mostra solo a barra chiusa, per riaprirla. Sul
                telefono resta sempre: la barra copre la pagina, e da chiusa
                questo e' l'unico modo di aprirla.
                Sul desktop non sparisce di colpo: il suo posto si stringe coi
                tempi della barra, e la penna e il titolo accanto scivolano
                invece di saltare. Il pulsante sfuma mentre la barra arriva e
                torna quando se n'e' andata (l'attesa sta in index.css). Il
                margine negativo a destra assorbe lo spazio fra il pannello e
                la penna, che altrimenti resterebbe vuoto.

                La penna, sul desktop, c'e' sempre, a barra chiusa e aperta:
                la nuova consultazione sta accanto al titolo, nello stesso
                punto della testata, qualunque cosa faccia la barra. A barra
                aperta il comando c'e' anche nella barra, ed e' voluto: e'
                stato chiesto l'08/12/2026, dopo una prima versione che la
                mostrava solo a barra chiusa. Prima di quel giorno a barra
                chiusa non c'era, e una nuova consultazione voleva due clic,
                tre per richiudere la barra. Sul telefono la penna sta a
                destra (piu' sotto), come nell'app di Claude. */}
            <div className="-ml-1.5 flex shrink-0 items-center md:gap-1">
              <div
                className={`ritorno-pannello flex shrink-0 transition-[width,margin] ease-cassetto md:overflow-hidden ${
                  sidebarOpen
                    ? 'md:-mr-1 md:w-0 md:duration-[460ms]'
                    : 'md:mr-0 md:w-9 md:duration-[340ms]'
                }`}
              >
                <button
                  onClick={() => setSidebarOpen((v) => !v)}
                  data-azione={sidebarOpen ? 'chiudi' : 'apri'}
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ink-2 ease-out hover:bg-panel hover:text-ink active:translate-y-px sm:h-9 sm:w-9 ${
                    sidebarOpen
                      ? 'duration-200 md:invisible md:scale-75 md:opacity-0 md:duration-150'
                      : 'duration-200 md:duration-300 md:[--attesa:140ms]'
                  }`}
                  title={sidebarOpen ? 'Nascondi il pannello' : 'Mostra il pannello'}
                  aria-label={sidebarOpen ? 'Nascondi il pannello' : 'Mostra il pannello'}
                >
                  <IconaPannello className="h-[18px] w-[18px]" />
                </button>
              </div>
              <button
                onClick={() => {
                  setBattute((n) => n + 1);
                  ricomincia();
                }}
                className="nuova hidden h-9 w-9 shrink-0 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-panel hover:text-ink active:translate-y-px md:flex"
                title="Nuova consultazione"
                aria-label="Nuova consultazione"
              >
                <IconaPenna battute={battute} className="h-[18px] w-[18px]" />
              </button>
            </div>

            {/* Su schermo largo, di cosa si sta parlando: con piu' consultazioni
                aperte nella giornata, e' la prima cosa che si cerca. Cambia
                insieme alla pagina, con la chiave della vista. */}
            {messages.length > 0 && (
              <span key={vista} className="frase-in hidden min-w-0 truncate text-[14.5px] font-semibold tracking-[-0.015em] text-ink md:block" title={sessionTitle}>
                {sessionTitle}
              </span>
            )}

          </div>

          <div className="flex min-w-0 items-center justify-center gap-2 md:hidden">
            {messages.length > 0 ? (
              <span key={`titolo-${vista}`} className="frase-in truncate text-[15px] font-semibold tracking-[-0.01em] text-ink" title={sessionTitle}>
                {sessionTitle}
              </span>
            ) : (
              <span key={`nome-${vista}`} className="frase-in flex items-center gap-2">
                <Sigillo className="h-[18px] w-[18px]" />
                <span className="text-[15.5px] font-semibold tracking-[-0.015em] text-ink">
                  Responsa
                </span>
              </span>
            )}
          </div>

          <button
            onClick={() => {
              setBattute((n) => n + 1);
              ricomincia();
            }}
            className="nuova -mr-1.5 flex h-11 w-11 items-center justify-center justify-self-end rounded-lg text-ink-2 transition-colors duration-200 hover:bg-panel hover:text-ink active:translate-y-px md:hidden"
            title="Nuova consultazione"
            aria-label="Nuova consultazione"
          >
            <IconaPenna battute={battute} className="h-[18px] w-[18px]" />
          </button>
        </header>

        <MessageList
          messages={messages}
          onSelectPrompt={(p) => {
            chiudiSidebarSuMobile();
            sendMessage(p);
          }}
          onSelectSource={(fonte, origine) => setFonteAperta({ fonte, origine: origine ?? null })}
          loading={loading}
          conversazione={conversazione || null}
          nomeUtente={storico.fase === 'pronto' ? storico.utente?.nome ?? null : null}
          vista={vista}
          attesa={inApertura !== null}
        />

        <InputBar
          input={input}
          onChange={setInput}
          onSubmit={() => sendMessage()}
          onStop={stopGeneration}
          loading={loading}
        />
      </main>

      <SourceDrawer
        source={fonteAperta?.fonte ?? null}
        origine={fonteAperta?.origine ?? null}
        onClose={() => setFonteAperta(null)}
      />
    </div>
  );
}

export default App;
