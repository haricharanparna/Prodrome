// The scene after the opening: the heartbeat line comes apart into a hand, and each sensor sends its line off to the right.
import bed from "./saved/bed4.json";
import type { Seen } from "./hand";

export type Vital = "hr" | "spo2" | "resp_rate" | "t_core";
export const LANES: { f: Vital; name: string; unit: string; color: string; d: number; from: string }[] = [
  { f: "hr", name: "Heart rate", unit: "/min", color: "#ff9d97", d: 0, from: "Fingertip" },
  { f: "spo2", name: "Oxygen", unit: "%", color: "#45d6ee", d: 0, from: "Fingertip" },
  { f: "resp_rate", name: "Breathing", unit: "/min", color: "#f5e663", d: 0, from: "Camera" },
  { f: "t_core", name: "Temperature", unit: "°C", color: "#e3b1ff", d: 1, from: "Chest" },
];
/** The first heartbeat line. */
const PULSE = "#ff4d52";
export const START_HR = bed.v.hr[0] as number;
/** How many screens of scrolling the scene takes, and how far into the hand's camera path it goes. */
export const SCENE = 6.4;
const REST = 0.05, END = 0.895;
/** Where the scene is, 0 to 1: p is the share of the scroll. `inScene` is the way back. */
export const step = (p: number) => part(p, [REST, 1]) * END, inScene = (s: number) => REST + (s / END) * (1 - REST);
export const LIT = { finger: [0.49, 0.53], chest: [0.655, 0.685], motion: [0.7, 0.73], camera: [0.795, 0.825] } as const;

const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
export const ease = (x: number) => x * x * (3 - 2 * x);
export const part = (p: number, [a, b]: readonly [number, number]) => clamp((p - a) / (b - a));

/** One heartbeat, 0 to 1 in time, about -0.25 to 1 in height. The shape is a drawing; its pace is Bed 4's own heart rate. */
export function beat(u: number) {
  const g = (c: number, w: number, h: number) => h * Math.exp(-(((u - c) / w) ** 2));
  return g(0.2, 0.035, 0.13) + g(0.335, 0.011, -0.16) + g(0.365, 0.0125, 1) + g(0.397, 0.012, -0.27) + g(0.6, 0.055, 0.23);
}

/** The heartbeat line, in pixels: middle, height, width of one beat, and how far it has moved along. */
export function heartbeat(w: number, h: number, p: number) {
  const phone = w < 760; return { mid: h * (phone ? 0.34 : 0.38), amp: phone ? h * 0.16 : Math.min(h * 0.24, Math.max(60, h * 0.38 - 132)), pace: phone ? 170 : 290, phase: (Math.min(p, REST) / REST) * w * 0.08 };
}

/** seen: where the sensors are on the screen, once the hand is there. */
export function paint(g: CanvasRenderingContext2D, w: number, h: number, p: number, seen?: Seen) {
  g.clearRect(0, 0, w, h); g.lineJoin = g.lineCap = "round"; const phone = w < 760, s = step(p), thick = phone ? 2.25 : 3;
  // from its left end the line comes apart into the points of the hand
  if (s < 0.19) {
    const b = heartbeat(w, h, p), gone = s <= 0 ? 0 : ((part(s, [0, 0.19]) - 0.07) / 0.56 / 0.94 - 0.03 / 0.94) * w, left = Math.max(0, gone); g.strokeStyle = PULSE;
    if (left < w) { g.beginPath(); for (let x = left; x <= w + 2; x += 2) { const X = Math.min(x, w); g.lineTo(X, b.mid - b.amp * beat(((X + b.phase) / b.pace) % 1)); } g.globalAlpha = 0.1; g.lineWidth = thick * 3.4; g.stroke(); g.globalAlpha = 1; g.lineWidth = thick; g.stroke(); dot(g, w, b.mid - b.amp * beat(((w + b.phase) / b.pace) % 1), PULSE, phone); }
  }
  if (seen && s > 0.4) sensors(g, { w, h, phone, margin: phone ? 20 : 48 }, s, seen);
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

/** What the sensors read, drawn over the picture: each reading beside its sensor, and the four lines that leave them. */
function sensors(g: CanvasRenderingContext2D, c: { w: number; h: number; phone: boolean; margin: number }, s: number, at: Seen) {
  const u = c.phone ? 0.55 : 1;
  // each line leaves the exact place its sensor reads and runs off to the right
  LANES.forEach(({ f, color }, i) => {
    const q = SOURCE[i], k = ease(part(s, q.go)); if (k <= 0) return; const from = at[q.from], x0 = from.x, y0 = from.y + q.up * 5, x1 = c.w + 40, y1 = (c.phone ? [0.315, 0.345, 0.4, 0.83] : [0.24, 0.275, 0.33, 0.83])[i] * c.h;
    // once the view moves on, the fingertip's two lines rise early, so they pass above the other sensors
    const bend = Math.max(60, Math.abs(x1 - x0) * 0.5), up = q.from === "tip" ? ease(part(s, [0.6, 0.7])) : 0, near = bend * (1 - 0.65 * up), far = bend * (1 + 0.6 * up), n = 64, pts: [number, number][] = [];
    for (let j = 0; j <= Math.ceil(n * k); j++) { const t = Math.min(k, j / n), v = 1 - t; pts.push([v * v * v * x0 + 3 * v * v * t * (x0 + near) + 3 * v * t * t * (x1 - far) + t * t * t * x1, v * v * v * y0 + 3 * v * v * t * y0 + 3 * v * t * t * y1 + t * t * t * y1]); }
    wire(g, pts, color, c.phone ? 2.25 : 3); const [x, y] = pts[pts.length - 1]; dot(g, x, y, color, c.phone);
  });
  // the first reading each sensor takes, at 0 h, and where the sensor goes on a real patient
  const say = (q: { x: number; y: number }, dx: number, dy: number, rows: [string, string][], on: number, off: number) => {
    const a = part(s, [on, on + 0.02]) * (1 - part(s, [off, off + 0.02])); if (a <= 0) return; const px = c.phone ? 14 : 16, lh = px + 7; g.font = `400 ${px}px "IBM Plex Sans", Arial, sans-serif`; g.textAlign = "left";
    const tw = Math.max(...rows.map((r) => g.measureText(r[0]).width)), left = dx < 0, x = Math.max(c.margin, Math.min(c.w - c.margin - tw - 16, q.x + dx * u - (left ? tw + 16 : 0))), y = q.y + dy * u, k = ease(a);
    g.globalAlpha = a; g.strokeStyle = rows[rows.length - 1][1]; g.lineWidth = 1; g.beginPath(); g.moveTo(q.x, q.y); g.lineTo(mix(q.x, left ? x + tw + 16 : x, k), mix(q.y, y + 0.5, k)); g.stroke();
    g.fillStyle = "#1f0306"; g.beginPath(); g.roundRect(x, y - lh / 2 - 6, tw + 16, lh * rows.length + 12, 8); g.fill(); g.beginPath(); g.arc(q.x, q.y, 4, 0, 7); g.fillStyle = rows[rows.length - 1][1]; g.fill(); rows.forEach((r, i) => { g.fillStyle = r[1]; g.fillText(r[0], x + 8, y + i * lh + px * 0.36); }); g.globalAlpha = 1; };
  const v0 = (f: Vital) => (bed.v[f][0] as number).toFixed(f === "t_core" ? 1 : 0), [G, C, Y, P] = LANES.map((l) => l.color);
  say(at.tip, -150, 70, [[`Heart rate ${v0("hr")} /min`, G], [`Oxygen ${v0("spo2")} %`, C]], 0.525, 0.61);
  say(at.chest, 170, -110, [["Goes on the chest", "#fff"], [`Temperature ${v0("t_core")} °C`, P]], 0.68, 0.76); say(at.motion, -130, 72, [["Goes on the chest", "#fff"], ["Movement", "#fff"]], 0.725, 0.76);
  say(at.camera, -150, 60, [["Goes above the bed", "#fff"], [`Breathing ${v0("resp_rate")} /min`, Y]], 0.82, 0.88);
}

/** Where the ward's own line will be when the page hands over to it (app.js, arrive). */
export function rows(w: number) { const m = w < 760 ? 20 : 48; return { left: m, right: w - m }; }
/** Bed 4's heart rate over the 12 hours the ward shows, 0 to 1 of its own height, gaps joined. */
export const WARD_HR = (() => { const raw = bed.ward as (number | null)[], v = raw.map((x, i) => { if (x != null) return x; let a = i, b = i; while (a >= 0 && raw[a] == null) a--; while (b < raw.length && raw[b] == null) b++; const p = raw[a] ?? raw[b]!, n = raw[b] ?? p; return p + ((n - p) * (i - a)) / Math.max(1, b - a); }), lo = Math.min(...v), hi = Math.max(...v); return v.map((x) => (x - lo) / (hi - lo)); })();
