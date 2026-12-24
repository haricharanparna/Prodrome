/* Two labels drawn as shapes on the canvas: ALERT, and the warning time that stretches as wide as its hours.
   As ordinary text the browser had to make every giant letter again on every frame, which dropped frames. */
import saved from "./saved/letters.json";
import { ALERT, AT, LEAD, ONSET, at, part, sixth, view } from "./night";

type Letter = { wide: number[]; path: string; at: number[][] };
const LETTERS = saved.letters as Record<string, Letter>, [NARROW, MIDDLE, WIDE] = saved.widths;
const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));

/** How far along the font's three saved widths a width is. Between them the outlines change in a straight line. */
const between = (width: number): [number, number] => (width <= MIDDLE ? [0, clamp((width - NARROW) / (MIDDLE - NARROW))] : [1, clamp((width - MIDDLE) / (WIDE - MIDDLE))]);
/** R and T sit a little closer together: the font's own spacing at its widest, the only width ALERT uses. */
const CLOSER = (ch: string) => (ch === "R" ? -0.01 : 0);
/** The width of some words at size 1. `tight` is the letter spacing, as a share of the size. */
export function measure(text: string, width: number, tight: number) {
  const [i, k] = between(width); let x = 0; for (const ch of text) { const w = LETTERS[ch].wide; x += (w[i] + (w[i + 1] - w[i]) * k) / 1000 + tight + CLOSER(ch); } return x;
}
/** Adds words to one path, starting at x on the baseline y. */
function write(g: CanvasRenderingContext2D, text: string, x: number, y: number, size: number, width: number, tight: number) {
  const [i, k] = between(width), s = size / 1000; g.beginPath();
  for (const ch of text) {
    const l = LETTERS[ch], a = l.at[i], b = l.at[i + 1]; let n = 0;
    const X = () => { const v = x + (a[n] + (b[n] - a[n]) * k) * s; n++; return v; }, Y = () => { const v = y - (a[n] + (b[n] - a[n]) * k) * s; n++; return v; };
    for (const op of l.path) { if (op === "M") g.moveTo(X(), Y()); else if (op === "L") g.lineTo(X(), Y()); else if (op === "Q") g.quadraticCurveTo(X(), Y(), X(), Y()); else g.closePath(); }
    x += (l.wide[i] + (l.wide[i + 1] - l.wide[i]) * k) * s + (tight + CLOSER(ch)) * size;
  }
  g.fill();
}

const HOURS = `${LEAD.toFixed(1)} hours`, LEAD_TIGHT = -0.03, HEAD_TIGHT = -0.022;
const NARROWEST = measure(HOURS, NARROW, LEAD_TIGHT), WIDEST = measure(HOURS, WIDE, LEAD_TIGHT), ALERT_WIDE = measure("ALERT", WIDE, HEAD_TIGHT);

/** Drawn last, over the lines. */
export function labels(g: CanvasRenderingContext2D, w: number, h: number, p: number) {
  if (p < AT.alert[0]) return; const c = view(w, h, p), slide = p > AT.join[0] ? sixth(w, h, p).slide : 0; if (slide > w * 1.1) return;
  g.textAlign = "left";

  // ALERT: a solid label on the red line, big at first, then out of the way
  if (p >= AT.alert[0] + at(0.066) && slide < w) {
    const k = part(p, AT.out), q = k * k * (3 - 2 * k), big = c.phone ? 66 : Math.min(150, (w * 0.34 - 56) / 3.75), size = big + ((c.phone ? 24 : 34) - big) * q, pad = size * 0.24, small = Math.max(16, size * 0.3);
    const wide = ALERT_WIDE * size + pad * 2, tall = pad * 1.7 + size * 0.85 + small * 1.65, y0 = c.phone ? 88 : 80, y1 = c.laneTop(0) - 30 - tall + 12, x = Math.min(c.alertX - (c.phone ? 1.5 : 2), w - wide) - slide, y = y0 + (y1 - y0) * q;
    g.fillStyle = "#c4161c"; g.fillRect(x, y, wide, tall); g.fillStyle = "#fff"; write(g, "ALERT", x + pad, y + pad + size * 0.759, size, WIDE, HEAD_TIGHT);
    g.font = `400 ${small}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(`${ALERT.toFixed(1)} h`, x + pad, y + pad + size * 0.85 + small * 1.4);
  }

  // the warning time: the words are as wide as the hours between the two lines
  const k = part(p, [AT.stretch[0] + at(0.33), AT.stretch[0] + at(0.83)]); if (k <= 0) return;
  const hours = c.now >= ONSET - 1e-6 ? LEAD : Math.max(0, c.now - ALERT), span = c.headX - c.alertX - (c.phone ? 16 : 48), tall = h * (c.phone ? 0.095 : 0.32), need = span / tall;
  const size = Math.min(h * 0.4, need < NARROWEST ? span / NARROWEST : need > WIDEST ? span / WIDEST : tall), width = NARROW + (WIDE - NARROW) * clamp((need - NARROWEST) / (WIDEST - NARROWEST));
  g.globalAlpha = k; g.fillStyle = "#fff"; write(g, `${hours.toFixed(1)} hours`, c.alertX + (c.phone ? 8 : 24) - slide, c.laneTop(2) - (c.phone ? 22 : 10) - size * 0.066, size, width, LEAD_TIGHT); g.globalAlpha = 1;
}
