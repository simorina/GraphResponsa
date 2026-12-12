import React, { useEffect, useRef, useState } from 'react';
import { LogOut, ArrowUpRight, ChevronUp, Moon, Sun } from 'lucide-react';
import { useTema } from '../tema';
import type { VoceConversazione, Consumi, Profilo } from '../hooks/useConversazioni';
import { Sigillo } from './Sigillo';
import { IconaPannello, IconaPenna, IconaPiu } from './Icone';
import { esci } from '../auth/cognito';

/**
 * Quanto manca, in forma breve: "3g 4h", "4h 12m", "38m".
 *
 * Un istante gia' passato non e' un errore: il contatore si azzera al primo
 * messaggio dopo la mezzanotte, non alla mezzanotte esatta, e fra i due
 * momenti la pagina mostrerebbe un tempo negativo.
 */
function mancante(iso: string, adesso: number): string {
  const ms = new Date(iso).getTime() - adesso;
  if (!isFinite(ms) || ms <= 0) return 'a momenti';
  const minuti = Math.floor(ms / 60_000);
  const giorni = Math.floor(minuti / 1440);
  const ore = Math.floor((minuti % 1440) / 60);
  if (giorni > 0) return `${giorni}g ${ore}h`;
  if (ore > 0) return `${ore}h ${minuti % 60}m`;
  return `${minuti}m`;
}

/** Una delle due barre di consumo: nome e valore in alto, la barra, e sotto
 *  quando riparte.
 *
 *  Il valore lo decide chi la usa perche' le due barre misurano cose diverse:
 *  i messaggi si contano ("12/50", e sapere che ne restano 38 e' cio' che
 *  serve), la spesa si guarda in proporzione al tetto - la cifra esatta in
 *  dollari non direbbe niente a chi non sa quanto costa una domanda. */
const Barra: React.FC<{
  nome: string;
  valore: string;
  frazione: number;
  riparte: string;
}> = ({ nome, valore, frazione, riparte }) => {
  const pieno = Math.min(1, Math.max(0, frazione)) || 0;
  return (
    <div className="mb-3">
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <span className="text-[12.5px] font-medium text-ink-2">{nome}</span>
        <span className="font-mono text-[12.5px] font-medium tabular-nums text-ink">{valore}</span>
      </div>
      <div className="h-[5px] overflow-hidden rounded-full bg-raise-2">
        <div
          className={`h-full rounded-full transition-[width] duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] ${
            pieno > 0.9 ? 'bg-rosso' : pieno > 0.7 ? 'bg-dorato' : 'bg-azzurro'
          }`}
          style={{ width: `${pieno * 100}%` }}
        />
      </div>
      <div className="mt-1 text-[11.5px] text-ink-3">riparte fra {riparte}</div>
    </div>
  );
};

interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  onNewChat: () => void;
  conversazioneAperta: string | null;
  /** La consultazione che si sta scaricando: si segna gia' come aperta. */
  inApertura: string | null;
  onApri: (id: string) => void;
  /** Il puntatore si e' fermato su una voce: la si puo' scaricare in anticipo. */
  onPrecarica: (id: string) => void;
  voci: VoceConversazione[];
  consumi: Consumi | null;
  utente: Profilo | null;
  caricando: boolean;
}

/** Quanto il puntatore deve fermarsi su una voce perche' la si precarichi:
 *  attraversare la lista per andare altrove non deve scaricarla tutta. */
const INTENZIONE = 90;

/** "oggi", "ieri", "12 mar" - una data intera occupa spazio e non aggiunge nulla. */
function quando(iso: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  const giorni = Math.floor((Date.now() - d.getTime()) / 86_400_000);
  if (giorni <= 0) return 'oggi';
  if (giorni === 1) return 'ieri';
  if (giorni < 7) return `${giorni} giorni fa`;
  return d.toLocaleDateString('it-IT', { day: 'numeric', month: 'short' });
}

export const Sidebar: React.FC<SidebarProps> = ({
  isOpen,
  onToggle,
  onNewChat,
  conversazioneAperta,
  inApertura,
  onApri,
  onPrecarica,
  voci,
  consumi,
  utente,
  caricando,
}) => {
  const intenzione = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(intenzione.current), []);
  // Al clic il precarico in attesa non serve piu': l'apertura scarica gia'.
  const lascia = () => window.clearTimeout(intenzione.current);
  const sosta = (id: string) => {
    lascia();
    intenzione.current = window.setTimeout(() => onPrecarica(id), INTENZIONE);
  };

  // L'orologio avanza da solo: il server manda l'istante dell'azzeramento, non
  // quanto manca, perche' una durata calcolata la' invecchia mentre si guarda
  // la pagina. Mezzo minuto basta: si mostrano i minuti.
  const [adesso, setAdesso] = useState(() => Date.now());
  // Sul telefono i contatori stanno dietro al profilo, come nell'app di
  // Claude: aperti sempre, prendevano meta' del cassetto e schiacciavano lo
  // storico, che e' la ragione per cui lo si apre.
  const [dettagli, setDettagli] = useState(false);
  // Quante nuove consultazioni sono partite da qui: ogni numero nuovo fa
  // ripartire il gesto dell'icona (vedi Icone.tsx).
  const [battute, setBattute] = useState(0);
  const [tema, cambiaTema] = useTema();
  useEffect(() => {
    const t = setInterval(() => setAdesso(Date.now()), 30_000);
    return () => clearInterval(t);
  }, []);

  return (
    <aside
      /* Chiusa, la barra e' inerte: resta nel DOM - fuori schermo - e senza
         questo il tasto Tab ci entrava, fermandosi su pulsanti che non si
         vedono.

         Sul telefono e' un cassetto sopra la pagina, e scivola lei. Sul
         desktop sta accanto alla chat, e qui le parti sono due: questo
         elemento fa spazio allargandosi, il pannello dentro scivola con
         `translate`. Prima si animava la larghezza della barra stessa, che
         rifa' l'impaginazione a ogni fotogramma: con una consultazione lunga
         il bordo andava a scatti. Una transizione di `translate` la porta
         avanti la scheda grafica anche quando la pagina e' occupata, e il
         bordo - cio' che l'occhio segue - resta fluido anche se la colonna
         della chat arriva un fotogramma dopo.

         `translate` e non `transform`: in Tailwind 4 le classi translate-*
         scrivono la proprieta' `translate`, e la transizione su `transform`
         dichiarata fino all'08/12/2026 non la vedeva. Sul telefono il
         cassetto compariva e spariva di colpo. */
      inert={!isOpen}
      className={`fixed inset-y-0 left-0 z-40 h-[100dvh] w-[min(86vw,340px)] transition-[translate] ease-cassetto md:relative md:z-30 md:shrink-0 md:translate-x-0 md:transition-[width] ${
        isOpen
          ? 'translate-x-0 duration-[460ms] md:w-[272px]'
          : '-translate-x-full duration-[340ms] md:w-0'
      }`}
    >
      {/* pl con l'inset: in orizzontale il notch sta a sinistra, cioe'
          esattamente sopra questo pannello. Si chiude piu' in fretta di come
          si apre: chi chiude ha gia' deciso, e non vuole aspettare.

          `notte`: dal 12/12/2026 la barra e' blu notte, come il pannello del
          prisma all'accesso (i token sono in index.css). */}
      <div
        className={`notte relative flex h-full w-full flex-col bg-panel pl-[env(safe-area-inset-left)] md:absolute md:inset-y-0 md:left-0 md:w-[272px] md:border-r md:border-line md:pl-0 md:transition-[translate] md:ease-cassetto ${
          isOpen ? 'md:translate-x-0 md:duration-[460ms]' : 'md:-translate-x-full md:duration-[340ms]'
        }`}
      >
      {/* La luce del prisma, ferma, in alto: un campo in WebGL qui
          costerebbe a ogni apertura del cassetto, e la barra e' stretta. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(22rem_16rem_at_100%_-6%,rgba(63,159,210,0.26),transparent_68%),radial-gradient(18rem_14rem_at_0%_104%,rgba(63,159,210,0.1),transparent_70%)]"
      />
      {/* Il contenuto arriva un attimo dopo il pannello, e se ne va prima. */}
      <div
        className={`cassetto-contenuto relative flex h-full flex-col transition-opacity ease-out ${
          isOpen ? 'opacity-100 delay-[80ms] duration-300' : 'opacity-0 duration-150'
        }`}
      >
        <div className="flex h-14 shrink-0 items-center justify-between px-3">
          <div className="flex items-center gap-2.5 pl-1.5">
            <Sigillo className="h-[18px] w-[18px]" />
            <span className="text-[14.5px] font-semibold tracking-[-0.015em] text-ink">
              Responsa
            </span>
          </div>
          <button
            onClick={onToggle}
            data-azione="chiudi"
            className="flex h-11 w-11 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-raise hover:text-ink active:translate-y-px sm:h-9 sm:w-9"
            title="Nascondi il pannello"
            aria-label="Nascondi il pannello"
          >
            <IconaPannello className="h-[17px] w-[17px]" />
          </button>
        </div>

        <div className="px-3">
          <button
            onClick={() => {
              setBattute((n) => n + 1);
              onNewChat();
            }}
            /* Sul desktop e' la pillola chiara delle sezioni scure della
               presentazione: bianca sul blu notte in entrambi i temi, quindi
               i colori sono scritti qui e non presi dai token, che dentro la
               barra valgono per lo scuro. */
            className="nuova lucido flex w-full items-center gap-2.5 overflow-hidden rounded-full bg-white px-4 py-2.5 text-[14px] font-semibold text-notte shadow-[0_10px_28px_-14px_rgba(0,0,0,0.9)] transition-all duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] hover:-translate-y-px hover:bg-[#eaf4fb] active:translate-y-0 max-md:gap-3 max-md:rounded-xl max-md:bg-transparent max-md:px-2 max-md:py-2 max-md:text-[15.5px] max-md:text-ink max-md:shadow-none max-md:hover:translate-y-0 max-md:hover:bg-transparent"
          >
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-azzurro text-canvas md:hidden">
              <IconaPiu battute={battute} className="h-4 w-4" />
            </span>
            <IconaPenna battute={battute} className="h-4 w-4 text-[#0a6b9f] max-md:hidden" />
            Nuova consultazione
          </button>
        </div>

        {/* Storico vero, dal grafo delle conversazioni su DynamoDB */}
        <div className="flex-1 overflow-y-auto px-3 py-4">
          {caricando ? (
            <div className="space-y-2 px-1">
              {[82, 64, 71, 58].map((w, i) => (
                <div key={i} className="skeleton h-[13px]" style={{ width: `${w}%` }} />
              ))}
            </div>
          ) : voci.length === 0 ? (
            <p className="px-2 text-[13px] leading-relaxed text-ink-2">
              Le consultazioni che apri restano qui, anche dopo aver chiuso il
              browser.
            </p>
          ) : (
            <>
              <p className="mb-1.5 px-2 text-[13px] font-medium text-ink-3 md:hidden">Recenti</p>
              <ul className="space-y-0.5">
              {voci.map((v, i) => {
                // Segnata subito, al clic, e non quando la consultazione e'
                // arrivata: il gesto ha una risposta immediata.
                const attiva = v.conversazione === (inApertura ?? conversazioneAperta);
                return (
                  <li key={v.conversazione}>
                    <button
                      onClick={() => {
                        lascia();
                        onApri(v.conversazione);
                      }}
                      onPointerEnter={() => sosta(v.conversazione)}
                      onPointerLeave={lascia}
                      onFocus={() => sosta(v.conversazione)}
                      className={`slide-in group flex w-full flex-col gap-0.5 rounded-xl px-3 py-2 text-left transition-colors duration-200 max-md:border-l-0 max-md:px-2 max-md:py-2.5 ${
                        attiva
                          ? 'border-l-[3px] border-azzurro bg-canvas shadow-[0_1px_3px_rgba(12,27,38,0.08)] max-md:bg-raise max-md:shadow-none'
                          : 'border-l-[3px] border-transparent hover:bg-raise'
                      }`}
                      style={{ ['--i' as string]: Math.min(i, 10) }}
                    >
                      <span
                        className={`truncate text-[13.5px] leading-snug max-md:text-[15px] ${
                          attiva ? 'font-semibold text-ink' : 'text-ink-2 group-hover:text-ink'
                        }`}
                      >
                        {v.titolo || 'Consultazione'}
                      </span>
                      <span className="text-[11.5px] tabular-nums text-ink-3 max-md:hidden">
                        {quando(v.aggiornata)}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
            </>
          )}
        </div>

        <div className="shrink-0 border-t border-line px-4 pb-[max(0.875rem,env(safe-area-inset-bottom))] pt-3.5">
          {/* I due tetti, sempre visibili: misurano cose diverse e nessuno dei
              due implica l'altro. Una domanda che costringe l'agente a otto
              ricerche resta un messaggio solo ma spende otto volte i token,
              quindi si puo' finire la spesa del mese con la giornata ancora
              quasi intatta - e senza entrambe le barre non si capirebbe
              perche' il servizio si e' fermato. */}
          <div id="dettagli-consumi" className={dettagli ? 'max-md:pb-1' : 'max-md:hidden'}>
          {consumi && (
            <div className="mb-3">
              <Barra
                nome="Consultazioni giornaliere"
                valore={`${consumi.richiesteOggi}/${consumi.limiteGiorno}`}
                frazione={consumi.richiesteOggi / consumi.limiteGiorno}
                riparte={mancante(consumi.azzeraGiorno, adesso)}
              />
              <Barra
                nome="Consumo mensile"
                valore={`${Math.round(
                  Math.min(1, consumi.costoMese / consumi.limiteMese || 0) * 100
                )}%`}
                frazione={consumi.costoMese / consumi.limiteMese}
                riparte={mancante(consumi.azzeraMese, adesso)}
              />
            </div>
          )}

          <a
            href="https://www.consigliograndeegenerale.sm"
            target="_blank"
            rel="noreferrer"
            className="group inline-flex items-center gap-1 text-[12px] text-ink-2 transition-colors duration-200 hover:text-azzurro"
          >
            Consiglio Grande e Generale
            <ArrowUpRight
              className="h-3 w-3 shrink-0 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:-translate-y-px group-hover:translate-x-px"
              strokeWidth={1.75}
            />
          </a>
          </div>

          <div
            className={`flex items-center justify-between gap-2 md:mt-3.5 md:border-t md:border-line md:pt-3 ${
              dettagli ? 'max-md:mt-3.5 max-md:border-t max-md:border-line max-md:pt-3' : ''
            }`}
          >
            {utente ? (<>
              {/* Sul telefono: chi sei e quanto hai usato oggi; un tocco apre i
                  contatori. Sul desktop resta la riga con l'indirizzo. */}
              <button
                type="button"
                onClick={() => setDettagli((v) => !v)}
                aria-expanded={dettagli}
                aria-controls="dettagli-consumi"
                className="flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-xl text-left md:hidden"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-ink text-[15px] font-semibold text-canvas">
                  {(utente.nome || utente.email || '?').trim().charAt(0).toUpperCase()}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[15px] font-medium text-ink">
                    {utente.nome || utente.email}
                  </span>
                  {consumi && (
                    <span className="block truncate text-[12.5px] text-ink-3">
                      {consumi.richiesteOggi} di {consumi.limiteGiorno} oggi
                    </span>
                  )}
                </span>
                <ChevronUp
                  className={`h-4 w-4 shrink-0 text-ink-3 transition-transform duration-200 ${dettagli ? 'rotate-180' : ''}`}
                  strokeWidth={1.75}
                />
              </button>
              <span className="truncate text-[12.5px] font-medium text-ink-2 max-md:hidden" title={utente.email}>
                {utente.email}
              </span>
            </>) : (
              <span className="flex-1" />
            )}

            <div className="flex shrink-0 items-center">
              {/* Chiaro o scuro, scelto a mano: si parte chiari. */}
              <button
                onClick={cambiaTema}
                title={tema === 'scuro' ? 'Passa al tema chiaro' : 'Passa al tema scuro'}
                aria-label={tema === 'scuro' ? 'Passa al tema chiaro' : 'Passa al tema scuro'}
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-raise hover:text-ink active:translate-y-px md:h-9 md:w-9"
              >
                {tema === 'scuro' ? (
                  <Sun className="h-4 w-4" strokeWidth={1.75} />
                ) : (
                  <Moon className="h-4 w-4" strokeWidth={1.75} />
                )}
              </button>
              {utente && (
              <button
                onClick={esci}
                title="Esci"
                aria-label="Esci"
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-rosso-2 hover:text-rosso active:translate-y-px sm:h-9 sm:w-9"
              >
                <LogOut className="h-4 w-4" strokeWidth={1.75} />
              </button>
              )}
            </div>
          </div>
        </div>
      </div>
      </div>
    </aside>
  );
};
