// The whole night as one drawing. paint() is a pure function of the scroll position, so scrolling back plays it backwards.
import bed from "./saved/bed4.json";
import six from "./saved/bed6.json";
import tested from "./saved/evidence.json";
import type { Seen } from "./hand";

export type Vital = "hr" | "spo2" | "resp_rate" | "t_core";
export const LANES: { f: Vital; name: string; unit: string; color: string; d: number }[] = [
  { f: "hr", name: "Heart rate", unit: "/min", color: "#4be07a", d: 0 },
  { f: "spo2", name: "Oxygen", unit: "%", color: "#45d6ee", d: 0 },
  { f: "resp_rate", name: "Breathing", unit: "/min", color: "#f5e663", d: 0 },
  { f: "t_core", name: "Temperature", unit: "°C", color: "#ff93be", d: 1 },
];
export const ALERT = Math.round(bed.first_alert * 12) / 12, ONSET = Math.round(bed.onset * 12) / 12, LEAD = Math.round((ONSET - ALERT) * 12) / 12;
export const CHECKS = bed.checks.filter((c) => c.t > 0 && c.t < ALERT);
const STEP = 1 / 12, T = bed.t.map((_, i) => i * STEP), N = T.length, ALERT_I = T.findIndex((t) => t >= ALERT - 1e-3);
export const BREATH_AT_ALERT = bed.v.resp_rate[ALERT_I] as number;
export const LIMIT_AT_ALERT = bed.normal.resp_rate[ALERT_I][1];
const RED = "#e3262d", BAND = "#333333";

/** Where each part of the page starts and ends, as a share of the scroll. */
const PAGE = 3260;                                                       // how far the page scrolls, in hundredths of a screen
export const at = (screens: number) => (screens * 100) / PAGE;
const later = (q: number) => at(9.4 + (q - 0.16) * 10);                  // scenes 4 and 5, 0.16 to 1
export const SCREENS = PAGE / 100 + 1;
export const AT = { patient: [at(0.4), at(7)], leave: [at(7), at(9.4)], drift: [later(0.16), later(0.42)], zoom: [later(0.42), later(0.5)], hold: [later(0.5), later(0.57)], alert: [later(0.57), later(0.6)], out: [later(0.62), later(0.7)], stretch: [later(0.7), later(0.93)],
  join: [at(17.8), at(21.2)], rejoin: [at(22.8), at(24.0)], dawn: [at(23.9), at(25)], caught: [at(25.5), at(26.1)], warning: [at(27.1), at(27.7)], alarms: [at(28.7), at(29.4)], quiet: [at(30.3), at(30.9)], open: [at(31.7), at(32.4)] } as const;
export { later };
/** Where scene 2 is, 0 to 1, and the places in it where things happen. */
export const step = (p: number) => part(p, AT.patient), inPatient = (s: number) => AT.patient[0] + s * (AT.patient[1] - AT.patient[0]);
export const LIT = { finger: [0.49, 0.53], chest: [0.655, 0.685], motion: [0.7, 0.73], camera: [0.795, 0.825], pull: [0.885, 0.985] } as const;

const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
const ease = (x: number) => x * x * (3 - 2 * x);
export const part = (p: number, [a, b]: readonly [number, number]) => clamp((p - a) / (b - a));

/** The hour of the night at a scroll position, and the way back. */
const HOURS: [number, number][] = [[0, 0], [AT.leave[0], 0], [AT.leave[1], 4.6], [later(0.35), 12], [later(0.4), 12.05], [AT.drift[1], 13], [AT.zoom[1], ALERT], [AT.stretch[0], ALERT], [AT.stretch[1], ONSET], [1, ONSET]];
/** The hour on the ruler: the same, then on through Bed 6's night to the morning. */
const RULER: [number, number][] = [[AT.join[0], ONSET], [at(19), 23.5], [AT.join[1], 25.84], [AT.rejoin[0], 25.84], [AT.dawn[0], 26.75], [AT.dawn[1], 30], [1, 30]];
export function rulerAt(p: number) {
  if (p <= AT.join[0]) return hourAt(p);
  for (let i = 1; i < RULER.length; i++) if (p <= RULER[i][0]) { const [a, x] = RULER[i - 1], [b, y] = RULER[i]; return mix(x, y, clamp((p - a) / (b - a || 1))); }
  return 30;
}
export function hourAt(p: number) {
  for (let i = 1; i < HOURS.length; i++) if (p <= HOURS[i][0]) { const [a, x] = HOURS[i - 1], [b, y] = HOURS[i]; return mix(x, y, clamp((p - a) / (b - a || 1))); }
  return ONSET;
}

/** Lines never break: across a gap in the readings the line carries on, but fainter. */
const FILLED = Object.fromEntries(LANES.map(({ f }) => {
  const raw = bed.v[f] as (number | null)[], v = raw.slice() as number[];
  for (let i = 0; i < N; i++) if (raw[i] == null) {
    let a = i - 1, b = i + 1; while (b < N && raw[b] == null) b++;
    const va = a >= 0 ? v[a] : (raw[b] as number), vb = b < N ? (raw[b] as number) : va; v[i] = mix(va, vb, 1 / (b - a));
  }
  return [f, { v, gap: raw.map((x) => x == null) }];
})) as Record<Vital, { v: number[]; gap: boolean[] }>;
const RANGE = Object.fromEntries(LANES.map(({ f }) => {
  const all = [...FILLED[f].v, ...bed.normal[f].flat()]; return [f, [Math.min(...all), Math.max(...all)]];
})) as Record<Vital, [number, number]>;

function valueAt(f: Vital, t: number) {
  const x = clamp(t / STEP, 0, N - 1), i = Math.min(N - 2, Math.floor(x));
  return mix(FILLED[f].v[i], FILLED[f].v[i + 1], x - i);
}
/** The last real reading at an hour: what a screen beside the bed would show. */
export function readingAt(f: Vital, t: number) {
  const i = clamp(Math.floor(t / STEP + 1e-3), 0, N - 1); return (bed.v[f] as (number | null)[])[i];
}
export const START_HR = bed.v.hr[0] as number;

/** One heartbeat, 0 to 1 in time, about -0.25 to 1 in height. The shape is a drawing; its pace is Bed 4's own heart rate. */
function beat(u: number) {
  const g = (c: number, w: number, h: number) => h * Math.exp(-(((u - c) / w) ** 2));
  return g(0.2, 0.035, 0.13) + g(0.335, 0.011, -0.16) + g(0.365, 0.0125, 1) + g(0.397, 0.012, -0.27) + g(0.6, 0.055, 0.23);
}

/** Where a place on the sheet lands on the screen; `deep` is behind it (or in front, below 0). The third number is how near it is: 1 at the moving point. */
function lens(w: number, x0: number, y0: number, turn: number, push = 1) {
  const c = Math.cos(turn), n = Math.sin(turn), f = w * 1.45;
  return (x: number, y: number, deep = 0): [number, number, number] => { const dx = x - x0, d = f / Math.max(f * 0.3, f - dx * n + deep * c); return [x0 + (dx * c + deep * n) * d * push, y0 + (y - y0) * d * push, d]; };
}
type Lens = ReturnType<typeof lens>;

export type View = ReturnType<typeof view>;
/** The camera: where every hour and every value lands on the screen. */
export function view(w: number, h: number, p: number) {
  const phone = w < 760, now = hourAt(p);
  const top = h * (phone ? 0.36 : 0.34), bottom = h - (phone ? 124 : 118), gap = phone ? 30 : 34, laneH = (bottom - top - 3 * gap) / 4;
  const wide = w / (phone ? 4.2 : 7), headX = w * (phone ? 0.7 : 0.66), zoomIn = ease(part(p, AT.zoom)), zoomOut = ease(part(p, AT.out)), z = zoomIn * (1 - zoomOut), s = ease(part(p, AT.stretch));
  // the middle of the small gap between the breathing line and the top of its band
  const unit = (f: Vital) => laneH / (RANGE[f][1] - RANGE[f][0]), laneTop = (i: number) => top + i * (laneH + gap);
  const baseY = (i: number, v: number) => laneTop(i) + (RANGE[LANES[i].f][1] - v) * unit(LANES[i].f);
  const gapV = (BREATH_AT_ALERT + LIMIT_AT_ALERT) / 2, focusY = baseY(2, gapV), diff = BREATH_AT_ALERT - LIMIT_AT_ALERT;
  const Zy = Math.exp(mix(0, Math.log((h * (phone ? 0.3 : 0.36)) / (diff * unit("resp_rate"))), z)), aimY = mix(focusY, h * (phone ? 0.44 : 0.54), z);
  const Zx = Math.exp(mix(0, Math.log((w * (phone ? 1.1 : 0.52)) / (STEP * wide)), z));
  const margin = phone ? 20 : 48, alertX = mix(headX, margin, s), end = w - margin;
  const nowX = p <= AT.stretch[0] ? headX : mix(headX, end, s), pph = p <= AT.stretch[0] ? wide * Zx : now - ALERT > 1e-4 ? Math.max(wide * 0.5, (nowX - alertX) / (now - ALERT)) : wide;
  // the camera turns a little, so the past runs off into the distance on the left. A flat sheet seen at an angle: the lines on it are never bent.
  const room = ease(part(p, [at(7.05), at(8.4)])) * (1 - ease(part(p, [later(0.37), later(0.44)]))), turn = (phone ? 0.24 : 0.36) * room, push = 1 + 0.07 * ease(part(p, [AT.leave[1], AT.drift[1]])) * (1 - ease(part(p, [AT.drift[1], later(0.47)]))), pr = lens(w, nowX, h * 0.5, turn, push);
  return { w, h, phone, now, z, s, laneH, laneTop, room, pr, headX: nowX, alertX: p <= AT.stretch[0] ? headX : nowX - (now - ALERT) * pph, margin, pph,
    X: (t: number) => nowX + (t - now) * pph, Y: (i: number, v: number) => aimY + (baseY(i, v) - focusY) * Zy, dim: part(p, AT.alert), Zy };
}

/** The heartbeat of the first scene, in pixels: middle, height, width of one beat, and how far it has moved along. */
export function heartbeat(w: number, h: number, p: number) {
  const phone = w < 760; return { mid: h * (phone ? 0.34 : 0.38), amp: h * (phone ? 0.16 : 0.24), pace: phone ? 170 : 290, phase: Math.min(p, AT.patient[0]) * PAGE * w * 0.002 };
}
/** How far the patient has slid to the left, in screen widths: she leaves with the first hours of the chart. */
export function away(w: number, h: number, p: number) { if (p <= AT.leave[0]) return 0; if (p > AT.zoom[0]) return 2; const c = view(w, h, p); return (c.headX - c.pr(c.X(0), h * 0.5)[0]) / w * 1.6; }

/** intro: 0 to 1 while the first line draws itself. seen: where the sensors are on the screen, once scene 2 has begun. */
export function paint(g: CanvasRenderingContext2D, w: number, h: number, p: number, intro = 1, seen3?: Seen) {
  g.clearRect(0, 0, w, h); g.lineJoin = g.lineCap = "round";
  const c = view(w, h, p), now = c.now, seen = Math.min(N - 1, Math.floor(now / STEP + 1e-6)), s2 = step(p), pull = part(s2, LIT.pull);
  const first = Math.max(0, Math.floor((now - (c.headX + 40) * (1 + c.room * 0.9) / c.pph) / STEP) - 1), others = 1 - 0.8 * c.dim, thick = c.phone ? 2.25 : 3, pr = c.pr;
  if (p > AT.join[0]) return after(g, w, h, p, c);

  // the heartbeat; from its left end it comes apart into the points of the figure
  if (s2 < 0.19) {
    const b = heartbeat(w, h, p), right = w * intro, gone = s2 <= 0 ? 0 : ((part(s2, [0, 0.19]) - 0.07) / 0.56 / 0.94 - 0.03 / 0.94) * w, left = Math.max(0, gone); g.strokeStyle = LANES[0].color;
    if (left < right) { g.beginPath(); for (let x = left; x <= right + 2; x += 2) { const X = Math.min(x, right); g.lineTo(X, b.mid - b.amp * beat(((X + b.phase) / b.pace) % 1)); } g.globalAlpha = 0.1; g.lineWidth = thick * 3.4; g.stroke(); g.globalAlpha = 1; g.lineWidth = thick; g.stroke(); dot(g, right, b.mid - b.amp * beat(((right + b.phase) / b.pace) % 1), LANES[0].color, c.phone); }
  }
  if (seen3 && s2 > 0.4) sensors(g, c, s2, p, seen3);
  if (pull < 1) return;

  // the room the chart stands in: hour lines on the wall behind it, and on the floor from the wall to in front of it
  if (c.room > 0.01) space(g, c, c.X, now, 0, 1.4 * w / c.pph, 1);

  // routine checks, every four hours
  if (c.z < 0.4) { g.strokeStyle = "#fff"; g.lineWidth = 1;
    for (const k of CHECKS) if (k.t <= now) { const [x, y0, d] = pr(c.X(k.t), c.laneTop(0) - 16), [x1, y1] = pr(c.X(k.t), c.laneTop(3) + c.laneH); if (x < -120) continue; g.globalAlpha = (1 - c.z / 0.4) * (1 - c.dim) * near(d); g.beginPath(); g.moveTo(x, y0); g.lineTo(x1, y1); g.stroke();
      const px = Math.max(14, Math.round((c.phone ? 14 : 16) * d)); g.fillStyle = "#fff"; g.font = `400 ${px}px "IBM Plex Sans", Arial, sans-serif`; g.textAlign = "left"; const s = `${k.t} h check: NEWS2 ${k.news2}`; const tw = g.measureText(s).width, left = x + 8 + tw > w; if (x > c.margin - 4) g.fillText(s, left ? x - 8 - tw : x + 8, y0 + 6); } }
  // this patient's normal: opens out from the line as Prodrome learns it, over the first three hours
  LANES.forEach(({ f }, i) => { const last = Math.min(N - 1, seen + 1), B = bed.normal[f], v = FILLED[f].v, x = (j: number) => Math.min(c.headX, c.X(T[j])), k = (j: number) => ease(clamp((T[j] - 0.15 * i) / 3)); if (last <= first) return;
    g.globalAlpha = i === 2 ? 1 : others; g.fillStyle = BAND; g.beginPath(); for (let j = first; j <= last; j++) { const q = pr(x(j), c.Y(i, mix(v[j], B[j][1], k(j)))); g.lineTo(q[0], q[1]); } for (let j = last; j >= first; j--) { const q = pr(x(j), c.Y(i, mix(v[j], B[j][0], k(j)))); g.lineTo(q[0], q[1]); } g.fill(); });
  g.globalAlpha = 1;

  LANES.forEach(({ f, color }, i) => {
    const { v, gap } = FILLED[f], B = bed.normal[f], alpha = i === 2 ? 1 : others, front = mix(1, i === 2 ? 1.15 : 0.9, c.room); g.strokeStyle = color;
    const headY = c.Y(i, valueAt(f, now)), pt = (j: number) => (j > seen ? pr(c.headX, headY) : pr(c.X(T[j]), c.Y(i, v[j])));
    // six readings at a time, so that what is nearer can be thicker and brighter
    const run = (want: (j: number) => boolean, lw: number, al: number) => { for (let a = first; a <= seen; a += 6) { const d = pt(Math.min(seen, a + 3))[2]; g.lineWidth = lw * d * d * front; g.globalAlpha = al * alpha * near(d); g.beginPath(); let any = false;
      for (let j = a; j < a + 6 && j <= seen; j++) { if (!want(j)) continue; const q = pt(j), r = pt(j + 1); g.moveTo(q[0], q[1]); g.lineTo(r[0], r[1]); any = true; } if (any) g.stroke(); } };
    const missing = (j: number) => gap[j] || (j + 1 < N && gap[j + 1]), out = (j: number) => { const r = Math.round(v[j]); return !missing(j) && f !== "t_core" && T[j] > 3.5 && (r > B[j][1] || r < B[j][0]); };
    run((j) => !missing(j), thick * 3.4, 0.1); run((j) => !missing(j), thick * (1 + c.z * (i === 2 ? 1 : 0)), 1); run(missing, thick * 0.6, 0.55); run(out, thick * 1.9, 1);
    // the newest readings are still bright
    if (c.z < 0.5 && c.dim < 1) for (let k = 0; k < 7; k++) { const j = seen - k; if (j < 0 || missing(j)) continue; const q = pt(j), r = pt(j + 1); g.strokeStyle = "#fff"; g.globalAlpha = 0.75 * (1 - k / 7) * alpha * (1 - c.z * 2) * (1 - c.dim); g.lineWidth = thick * 0.8; g.beginPath(); g.moveTo(q[0], q[1]); g.lineTo(r[0], r[1]); g.stroke(); }
    const e = pr(c.headX, headY); g.globalAlpha = alpha; dot(g, e[0], e[1], color, c.phone);
  });
  g.globalAlpha = 1;

  // how far above normal: from the top of the band to the reading
  if (c.z > 0.9 && c.dim < 1) { const a = c.Y(2, LIMIT_AT_ALERT), b = c.Y(2, BREATH_AT_ALERT) + 14; if (now >= ALERT - 1e-6) { g.strokeStyle = "#fff"; g.lineWidth = 2; const k = part(p, [AT.zoom[1], AT.zoom[1] + 0.012]); g.beginPath(); g.moveTo(c.headX, a); g.lineTo(c.headX, mix(a, b, k)); g.stroke(); } }
  if (c.dim > 0) { const top = c.laneTop(0) - 30, low = c.laneTop(3) + c.laneH, grow = ease(c.dim); g.fillStyle = RED; const a = c.phone ? 3 : 4, y0 = mix(top, 0, c.z), y1 = mix(low, h, c.z), mid = c.Y(2, BREATH_AT_ALERT);
    g.fillRect(c.alertX - a / 2, mix(mid, y0, grow), a, mix(0, y1 - y0, grow)); dot(g, c.headX, c.Y(2, valueAt("resp_rate", now)), LANES[2].color, c.phone); }
  if (c.s > 0.97) { g.strokeStyle = "#fff"; g.lineWidth = 2; g.setLineDash([6, 5]); g.beginPath(); g.moveTo(c.headX, c.laneTop(0) - 30); g.lineTo(c.headX, c.laneTop(3) + c.laneH); g.stroke(); g.setLineDash([]); }
}

function dot(g: CanvasRenderingContext2D, x: number, y: number, color: string, phone: boolean) {
  const was = g.globalAlpha; g.globalAlpha = was * 0.16; g.fillStyle = color; g.beginPath(); g.arc(x, y, phone ? 11 : 15, 0, 7); g.fill(); g.globalAlpha = was; g.fillStyle = color; g.beginPath(); g.arc(x, y, phone ? 5 : 6.5, 0, 7); g.fill();
}

/** A line with a bright core and a very faint soft edge. */
function wire(g: CanvasRenderingContext2D, pts: [number, number][], color: string, lw: number, alpha = 1) {
  if (pts.length < 2) return; g.beginPath(); for (const [x, y] of pts) g.lineTo(x, y); g.strokeStyle = color; g.globalAlpha = 0.12 * alpha; g.lineWidth = lw * 3.4; g.stroke(); g.globalAlpha = alpha; g.lineWidth = lw; g.stroke(); g.globalAlpha = 1;
}
/** Which sensor each line leaves, and when: the fingertip's two first, then the chest, then the camera. */
const SOURCE: { from: "tip" | "chest" | "camera"; go: [number, number]; up: number }[] = [{ from: "tip", go: [0.53, 0.59], up: 0 }, { from: "tip", go: [0.535, 0.6], up: 1 }, { from: "camera", go: [0.825, 0.88], up: 0 }, { from: "chest", go: [0.685, 0.74], up: 0 }];

/** What the sensors read, drawn over the picture: each reading beside its sensor, and four lines that leave for the chart. */
function sensors(g: CanvasRenderingContext2D, c: View, s: number, _p: number, at: Seen) {
  const pull = ease(part(s, LIT.pull)), u = c.phone ? 0.55 : 1;
  // each line leaves the exact place its sensor reads and runs off to the right; at the end all four settle into the lanes of the chart
  LANES.forEach(({ f, color }, i) => {
    const q = SOURCE[i], k = ease(part(s, q.go)); if (k <= 0) return; const [zero, lane] = c.pr(c.X(0), c.Y(i, valueAt(f, 0))), from = at[q.from], x0 = from.x, y0 = from.y + q.up * 5, x1 = mix(c.w + 40, zero, pull), y1 = mix((c.phone ? [0.315, 0.345, 0.4, 0.83] : [0.24, 0.275, 0.33, 0.83])[i] * c.h, lane, pull); if (x1 < -40 && x0 < -40) return;
    // once the view moves on, the fingertip's two lines rise early, so they pass above the other sensors
    const bend = Math.max(60, Math.abs(x1 - x0) * 0.5), up = q.from === "tip" ? ease(part(s, [0.6, 0.7])) * mix(1, 0.6, pull) : 0, near = bend * (1 - 0.65 * up), far = bend * (1 + 0.6 * up), n = 64, pts: [number, number][] = [];
    for (let j = 0; j <= Math.ceil(n * k); j++) { const t = Math.min(k, j / n), v = 1 - t; pts.push([v * v * v * x0 + 3 * v * v * t * (x0 + near) + 3 * v * t * t * (x1 - far) + t * t * t * x1, v * v * v * y0 + 3 * v * v * t * y0 + 3 * v * t * t * y1 + t * t * t * y1]); }
    wire(g, pts, color, c.phone ? 2.25 : 3); const [x, y] = pts[pts.length - 1]; if (pull < 1) dot(g, x, y, color, c.phone);
  });
  // the first reading each sensor takes, at 0 h, and where the sensor goes on a real patient
  const say = (q: { x: number; y: number }, dx: number, dy: number, rows: [string, string][], on: number, off: number) => {
    const a = part(s, [on, on + 0.02]) * (1 - part(s, [off, off + 0.02])); if (a <= 0) return; const px = c.phone ? 14 : 16, lh = px + 7; g.font = `400 ${px}px "IBM Plex Sans", Arial, sans-serif`; g.textAlign = "left";
    const tw = Math.max(...rows.map((r) => g.measureText(r[0]).width)), left = dx < 0, x = Math.max(c.margin, Math.min(c.w - c.margin - tw - 16, q.x + dx * u - (left ? tw + 16 : 0))), y = q.y + dy * u, k = ease(a);
    g.globalAlpha = a; g.strokeStyle = rows[rows.length - 1][1]; g.lineWidth = 1; g.beginPath(); g.moveTo(q.x, q.y); g.lineTo(mix(q.x, left ? x + tw + 16 : x, k), mix(q.y, y + 0.5, k)); g.stroke();
    g.fillStyle = "#000"; g.fillRect(x, y - lh / 2 - 3, tw + 16, lh * rows.length + 6); rows.forEach((r, i) => { g.fillStyle = r[1]; g.fillText(r[0], x + 8, y + i * lh + px * 0.36); }); g.globalAlpha = 1; };
  const v0 = (f: Vital) => valueAt(f, 0).toFixed(f === "t_core" ? 1 : 0), [G, C, Y, P] = LANES.map((l) => l.color);
  say(at.tip, -150, 70, [[`Heart rate ${v0("hr")} /min`, G], [`Oxygen ${v0("spo2")} %`, C]], 0.525, 0.61);
  say(at.chest, 170, -110, [["Goes on the chest", "#fff"], [`Temperature ${v0("t_core")} °C`, P]], 0.68, 0.76); say(at.motion, -130, 72, [["Goes on the chest", "#fff"], ["Movement", "#fff"]], 0.725, 0.76);
  say(at.camera, -150, 60, [["Goes above the bed", "#fff"], [`Breathing ${v0("resp_rate")} /min`, Y]], 0.82, 0.88);
}

/** How bright something is at a distance. */
const near = (d: number) => clamp(1 - (1 - d) * 3.2, 0.3, 1);

/** Hour lines on the back wall and on the floor. They mark real hours, and give the lines a place to stand. */
function space(g: CanvasRenderingContext2D, c: View, X: (t: number) => number, now: number, from: number, back: number, every: number, pr: Lens = c.pr, a = c.room) {
  const wall = c.w * 0.42, front = -c.w * 0.3, low = c.laneTop(3) + c.laneH + (c.phone ? 10 : 16), high = c.laneTop(0) - c.h * 0.1, px = 14; g.strokeStyle = "#fff"; g.lineWidth = 1; g.font = `400 ${px}px "IBM Plex Sans", Arial, sans-serif`; g.textAlign = "center";
  for (let t = Math.max(from, Math.ceil((now - back) / every) * every); t <= now + 3; t += every) { const x = X(t), p0 = pr(x, high, wall), p1 = pr(x, low, wall), p2 = pr(x, low, front), k = a * near(pr(x, low)[2]) * clamp((c.w * 1.1 - p1[0]) / (c.w * 0.2));
    if (p2[0] < -c.w * 0.4 || k <= 0) continue; g.globalAlpha = 0.13 * k; g.beginPath(); g.moveTo(p0[0], p0[1]); g.lineTo(p1[0], p1[1]); g.stroke(); g.globalAlpha = 0.3 * k; g.beginPath(); g.moveTo(p1[0], p1[1]); g.lineTo(p2[0], p2[1]); g.stroke();
    const q = pr(x, low, -c.w * 0.04); if (t <= now + 1e-6 && q[0] > c.margin + 10 && q[1] < c.h - 74) { const s = `${+t.toFixed(1)} h`, tw = g.measureText(s).width; g.globalAlpha = 1; g.fillStyle = "#000"; g.fillRect(q[0] - tw / 2 - 5, q[1] - 11, tw + 10, 20); g.globalAlpha = 0.8 * k; g.fillStyle = "#fff"; g.fillText(s, q[0], q[1] + 4); } }
  for (const deep of [wall, wall * 0.5, 0]) { const l = pr(c.headX - c.w * 1.3, low, deep), r = pr(c.headX + c.w * 0.7, low, deep); g.globalAlpha = 0.16 * a; g.beginPath(); g.moveTo(l[0], l[1]); g.lineTo(r[0], r[1]); g.stroke(); }
  g.globalAlpha = 1; g.textAlign = "left";
}

/* ---------------- after Bed 4: the four lines join into one, which is Bed 6's, and that one runs on into the morning */
export const REVIEW = six.t[six.status.indexOf("REVIEW")], ASK_H = 25 + 10 / 12, INK = "#111412", MORNING = "#f2f5f4";
const T6 = six.t, END6 = T6[T6.length - 1];
/** What the models said at an hour, 0 to 1 each. */
export function modelsAt(t: number) { const x = clamp((t - T6[0]) / STEP, 0, T6.length - 1), i = Math.min(T6.length - 2, Math.floor(x)); return six.models.map((m) => mix(m[i], m[i + 1], x - i)); }

export type Six = ReturnType<typeof sixth>;
/** The camera for Bed 6 and the morning. X(t) is Bed 6's hour on the screen, base the height of the line once it lies flat. */
export function sixth(w: number, h: number, p: number) {
  const phone = w < 760, margin = phone ? 20 : 48, E = w - margin, home = w * (phone ? 0.6 : 0.64), join = w * 0.55, pph = w * (phone ? 0.34 : 0.27), start = E + join, stop = start + (END6 - T6[0]) * pph, ask = start + (ASK_H - T6[0]) * pph;
  const r = ease(part(p, AT.rejoin)), run = stop - ask + w * 1.55;
  const world = E + w * 0.66 * ease(part(p, [AT.join[0], at(19.4)])) + (ask - E - w * 0.66) * ease(part(p, [at(19), AT.join[1]])) + run * r, tip = mix(mix(E, home, ease(part(p, [AT.join[0], at(18.9)]))), w * 1.06, ease(part(p, [at(23), at(23.8)]))), slide = world - tip;
  const top = h * (phone ? 0.43 : 0.4), tall = h * (phone ? 0.29 : 0.38), base = h * (phone ? 0.6 : 0.64), turn = (phone ? 0.2 : 0.3) * ease(part(p, [at(19.3), at(20.4)])) * (1 - ease(part(p, [AT.rejoin[0], at(23.5)])));
  return { w, h, phone, margin, tip, slide, start: start - slide, stop: stop - slide, E: E - slide, now: T6[0] + (Math.min(world, stop) - start) / pph, X: (t: number) => start + (t - T6[0]) * pph - slide, Y: (m: number) => top + (1 - m) * tall, top, tall, base, room: turn / (phone ? 0.2 : 0.3), pr: lens(w, tip, h * 0.5, turn), pph };
}

/** Where the light has reached, in pixels from the left. */
export function edgeAt(w: number, p: number) { const k = part(p, AT.dawn); return k <= 0 ? -w : k >= 1 ? w * 2 : mix(-w * 0.03, w * 1.02, k < 0.5 ? 4 * k ** 3 : 1 - (2 - 2 * k) ** 3 / 2); }

function after(g: CanvasRenderingContext2D, w: number, h: number, p: number, c: View) {
  const q = sixth(w, h, p), edge = edgeAt(w, p), dark = edge < w; if (!dark && p > AT.caught[0] - at(0.6)) { g.fillStyle = MORNING; g.fillRect(0, 0, w, h); return morning(g, w, h, p); }
  if (dark) { if (q.E > -80) { g.save(); g.translate(-q.slide, 0); bed4End(g, c); g.restore(); } g.save(); g.beginPath(); g.rect(Math.max(0, edge), 0, w, h); g.clip(); path(g, q, "#fff", c); g.restore(); }
  if (edge > -w * 0.5) {                                                   // sunrise in flat steps, brightest at the edge
    const step = (a: number, b: number, color: string) => { g.fillStyle = color; g.fillRect(edge + a * w, 0, (b - a) * w, h); }; g.globalCompositeOperation = "destination-over"; const k = Math.sin(Math.PI * clamp(edge / w)) ** 0.5; step(0, 0.045 * k, "#7d7d7d"); step(0, 0.12 * k, "#454545"); step(0, 0.24 * k, "#1f1f1f"); g.globalCompositeOperation = "source-over";
    g.fillStyle = MORNING; g.fillRect(0, 0, Math.max(0, edge), h); g.save(); g.beginPath(); g.rect(0, 0, Math.max(0, edge), h); g.clip(); path(g, q, INK, c); g.restore(); g.fillStyle = "#fff"; g.fillRect(edge - (q.phone ? 4 : 8), 0, q.phone ? 4 : 8, h); }
}
/** Bed 4 as scene 5 leaves it, sliding away to the left. */
function bed4End(g: CanvasRenderingContext2D, c: View) {
  const thick = c.phone ? 2.25 : 3, top = c.laneTop(0) - 30, low = c.laneTop(3) + c.laneH, a = Math.max(0, Math.floor((c.now - (c.headX + 40) / c.pph) / STEP) - 1);
  LANES.forEach(({ f }, i) => { g.globalAlpha = i === 2 ? 1 : 0.2; g.fillStyle = BAND; g.beginPath(); const B = bed.normal[f], e = Math.min(N - 1, Math.round(ONSET / STEP)); for (let j = a; j <= e; j++) g.lineTo(c.X(T[j]), c.Y(i, B[j][1])); for (let j = e; j >= a; j--) g.lineTo(c.X(T[j]), c.Y(i, B[j][0])); g.fill(); });
  LANES.forEach(({ f, color }, i) => { const v = FILLED[f].v, gap = FILLED[f].gap, e = Math.round(ONSET / STEP), al = i === 2 ? 1 : 0.2; g.strokeStyle = color; for (let j = a; j < e; j++) { const lost = gap[j] || gap[j + 1], r = Math.round(v[j]), out = f !== "t_core" && (r > bed.normal[f][j][1] || r < bed.normal[f][j][0]); g.globalAlpha = al * (lost ? 0.55 : 1); g.lineWidth = lost ? thick * 0.6 : out ? thick * 1.9 : thick; g.beginPath(); g.moveTo(c.X(T[j]), c.Y(i, v[j])); g.lineTo(c.X(T[j + 1]), c.Y(i, v[j + 1])); g.stroke(); } });
  g.globalAlpha = 1; g.fillStyle = RED; g.fillRect(c.alertX - (c.phone ? 1.5 : 2), top, c.phone ? 3 : 4, low - top);
  g.strokeStyle = "#fff"; g.lineWidth = 2; g.setLineDash([6, 5]); g.beginPath(); g.moveTo(c.headX, top); g.lineTo(c.headX, low); g.stroke(); g.setLineDash([]);
}

/** The line itself: four become one, one becomes three where the models disagree, and three become one again. */
function path(g: CanvasRenderingContext2D, q: Six, color: string, c4: View) {
  const { pr } = q, thick = q.phone ? 2.25 : 3, tipX = q.tip, night = color === "#fff", y0 = q.Y(modelsAt(T6[0])[0]);
  if (night && q.room > 0.01) { const c = { ...q, headX: q.tip, laneTop: (i: number) => (i ? q.top + q.tall : q.top), laneH: 0 } as unknown as View; space(g, c, q.X, q.now, T6[0], 1.8 * q.w / q.pph, 0.5, pr, q.room); }
  const join4 = LANES.map(({ f }, i) => c4.Y(i, valueAt(f, ONSET)));
  if (q.start > -60) LANES.forEach((l, i) => { const n = 48, X = (k: number) => mix(q.E, q.start, k / n); const pts: [number, number][] = []; for (let k = 0; k <= n; k++) { const x = Math.min(tipX, X(k)), u = clamp((x - q.E) / (q.start - q.E)), s = pr(x, mix(join4[i], y0, u * u * u * (u * (6 * u - 15) + 10))); pts.push([s[0], s[1]]); if (X(k) >= tipX) break; }
    g.globalAlpha = 1; wire(g, pts, l.color, thick, mix(i === 2 ? 1 : 0.2, 1, clamp((tipX - q.E) / 200))); if (tipX < q.start) dot(g, pts[pts.length - 1][0], pts[pts.length - 1][1], l.color, q.phone); });
  if (tipX <= q.start) return;
  // 0, 50 and 100 percent, behind the lines
  if (night && q.room > 0.01) { g.font = '400 14px "IBM Plex Sans", Arial, sans-serif'; for (const m of [0, 0.5, 1]) { const a = pr(q.start, q.Y(m)), b = pr(tipX, q.Y(m)); g.globalAlpha = 0.28 * q.room; g.strokeStyle = "#fff"; g.lineWidth = 1; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); } g.globalAlpha = 1; }
  if (night && q.now > REVIEW - 0.25) { const x = pr(q.X(REVIEW), q.Y(1) - 34), y = pr(q.X(REVIEW), q.Y(0) + 6), k = ease(clamp((q.now - REVIEW) / 0.12)); if (k > 0) { g.fillStyle = "#ffb000"; const lw = q.phone ? 3 : 4; g.beginPath(); g.moveTo(x[0] - lw / 2, mix(y[1], x[1], k)); g.lineTo(x[0] + lw / 2, mix(y[1], x[1], k)); g.lineTo(y[0] + lw / 2, y[1]); g.lineTo(y[0] - lw / 2, y[1]); g.fill(); } }
  const n = T6.length - 1, ends: [number, number][] = [];
  six.models.forEach((m) => { const pts: [number, number][] = []; for (let i = 0; i <= n; i++) { if (q.X(T6[i]) > tipX) break; const s = pr(q.X(T6[i]), q.Y(m[i])); pts.push([s[0], s[1]]); } if (q.now < END6 - 1e-6) { const i = Math.min(n - 1, Math.floor((q.now - T6[0]) / STEP + 1e-6)), s = pr(tipX, q.Y(mix(m[i], m[i + 1], (q.now - T6[i]) / STEP))); pts.push([s[0], s[1]]); }
    if (night) wire(g, pts, color, thick); else { g.strokeStyle = color; g.lineWidth = thick; g.beginPath(); for (const s of pts) g.lineTo(s[0], s[1]); g.stroke(); } ends.push(pts[pts.length - 1]); });
  if (q.now < END6 - 1e-6) { for (const e of ends) dot(g, e[0], e[1], color, q.phone);
    // each model's own answer at the moving point; answers that are close share a label
    if (night && tipX < q.w * 0.7) { const said = six.models.map((_, i) => ({ m: modelsAt(q.now)[i], y: ends[i][1] })).sort((a, b) => b.m - a.m), groups: { m: number; y: number }[][] = []; for (const s of said) { const last = groups[groups.length - 1]; if (last && Math.abs(last[0].y - s.y) < 56) last.push(s); else groups.push([s]); }
      const px = q.phone ? 22 : 34, x = tipX + (q.phone ? 14 : 28), few = ["", "One model", "Two models", "All three models"], share = (m: number) => Math.min(99, Math.round(m * 100)); g.fillStyle = color; g.textAlign = "left"; g.globalAlpha = clamp((q.now - T6[0]) / 0.2) * (1 - part(tipX, [q.w * 0.66, q.w * 0.7]));
      for (const s of groups) { const y = s.reduce((a, b) => a + b.y, 0) / s.length, a = share(s[0].m), b = share(s[s.length - 1].m); g.font = `400 ${q.phone ? 14 : 16}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(few[s.length], x, y - px * 0.45); g.font = `400 ${px}px "IBM Plex Sans", Arial, sans-serif`; g.fillText(a === b ? `${a}%` : `${b}–${a}%`, x, y + px * 0.62); } g.globalAlpha = 1; }
    return; }
  // and on, level, into the morning
  g.strokeStyle = color; g.lineWidth = thick; g.beginPath(); const y1 = q.Y(six.models[0][n]), wide = q.w * 0.5; for (let k = 0; k <= 40; k++) { const x = q.stop + (k / 40) * wide; if (x > tipX) break; g.lineTo(x, mix(y1, q.base, ease(k / 40))); } if (tipX > q.stop + wide) g.lineTo(tipX, q.base); g.stroke();
}

/* ---------------- the morning: the line splits in two, Prodrome and NEWS2, and carries the results */
const P1 = tested.prodrome, N2 = tested.news2;
export const RESULT = { septic: tested.septic, patients: tested.patients, caught: [Math.round(P1.patients_detected * tested.septic), Math.round(N2.patients_detected * tested.septic)], hours: [P1.median_hours_warning, N2.median_hours_warning], alarms: [Math.round(P1.false_alarms_per_patient_day * 100), Math.round(N2.false_alarms_per_patient_day * 100)], checks: Math.round(P1.reviews_per_patient_day * 100) };
export function rows(w: number, h: number) { const phone = w < 760; return { left: phone ? 20 : 48, right: w - (phone ? 20 : 48), y: [h * (phone ? 0.5 : 0.56), h * (phone ? 0.67 : 0.75)] }; }
const HOURS_SHOWN = 4.5;
function morning(g: CanvasRenderingContext2D, w: number, h: number, p: number) {
  const r = rows(w, h), phone = w < 760, base = h * (phone ? 0.6 : 0.64), split = ease(part(p, [AT.caught[0] - at(0.45), AT.caught[0]])), join = ease(part(p, AT.quiet)), wide = r.right - r.left, thick = phone ? 2 : 3, last = h * (phone ? 0.66 : 0.62);
  const beats = ease(part(p, [AT.caught[0], AT.caught[1]])) * (1 - ease(part(p, [AT.warning[0] - at(0.25), AT.warning[0]]))), warn = ease(part(p, AT.warning)) * (1 - ease(part(p, [AT.alarms[0] - at(0.25), AT.alarms[0]]))), marks = part(p, AT.alarms), gone = ease(part(p, [AT.quiet[0] - at(0.25), AT.quiet[0]]));
  [0, 1].forEach((i) => {
    const y = mix(mix(base, r.y[i], split), last, join), color = i ? "#646a67" : INK, tall = h * (phone ? 0.08 : 0.115); if (i && join >= 1) return; g.strokeStyle = color; g.globalAlpha = i ? split : 1;
    g.lineWidth = i ? thick * 0.8 : thick; g.beginPath(); g.moveTo(-4, y); const n = RESULT.septic, hit = RESULT.caught[i], live = part(p, AT.open) > 0 && !i;
    if (beats > 0.001) { g.lineTo(r.left, y); for (let k = 0; k <= n * 12; k++) { const u = k / 12, one = Math.floor(u), on = one < hit ? ease(clamp(part(p, AT.caught) * 1.6 - (one / n) * 0.6)) : 0; g.lineTo(r.left + (u / n) * wide, y - tall * beats * on * spike(u - one)); } g.lineTo(w + 4, y); }
    else if (live) { const k = ease(part(p, AT.open)), v = WARD_HR; g.lineTo(r.left, y); v.forEach((x, j) => g.lineTo(r.left + (j / (v.length - 1)) * wide, y - k * h * 0.13 * x)); g.lineTo(w + 4, y - k * h * 0.13 * v[v.length - 1]); }
    else g.lineTo(w + 4, y); g.stroke();
    if (warn > 0.001) { const len = (RESULT.hours[i] / HOURS_SHOWN) * wide * warn; g.fillStyle = color; g.fillRect(r.right - len, y - (phone ? 7 : 11), len, phone ? 14 : 22); g.fillStyle = MORNING; g.strokeStyle = INK; }
    if (marks > 0 && gone < 1) { const many = RESULT.alarms[i]; g.strokeStyle = "#c4161c"; g.lineWidth = phone ? 2.5 : 5; g.beginPath(); for (let k = 0; k < many; k++) { const on = ease(clamp(marks * 1.5 - (k / 55) * 0.5)) * (1 - gone); if (on <= 0) continue; const x = r.left + ((k + 0.5) / 55) * wide; g.moveTo(x, y); g.lineTo(x, y - tall * 0.95 * on); } g.stroke(); }
  });
  g.globalAlpha = 1;
  // hours before sepsis, to the right-hand edge where it starts
  if (warn > 0.001) { const y = r.y[1] + (phone ? 26 : 34); g.globalAlpha = warn; g.strokeStyle = INK; g.fillStyle = INK; g.lineWidth = 1; g.font = `400 ${phone ? 14 : 16}px "IBM Plex Sans", Arial, sans-serif`; for (let t = 0; t <= 4; t++) { const x = r.right - (t / HOURS_SHOWN) * wide; g.beginPath(); g.moveTo(x, t ? r.y[1] + 11 : r.y[0] - 22); g.lineTo(x, y - 14); g.stroke(); g.globalAlpha = warn; g.textAlign = t ? "center" : "right"; if (!phone || t !== 1) g.fillText(t ? `${t} h` : "Sepsis starts", x, y + 4); } g.textAlign = "left"; g.globalAlpha = 1; }
}
/** One patient on the line of results: a single beat, flat at both ends. */
const spike = (u: number) => { const g = (c: number, s: number, a: number) => a * Math.exp(-(((u - c) / s) ** 2)); return g(0.42, 0.05, -0.16) + g(0.52, 0.06, 1) + g(0.63, 0.05, -0.25); };
/** Bed 4's heart rate over the 12 hours the ward shows, 0 to 1 of its own height, gaps joined. */
export const WARD_HR = (() => { const raw = bed.ward as (number | null)[], v = raw.map((x, i) => { if (x != null) return x; let a = i, b = i; while (a >= 0 && raw[a] == null) a--; while (b < raw.length && raw[b] == null) b++; const p = raw[a] ?? raw[b]!, n = raw[b] ?? p; return p + ((n - p) * (i - a)) / Math.max(1, b - a); }), lo = Math.min(...v), hi = Math.max(...v); return v.map((x) => (x - lo) / (hi - lo)); })();
