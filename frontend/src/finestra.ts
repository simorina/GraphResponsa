/**
 * La finestra della fonte che nasce dal riferimento cliccato.
 *
 * Il riferimento azzurro nella risposta si allarga fino a diventare la
 * finestra al centro dello schermo, e chiudendola ci rientra: si vede da
 * dove viene il testo e dove torna. Il guscio si sposta dal riferimento al
 * centro con una molla appena oltre il segno; la scheda dentro si apre col
 * ritaglio (clip-path), che a differenza di una scala non deforma gli angoli
 * ne' il testo; il colore passa da quello del riferimento a quello della
 * pagina. Il contenuto arriva quando la scheda e' quasi aperta, a cascata.
 *
 * Tutto con le Web Animations: si interrompono a meta' (chiudendo mentre la
 * finestra si apre, l'animazione torna indietro dal punto in cui e') e non
 * fermano la pagina come farebbe una View Transition.
 *
 * Se il riferimento non c'e' o e' fuori dallo schermo, la finestra sale
 * soltanto dal centro. Col movimento ridotto, compare e scompare.
 */

export interface Parti {
  velo: HTMLElement;
  /** Si sposta: porta l'ombra durante il volo. */
  guscio: HTMLElement;
  /** Si ritaglia e cambia colore. */
  scheda: HTMLElement;
  /** Testata, testo e piede: entrano uno dopo l'altro. */
  pezzi: HTMLElement[];
}

/** Gli angoli della scheda aperta: rounded-[22px] in SourceDrawer. */
const RAGGIO = 22;
const APERTA = `inset(0px 0px round ${RAGGIO}px)`;

const CASSETTO = 'cubic-bezier(0.32, 0.72, 0, 1)';
const EXPO = 'cubic-bezier(0.16, 1, 0.3, 1)';
const RIENTRO = 'cubic-bezier(0.45, 0, 0.2, 1)';

/**
 * Una molla sottosmorzata (smorzamento 0,75): supera il segno del 3% circa e
 * si posa. Per lo spostamento soltanto, mai per il ritaglio: un bordo che
 * rimbalza sembra un giocattolo, uno spostamento che si posa no. Dove il
 * browser non conosce linear(), il cassetto.
 */
const MOLLA = (() => {
  if (typeof CSS === 'undefined' || !CSS.supports('animation-timing-function', 'linear(0, 1)')) {
    return CASSETTO;
  }
  const z = 0.75;
  const w = 8.4;
  const wd = w * Math.sqrt(1 - z * z);
  const punti: string[] = [];
  for (let i = 0; i <= 60; i++) {
    const t = i / 60;
    const v = 1 - Math.exp(-z * w * t) * (Math.cos(wd * t) + (z * w / wd) * Math.sin(wd * t));
    punti.push((i === 60 ? 1 : v).toFixed(4));
  }
  return `linear(${punti.join(', ')})`;
})();

interface Partenza {
  dx: number;
  dy: number;
  ritaglio: string;
  fondo: string;
  bordo: string;
}

/** Dove sta il riferimento rispetto alla scheda aperta, se si vede. */
function partenza(scheda: HTMLElement, origine: HTMLElement | null): Partenza | null {
  if (!origine?.isConnected) return null;
  const o = origine.getBoundingClientRect();
  const visibile = o.width > 0 && o.height > 0 && o.bottom > 0 && o.right > 0
    && o.top < window.innerHeight && o.left < window.innerWidth;
  if (!visibile) return null;
  const r = scheda.getBoundingClientRect();
  const stile = getComputedStyle(origine);
  const raggio = parseFloat(stile.borderTopLeftRadius) || 6;
  return {
    dx: o.left + o.width / 2 - (r.left + r.width / 2),
    dy: o.top + o.height / 2 - (r.top + r.height / 2),
    ritaglio: `inset(${Math.max(0, (r.height - o.height) / 2)}px ${Math.max(0, (r.width - o.width) / 2)}px round ${raggio}px)`,
    fondo: stile.backgroundColor,
    bordo: stile.borderTopColor,
  };
}

const ridotto = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/**
 * Il colore del riferimento steso sopra la scheda, come ombra interna. Il
 * riferimento e' un azzurro trasparente appoggiato sulla pagina: dato come
 * sfondo, la scheda in volo diventava trasparente anche lei, e attraverso si
 * leggeva la risposta. Cosi' lo sfondo resta pieno e il velo azzurro sopra
 * sfuma: in partenza la scheda ha esattamente il colore del riferimento.
 * Durante il volo l'ombra esterna della scheda non serve: la taglia il
 * ritaglio, e la porta il guscio.
 */
const velatura = (colore: string) => `inset 0 0 0 2000px ${colore}`;

/** Apre la finestra. Restituisce le animazioni, per poterle invertire. */
export function apri(p: Parti, origine: HTMLElement | null): Animation[] {
  const tutte: Animation[] = [];
  // fill "backwards": il primo fotogramma e' gia' quello di partenza, e a
  // fine corsa non resta nulla imposto sopra lo stile della scheda.
  const anima = (el: HTMLElement, k: Keyframe[], o: KeyframeAnimationOptions) =>
    tutte.push(el.animate(k, { fill: 'backwards', ...o }));

  if (ridotto()) {
    anima(p.velo, [{ opacity: 0 }, { opacity: 1 }], { duration: 160 });
    anima(p.guscio, [{ opacity: 0 }, { opacity: 1 }], { duration: 160 });
    return tutte;
  }

  anima(p.velo, [{ opacity: 0 }, { opacity: 1 }], { duration: 380, easing: 'ease-out' });
  const g = partenza(p.scheda, origine);

  if (!g) {
    anima(p.guscio, [
      { opacity: 0, transform: 'translateY(16px) scale(0.97)' },
      { opacity: 1, transform: 'none' },
    ], { duration: 460, easing: EXPO });
  } else {
    const fine = getComputedStyle(p.scheda);
    p.guscio.classList.add('in-volo');
    anima(p.guscio, [
      { transform: `translate(${g.dx}px, ${g.dy}px)` },
      { transform: 'translate(0px, 0px)' },
    ], { duration: 640, easing: MOLLA });
    anima(p.scheda, [{ clipPath: g.ritaglio }, { clipPath: APERTA }], { duration: 560, easing: CASSETTO });
    anima(p.scheda, [
      { boxShadow: velatura(g.fondo), borderColor: g.bordo },
      { boxShadow: velatura('transparent'), borderColor: fine.borderTopColor },
    ], { duration: 320, easing: 'ease-out' });
    // Finito il volo, l'ombra torna quella della scheda (vedi .in-volo).
    Promise.all(tutte.map((a) => a.finished))
      .then(() => p.guscio.classList.remove('in-volo'))
      .catch(() => {});
  }

  p.pezzi.forEach((el, i) =>
    anima(el, [
      { opacity: 0, transform: 'translateY(10px)' },
      { opacity: 1, transform: 'none' },
    ], { duration: 440, delay: (g ? 190 : 90) + i * 55, easing: EXPO }));

  return tutte;
}

/** Chiude la finestra; si risolve quando e' sparita. */
export function chiudi(p: Parti, origine: HTMLElement | null, apertura: Animation[]): Promise<void> {
  const finite = (a: Animation[]) =>
    Promise.all(a.map((x) => x.finished)).then(() => undefined, () => undefined);

  // Chiusa mentre si apriva: torna indietro dal punto in cui e', piu' svelta.
  // reverse() e non solo la velocita' negativa: rimette in moto anche quelle
  // gia' finite, come il velo, che altrimenti resterebbe fermo e pieno.
  if (apertura.some((a) => a.playState === 'running')) {
    apertura.forEach((a) => {
      a.reverse();
      a.updatePlaybackRate(-1.7);
    });
    return finite(apertura);
  }

  const tutte: Animation[] = [];
  const anima = (el: HTMLElement, k: Keyframe[], o: KeyframeAnimationOptions) =>
    tutte.push(el.animate(k, { fill: 'forwards', ...o }));

  if (ridotto()) {
    anima(p.velo, [{ opacity: 0 }], { duration: 140 });
    anima(p.guscio, [{ opacity: 0 }], { duration: 140 });
    return finite(tutte);
  }

  anima(p.velo, [{ opacity: 1 }, { opacity: 0 }], { duration: 340, easing: 'ease-in' });
  p.pezzi.forEach((el) =>
    anima(el, [{ opacity: 1 }, { opacity: 0 }], { duration: 120, easing: 'ease-out' }));

  const g = partenza(p.scheda, origine);
  if (!g) {
    anima(p.guscio, [
      { opacity: 1, transform: 'none' },
      { opacity: 0, transform: 'translateY(8px) scale(0.98)' },
    ], { duration: 220, easing: 'ease-in' });
    return finite(tutte);
  }

  const inizio = getComputedStyle(p.scheda);
  p.guscio.classList.add('in-volo');
  anima(p.guscio, [
    { transform: 'translate(0px, 0px)' },
    { transform: `translate(${g.dx}px, ${g.dy}px)` },
  ], { duration: 400, easing: RIENTRO });
  anima(p.scheda, [{ clipPath: APERTA }, { clipPath: g.ritaglio }], { duration: 380, easing: RIENTRO });
  anima(p.scheda, [
    { boxShadow: velatura('transparent'), borderColor: inizio.borderTopColor },
    { boxShadow: velatura(g.fondo), borderColor: g.bordo },
  ], { duration: 200, delay: 180, easing: 'ease-in' });
  // Gli ultimi fotogrammi sfumano nel riferimento vero, che sta sotto.
  anima(p.guscio, [{ opacity: 1 }, { opacity: 0 }], { duration: 90, delay: 320 });
  return finite(tutte);
}
