// Every sound on the page, made here from simple waves and noise, so there are no sound files and it works offline.
// Browsers stay silent until the first click, tap or key press, so that is when the sound starts.
import { useEffect, useRef, useSyncExternalStore } from "react";
import type { MotionValue } from "motion/react";

const KEY = "prodrome-sound";
let wanted = (() => { try { return localStorage.getItem(KEY) !== "off"; } catch { return true; } })(), allowed = true;
let ctx: AudioContext | null = null, out: GainNode, room: GainNode, hiss: AudioBuffer, blood: GainNode, dread: GainNode;
const heard = new Set<() => void>(), tell = () => heard.forEach((f) => f());
const live = () => (ctx && wanted && allowed && ctx.state === "running" ? ctx : null);

function build() {
  const c = (ctx = new AudioContext()), rate = c.sampleRate; out = c.createGain(); out.gain.value = 0; const limit = c.createDynamicsCompressor(); limit.threshold.value = -10; limit.ratio.value = 12; limit.attack.value = 0.003; limit.release.value = 0.2; out.connect(limit).connect(c.destination);
  hiss = c.createBuffer(1, rate * 3, rate); const d = hiss.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  // a small, dark room, so nothing sounds dry
  const tail = c.createBuffer(2, rate * 1.4, rate); for (let ch = 0; ch < 2; ch++) { const t = tail.getChannelData(ch); let low = 0; for (let i = 0; i < t.length; i++) { low += ((Math.random() * 2 - 1) - low) * 0.22; t[i] = low * (1 - i / t.length) ** 3; } } const verb = c.createConvolver(); verb.buffer = tail; room = c.createGain(); room.gain.value = 0.35; room.connect(verb).connect(out);
  // two sounds that never stop, only rise and fall: blood moving past, and a low uneasy hum
  const loop = c.createBufferSource(), soft = c.createBiquadFilter(); loop.buffer = hiss; loop.loop = true; soft.type = "lowpass"; soft.frequency.value = 260; soft.Q.value = 0.4; blood = c.createGain(); blood.gain.value = 0; loop.connect(soft).connect(blood).connect(out); loop.start();
  dread = c.createGain(); dread.gain.value = 0; const dark = c.createBiquadFilter(); dark.type = "lowpass"; dark.frequency.value = 320; dark.connect(dread).connect(out); for (const f of [73.4, 77.8, 146.2]) { const o = c.createOscillator(); o.type = "sawtooth"; o.frequency.value = f; const g = c.createGain(); g.gain.value = 0.3; o.connect(g).connect(dark); o.start(); }
}
function level() { if (ctx) { const t = ctx.currentTime; out.gain.cancelScheduledValues(t); out.gain.setTargetAtTime(wanted && allowed ? 0.9 : 0, t, 0.06); } }
/** Must be called from a click, tap or key press. */
function start() { if (!wanted || !allowed) return; if (!ctx) { try { build(); } catch { allowed = false; tell(); return; } ctx!.onstatechange = tell; } if (ctx!.state !== "running" && !document.hidden) void ctx!.resume(); level(); tell(); }
function toggle() { const on = !!live(); wanted = !on; try { localStorage.setItem(KEY, wanted ? "on" : "off"); } catch { /* it is only remembered for this visit */ } if (wanted) start(); level(); tell(); }

/** A tone that swells and fades. */
function tone(f: number, at: number, long: number, loud: number, o: { to?: number; type?: OscillatorType; rise?: number; wet?: boolean } = {}) {
  const c = live(); if (!c) return; const t = c.currentTime + at, s = c.createOscillator(), g = c.createGain(); s.type = o.type ?? "sine"; s.frequency.setValueAtTime(f, t); if (o.to) s.frequency.exponentialRampToValueAtTime(o.to, t + long * 0.6);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud, t + (o.rise ?? 0.008)); g.gain.exponentialRampToValueAtTime(0.0001, t + long); s.connect(g).connect(out); if (o.wet) g.connect(room); s.start(t); s.stop(t + long + 0.02);
}
/** Air: noise through a filter that slides from one pitch to another. */
function air(from: number, to: number, at: number, long: number, loud: number, type: BiquadFilterType = "bandpass", peak = 0.4, q = 0.9) {
  const c = live(); if (!c) return; const t = c.currentTime + at, s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain(); s.buffer = hiss; f.type = type; f.Q.value = q; f.frequency.setValueAtTime(from, t); f.frequency.exponentialRampToValueAtTime(to, t + long);
  g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(loud, t + long * peak); g.gain.exponentialRampToValueAtTime(0.0001, t + long); s.connect(f).connect(g).connect(out); s.start(t, Math.random() * 1.5, long + 0.02);
}
let lastTick = 0, lastAir = 0;
const hum = (g: GainNode, v: number) => { const c = live(); if (!c) return; const t = c.currentTime; g.gain.cancelScheduledValues(t); g.gain.setTargetAtTime(v, t, 0.06); g.gain.setTargetAtTime(0, t + 0.3, 0.15); };   // fades by itself when the picture stops

export const sound = {
  lub(loud = 1) { if (loud < 0.03) return; tone(118, 0, 0.24, 0.62 * loud, { to: 44, wet: true }); tone(196, 0, 0.09, 0.16 * loud, { to: 90, type: "triangle" }); air(240, 90, 0, 0.09, 0.3 * loud, "lowpass", 0.1); },
  dub(loud = 1) { if (loud < 0.03) return; tone(150, 0, 0.16, 0.36 * loud, { to: 62, wet: true }); tone(250, 0, 0.06, 0.1 * loud, { to: 130, type: "triangle" }); air(320, 130, 0, 0.06, 0.16 * loud, "lowpass", 0.1); },
  /** Plays the two halves of a heartbeat when a picture's own clock passes them. */
  beat(was: number, now: number, one: number, two: number, loud = 1) { if (passed(was, now, one)) sound.lub(loud); if (passed(was, now, two)) sound.dub(loud); },
  flow(v: number) { hum(blood, 0.34 * v); }, dread(v: number) { hum(dread, 0.11 * v); },
  /** The short beep of a bedside monitor. */
  beep(loud = 1) { tone(940, 0, 0.11, 0.075 * loud, { rise: 0.006, wet: true }); },
  whoosh(loud = 1) { const c = live(); if (!c || c.currentTime - lastAir < 0.25) return; lastAir = c.currentTime; air(260, 1100, 0, 0.55, 0.16 * loud); },
  click(pitch = 1) { tone(1500 * pitch, 0, 0.045, 0.09, { to: 700 * pitch, type: "triangle", rise: 0.002, wet: true }); air(2600, 1400, 0, 0.03, 0.08, "bandpass", 0.1); },
  tick(k = 0) { const c = live(); if (!c || c.currentTime - lastTick < 0.032) return; lastTick = c.currentTime; tone(520 + 420 * k, 0, 0.05, 0.045, { rise: 0.003 }); },
  breath() { air(420, 950, 0, 1.3, 0.1, "bandpass", 0.6, 0.6); air(800, 300, 1.45, 1.7, 0.08, "bandpass", 0.25, 0.6); },
  /** The same three tones the ward plays for an ALERT (app.js, beep), and its one tone for a REVIEW. */
  alert() { [880, 660, 880].forEach((f, i) => tone(f, i * 0.22, 0.2, 0.2, { rise: 0.02, wet: true })); }, review() { tone(660, 0, 0.32, 0.15, { rise: 0.02, wet: true }); },
  sink() { tone(130, 0, 1.8, 0.4, { to: 41, rise: 0.05, wet: true }); },
};
const passed = (was: number, now: number, at: number) => (now >= was ? was < at && now >= at : was < at || now >= at);

/** Sounds at set places in the scroll. Going back is silent, and so is flying past on the way to another section. */
export function useCues(k: MotionValue<number>, cues: [number, () => void][], on = true) {
  const list = useRef(cues); list.current = cues;
  useEffect(() => { if (!on) return; let was = k.get(); const wait = new Set<number>(); const off = k.on("change", (v) => { for (const [at, play] of list.current) if (was < at && v >= at) { const id = window.setTimeout(() => { wait.delete(id); if (Math.abs(k.get() - at) < 0.13) play(); }, 70); wait.add(id); } was = v; }); return () => { off(); wait.forEach(clearTimeout); }; }, [k, on]);
}

/** Starts the sound with the reader's first click, tap or key press, and pauses it while the page is hidden. */
export function useSound(on: boolean) {
  useEffect(() => {
    allowed = on; tell(); if (!on) return; const first = (e: Event) => { if (!(e.target as Element | null)?.closest?.("[data-sound]")) start(); }, away = () => { if (!ctx) return; if (document.hidden) void ctx.suspend(); else if (wanted) void ctx.resume(); }, kinds = ["pointerup", "keydown"] as const;
    kinds.forEach((x) => addEventListener(x, first)); document.addEventListener("visibilitychange", away); return () => { kinds.forEach((x) => removeEventListener(x, first)); document.removeEventListener("visibilitychange", away); allowed = false; level(); };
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
