import React, { useRef } from 'react';
import { m, useReducedMotion, useScroll, useTransform, type MotionValue } from 'motion/react';
import { Parole, sale } from './comuni';

/**
 * Quattro secoli di leggi: il momento in cui la pagina fa vedere quanto e'
 * grande quello che Responsa ha dietro, senza un numero. Un muro di atti veri
 * che scorre, dallo Statuto del 1600 alle leggi del 2026, e al centro una
 * lente: gli atti che ci passano si accendono, come quando Responsa li legge.
 *
 * Gli atti sono veri, con l'anno e il titolo come sono nell'archivio
 * (data/parsed): uno strumento che cita le fonti non puo' inventarne neanche
 * per bellezza. Niente conteggi di atti, articoli o commi: e' una scelta
 * della pagina, vedi Presentazione.tsx. "2026" e "quattro secoli" vanno
 * aggiornati quando l'archivio si allunga.
 *
 * Il movimento: ogni fila scorre piano da sola (CSS, .nastro), e lo
 * scorrimento della pagina le spinge in versi opposti, cosi' il muro risponde
 * a chi scende. Col movimento ridotto il muro sta fermo, e la lente resta.
 *
 * Prima qui c'era "Riservato, per scelta.": l'accesso chiuso come pregio, col
 * sigillo che girava. La pagina adesso lo mostra figo per quello che fa, non
 * per chi lascia fuori.
 */

type Atto = readonly [anno: number, titolo: string];

const FILE: readonly { atti: readonly Atto[]; verso: 1 | -1; durata: number }[] = [
  {
    verso: 1,
    durata: 110,
    atti: [
      [1600, 'Statuto, libro primo dell’Arringo generale'],
      [1600, 'Statuto, libro secondo delle cause civili'],
      [1600, 'Statuto, libro terzo dei delitti e cause criminali'],
      [1600, 'Statuto, libro quarto delle appellazioni'],
      [1747, 'De hora iuridica'],
      [1760, 'Surrogazione dei Capitani Reggenti'],
      [1854, 'Legge ipotecaria'],
      [1859, 'Statuto dell’Ordine equestre di San Marino'],
      [1865, 'Codice penale'],
      [1873, 'Appendice alla legge sullo stato civile'],
      [1919, 'Riforma del codice penale'],
      [1959, 'Estensione del diritto di voto alle donne'],
    ],
  },
  {
    verso: -1,
    durata: 130,
    atti: [
      [1974, 'Dichiarazione dei diritti dei cittadini'],
      [1974, 'Nuovo codice penale'],
      [1981, 'Disciplina del commercio'],
      [1988, 'Norme sulla documentazione amministrativa'],
      [1990, 'Legge sull’artigianato'],
      [1993, 'Credito agevolato alle imprese'],
      [1998, 'Ordinamento contabile dello Stato'],
      [2005, 'Legge costituzionale sui Capitani Reggenti'],
      [2006, 'Legge sulle società'],
      [2008, 'Codice della strada'],
      [2009, 'Rogatorie internazionali in materia penale'],
      [2010, 'Ingresso e permanenza degli stranieri'],
    ],
  },
  {
    verso: 1,
    durata: 120,
    atti: [
      [2011, 'Organi del potere giudiziario'],
      [2012, 'Codice ambientale'],
      [2012, 'Testo unico in materia di armi ed esplosivi'],
      [2013, 'Imposta generale sui redditi'],
      [2013, 'Referendum e iniziativa legislativa popolare'],
      [2013, 'Procedimento innanzi la Corte per il trust'],
      [2014, 'Codice di condotta per gli agenti pubblici'],
      [2015, 'Disposizioni in materia di edilizia sovvenzionata'],
      [2015, 'Sostegno ai giovani imprenditori'],
      [2016, 'Disciplina dei reati informatici'],
      [2017, 'Norme in materia di mobilità sostenibile'],
      [2019, 'Riforma in materia di navigazione marittima'],
    ],
  },
  {
    verso: -1,
    durata: 140,
    atti: [
      [2020, 'Disciplina del lavoro agile'],
      [2021, 'Frodi e falsificazioni di strumenti di pagamento'],
      [2022, 'Riforma del sistema previdenziale'],
      [2022, 'Disciplina dei dipendenti pubblici'],
      [2022, 'Trasferimento transfrontaliero di denaro contante'],
      [2023, 'Riforma dell’ordinamento penitenziario'],
      [2023, 'Codice degli esport'],
      [2024, 'Applicazione delle leggi ipotecarie'],
      [2025, 'Interventi straordinari per emergenza casa'],
      [2026, 'Disposizioni in materia di sandbox normative'],
      [2026, 'Pianificazione territoriale strategica'],
    ],
  },
];

/**
 * La lente: piena al centro, e ai lati gli atti restano un'eco. Sta sul muro
 * intero come maschera, cosi' ogni atto si accende da solo quando la
 * attraversa, senza una seconda copia da tenere al passo.
 */
const LENTE =
  'linear-gradient(90deg, transparent 0%, rgba(0,0,0,0.18) 12%, rgba(0,0,0,0.24) 33%, #000 44%, #000 56%, rgba(0,0,0,0.24) 67%, rgba(0,0,0,0.18) 88%, transparent 100%)';

const Fila: React.FC<{ atti: readonly Atto[]; verso: 1 | -1; durata: number; p: MotionValue<number>; ferma: boolean }> = ({
  atti, verso, durata, p, ferma,
}) => {
  const x = useTransform(p, [0, 1], [verso * 160, verso * -160]);
  // Due copie della fila una dopo l'altra: il nastro scorre di mezza
  // lunghezza e ricomincia, e la giunta non si vede. Il margine a destra di
  // ogni copia e' lo stesso spazio che c'e' fra due atti.
  const copia = (n: number) => (
    <div key={n} className="flex shrink-0 gap-3 pr-3">
      {atti.map(([anno, titolo]) => (
        <span
          key={`${anno}-${titolo}`}
          className="flex shrink-0 items-baseline gap-2.5 whitespace-nowrap rounded-full border border-azzurro-2/45 bg-azzurro-2/[0.12] px-4 py-2.5 text-[13.5px] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)] sm:px-5 sm:py-3 sm:text-[15px]"
        >
          <span className="font-semibold tabular-nums text-[#9fd3f0]">{anno}</span>
          <span className="font-medium tracking-[-0.01em] text-white">{titolo}</span>
        </span>
      ))}
    </div>
  );
  return (
    <m.div style={ferma ? undefined : { x }}>
      <div className={`nastro ${verso < 0 ? 'al-contrario' : ''}`} style={{ ['--durata' as string]: `${durata}s` }}>
        {copia(0)}
        {copia(1)}
      </div>
    </m.div>
  );
};

export const Archivio: React.FC = () => {
  const muro = useRef<HTMLDivElement>(null);
  const ferma = useReducedMotion() ?? false;
  const { scrollYProgress: p } = useScroll({ target: muro, offset: ['start end', 'end start'] });

  return (
    <section id="archivio" className="relative scroll-mt-16 overflow-hidden bg-[linear-gradient(180deg,#061f2f_0%,#05192a_100%)] py-28 text-white md:py-40">
      <m.div
        initial={ferma ? false : 'via'}
        whileInView="qui"
        viewport={{ once: true, amount: 0.6 }}
        className="relative mx-auto max-w-[1240px] px-5 text-center sm:px-10 lg:px-16"
      >
        {/* Una frase per blocco: sul telefono ciascuna va a capo da sola, e
            "leggi." non finisce in testa alla riga della domanda. "Quattro
            secoli" e' legato da uno spazio che non va a capo: le due righe
            pesano quasi uguale, e senza il legame il bilanciamento lascia
            "Quattro" da solo. */}
        <h2 className="text-[40px] font-semibold leading-[1.02] tracking-[-0.05em] sm:text-[60px] lg:text-[72px]">
          <span className="block text-balance"><Parole testo={'Quattro secoli di leggi.'} passo={0.06} /></span>
          <span className="block text-balance"><Parole testo="Tu fai solo la domanda." ritardo={0.3} passo={0.06} /></span>
        </h2>
      </m.div>

      {/* Il muro, da bordo a bordo. Per chi non lo vede basta il riassunto:
          i titoli sono un esempio, non un elenco da leggere. */}
      <div
        ref={muro}
        role="img"
        aria-label="Atti veri dell’archivio che scorrono, dallo Statuto del 1600 alle leggi del 2026."
        className="relative mt-16 md:mt-24"
      >
        <div aria-hidden className="pointer-events-none absolute left-1/2 top-1/2 h-[150%] w-[34rem] max-w-[90vw] -translate-x-1/2 -translate-y-1/2 bg-[radial-gradient(closest-side,rgba(63,159,210,0.26),transparent)]" />
        <div className="relative flex flex-col gap-3 sm:gap-3.5" style={{ WebkitMaskImage: LENTE, maskImage: LENTE }}>
          {FILE.map((f) => <Fila key={f.atti[0][0]} {...f} p={p} ferma={ferma} />)}
        </div>
      </div>

      <m.div
        initial={ferma ? false : 'via'}
        whileInView="qui"
        viewport={{ once: true, amount: 0.8 }}
        className="relative mx-auto mt-16 max-w-[1240px] px-5 text-center sm:px-10 md:mt-24 lg:px-16"
      >
        <m.p variants={sale(0)} className="mx-auto max-w-[50ch] text-[17px] leading-relaxed text-white/72 sm:text-[18px]">
          Dallo Statuto del 1600 alle leggi del 2026: Responsa cerca fra leggi,
          decreti e regolamenti della Repubblica, apre gli articoli che servono
          e ti risponde con articolo e comma.
        </m.p>
      </m.div>
    </section>
  );
};
