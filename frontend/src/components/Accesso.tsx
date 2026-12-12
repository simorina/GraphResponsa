import React, { useRef, useState } from 'react';
import { LazyMotion, MotionConfig, domAnimation, m, useReducedMotion } from 'motion/react';
import {
  ArrowLeft, ArrowRight, AlertTriangle, ArrowBigUp, AtSign, Check, CircleAlert, CircleCheck, Eye,
  EyeOff, KeyRound, LockKeyhole, ShieldCheck,
} from 'lucide-react';
import { Sigillo } from './Sigillo';
import { PrismGradient } from './PrismGradient';
import { ESPO, Etichetta, Parole, sale } from './presentazione/comuni';
import {
  accedi,
  chiediPasswordTemporanea,
  impostaNuovaPassword,
  ErroreAccesso,
  erroreDiRete,
  type NuovaPasswordRichiesta,
} from '../auth/cognito';

/**
 * Il prisma dietro la citazione (Prism Gradient di componentry): i colori
 * dell'originale - nero, blu elettrico, bianco - diventano il blu notte,
 * l'azzurro della bandiera e il suo riflesso chiaro.
 *
 * La pagina parla la lingua della presentazione: titoli pieni che entrano
 * parola per parola, etichette in tondo, la stessa frase in corsivo con cui
 * la presentazione si chiude ("a una domanda di distanza"). Il prisma sta
 * nella stessa colonna e alla stessa misura, e passando da una pagina
 * all'altra resta fermo (passaggio.ts): per questo qui non ha un'entrata sua.
 */
const PRISMA = ['#061f2f', '#3f9fd2', '#e3f1fa'] as const;

// Abbastanza per dire "manca la @" o "manca il dominio" prima di chiedere a
// Cognito; la verifica vera la fa lui.
const RE_EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

/** I requisiti della password del pool, spuntati mentre si scrive. */
const REQUISITI: { testo: string; ok: (p: string) => boolean }[] = [
  { testo: 'Almeno 12 caratteri', ok: (p) => p.length >= 12 },
  { testo: 'Una maiuscola', ok: (p) => /[A-Z]/.test(p) },
  { testo: 'Una minuscola', ok: (p) => /[a-z]/.test(p) },
  { testo: 'Un numero', ok: (p) => /\d/.test(p) },
];

// Da telefono il fuoco automatico apre subito la tastiera, che copre la fascia
// e meta' del modulo prima ancora che si sia letto cosa chiede.
const SCHERMO_LARGO =
  typeof window !== 'undefined' && window.matchMedia('(min-width: 1024px)').matches;

/**
 * Dove si trova il modulo: l'accesso, o la richiesta della password
 * temporanea. Con la temporanea si torna all'accesso, e la scelta della
 * password nuova e' la stessa del primo accesso (`sfida`), perche' per Cognito
 * e' la stessa cosa.
 */
type Modo = 'accesso' | 'email';

const NESSUNA_RETE = 'Nessuna connessione: controlla la rete e riprova.';

/** La frase con cui la presentazione si chiude, e da cui l'accesso riparte. */
const FRASE = 'Le norme della Repubblica, a una domanda di distanza.';

function messaggio(err: unknown, altrimenti: string): string {
  return err instanceof ErroreAccesso ? err.leggibile : erroreDiRete(err) ? NESSUNA_RETE : altrimenti;
}

interface AccessoProps {
  onEntrato: () => void;
}

/**
 * Etichetta sopra, il campo, e sotto l'errore e l'aiuto: l'errore sta accanto
 * a cio' che lo ha causato, non in un riquadro in fondo al modulo.
 */
const Campo: React.FC<{
  id: string;
  etichetta: string;
  azione?: React.ReactNode;
  errore?: string | null;
  sotto?: React.ReactNode;
  children: React.ReactNode;
}> = ({ id, etichetta, azione, errore, sotto, children }) => (
  <div className="flex flex-col gap-2">
    <div className="flex items-baseline justify-between gap-3">
      <label htmlFor={id} className="text-[13.5px] font-semibold text-ink">
        {etichetta}
      </label>
      {azione}
    </div>
    {children}
    {/* L'errore e l'aiuto insieme, non l'uno al posto dell'altro: chi ha
        lasciato vuota la password e chiede come recuperarla deve vedere
        entrambe le cose. */}
    {errore && (
      <p id={`${id}-errore`} className="frase-in flex items-center gap-1.5 text-[12.5px] font-medium text-rosso">
        <CircleAlert className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
        {errore}
      </p>
    )}
    {sotto}
  </div>
);

/**
 * Il campo come capsula unica: l'icona in una fascia sua, separata da un
 * filetto, il testo, e in coda cio' che serve (la spunta, l'occhio). Il bordo
 * e l'alone del fuoco stanno sulla capsula e non sull'input, cosi' abbracciano
 * anche icona e pulsanti.
 */
const Capsula: React.FC<{
  icona: React.ElementType;
  invalida?: boolean;
  coda?: React.ReactNode;
  children: React.ReactNode;
}> = ({ icona: Icona, invalida, coda, children }) => (
  <div
    className={`group flex h-[52px] items-center overflow-hidden rounded-xl border bg-canvas shadow-[inset_0_1px_2px_rgba(12,27,38,0.05)] transition-[border-color,box-shadow] duration-200 focus-within:ring-4 ${
      invalida
        ? 'border-rosso focus-within:ring-rosso-2'
        : 'border-campo hover:border-ink-3 focus-within:border-azzurro focus-within:ring-azzurro-3/70'
    }`}
  >
    <span
      aria-hidden
      className={`flex h-full w-11 shrink-0 items-center justify-center border-r transition-colors duration-200 ${
        invalida
          ? 'border-rosso/30 text-rosso'
          : 'border-line text-ink-3 group-focus-within:border-azzurro-3 group-focus-within:text-azzurro'
      }`}
    >
      <Icona className="h-4 w-4" strokeWidth={1.75} />
    </span>
    {children}
    {coda}
  </div>
);

// 16 pixel e non meno: sotto, Safari su iPhone ingrandisce la pagina a ogni
// tocco sul campo, e poi la lascia ingrandita.
const classiInput =
  'h-full min-w-0 flex-1 bg-transparent px-3.5 text-[16px] text-ink placeholder-ink-3 ' +
  'focus:outline-none focus-visible:outline-none disabled:opacity-60';

export const Accesso: React.FC<AccessoProps> = ({ onEntrato }) => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [nuova, setNuova] = useState('');
  const [conferma, setConferma] = useState('');
  const [mostra, setMostra] = useState(false);
  const [sfida, setSfida] = useState<NuovaPasswordRichiesta | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const [entrato, setEntrato] = useState(false);

  const [modo, setModo] = useState<Modo>('accesso');
  // Dopo "Password smarrita?" la password che si aspetta e' la temporanea
  // arrivata per email: lo dicono l'etichetta del campo e i testi dopo.
  const [temporanea, setTemporanea] = useState(false);
  // Le notizie buone (password mandata) hanno un loro riquadro: in quello
  // rosso sembrerebbero errori.
  const [avviso, setAvviso] = useState<string | null>(null);

  // Errori dei singoli campi, sotto il campo; l'errore del server (credenziali
  // rifiutate, rete) nel riquadro sopra il pulsante.
  const [erroreEmail, setErroreEmail] = useState<string | null>(null);
  const [errorePassword, setErrorePassword] = useState<string | null>(null);
  const [errore, setErroreTesto] = useState<string | null>(null);
  const [scossa, setScossa] = useState(0);
  const setErrore = (testo: string | null) => {
    setErroreTesto(testo);
    if (testo) setScossa((n) => n + 1);   // lo scossone riparte anche sullo stesso messaggio
  };

  // Una password rifiutata per il Bloc Maiuscole e' l'errore piu' frustrante
  // da capire: lo si dice prima di inviare.
  const [maiuscole, setMaiuscole] = useState(false);
  const leggiMaiuscole = (e: React.KeyboardEvent) =>
    setMaiuscole(e.getModifierState?.('CapsLock') ?? false);

  const pannello = useRef<HTMLDivElement>(null);
  const campoPassword = useRef<HTMLInputElement>(null);
  const campoEmail = useRef<HTMLInputElement>(null);

  /** Le coordinate del puntatore finiscono in due variabili CSS, non nello
   *  stato di React: aggiornare lo stato a ogni movimento del mouse
   *  ridisegnerebbe il modulo decine di volte al secondo. */
  const seguiPuntatore = (e: React.PointerEvent<HTMLDivElement>) => {
    const el = pannello.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty('--x', `${e.clientX - r.left}px`);
    el.style.setProperty('--y', `${e.clientY - r.top}px`);
  };

  const emailValida = RE_EMAIL.test(email.trim());
  const requisitiOk = REQUISITI.every((r) => r.ok(nuova));
  const coincidono = conferma.length > 0 && conferma === nuova;

  /** Un attimo di conferma sul pulsante prima di cambiare pagina: senza, il
   *  modulo sparisce e non si capisce se l'accesso e' riuscito o e' saltato. */
  const entra = () => {
    setEntrato(true);
    setTimeout(onEntrato, 450);
  };

  /** Cambia passo ripartendo pulito: nessun errore o campo del passo prima.
   *  L'email resta, e' la stessa in tutti i passi. */
  const vaiA = (m: Modo) => {
    setModo(m);
    setErrore(null);
    setErroreEmail(null);
    setErrorePassword(null);
    setAvviso(null);
    setMostra(false);
  };

  /** Il controllo dell'email, uguale in accesso e recupero. */
  const controllaEmail = () => {
    const eEmail = !email.trim() ? 'Inserisci l’email.' : !emailValida ? 'Indirizzo email non valido.' : null;
    setErroreEmail(eEmail);
    if (eEmail) campoEmail.current?.focus();
    return !eEmail;
  };

  /** Fa mandare la password temporanea e riporta all'accesso, con l'email
   *  gia' scritta e il fuoco sul campo della password. */
  const mandaTemporanea = async (avvisoDopo: string): Promise<void> => {
    setInCorso(true);
    try {
      await chiediPasswordTemporanea(email.trim());
      vaiA('accesso');
      setPassword('');
      setTemporanea(true);
      setAvviso(avvisoDopo);
      setTimeout(() => campoPassword.current?.focus(), 60);
    } catch (err) {
      setErrore(messaggio(err, 'Non è stato possibile mandare la password temporanea. Riprova tra poco.'));
    } finally {
      setInCorso(false);
    }
  };

  const invia = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrore(null);

    if (sfida) {
      if (!requisitiOk) return setErrore('La nuova password non rispetta ancora tutti i requisiti.');
      if (nuova !== conferma) return setErrore('Le due password non coincidono.');
      setInCorso(true);
      try {
        await impostaNuovaPassword(sfida, nuova);
        entra();
      } catch (err) {
        setErrore(messaggio(err, 'Accesso non riuscito.'));
      } finally {
        setInCorso(false);
      }
      return;
    }

    if (modo === 'email') {
      // "Se l'indirizzo ha un account": il backend risponde allo stesso modo
      // per tutti, e la pagina non puo' promettere di piu'.
      if (controllaEmail()) {
        await mandaTemporanea('Se l’indirizzo ha un account, ti abbiamo mandato una password temporanea. Controlla l’email, anche lo spam: accedi con quella e poi ne sceglierai una nuova.');
      }
      return;
    }

    // Controlli nostri al posto dei fumetti del browser: stesso tono del resto
    // della pagina, e il fuoco va al primo campo da sistemare.
    const ePassword = !password ? 'Inserisci la password.' : null;
    setErrorePassword(ePassword);
    if (!controllaEmail()) return;
    if (ePassword) return campoPassword.current?.focus();

    setInCorso(true);
    try {
      const esito = await accedi(email.trim(), password);
      if (esito === 'dentro') entra();
      else {                         // password temporanea: se ne sceglie una nuova
        setAvviso(null);             // "ti abbiamo mandato la temporanea" e' superato
        setSfida(esito);
      }
    } catch (err) {
      // L'amministratore ha chiesto di reimpostarla: la temporanea parte da
      // sola, invece di mandare l'utente a cercare il pulsante giusto.
      if (err instanceof ErroreAccesso && err.tipo === 'PasswordResetRequiredException') {
        setInCorso(false);
        await mandaTemporanea('La password va reimpostata: ti abbiamo mandato per email una password temporanea. Accedi con quella e poi ne sceglierai una nuova.');
        return;
      }
      setErrore(messaggio(err, 'Accesso non riuscito.'));
    } finally {
      setInCorso(false);
    }
  };

  const bloccato = inCorso || entrato;

  const occhio = (
    <button
      type="button"
      onClick={() => setMostra((v) => !v)}
      title={mostra ? 'Nascondi la password' : 'Mostra la password'}
      aria-label={mostra ? 'Nascondi la password' : 'Mostra la password'}
      aria-pressed={mostra}
      className="mr-1.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-ink-2 transition-colors duration-200 hover:bg-raise hover:text-ink active:scale-95"
    >
      {mostra ? <EyeOff className="h-4 w-4" strokeWidth={1.75} /> : <Eye className="h-4 w-4" strokeWidth={1.75} />}
    </button>
  );

  const avvisoMaiuscole = maiuscole ? (
    <p className="frase-in flex items-center gap-1.5 text-[12.5px] font-medium text-dorato">
      <ArrowBigUp className="h-4 w-4" strokeWidth={1.75} />
      Bloc Maiuscole attivo
    </p>
  ) : null;

  // I tre passi del modulo, coi loro testi. Il titolo cambia insieme al
  // passo e rientra parola per parola: si vede che la pagina ha cambiato
  // domanda, anche senza leggerla.
  const passo = sfida ? 'sfida' : modo;
  const etichetta = sfida ? (temporanea ? 'Nuova password' : 'Primo accesso')
    : modo === 'email' ? 'Password smarrita' : 'Area riservata';
  const titolo = sfida ? `Scegli ${temporanea ? 'una nuova' : 'la tua'} password.`
    : modo === 'email' ? 'Recupera l’accesso.' : 'Bentornato in archivio.';
  const sottotitolo = sfida
    ? 'La password temporanea è servita una volta sola. Da adesso userai questa.'
    : modo === 'email'
      ? 'Ti mandiamo per email una password temporanea: entri con quella e subito dopo ne scegli una nuova.'
      : 'Le credenziali sono personali e le rilascia l’amministratore.';

  // Col movimento ridotto si parte gia' arrivati: MotionConfig ferma gli
  // spostamenti, ma lascerebbe passare sfocature e dissolvenze.
  const ferma = useReducedMotion() ?? false;
  const via = ferma ? false : 'via';

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
    <div className="grid min-h-[100dvh] grid-cols-1 grid-rows-[auto_1fr] bg-canvas lg:grid-cols-[minmax(0,1fr)_minmax(0,0.92fr)] lg:grid-rows-1">
      {/* ═══ Fascia, solo su telefono e tablet ═══════════════════ */}
      <header className="relative h-[236px] overflow-hidden sm:h-[268px] lg:hidden">
        {/* Qui il prisma non viene dalla presentazione (sul telefono non
            passa da una pagina all'altra): entra da vicino e si posa. */}
        <m.div
          className="absolute inset-0"
          initial={ferma ? false : { opacity: 0, scale: 1.14 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 1.6, ease: ESPO }}
        >
          <PrismGradient colori={PRISMA} speed={0.6} noise={{ opacity: 0.18, scale: 0.8 }} />
        </m.div>
        <div aria-hidden className="absolute inset-0 bg-gradient-to-r from-notte/95 via-notte/60 to-transparent" />
        <m.div className="relative flex h-full flex-col justify-between px-5 pb-12 pt-6 sm:px-10" initial={via} animate="qui">
          {/* Il marchio riporta alla presentazione: #accesso si toglie, e
              App torna a mostrarla. */}
          <m.a variants={sale(0)} href="#" aria-label="Responsa: torna alla presentazione" className="flex w-fit items-center gap-3 rounded-xl">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-canvas shadow-[0_6px_16px_-8px_rgba(6,31,47,0.8)]">
              <Sigillo className="h-5 w-5" animato />
            </div>
            <div>
              <div className="text-[15px] font-semibold tracking-[-0.02em] text-white">Responsa</div>
              <div className="text-[12.5px] font-medium text-white/75">Repubblica di San Marino</div>
            </div>
          </m.a>
          <p className="max-w-[20ch] font-editorial text-[25px] italic leading-[1.16] tracking-[-0.01em] text-white sm:text-[30px]">
            <Parole testo={FRASE} ritardo={0.2} passo={0.05} />
          </p>
        </m.div>
      </header>

      {/* ═══ Modulo ══════════════════════════════════════════════ */}
      {/* Su telefono e' un foglio che sale sopra la fascia, con gli angoli
          arrotondati; da lg torna una colonna piana accanto al pannello.
          Da lg la colonna non si centra: parte da un'altezza fissa, quella che
          centra il passo d'accesso, cosi' cambiando passo il titolo resta dov'e'
          e solo il modulo si allunga o si accorcia sotto. */}
      <div className="relative z-10 -mt-7 flex items-start justify-center rounded-t-[28px] bg-canvas px-5 pb-12 pt-9 shadow-[0_-12px_30px_-18px_rgba(6,31,47,0.45)] sm:px-10 lg:mt-0 lg:rounded-none lg:px-16 lg:pb-12 lg:pt-[max(3rem,calc(50dvh_-_19rem))] lg:shadow-none">
        <m.div className="w-full max-w-[26rem]" initial={via} animate="qui">
          <m.a variants={sale(0)} href="#" aria-label="Responsa: torna alla presentazione" className="mb-10 hidden w-fit items-center gap-3 rounded-xl lg:flex">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-line-2 bg-canvas shadow-[0_2px_8px_-4px_rgba(12,27,38,0.18)]">
              <Sigillo className="h-5 w-5" animato />
            </div>
            <div>
              <div className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Responsa</div>
              <div className="text-[12.5px] font-medium text-ink-2">Repubblica di San Marino</div>
            </div>
          </m.a>

          <m.div variants={sale(0.08)} className="mb-3">
            <Etichetta>{etichetta}</Etichetta>
          </m.div>
          {/* Ogni passo ha il suo titolo, e un titolo nuovo rientra: la
              chiave lo fa rinascere, e rinascendo riparte da "via". */}
          <m.h1
            key={titolo}
            initial={via}
            animate="qui"
            className="text-[34px] font-semibold leading-[1.04] tracking-[-0.045em] text-ink sm:text-[40px]"
          >
            <Parole testo={titolo} ritardo={0.12} passo={0.055} />
          </m.h1>
          <m.p
            key={sottotitolo}
            variants={sale(0.32)}
            initial={via}
            animate="qui"
            className="mt-4 text-[16px] leading-relaxed text-ink-2"
          >
            {sottotitolo}
          </m.p>

          {/* La scheda del modulo: su schermo largo un piano rialzato con il
              bordo che si accende sotto il puntatore; su telefono il foglio
              bianco basta, e una scheda dentro il foglio sarebbe un doppione. */}
          <m.div
            ref={pannello}
            variants={sale(0.42)}
            onPointerMove={seguiPuntatore}
            className="faro mt-8 lg:rounded-[24px] lg:border lg:border-line lg:bg-canvas lg:p-6 lg:shadow-[0_32px_64px_-36px_rgba(6,31,47,0.38)]"
          >
            <form onSubmit={invia} noValidate className="flex flex-col gap-5">
              {/* I campi del passo: cambiando passo arrivano i nuovi, dal
                  basso, mentre il titolo si rimette a fuoco. */}
              <m.div
                key={passo}
                initial={ferma ? false : { opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, ease: ESPO }}
                className="flex flex-col gap-5"
              >
                {!sfida ? (
                  <>
                    <Campo id="email" etichetta="Email" errore={erroreEmail}>
                      <Capsula
                        icona={AtSign}
                        invalida={!!erroreEmail || !!errore}
                        coda={
                          emailValida && !erroreEmail && !errore ? (
                            <CircleCheck
                              aria-label="Indirizzo valido"
                              className="frase-in mr-3.5 h-4 w-4 shrink-0 text-azzurro"
                              strokeWidth={1.75}
                            />
                          ) : null
                        }
                      >
                        <input
                          ref={campoEmail}
                          id="email"
                          type="email"
                          inputMode="email"
                          autoComplete="username"
                          autoCapitalize="none"
                          autoCorrect="off"
                          spellCheck={false}
                          enterKeyHint={modo === 'email' ? 'send' : 'next'}
                          autoFocus={SCHERMO_LARGO}
                          value={email}
                          onChange={(e) => {
                            setEmail(e.target.value);
                            if (erroreEmail && RE_EMAIL.test(e.target.value.trim())) setErroreEmail(null);
                            if (errore) setErrore(null);
                          }}
                          onBlur={() => {
                            if (email.trim() && !emailValida) setErroreEmail('Indirizzo email non valido.');
                          }}
                          onKeyDown={(e) => {
                            // Invio sull'email porta alla password, se e' ancora
                            // vuota: inviare a meta' darebbe solo un errore. Nel
                            // recupero l'email e' l'unico campo, e Invio invia.
                            if (modo === 'accesso' && e.key === 'Enter' && !password) {
                              e.preventDefault();
                              campoPassword.current?.focus();
                            }
                          }}
                          disabled={bloccato}
                          placeholder="nome@dominio.sm"
                          aria-invalid={!!erroreEmail || !!errore}
                          aria-describedby={erroreEmail ? 'email-errore' : undefined}
                          className={classiInput}
                        />
                      </Capsula>
                    </Campo>

                    {modo === 'accesso' && (
                    <Campo
                      id="password"
                      etichetta={temporanea ? 'Password temporanea' : 'Password'}
                      errore={errorePassword}
                      azione={
                        <button
                          type="button"
                          onClick={() => vaiA('email')}
                          disabled={bloccato}
                          className="rounded text-[12.5px] font-medium text-azzurro underline-offset-4 transition-colors duration-200 hover:text-azzurro-scuro hover:underline disabled:opacity-60"
                        >
                          Password smarrita?
                        </button>
                      }
                      sotto={avvisoMaiuscole}
                    >
                      <Capsula icona={LockKeyhole} invalida={!!errorePassword || !!errore} coda={occhio}>
                        <input
                          ref={campoPassword}
                          id="password"
                          type={mostra ? 'text' : 'password'}
                          autoComplete="current-password"
                          enterKeyHint="go"
                          value={password}
                          onChange={(e) => {
                            setPassword(e.target.value);
                            if (errorePassword && e.target.value) setErrorePassword(null);
                            if (errore) setErrore(null);
                          }}
                          onKeyUp={leggiMaiuscole}
                          onKeyDown={leggiMaiuscole}
                          onBlur={() => setMaiuscole(false)}
                          disabled={bloccato}
                          aria-invalid={!!errorePassword || !!errore}
                          aria-describedby={errorePassword ? 'password-errore' : undefined}
                          className={classiInput}
                        />
                      </Capsula>
                    </Campo>
                    )}
                  </>
                ) : (
                  <>
                    <div className="flex items-start gap-2.5 rounded-xl border border-azzurro/25 bg-azzurro-3/30 px-3.5 py-3">
                      <KeyRound className="mt-0.5 h-4 w-4 shrink-0 text-azzurro" strokeWidth={1.75} />
                      <p className="min-w-0 text-[13px] leading-relaxed text-ink">
                        {temporanea ? 'Password temporanea accettata per ' : 'Primo accesso per '}
                        <span className="font-medium text-ink [overflow-wrap:anywhere]">{sfida.email}</span>.
                      </p>
                    </div>

                    {/* Per i gestori di password: la nuova password va salvata
                        sotto questo indirizzo. */}
                    <input type="email" autoComplete="username" value={sfida.email} readOnly hidden />

                    <Campo
                      id="nuova"
                      etichetta="Nuova password"
                      sotto={
                        <>
                          {avvisoMaiuscole}
                          {/* I requisiti si spuntano mentre si scrive: si sa
                              cosa manca prima di inviare, non dopo. */}
                          <ul className="grid grid-cols-2 gap-x-3 gap-y-1.5" aria-label="Requisiti della password">
                            {REQUISITI.map((r) => {
                              const ok = r.ok(nuova);
                              return (
                                <li
                                  key={r.testo}
                                  className={`flex items-center gap-1.5 text-[12.5px] transition-colors duration-200 ${ok ? 'text-ink' : 'text-ink-3'}`}
                                >
                                  <span
                                    className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border transition-colors duration-200 ${
                                      ok ? 'border-azzurro bg-azzurro text-canvas' : 'border-line-2 text-transparent'
                                    }`}
                                  >
                                    <Check className="h-2.5 w-2.5" strokeWidth={3} />
                                  </span>
                                  {r.testo}
                                </li>
                              );
                            })}
                          </ul>
                        </>
                      }
                    >
                      <Capsula icona={LockKeyhole} invalida={!!errore && !requisitiOk} coda={occhio}>
                        <input
                          id="nuova"
                          type={mostra ? 'text' : 'password'}
                          autoComplete="new-password"
                          autoFocus={SCHERMO_LARGO && !!sfida}
                          value={nuova}
                          onChange={(e) => {
                            setNuova(e.target.value);
                            if (errore) setErrore(null);
                          }}
                          onKeyUp={leggiMaiuscole}
                          onKeyDown={leggiMaiuscole}
                          onBlur={() => setMaiuscole(false)}
                          disabled={bloccato}
                          className={classiInput}
                        />
                      </Capsula>
                    </Campo>

                    <Campo
                      id="conferma"
                      etichetta="Ripeti la password"
                      sotto={
                        conferma && !coincidono ? (
                          <p className="text-[12.5px] text-ink-3">Le due password non coincidono ancora.</p>
                        ) : null
                      }
                    >
                      <Capsula
                        icona={LockKeyhole}
                        invalida={!!errore && !coincidono}
                        coda={
                          coincidono ? (
                            <CircleCheck
                              aria-label="Le password coincidono"
                              className="frase-in mr-3.5 h-4 w-4 shrink-0 text-azzurro"
                              strokeWidth={1.75}
                            />
                          ) : null
                        }
                      >
                        <input
                          id="conferma"
                          type={mostra ? 'text' : 'password'}
                          autoComplete="new-password"
                          value={conferma}
                          onChange={(e) => {
                            setConferma(e.target.value);
                            if (errore) setErrore(null);
                          }}
                          disabled={bloccato}
                          className={classiInput}
                        />
                      </Capsula>
                    </Campo>
                  </>
                )}
              </m.div>

              {errore && (
                <div
                  key={scossa}
                  role="alert"
                  className="scuoti flex items-start gap-2.5 rounded-xl border border-rosso/45 bg-rosso-2 px-3.5 py-3"
                >
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rosso" strokeWidth={1.75} />
                  <p className="text-[13.5px] font-medium leading-relaxed text-ink">{errore}</p>
                </div>
              )}

              {avviso && !errore && (
                <div
                  role="status"
                  className="frase-in flex items-start gap-2.5 rounded-xl border border-alloro/35 bg-alloro-3 px-3.5 py-3"
                >
                  <CircleCheck className="mt-0.5 h-4 w-4 shrink-0 text-alloro" strokeWidth={1.75} />
                  <p className="text-[13.5px] font-medium leading-relaxed text-ink">{avviso}</p>
                </div>
              )}

              <button
                type="submit"
                disabled={bloccato}
                className={`lucido group mt-1 flex h-[52px] items-center justify-center gap-2 overflow-hidden rounded-full px-4 text-[15px] font-semibold text-canvas transition-all duration-200 ease-[cubic-bezier(0.16,1,0.3,1)] focus-visible:ring-4 focus-visible:ring-azzurro-3 active:scale-[0.985] ${
                  entrato
                    ? 'bg-azzurro-scuro'
                    : 'bg-azzurro shadow-[0_6px_18px_-10px_rgba(10,107,159,0.9)] hover:-translate-y-px hover:bg-azzurro-scuro hover:shadow-[0_10px_24px_-10px_rgba(10,107,159,0.85)] active:translate-y-0 active:shadow-none disabled:cursor-wait disabled:opacity-80'
                }`}
              >
                {entrato ? (
                  <span className="frase-in flex items-center gap-2">
                    <Check className="h-4 w-4" strokeWidth={2.25} />
                    Accesso consentito
                  </span>
                ) : inCorso ? (
                  <span className="flex items-center gap-2.5">
                    <span className="battito" style={{ ['--battito' as string]: '#fff' }} />
                    {modo === 'email' && !sfida ? 'Invio in corso…' : 'Verifica in corso…'}
                  </span>
                ) : (
                  <>
                    {sfida ? 'Imposta ed entra'
                      : modo === 'email' ? 'Manda la password temporanea'
                        : 'Accedi'}
                    <ArrowRight
                      className="h-4 w-4 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:translate-x-0.5"
                      strokeWidth={1.75}
                    />
                  </>
                )}
              </button>

              {!sfida && modo === 'email' && (
                <button
                  type="button"
                  onClick={() => vaiA('accesso')}
                  disabled={bloccato}
                  className="-mt-1 inline-flex items-center gap-1.5 self-start rounded text-[13px] font-medium text-ink-2 transition-colors duration-200 hover:text-ink disabled:opacity-60"
                >
                  <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.75} />
                  Torna all’accesso
                </button>
              )}
            </form>
          </m.div>

          <m.p variants={sale(0.55)} className="mt-6 flex items-start gap-2.5 text-[12.5px] leading-relaxed text-ink-3">
            <ShieldCheck className="mt-[2px] h-3.5 w-3.5 shrink-0" strokeWidth={1.75} />
            Connessione cifrata: le credenziali non viaggiano mai in chiaro.
          </m.p>
        </m.div>
      </div>

      {/* ═══ Pannello ════════════════════════════════════════════ */}
      {/* data-prisma: e' il prisma che resta fermo passando dalla
          presentazione all'accesso e ritorno (passaggio.ts). */}
      <aside data-prisma className="relative hidden overflow-hidden lg:block">
        <div className="absolute inset-0">
          <PrismGradient colori={PRISMA} speed={0.6} noise={{ opacity: 0.18, scale: 0.8 }} />
        </div>
        {/* Il prisma si muove e prima o poi un nastro chiaro passa dove sta il
            testo: la velatura tiene scura la colonna del testo e lascia il
            prisma libero sul lato destro. */}
        <div
          aria-hidden
          className="absolute inset-0 bg-[linear-gradient(100deg,#061f2f_0%,rgba(6,31,47,0.9)_38%,rgba(6,31,47,0)_74%)]"
        />

        <m.div className="relative flex h-full flex-col justify-between px-12 py-10 xl:px-16" initial={via} animate="qui">
          {/* Dove la presentazione ha il suo menu, qui c'e' la strada per
              tornarci. */}
          <m.div variants={sale(0.2)} className="flex justify-end">
            <a
              href="#"
              className="group inline-flex h-10 items-center gap-2 rounded-full px-1 text-[13.5px] font-medium text-white/80 transition-colors duration-200 hover:text-white focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-white/30"
            >
              <ArrowLeft className="h-4 w-4 transition-transform duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:-translate-x-0.5" strokeWidth={1.75} />
              Torna alla presentazione
            </a>
          </m.div>

          <div>
            <p className="max-w-[17ch] font-editorial text-[46px] italic leading-[1.1] tracking-[-0.01em] text-white xl:text-[56px]">
              <Parole testo={FRASE} ritardo={0.32} passo={0.05} />
            </p>
            <m.p variants={sale(0.85)} className="mt-6 max-w-[40ch] text-[16px] leading-relaxed text-white/80">
              Leggi, decreti e regolamenti in un solo archivio: ogni risposta
              cita articolo e comma delle fonti su cui si fonda.
            </m.p>
          </div>

          <m.div variants={sale(1)} className="flex items-center gap-3">
            <span className="font-mono text-[10.5px] uppercase tracking-[0.42em] text-white/70">
              Libertas
            </span>
            <span className="h-px w-16 bg-white/40" />
          </m.div>
        </m.div>
      </aside>
    </div>
      </MotionConfig>
    </LazyMotion>
  );
};
