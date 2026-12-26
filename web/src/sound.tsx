// Every sound on the page, made here from waves and noise, so there are no sound files and it works offline.
// Browsers stay silent until the first click, tap or key press, so that is when the sound starts.
// A slow chord sits under everything and changes with each section. The notes on top always fit that chord.
import { useEffect, useRef, useSyncExternalStore } from "react";
import type { MotionValue } from "motion/react";

const KEY = "prodrome-sound";
let wanted = (() => { try { return localStorage.getItem(KEY) !== "off"; } catch { return true; } })(), allowed = true;
let ctx: AudioContext | null = null, out: GainNode, room: GainNode, hiss: AudioBuffer, blood: GainNode, dread: GainNode, dreadTone: BiquadFilterNode, deep: OscillatorNode, pad: { o: OscillatorNode[]; g: GainNode; f: BiquadFilterNode }, rise: { g: GainNode; o: OscillatorNode[]; f: BiquadFilterNode }, warm: WaveShaperNode;
const heard = new Set<() => void>(), tell = () => heard.forEach((f) => f());
const live = () => (ctx && wanted && allowed && ctx.state === "running" ? ctx : null);

/** One chord, how bright and how loud, for each part of the page. */
const MOODS: Record<string, { notes: number[]; bright: number; loud: number }> = {
  "s-top": { notes: [73.4, 110, 146.8, 174.6], bright: 420, loud: 0.8 }, "s-kit": { notes: [58.3, 116.5, 174.6, 293.7], bright: 850, loud: 0.8 }, "s-why": { notes: [73.4, 110, 146.8, 164.8], bright: 260, loud: 0.6 },
  "s-steps": { notes: [87.3, 130.8, 220, 261.6], bright: 1100, loud: 0.75 }, "s-night": { notes: [73.4, 110, 155.6, 220], bright: 340, loud: 0.8 }, "s-unsure": { notes: [73.4, 98, 146.8, 196], bright: 520, loud: 0.7 },
  "c-why": { notes: [73.4, 110, 146.8, 164.8], bright: 220, loud: 0.7 }, "c-night": { notes: [73.4, 110, 155.6, 220], bright: 240, loud: 0.7 }, "c-results": { notes: [87.3, 130.8, 174.6, 261.6], bright: 700, loud: 0.7 },
  "s-results": { notes: [87.3, 130.8, 174.6, 329.6], bright: 800, loud: 0.55 }, "s-limits": { notes: [73.4, 110, 146.8, 220], bright: 300, loud: 0.35 }, end: { notes: [73.4, 110, 185, 293.7], bright: 1000, loud: 0.85 } };
const NOTES = [293.7, 349.2, 440, 523.3, 587.3, 698.5, 880, 1046.5];                                                 // D minor, without the notes that clash

function build() {
  const c = (ctx = new AudioContext()), rate = c.sampleRate, osc = (type: OscillatorType, f: number, to: AudioNode, tune = 0) => { const o = c.createOscillator(); o.type = type; o.frequency.value = f; o.detune.value = tune; o.connect(to); o.start(); return o; }, gain = (v: number, to: AudioNode) => { const g = c.createGain(); g.gain.value = v; g.connect(to); return g; }, lfo = (v: number, p: AudioParam) => { const g = c.createGain(); g.gain.value = v; g.connect(p); return g; }, low = (f: number, to: AudioNode, q = 0.5) => { const b = c.createBiquadFilter(); b.type = "lowpass"; b.frequency.value = f; b.Q.value = q; b.connect(to); return b; };
  const limit = c.createDynamicsCompressor(); limit.threshold.value = -9; limit.ratio.value = 14; limit.attack.value = 0.003; limit.release.value = 0.22; const top = c.createWaveShaper(); top.curve = Float32Array.from({ length: 2049 }, (_, i) => { const x = i / 1024 - 1, a = Math.abs(x); return Math.sign(x) * (a < 0.7 ? a : 0.7 + 0.25 * Math.tanh((a - 0.7) / 0.25)); }); limit.connect(top).connect(c.destination); out = gain(0, limit);
  hiss = c.createBuffer(2, rate * 4, rate); for (let ch = 0; ch < 2; ch++) { const d = hiss.getChannelData(ch); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; }
  // a large, dark space with a long tail that loses its brightness as it fades
  const tail = c.createBuffer(2, rate * 3.6, rate); for (let ch = 0; ch < 2; ch++) { const t = tail.getChannelData(ch); let was = 0; for (let i = 0; i < t.length; i++) { const k = i / t.length; was += (Math.random() * 2 - 1 - was) * (0.45 * (1 - k) ** 2 + 0.03); t[i] = was * (1 - k) ** 2.6 * Math.min(1, i / (rate * 0.012)); } } const verb = c.createConvolver(); verb.buffer = tail; verb.connect(gain(0.8, out)); room = gain(0.7, verb);
  warm = c.createWaveShaper(); warm.curve = Float32Array.from({ length: 1025 }, (_, i) => Math.tanh((i / 512 - 1) * 2.2) / Math.tanh(2.2)); warm.connect(out); warm.connect(gain(0.22, room));
  // the chord: a string section spread across the room, a choir singing "oo" above it, and one deep note underneath
  { const g = gain(0, out), f = low(400, g, 0.4), o: OscillatorNode[] = [], choir = gain(0.12, g); g.connect(gain(0.75, room)); const mouth = [[380, 5, 1], [820, 7, 0.45], [2500, 9, 0.1]].map(([at, q, v]) => { const b = c.createBiquadFilter(); b.type = "bandpass"; b.frequency.value = at; b.Q.value = q; b.connect(gain(v, choir)); return b; }), sway = c.createGain(); sway.gain.value = 5; osc("sine", 4.6, sway);
    MOODS["s-top"].notes.forEach((n, i) => { for (const [k, tune] of [[-1, -9], [0, 0], [1, 8]]) { const p = c.createStereoPanner(), v = gain(0.13, p); p.pan.value = k * 0.75; p.connect(f); const x = osc("sawtooth", n, v, tune); sway.connect(x.detune); if (!k && i) mouth.forEach((b) => x.connect(b)); o.push(x); } }); osc("sine", 0.07, lfo(90, f.frequency)); osc("sine", 0.11, lfo(0.05, choir.gain)); deep = osc("sine", 36.7, gain(0.5, g)); pad = { o, g, f }; }
  // blood moving past: two bands of air, left and right
  blood = gain(0, out); blood.connect(gain(0.3, room)); { const s = c.createBufferSource(); s.buffer = hiss; s.loop = true; s.connect(low(240, blood, 0.4)); const b = c.createBiquadFilter(); b.type = "bandpass"; b.frequency.value = 520; b.Q.value = 1.4; s.connect(b).connect(gain(0.35, blood)); osc("sine", 0.23, lfo(220, b.frequency)); s.start(); }
  // unease: notes that rub against the chord, trembling
  dread = gain(0, out); dread.connect(gain(0.6, room)); dreadTone = low(260, dread, 3); { const shake = gain(0.6, dreadTone); osc("sine", 1.7, lfo(0.3, shake.gain)); for (const f of [36.7, 38.9, 73.4, 77.8, 110, 116.5]) { osc("sawtooth", f, gain(0.17, shake), -6); osc("sawtooth", f, gain(0.17, shake), 7); } }
  // holding the cell: everything climbs
  { const g = gain(0, out), f = low(300, g, 4); g.connect(gain(0.6, room)); rise = { g, f, o: [36.7, 73.4, 110, 110.6].map((n) => osc("sawtooth", n, gain(0.25, f))) }; const s = c.createBufferSource(); s.buffer = hiss; s.loop = true; s.connect(gain(0.12, f)); s.start(); }
  setMood(place, 0.01);
}
let place = "s-top";
function setMood(id: string, slow = 1.1) { place = id; const m = MOODS[id]; if (!ctx || !m) return; const t = ctx.currentTime; pad.o.forEach((o, i) => o.frequency.setTargetAtTime(m.notes[Math.floor(i / 3)], t, slow * 0.4)); deep.frequency.setTargetAtTime(m.notes[0] / 2, t, slow * 0.4); pad.f.frequency.setTargetAtTime(m.bright, t, slow); pad.g.gain.setTargetAtTime(0.13 * m.loud, t, slow); }
function level() { if (ctx) { const t = ctx.currentTime; out.gain.cancelScheduledValues(t); out.gain.setTargetAtTime(wanted && allowed ? 0.9 : 0, t, 0.08); } }
/** Must be called from a click, tap or key press. */
export function startSound() { if (!wanted || !allowed) return; if (!ctx) { try { build(); } catch { ctx = null; allowed = false; tell(); return; } ctx!.onstatechange = tell; if (place === "s-top") setTimeout(() => sound.wake(), 200); } if (ctx!.state !== "running" && !document.hidden) void ctx!.resume(); level(); tell(); }
function toggle() { const on = !!live(); wanted = !on; try { localStorage.setItem(KEY, wanted ? "on" : "off"); } catch { /* it is only remembered for this visit */ } if (wanted) startSound(); level(); tell(); }

const to = (pan: number, wet: number) => { const c = ctx!, p = c.createStereoPanner(), g = c.createGain(); p.pan.value = Math.max(-0.9, Math.min(0.9, pan)); p.connect(out); g.gain.value = wet; p.connect(g).connect(room); return p; };
/** A plain tone that swells and fades. */
function tone(f: number, at: number, long: number, loud: number, o: { end?: number; type?: OscillatorType; rise?: number; wet?: number; pan?: number; into?: AudioNode } = {}) {
  const c = live(); if (!c) return; const t = c.currentTime + at, s = c.createOscillator(), g = c.createGain(); s.type = o.type ?? "sine"; s.frequency.setValueAtTime(f, t); if (o.end) s.frequency.exponentialRampToValueAtTime(o.end, t + long * 0.55);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud, t + (o.rise ?? 0.008)); g.gain.exponentialRampToValueAtTime(0.0001, t + long); s.connect(g).connect(o.into ?? to(o.pan ?? 0, o.wet ?? 0.4)); s.start(t); s.stop(t + long + 0.02);
}
/** A struck note, like a soft piano in a large hall: each overtone is quieter and dies sooner. bend: how bright. ratio: 2 for a string, anything uneven for metal. */
function glass(f: number, at: number, long: number, loud: number, pan = 0, bend = 2.6, ratio = 2, wet = 1) {
  const c = live(); if (!c) return; const t = c.currentTime + at, p = to(pan, wet), metal = Math.abs(ratio - Math.round(ratio)) > 0.05;
  [1, 2, 3, 4].forEach((n, i) => { const s = c.createOscillator(), g = c.createGain(), end = long / (1 + i * 0.7); s.frequency.value = metal ? f * ratio ** i : f * n * (1 + 0.0004 * n * n); if (s.frequency.value > 9000) return; g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud * [1, 0.17, 0.08, 0.035][i] * bend ** (i ? 0.7 : 0), t + 0.006); g.gain.exponentialRampToValueAtTime(0.0001, t + end); s.connect(g).connect(p); s.start(t); s.stop(t + end + 0.02); });
  air(900, 300, at, 0.05, loud * 0.35, { type: "lowpass", peak: 0.1, left: pan, wet });
}
/** A big skin drum: the pitch falls as the skin settles, with the slap of the stick on top. */
function drum(loud = 1, at = 0, pan = 0) { tone(104, at, 1.5, 0.6 * loud, { end: 43, rise: 0.004, into: warm }); tone(163, at, 0.5, 0.2 * loud, { end: 88, rise: 0.004, wet: 0.9, pan }); air(1500, 160, at, 0.2, 0.3 * loud, { type: "lowpass", peak: 0.03, left: pan, wet: 1 }); }
/** Low brass: it opens up after the first moment, as a player's breath does. */
function brass(notes: number[], at: number, long: number, loud: number) {
  const c = live(); if (!c) return; const t = c.currentTime + at, f = c.createBiquadFilter(), g = c.createGain(); f.type = "lowpass"; f.Q.value = 0.6; f.frequency.setValueAtTime(140, t); f.frequency.exponentialRampToValueAtTime(1300, t + 0.22); f.frequency.exponentialRampToValueAtTime(180, t + long);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud, t + 0.09); g.gain.exponentialRampToValueAtTime(0.0001, t + long); f.connect(g).connect(to(0, 0.9)); for (const n of notes) for (const d of [-8, 0, 7]) { const s = c.createOscillator(); s.type = "sawtooth"; s.frequency.value = n; s.detune.value = d; s.connect(f); s.start(t); s.stop(t + long + 0.02); }
}
/** Air: noise through a filter that slides from one pitch to another, and from one side to the other. */
function air(from: number, end: number, at: number, long: number, loud: number, o: { type?: BiquadFilterType; peak?: number; q?: number; left?: number; right?: number; wet?: number } = {}) {
  const c = live(); if (!c) return; const t = c.currentTime + at, s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(), p = to(o.left ?? 0, o.wet ?? 0.3); s.buffer = hiss; s.loop = true; f.type = o.type ?? "bandpass"; f.Q.value = o.q ?? 0.9; f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(end, t + long); if (o.right != null) p.pan.linearRampToValueAtTime(o.right, t + long);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud, t + long * (o.peak ?? 0.4)); g.gain.exponentialRampToValueAtTime(0.0001, t + long); s.connect(f).connect(g).connect(p); s.start(t, Math.random() * 3); s.stop(t + long + 0.02);
}
let lastTick = 0, lastTap = 0;
const tapped = () => { const c = live(); if (!c || c.currentTime - lastTap < 0.07) return false; lastTap = c.currentTime; return true; };
let lastAir = 0, side = 1, step = 0;
const swell = (g: GainNode, v: number) => { const c = live(); if (!c) return; const t = c.currentTime; g.gain.cancelScheduledValues(t); g.gain.setTargetAtTime(v, t, 0.06); g.gain.setTargetAtTime(0, t + 0.3, 0.2); };   // fades by itself when the picture stops

export const sound = {
  /** The first light: one far drum and a low breath. */
  wake() { drum(0.7); air(120, 420, 0.1, 3.4, 0.1, { type: "lowpass", peak: 0.6, left: -0.6, right: 0.6, wet: 1 }); },
  /** Through the valve: the drum that throws you into the stream. */
  plunge() { drum(1); drum(0.55, 0.19, 0.4); air(160, 2400, 0, 1.5, 0.22, { left: -0.9, right: 0.9, peak: 0.25, q: 0.6, wet: 0.9 }); brass([36.7, 73.4], 0.02, 2.2, 0.07); },
  /** Something is wrong: two low strings slide apart by a half step. */
  omen(loud = 1) { drum(0.6 * loud); for (const [a, b, pan] of [[73.4, 77.8, -0.5], [73.4, 69.3, 0.5], [146.8, 155.6, 0]]) tone(a, 0.05, 3.2, 0.05 * loud, { end: b, type: "sawtooth", rise: 0.7, wet: 0.9, pan }); },
  /** The body answers: drums, closing in. */
  march() { [0, 0.42, 0.84, 1.05, 1.26].forEach((t, i) => drum(0.34 + 0.08 * i, t, i % 2 ? 0.5 : -0.5)); },
  /** Everything stops. Only the heartbeat is left. */
  hush() { const c = live(); if (!c) return; const t = c.currentTime; air(3000, 90, 0, 0.7, 0.16, { type: "lowpass", peak: 0.04, wet: 1 }); pad.g.gain.cancelScheduledValues(t); pad.g.gain.setTargetAtTime(0.0001, t, 0.12); pad.g.gain.setTargetAtTime(0.13 * MOODS["s-top"].loud, t + 6, 1.5); },
  /** Two valves closing, heard through the chest: a deep push with a little warmth so small speakers carry it too. */
  lub(loud = 1) { if (loud < 0.03) return; tone(92, 0, 0.42, 0.62 * loud, { end: 41, rise: 0.012, into: warm }); tone(168, 0, 0.13, 0.2 * loud, { end: 80, type: "triangle", into: warm }); air(300, 90, 0, 0.12, 0.3 * loud, { type: "lowpass", peak: 0.12, wet: 0.5 }); },
  dub(loud = 1) { if (loud < 0.03) return; tone(118, 0, 0.26, 0.38 * loud, { end: 56, rise: 0.008, into: warm }); tone(215, 0, 0.08, 0.12 * loud, { end: 120, type: "triangle", into: warm }); air(420, 140, 0, 0.08, 0.16 * loud, { type: "lowpass", peak: 0.12, wet: 0.5 }); },
  /** Plays the two halves of a heartbeat when a picture's own clock passes them. */
  beat(was: number, now: number, one: number, two: number, loud = 1) { if (passed(was, now, one)) sound.lub(loud); if (passed(was, now, two)) sound.dub(loud); },
  flow(v: number) { swell(blood, 0.32 * v); }, dread(v: number) { swell(dread, 0.12 * v); if (live()) dreadTone.frequency.setTargetAtTime(200 + 700 * v * v, ctx!.currentTime, 0.2); },
  /** The first cell is being held, 0 to 1. */
  hold(v: number) { if (!live()) return; const t = ctx!.currentTime; swell(rise.g, 0.2 * v * v); rise.f.frequency.setTargetAtTime(260 + 2600 * v * v, t, 0.05); [36.7, 73.4, 110, 110.6].forEach((n, i) => rise.o[i].frequency.setTargetAtTime(n * (1 + v), t, 0.05)); },
  /** It lets go: a deep hit, then glass falling through a long space. */
  burst() { drum(1.1); tone(70, 0, 3, 0.45, { end: 28, rise: 0.01, into: warm }); air(1800, 70, 0, 1.6, 0.34, { type: "lowpass", peak: 0.03, wet: 1 }); [7, 5, 4, 2, 1].forEach((n, i) => glass(NOTES[n], 0.12 + i * 0.11, 2.4, 0.055, i % 2 ? 0.6 : -0.6)); air(200, 1400, 0.3, 2.4, 0.12, { left: -0.8, right: 0.8, wet: 0.8 }); },
  /** A tap in the bloodstream pushes the cells away. */
  push(pan = 0) { if (!tapped()) return; tone(150, 0, 0.7, 0.34, { end: 48, pan, wet: 0.8 }); air(500, 1500, 0, 0.5, 0.09, { left: pan, right: -pan, wet: 0.9 }); },
  /** A germ bursts. Each one plays the next note up. */
  germ(pan = 0) { if (!tapped()) return; const n = step++ % NOTES.length; glass(NOTES[n], 0, 1.6, 0.15, pan, 3.4); glass(NOTES[n] * 1.5, 0.07, 1.1, 0.05, -pan, 2); air(3200, 700, 0, 0.16, 0.14, { left: pan, peak: 0.06, wet: 0.7 }); },
  /** The beep of a bedside monitor, far away in the same space. */
  beep(loud = 1) { tone(880, 0, 0.13, 0.055 * loud, { rise: 0.006, wet: 1 }); tone(1760, 0, 0.07, 0.012 * loud, { wet: 1 }); },
  whoosh(loud = 1) { const c = live(); if (!c || c.currentTime - lastAir < 0.25) return; lastAir = c.currentTime; side = -side; air(180, 1300, 0, 0.9, 0.17 * loud, { left: 0.8 * side, right: -0.8 * side, q: 0.7, wet: 0.7 }); tone(73.4, 0, 0.9, 0.14 * loud, { end: 55, rise: 0.12 }); },
  /** Something connects: a small latch and a note from the chord. */
  link(n = 0, pan = 0) { air(3800, 1800, 0, 0.03, 0.16, { peak: 0.08, left: pan }); glass(NOTES[n % NOTES.length], 0.015, 1.5, 0.085, pan, 1.8, 2.0); },
  /** The heatsink lifts off, or settles back. */
  metal(up: boolean) { [196, 311, 523].forEach((f, i) => glass(up ? f : f * 0.75, i * 0.02, 1.8, 0.05, 0, 5, 1.41)); air(up ? 300 : 900, up ? 1500 : 250, 0, 0.5, 0.07); },
  tick(k = 0) { const c = live(); if (!c || c.currentTime - lastTick < 0.036) return; lastTick = c.currentTime; const n = Math.min(NOTES.length - 1, Math.floor(k * NOTES.length)); glass(NOTES[n], 0, 0.28, 0.04, k * 1.2 - 0.6, 1.2, 4, 0.5); },
  breath() { air(380, 900, 0, 1.5, 0.13, { peak: 0.65, q: 0.7, wet: 0.7 }); air(760, 260, 1.65, 2.1, 0.1, { peak: 0.2, q: 0.7, wet: 0.7 }); },
  /** The same three tones the ward plays for an ALERT (app.js, beep), over a deep hit. The chord drops away so they stand alone. */
  alert() { const c = live(); if (!c) return; const t = c.currentTime; pad.g.gain.cancelScheduledValues(t); pad.g.gain.setTargetAtTime(0.01, t, 0.05); pad.g.gain.setTargetAtTime(0.13 * MOODS["s-night"].loud, t + 1.8, 1.2); tone(98, 0, 2, 0.6, { end: 33, into: warm }); [880, 660, 880].forEach((f, i) => tone(f, 0.12 + i * 0.22, 0.2, 0.2, { rise: 0.02, wet: 0.9 })); },
  /** The ward's one tone for a REVIEW, with two notes that can't agree behind it. */
  review() { tone(660, 0, 0.34, 0.14, { rise: 0.02, wet: 0.9 }); glass(311, 0.25, 2.4, 0.05, -0.7); glass(329.6, 0.25, 2.4, 0.05, 0.7); },
  /** Before a cut: air and a string that climb together, and stop dead. */
  riser(long = 1.6) { air(200, 3200, 0, long, 0.16, { peak: 0.97, q: 0.5, left: -0.5, right: 0.5, wet: 0.6 }); for (const f of [73.4, 74, 110]) tone(f, 0, long, 0.035, { type: "sawtooth", rise: long * 0.94, wet: 0.8 }); [0.55, 0.72, 0.85, 0.93].forEach((k, i) => drum(0.16 + 0.08 * i, long * k, i % 2 ? 0.4 : -0.4)); },
  /** The cut itself: brass and a deep drum in a very large room. */
  braam(low = 36.7) { drum(1.1); drum(0.5, 0.05, 0.5); tone(low * 1.5, 0, 3.2, 0.4, { end: low * 0.75, rise: 0.02, into: warm }); brass([low, low * 1.5, low * 2, low * 3], 0, 3.2, 0.1); },
  /** A lamp is switched on. */
  lamp() { air(2600, 900, 0, 0.05, 0.3, { peak: 0.06, wet: 0.9 }); tone(61.7, 0.02, 1.6, 0.16, { rise: 0.05, wet: 0.8 }); tone(123.5, 0.02, 1.1, 0.03, { type: "sawtooth", rise: 0.04, wet: 0.8 }); },
  /** The cells have spelled the name. */
  name() { if (live()) { const t = ctx!.currentTime; pad.g.gain.cancelScheduledValues(t); pad.g.gain.setTargetAtTime(0.16, t, 0.5); pad.f.frequency.setTargetAtTime(1500, t, 0.25); pad.f.frequency.setTargetAtTime(MOODS[place].bright, t + 2.5, 1.5); } drum(1.1); drum(0.6, 0.03, -0.6); tone(58, 0, 4.5, 0.5, { end: 27, rise: 0.02, into: warm }); brass([73.4, 110, 146.8, 220], 0, 4, 0.085); [0, 2, 4, 6].forEach((n, i) => glass(NOTES[n], 0.35 + i * 0.16, 4, 0.05, i * 0.4 - 0.6, 1.6)); },
  sink() { tone(146.8, 0, 2.8, 0.42, { end: 36.7, rise: 0.05, into: warm }); [220, 207.7, 174.6].forEach((f, i) => tone(f, i * 0.09, 2.4, 0.05, { end: f / 2, type: "sawtooth", rise: 0.1, wet: 0.9, pan: i - 1 })); },
};
const passed = (was: number, now: number, at: number) => (now >= was ? was < at && now >= at : was < at || now >= at);

/** Sounds at set places in the scroll. Going back is silent, and so is flying past on the way to another section. */
export function useCues(k: MotionValue<number>, cues: [number, () => void][], on = true) {
  const list = useRef(cues); list.current = cues;
  useEffect(() => { if (!on) return; let was = k.get(); const wait = new Set<number>(); const off = k.on("change", (v) => { for (const [at, play] of list.current) if (was < at && v >= at) { const id = window.setTimeout(() => { wait.delete(id); if (Math.abs(k.get() - at) < 0.13) play(); }, 70); wait.add(id); } was = v; }); return () => { off(); wait.forEach(clearTimeout); }; }, [k, on]);
}

/** Starts the sound with the reader's first click, tap or key press, follows the sections with the chord, and pauses while the page is hidden. */
export function useSound(on: boolean) {
  useEffect(() => {
    allowed = on; tell(); if (!on) return; const first = (e: Event) => { if (!(e.target as Element | null)?.closest?.("[data-sound]")) startSound(); }, away = () => { if (!ctx) return; if (document.hidden) void ctx.suspend(); else if (wanted) void ctx.resume(); }, kinds = ["pointerup", "keydown"] as const;
    const look = () => { let now = "end"; for (const e of document.querySelectorAll("main > section")) { const r = e.getBoundingClientRect(); if (r.top <= innerHeight / 2 && r.bottom > innerHeight / 2) { now = MOODS[e.id] ? e.id : "end"; break; } } if (now !== place) setMood(now); }, id = setInterval(look, 300);
    kinds.forEach((x) => addEventListener(x, first)); document.addEventListener("visibilitychange", away); return () => { clearInterval(id); kinds.forEach((x) => removeEventListener(x, first)); document.removeEventListener("visibilitychange", away); allowed = false; level(); };
  }, [on]);
}
export function SoundButton({ words = false, className = "" }: { words?: boolean; className?: string }) {
  const on = useSyncExternalStore((f) => { heard.add(f); return () => heard.delete(f); }, () => !!live()), name = on ? "Turn sound off" : "Turn sound on";
  return (
    <button type="button" data-sound onClick={toggle} aria-label={name} title={name} className={`inline-flex min-h-10 min-w-10 cursor-pointer items-center justify-center gap-2 rounded-full border-0 bg-transparent p-0 text-white ${className}`}>
      <svg viewBox="0 0 24 24" width={20} height={20} aria-hidden="true" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round"><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5Z" fill="currentColor" />{on ? <path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11" /> : <path d="m16 9.5 5 5m0-5-5 5" />}</svg>
      {words && <span className="whitespace-nowrap">{on ? "Sound on" : <><span className="max-md:hidden">Turn sound on</span><span className="md:hidden">Sound off</span></>}</span>}
    </button>
  );
}
