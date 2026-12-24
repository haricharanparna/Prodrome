import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode } from "react";
import { animate, motion, useMotionValue, useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from "motion/react";
import { ALERT, AT, BREATH_AT_ALERT, LANES, LEAD, LIMIT_AT_ALERT, LIT, ONSET, RESULT, REVIEW, SCREENS, WARD_HR, at, away, edgeAt, heartbeat, hourAt, inPatient, later, paint, part, readingAt, rows, rulerAt, sixth, step, view } from "./night";
import { Hand } from "./hand";

const NEWS2 = "https://www.rcp.ac.uk/media/2acdezkd/news2-chart-2_news-thresholds-and-triggers_0.pdf";
type P = MotionValue<number>;

/** Where the hour buttons jump to. `small`: still there on a phone. */
const STOPS = [
  { p: 0, hour: 0, label: "0 h", name: "The first heartbeat", word: "", small: true },
  { p: later(0.38), hour: 12, label: "12 h", name: "The routine check", word: "Check", small: false },
  { p: later(0.6), hour: ALERT, label: "14.3 h", name: "The alert", word: "Alert", small: true },
  { p: later(1), hour: ONSET, label: "17.6 h", name: "Sepsis starts", word: "Sepsis", small: true },
  { p: at(21.3), hour: REVIEW, label: `${REVIEW.toFixed(1)} h`, name: "Not sure", word: "Review", small: true },
  { p: at(26.6), hour: 30, label: "Morning", short: "End", name: "The results", word: "", small: true },
];
const LAST_HOUR = 30, OPEN = at(32.6);
const light = { "--fg": "#111412", "--bg": "#f2f5f4", "--mute": "#4a504d", "--rule": "#b9c0bd", "--tick": "#6d7370" } as CSSProperties;

export function Home() {
  const reduce = !!useReducedMotion(), track = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: track, offset: ["start start", "end end"] });
  const smooth = useSpring(scrollYProgress, { stiffness: 150, damping: 32, mass: 0.3, restDelta: 0.00005 });
  const intro = useMotionValue(0), [opening, setOpening] = useState(true), run = useRef<{ stop(): void } | null>(null);
  const finish = useCallback(() => { run.current?.stop(); intro.set(1); setOpening(false); }, [intro]);

  useEffect(() => {
    if (reduce || window.scrollY > 40) return finish();
    let gone = false; document.fonts.load('780 40px "Archivo"').finally(() => { if (!gone) run.current = animate(intro, 1, { duration: 2.6, ease: [0.45, 0, 0.2, 1], onComplete: () => setOpening(false) }); });
    return () => { gone = true; run.current?.stop(); };
  }, [reduce, finish, intro]);
  useEffect(() => { if (!opening) return; const key = (e: KeyboardEvent) => { if (e.key === "Escape") finish(); }, scrolled = () => { if (window.scrollY > 40) finish(); };
    addEventListener("keydown", key); addEventListener("scroll", scrolled, { passive: true }); return () => { removeEventListener("keydown", key); removeEventListener("scroll", scrolled); }; }, [opening, finish]);

  // once the light has crossed the page, the bars at the top and bottom are light as well
  const [day, setDay] = useState(false); useMotionValueEvent(smooth, "change", (v) => setDay(!reduce && v >= AT.dawn[1]));
  useEffect(() => { document.documentElement.style.background = day ? "#f2f5f4" : ""; }, [day]);
  const [exit, setExit] = useState(false);
  useEffect(() => { const back = () => setExit(false); addEventListener("pageshow", back); return () => removeEventListener("pageshow", back); }, []);
  const toWard = useCallback((e: MouseEvent) => { if (reduce || e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); setExit(true); }, [reduce]);
  const jump = useCallback((i: number) => {
    finish();
    if (reduce) { document.getElementById(`still-${i}`)?.scrollIntoView(); return; }
    const el = track.current!, to = el.offsetTop + STOPS[i].p * (el.offsetHeight - innerHeight), far = Math.abs(to - scrollY) / innerHeight;
    run.current = animate(scrollY, to, { duration: Math.min(4, 0.7 + far * 0.2), ease: [0.5, 0, 0.15, 1], onUpdate: (v) => scrollTo({ top: v, behavior: "instant" }) });
  }, [finish, reduce]);
  useEffect(() => { const stop = () => { if (!opening) run.current?.stop(); }; addEventListener("wheel", stop, { passive: true }); addEventListener("touchstart", stop, { passive: true }); return () => { removeEventListener("wheel", stop); removeEventListener("touchstart", stop); }; }, [opening]);

  return (
    <>
      <a href="/app" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:px-4 focus:py-2 focus:text-black">Skip to the ward</a>
      <Bars p={smooth} day={day} reduce={reduce} jump={jump} skip={opening && !reduce ? finish : null} />
      <main>
        <h1 className="sr-only">Prodrome: one night, one line</h1>
        {reduce ? <Stills /> : <div ref={track} className="relative" style={{ height: `${SCREENS * 100}vh` }}><Stage p={smooth} intro={intro} toWard={toWard} /></div>}
        <section className="relative bg-[var(--bg)] px-5 pb-32 pt-16 text-[var(--fg)] md:px-12" style={light} aria-label="Credits">
          <p className="m-0 max-w-[70ch] text-[15px]">Bed 4 and Bed 6 are simulated patients, and every reading above is their saved output. The heartbeat and the hand are drawings. A thin, faint line means a sensor gave no reading.</p>
          <p className="mb-0 mt-4 max-w-[70ch] text-[15px]">The levels for NEWS2, a score hospitals use, come from the <a className="link" href={NEWS2}>Royal College of Physicians chart</a>. The hand is shaped from Blender's <a className="link" href="https://www.blender.org/download/demo-files/">Human Base Meshes</a> (CC0). Made with React, Motion, Three.js, Tailwind and Vite (MIT), and the fonts Archivo and IBM Plex Sans (OFL).</p>
        </section>
      </main>
      {exit && <Exit />}
    </>
  );
}

/** The name at the top and the ruler at the bottom. While the light crosses the page, a light copy is uncovered along with it. */
function Bars({ p, day, reduce, jump, skip }: { p: P; day: boolean; reduce: boolean; jump: (i: number) => void; skip: (() => void) | null }) {
  const cover = useTransform(p, (v) => `inset(0 ${Math.max(0, innerWidth - edgeAt(innerWidth, v))}px 0 0)`), visibility = useTransform(p, (v) => (v > AT.dawn[0] && v < AT.dawn[1] ? "visible" : "hidden"));
  const [clear, setClear] = useState(false); useMotionValueEvent(p, "change", (v) => setClear(v > at(23.8) && v < AT.dawn[1]));      // the light passes behind the bars, not under them
  const both = (copy: boolean) => <><Top skip={copy ? null : skip} /><Hours p={reduce ? null : p} jump={jump} /></>;
  return <><div className="contents" style={day ? light : clear ? ({ "--bar": "transparent" } as CSSProperties) : undefined}>{both(false)}</div>{!reduce && <motion.div aria-hidden="true" inert style={{ ...light, clipPath: cover, visibility }} className="pointer-events-none fixed inset-0 z-40">{both(true)}</motion.div>}</>;
}
function Top({ skip }: { skip: (() => void) | null }) {
  return (
    <header className="fixed inset-x-0 top-0 z-40 bg-[var(--bar,var(--bg))] px-5 pb-2 pt-3 text-[var(--fg)] md:px-12 md:pb-3 md:pt-5">
      <div className="flex items-baseline justify-between gap-6"><span className="font-semibold">Prodrome</span>
        <span className="flex gap-6">{skip && <button type="button" className="link" onClick={skip}>Skip</button>}<a className="link" href="/app">Open the ward</a></span></div>
      <p className="m-0 text-balance text-[14px] text-[var(--mute)] md:text-[15px]">Simulated patient, research prototype. Not a medical device.</p>
    </header>
  );
}

/** Leaving for the ward: night closes in again from the right, and the line turns green. The ward page picks up the same line in the same place (app.js, arrive). */
function Exit() {
  const cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = cv.current!, w = innerWidth, h = innerHeight, d = Math.min(devicePixelRatio || 1, 2), phone = w < 760, g = c.getContext("2d")!; c.width = w * d; c.height = h * d; g.scale(d, d); g.lineJoin = g.lineCap = "round"; const r = rows(w, h), y = h * (phone ? 0.66 : 0.62), tall = h * 0.13;
    const run = animate(0, 1, { duration: 0.6, ease: [0.5, 0, 0.2, 1], onUpdate: (k) => { g.clearRect(0, 0, w, h); const x = w * (1 - k); g.fillStyle = "#000"; g.fillRect(x, 0, w - x, h); g.save(); g.beginPath(); g.rect(x, 0, w, h); g.clip(); g.strokeStyle = LANES[0].color; g.lineWidth = phone ? 2 : 3; g.beginPath(); g.moveTo(-4, y); WARD_HR.forEach((v, j) => g.lineTo(r.left + (j / (WARD_HR.length - 1)) * (r.right - r.left), y - tall * v)); g.stroke(); g.restore(); g.fillStyle = "#fff"; if (k < 1) g.fillRect(x, 0, 6, h); },
      onComplete: () => { try { sessionStorage.setItem("prodrome-line", JSON.stringify({ left: r.left / w, right: r.right / w, y: y / h, tall: tall / h, v: WARD_HR.map((v) => +v.toFixed(3)) })); } catch { /* the ward simply opens */ } location.assign("/app"); } });
    return () => run.stop();
  }, []);
  return <canvas ref={cv} aria-hidden="true" className="fixed inset-0 z-50 h-full w-full" />;
}

/** Reduced motion: the same drawing, as still pictures one under another. */
function Stills() {
  return <>{[[0, 0], [inPatient(0.22), null], [inPatient(0.605), null], [inPatient(0.745), null], [inPatient(0.865), null], [inPatient(1), null], [at(9), null], [later(0.38), 1], [later(0.54), null], [later(0.61), 2], [later(1), 3], [at(21.3), 4], [at(24.95), null], [at(26.6), 5], [at(28.2), null], [at(29.9), null], [at(31.3), null], [OPEN, null]].map(([p, i]) => <div key={p} id={i == null ? undefined : `still-${i}`} className="relative h-screen"><Fixed at={p as number} /></div>)}</>;
}
function Fixed({ at: here }: { at: number }) { const p = useMotionValue(here), one = useMotionValue(1); return <Stage p={p} intro={one} still />; }

function Stage({ p, intro, still = false, toWard }: { p: P; intro: P; still?: boolean; toWard?: (e: MouseEvent) => void }) {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), size = useRef({ w: 0, h: 0 }), [dims, setDims] = useState({ w: 0, h: 0 });
  const lit = useRef<HTMLCanvasElement>(null), figure = useRef<Hand | null>(null), clock = useRef(0);
  const draw = useCallback(() => {
    const c = cv.current, { w, h } = size.current; if (!c || !w) return; const v = p.get(), s = step(v), f = figure.current, gone = away(w, h, v), on = !!f && s > 0 && gone < 1.05;
    if (lit.current) lit.current.style.visibility = on ? "visible" : "hidden";
    if (on) { const b = heartbeat(w, h, v); f.draw({ s, away: gone, seconds: still ? null : clock.current, line: [b.mid, b.amp, b.pace, 0], phase: b.phase, lit: [ramp(s, LIT.finger), ramp(s, LIT.chest), ramp(s, LIT.motion), ramp(s, LIT.camera)], alpha: 1 - part(gone, [0.75, 1.05]) }); }
    const d = c.width / w, g = c.getContext("2d")!; g.setTransform(d, 0, 0, d, 0, 0); paint(g, w, h, v, intro.get(), on ? f.seen : undefined);
  }, [p, intro, still]);
  useLayoutEffect(() => {
    const fit = () => { const c = cv.current!, w = box.current!.clientWidth, h = box.current!.clientHeight, d = Math.min(devicePixelRatio || 1, 2); size.current = { w, h }; c.width = Math.round(w * d); c.height = Math.round(h * d); figure.current?.fit(w, h); setDims({ w, h }); draw(); };
    fit(); const ro = new ResizeObserver(fit); ro.observe(box.current!); document.fonts.ready.then(draw); return () => ro.disconnect();
  }, [draw]);
  // the figure: loaded as soon as the page opens, long before it is needed
  useEffect(() => {
    let gone = false, f: Hand | null = null; const { w, h } = size.current; if (still && (step(p.get()) <= 0 || away(w, h, p.get()) >= 1.05)) return;
    try { f = new Hand(lit.current!, w < 760); f.fit(w, h); f.load().then(() => { if (gone) return; figure.current = f; draw(); }, () => {}); } catch { /* no 3D on this device: the words and lines still tell the story */ }
    return () => { gone = true; figure.current = null; f?.dispose(); };
  }, [draw, still, p]);
  // one picture per frame: when the page moves, and while the hand is on screen, because its pulse moves
  useEffect(() => {
    if (still) { const a = p.on("change", draw); return a; }
    let id = 0, last = 0, dirty = true; const mark = () => { dirty = true; if (!id) id = requestAnimationFrame(tick); };
    const tick = (t: number) => { id = 0; const s = step(p.get()), alive = !!figure.current && s > 0.02 && away(size.current.w, size.current.h, p.get()) < 1.05 && box.current!.getBoundingClientRect().bottom > 0; if (alive) clock.current += last ? Math.min(0.05, (t - last) / 1000) : 0; last = alive ? t : 0; if (alive || dirty) draw(); dirty = false; if (alive) id = requestAnimationFrame(tick); };
    const a = p.on("change", mark), b = intro.on("change", mark); mark(); return () => { a(); b(); cancelAnimationFrame(id); };
  }, [draw, p, intro, still]);
  const wipe = useTransform(intro, (v) => `inset(-10% ${(1 - v) * 100}% -10% 0)`);
  const hint = useTransform(intro, [0.85, 1], [0, 1]);
  return (
    <div ref={box} className={`${still ? "relative" : "sticky top-0"} h-screen w-full overflow-hidden`}>
      <canvas ref={lit} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <canvas ref={cv} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <Say p={p} show={[-1, -1, inPatient(-0.045), inPatient(-0.004)]} className="bottom-[17vh] max-md:bottom-[19vh]">
        <motion.h2 style={{ clipPath: wipe }} className="head m-0 text-[clamp(46px,8.6vw,168px)]">The body{" "}<br />warns you first.</motion.h2>
        <motion.p style={{ opacity: hint }} className="mb-0 mt-5 md:text-[19px]">Scroll to follow one patient's night.</motion.p>
      </Say>
      {WORDS.map((x) => <Wipe key={x.title} p={p} {...x} />)}
      {dims.w > 0 && <><Values p={p} dims={dims} /><Alert p={p} dims={dims} /><Lead p={p} dims={dims} /><Review p={p} dims={dims} /><Morning p={p} dims={dims} /><Results p={p} dims={dims} /></>}
      <Wipe p={p} show={[at(31.6), at(31.95), 1.2, 1.3]} title="Now open the ward." text="Six simulated beds, one screen. This line is Bed 4." day><a className="head mt-7 inline-block bg-[#111412] px-7 py-5 text-[clamp(22px,2.4vw,36px)] text-[#f2f5f4] no-underline hover:bg-black" href="/app" onClick={toWard}>Open the live ward</a></Wipe>
    </div>
  );
}

const ramp = (s: number, r: readonly [number, number]) => { const k = part(s, r); return k * k * (3 - 2 * k); };
type Words = { show: [number, number, number, number]; title: string; text?: string; small?: string; day?: boolean; place?: string; size?: string };
const hand = (a: number, b: number, c: number, d: number) => [a, b, c, d].map(inPatient) as Words["show"], screens = (a: number, b: number, c: number, d: number) => [a, b, c, d].map(at) as Words["show"], night = (a: number, b: number, c: number, d: number) => [a, b, c, d].map(later) as Words["show"];
const WORDS: Words[] = [
  { show: hand(0.1, 0.16, 0.44, 0.475), title: "It starts with a fingertip.", text: "Every heartbeat reaches it." },
  { show: hand(0.49, 0.53, 0.605, 0.635), title: "One fingertip.\nHeart rate and oxygen.", small: "SparkFun SEN-15219" },
  { show: hand(0.65, 0.69, 0.755, 0.78), title: "Two for the chest.", text: "One reads skin temperature. One feels movement.", small: "SparkFun TMP117 and Adafruit LIS3DH" },
  { show: hand(0.79, 0.825, 0.875, 0.895), title: "A camera, for breathing.", text: "It saves numbers, never a picture.", small: "Raspberry Pi HQ Camera" },
  { show: hand(0.91, 0.94, 1.02, 1.045), title: "Four lines. All night.", text: "A reading every five minutes." },
  { show: screens(7.35, 7.7, 9.0, 9.3), title: "First, it learns this patient.", text: "The grey bands open out as Prodrome works out what is normal for this one person." },
  { show: night(0.16, 0.19, 0.31, 0.335), title: "Nothing looks wrong.", text: "The grey bands are this patient's own normal." },
  { show: night(0.345, 0.365, 0.425, 0.445), title: "The 12-hour check looks fine.", text: "NEWS2, a score hospitals use, is 1. Urgent starts at 5." },
  { show: night(0.485, 0.505, 0.615, 0.635), title: "One breath above normal.", text: `Breathing is ${BREATH_AT_ALERT.toFixed(1)} a minute. This patient's normal stops at ${LIMIT_AT_ALERT}. NEWS2 is still 1.`, place: "inset-x-5 bottom-[14vh] max-md:right-[33%] md:left-[68.5%] md:right-8", size: "text-[clamp(26px,3vw,58px)]" },
  { show: screens(18.6, 18.9, 20.15, 20.35), title: "Same night, another bed.", text: "Bed 6, also simulated. Prodrome is three AI models. While they agree, you see one line." },
  { show: screens(20.4, 20.7, 21.5, 21.7), title: "Not sure? It says so.", text: "One model stops agreeing. Prodrome shows REVIEW instead of guessing." },
  { show: screens(21.75, 22.0, 22.75, 22.95), title: "It asks for one check.", text: "Take a blood pressure.", small: "A prototype rule, not yet tested. Bed 6 had been on ALERT before, so it still needs a clinician." },
  { show: screens(23.0, 23.2, 23.55, 23.7), title: "The models agree again.", text: "By 26.1 h this patient is back on ALERT." },
  { show: screens(25.2, 25.55, 26.75, 26.95), title: `It caught all ${RESULT.caught[0]}.`, text: `Each beat is one simulated patient who got sepsis. NEWS2 caught ${RESULT.caught[1]}.`, day: true },
  { show: screens(27.0, 27.3, 28.35, 28.55), title: `${RESULT.hours[0].toFixed(1)} hours of warning.`, text: `The typical time from the first alert to sepsis. NEWS2 gave ${RESULT.hours[1].toFixed(1)}.`, day: true },
  { show: screens(28.6, 28.9, 30.05, 30.25), title: "Three times the false alarms.", text: `Here NEWS2 is better. Each red mark is one false alarm if you watched 100 patients for a day. Prodrome also asks for ${RESULT.checks} checks.`, day: true },
];
/** A headline that is wiped on from the left while its letters widen, and wiped off the same way. */
function Wipe({ p, show, title, text, small, day, place = "inset-x-5 top-[13vh] md:inset-x-12", size = "text-[clamp(30px,4.6vw,84px)]", children }: Words & { p: P; children?: ReactNode }) {
  const open = useTransform(p, show, [0, 1, 1, 2]), clipPath = useTransform(open, (o) => (o <= 1 ? `inset(-20% ${(1 - o) * 102}% -20% -2%)` : `inset(-20% -2% -20% ${(o - 1) * 104 - 2}%)`)), fontStretch = useTransform(open, (o) => `${100 + 25 * Math.min(1, o)}%`), visibility = useTransform(open, (o) => (o <= 0.001 || o >= 1.999 ? "hidden" : "visible"));
  return <motion.div style={{ clipPath, visibility }} className={`absolute ${place} ${day ? "text-[#111412]" : ""}`}><motion.h2 style={{ fontStretch }} className={`head m-0 whitespace-pre-line ${size}`}>{title}</motion.h2>{text && <p className="mb-0 mt-3 max-w-[50ch] text-balance md:text-[19px]">{text}</p>}{small && <p className={`mb-0 mt-2 max-w-[60ch] text-balance text-[14px] ${day ? "text-[#4a504d]" : "text-mute"}`}>{small}</p>}{children}</motion.div>;
}

/** The label on Bed 6's amber line. */
function Review({ p, dims: { w, h } }: Dims) {
  const el = useRef<HTMLDivElement>(null);
  const set = useCallback(() => { const e = el.current; if (!e) return; const v = p.get(), q = sixth(w, h, v), k = Math.min(1, Math.max(0, (q.now - REVIEW - 0.08) / 0.08)), on = v > at(20) && v < AT.dawn[1] && k > 0; e.style.visibility = on ? "visible" : "hidden"; if (!on) return;
    const [x, y] = q.pr(q.X(REVIEW), q.Y(1) - 34); e.style.clipPath = `inset(0 ${(1 - k) * 100}% 0 0)`; e.style.transform = `translate3d(${x - (q.phone ? 1.5 : 2)}px, ${y - e.offsetHeight + 1}px, 0)`; }, [p, w, h]);
  useMotionValueEvent(p, "change", set); useLayoutEffect(() => { set(); document.fonts.ready.then(set); }, [set]);
  return <div ref={el} className="absolute left-0 top-0 whitespace-nowrap bg-[#ffb000] px-2 pb-1 pt-2 text-black md:px-3" style={{ visibility: "hidden", willChange: "transform" }}><span className="head block text-[24px] md:text-[34px]" style={{ lineHeight: 0.85 }}>REVIEW</span><span className="mt-1 block text-[16px] leading-tight">{REVIEW.toFixed(1)} h</span></div>;
}

/** One word as wide as the page: white on the night, black where the light has reached it. */
function Morning({ p, dims: { w, h } }: Dims) {
  const phone = w < 760, size = (w - (phone ? 40 : 96)) / 4.95, style = { fontSize: size, top: h * (phone ? 0.42 : 0.31), left: phone ? 20 : 48, letterSpacing: "-0.035em", lineHeight: 0.8 } as CSSProperties;
  const open = useTransform(p, [at(23.75), at(24.1), at(25.0), at(25.2)], [0, 1, 1, 2]), visibility = useTransform(open, (o) => (o <= 0.001 || o >= 1.999 ? "hidden" : "visible")), stretch = useTransform(open, (o) => `${62 + 63 * Math.min(1, o)}%`);
  const lit = useTransform(p, (v) => { const o = open.get(), e = edgeAt(w, v); return `inset(-20px ${Math.max(0, w - e)}px -40px ${o > 1 ? (o - 1) * 100 : 0}%)`; }), dark = useTransform(p, (v) => `inset(-20px ${(1 - Math.min(1, open.get())) * 100}% -40px ${Math.max(0, edgeAt(w, v))}px)`);
  return <>{[["#fff", dark], ["#111412", lit]].map(([color, clipPath], i) => <motion.div key={i} aria-hidden={i > 0} style={{ clipPath: clipPath as MotionValue<string>, visibility, color: color as string }} className="absolute inset-0"><motion.p style={{ ...style, fontStretch: stretch }} className="head absolute m-0 whitespace-nowrap">Morning.</motion.p></motion.div>)}</>;
}

/** Names and numbers beside the two lines of results, the note that belongs to them, and what Prodrome can't do yet. */
function Results({ p, dims: { w, h } }: Dims) {
  const r = rows(w, h), low = { top: w < 760 ? 12 : 20 }, up = { bottom: w < 760 ? 14 : 20 }, note = useTransform(p, [at(25.3), at(25.6), at(30.05), at(30.25)], [0, 1, 1, 0]), seen = useTransform(note, (o) => (o < 0.01 ? "hidden" : "visible"));
  const sets: { show: Words["show"]; where: CSSProperties; say: string[] }[] = [
    { show: screens(25.6, 25.9, 26.75, 26.95), where: low, say: RESULT.caught.map((n) => `${n} of ${RESULT.septic}`) },
    { show: screens(27.2, 27.5, 28.35, 28.55), where: up, say: RESULT.hours.map((n) => `${n.toFixed(1)} h`) },
    { show: screens(28.8, 29.1, 30.05, 30.25), where: low, say: RESULT.alarms.map((n) => `${n} false alarms`) }];
  return (
    <div className="text-[#111412]">
      {sets.map((s, j) => s.say.map((t, i) => <Row key={`${j}${i}`} p={p} show={s.show} left={r.left} top={r.y[i]} where={s.where} name={i ? "NEWS2" : "Prodrome"} text={t} />))}
      <motion.p style={{ opacity: note, visibility: seen }} className="absolute inset-x-5 bottom-[106px] m-0 text-[14px] md:bottom-[74px] text-[#4a504d] md:left-12 md:right-[140px] md:text-balance md:text-[15px]">From {RESULT.patients} simulated patients. There is no valid accuracy figure for real patients yet. This test also used a finger temperature sensor, which the demo ward doesn't have.</motion.p>
      <Wipe p={p} show={screens(30.35, 30.7, 31.4, 31.6)} title="What it can't do yet." day>
        <div className="mt-5 grid max-w-[62ch] gap-2 md:text-[19px]"><p className="m-0">It has never watched a real patient.</p><p className="m-0">It hasn't been tested on real sensors.</p><p className="m-0">It isn't a medical device, so never use it to make decisions about a real person.</p></div></Wipe>
      <Wipe p={p} show={screens(30.6, 30.9, 31.4, 31.6)} title="FutureMinds SI" text="A student research project, built with help from AI tools." place={w < 760 ? "inset-x-5 top-[70vh]" : "inset-x-12 top-[67vh]"} size="text-[clamp(24px,2.4vw,40px)]" day />
    </div>
  );
}
function Row({ p, show, left, top, where, name, text }: { p: P; show: Words["show"]; left: number; top: number; where: CSSProperties; name: string; text: string }) {
  const open = useTransform(p, show, [0, 1, 1, 2]), clipPath = useTransform(open, (o) => (o <= 1 ? `inset(0 ${(1 - o) * 100}% 0 0)` : `inset(0 0 0 ${(o - 1) * 100}%)`)), visibility = useTransform(open, (o) => (o <= 0.001 || o >= 1.999 ? "hidden" : "visible"));
  return <div className="absolute h-0" style={{ left, top }}><motion.p style={{ clipPath, visibility, ...where }} className="absolute m-0 flex items-baseline gap-3 whitespace-nowrap leading-none"><span className="text-[16px]">{name}</span><span className="text-[26px] md:text-[34px]">{text}</span></motion.p></div>;
}

/** Words that arrive, hold and leave with the scroll. Hidden words can't be reached or read out of turn. */
function Say({ p, show, className, children }: { p: P; show: [number, number, number, number]; className: string; children: ReactNode }) {
  const opacity = useTransform(p, show, [0, 1, 1, 0]), y = useTransform(p, show, [28, 0, 0, -28]), visibility = useTransform(opacity, (o) => (o < 0.01 ? "hidden" : "visible"));
  return <motion.div style={{ opacity, y, visibility }} className={`absolute inset-x-5 md:inset-x-12 ${className}`}>{children}</motion.div>;
}

type Dims = { dims: { w: number; h: number }; p: P };

/** Name and current reading at the end of each line. */
function Values({ p, dims: { w, h } }: Dims) {
  return <>{LANES.map((l, i) => <Value key={l.f} i={i} p={p} w={w} h={h} />)}</>;
}
const FROM = { hr: "Fingertip", spo2: "Fingertip", resp_rate: "Camera", t_core: "Chest" };
function Value({ i, p, w, h }: { i: number; p: P; w: number; h: number }) {
  const l = LANES[i], c = view(w, h, AT.drift[0]), fade = (v: number) => (part(v, [inPatient(0.975), inPatient(1)]) * (1 - part(v, [AT.zoom[0], AT.zoom[0] + at(0.2)])));
  const opacity = useTransform(p, fade), visibility = useTransform(opacity, (o) => (o < 0.01 ? "hidden" : "visible")), text = useTransform(p, (v) => { const r = readingAt(l.f, hourAt(v)); return r == null ? "no reading" : r.toFixed(l.d); }), size = useTransform(text, (t) => (t === "no reading" ? "16px" : c.phone ? "28px" : "44px"));
  const y = useTransform(p, (v) => (v < AT.leave[0] || v > AT.zoom[1] ? 0 : view(w, h, v).pr(c.headX, c.laneTop(i) + c.laneH / 2)[1] - c.laneTop(i) - c.laneH / 2));
  return (
    <motion.div style={{ opacity, visibility, y, color: l.color, left: c.headX + (c.phone ? 16 : 28), top: c.laneTop(i) + c.laneH / 2 - (c.phone ? 24 : 35) }} className="absolute leading-none">
      <span className="block whitespace-nowrap text-[14px] md:text-[16px]">{l.name}<span className="ml-2 text-[14px] text-mute max-md:hidden">{FROM[l.f]}</span></span>
      <span className="mt-1 flex h-[28px] items-center gap-1 md:h-[44px]"><motion.b className="font-normal" style={{ fontSize: size }}>{text}</motion.b><small className="text-[14px]">{l.unit}</small></span>
    </motion.div>
  );
}

function Alert({ p, dims: { w, h } }: Dims) {
  const el = useRef<HTMLDivElement>(null), word = useRef<HTMLSpanElement>(null), time = useRef<HTMLSpanElement>(null);
  const set = useCallback(() => {
    const e = el.current; if (!e) return; const v = p.get(), c = view(w, h, v), slide = v > AT.join[0] ? sixth(w, h, v).slide : 0, on = v >= AT.alert[0] + at(0.066) && slide < w; e.style.visibility = on ? "visible" : "hidden"; if (!on) return;
    const k = part(v, AT.out), q = k * k * (3 - 2 * k), big = c.phone ? 66 : Math.min(150, (w * 0.34 - 56) / 3.75), size = big + ((c.phone ? 24 : 34) - big) * q, pad = size * 0.24;
    word.current!.style.fontSize = `${size}px`; time.current!.style.fontSize = `${Math.max(16, size * 0.3)}px`; e.style.padding = `${pad}px ${pad}px ${pad * 0.7}px`;
    const y0 = c.phone ? 88 : 80, y1 = c.laneTop(0) - 30 - e.offsetHeight + 12;
    e.style.transform = `translate3d(${Math.min(c.alertX - (c.phone ? 1.5 : 2), w - e.offsetWidth) - slide}px, ${y0 + (y1 - y0) * q}px, 0)`;
  }, [p, w, h]);
  useMotionValueEvent(p, "change", set); useLayoutEffect(() => { set(); document.fonts.ready.then(set); }, [set]);
  return (
    <div ref={el} className="absolute left-0 top-0 whitespace-nowrap bg-alert text-white" style={{ visibility: "hidden", willChange: "transform" }}>
      <span ref={word} className="head block" style={{ lineHeight: 0.85 }}>ALERT</span><span ref={time} className="mt-[0.4em] block leading-tight">14.3 h</span>
    </div>
  );
}

/** The warning time: the words are as wide as the hours between the two lines. */
function Lead({ p, dims: { w, h } }: Dims) {
  const el = useRef<HTMLParagraphElement>(null), wide = useRef({ a: 0, b: 0 });
  const set = useCallback(() => {
    const e = el.current; if (!e) return; const v = p.get(), c = view(w, h, v), slide = v > AT.join[0] ? sixth(w, h, v).slide : 0, hours = c.now >= ONSET - 1e-6 ? LEAD : Math.max(0, c.now - ALERT), span = c.headX - c.alertX - (c.phone ? 16 : 48), k = slide > w * 1.1 ? 0 : part(v, [AT.stretch[0] + at(0.33), AT.stretch[0] + at(0.83)]);
    e.style.visibility = k > 0 ? "visible" : "hidden"; if (k <= 0) return; e.textContent = `${hours.toFixed(1)} hours`;
    if (!wide.current.a) { const was = e.style.cssText; e.textContent = `${LEAD.toFixed(1)} hours`; e.style.fontSize = "100px"; e.style.fontStretch = "62%"; wide.current.a = e.offsetWidth; e.style.fontStretch = "125%"; wide.current.b = e.offsetWidth; e.style.cssText = was; e.textContent = `${hours.toFixed(1)} hours`; }
    const { a, b } = wide.current, tall = h * (c.phone ? 0.095 : 0.32), need = (span / tall) * 100, fs = need < a ? (span / a) * 100 : need > b ? (span / b) * 100 : tall, st = 62 + 63 * Math.min(1, Math.max(0, (need - a) / (b - a)));
    e.style.fontSize = `${Math.min(fs, h * 0.4)}px`; e.style.fontStretch = `${st}%`; e.style.opacity = String(k); e.style.transform = `translate3d(${c.alertX + (c.phone ? 8 : 24) - slide}px, ${c.laneTop(2) - (c.phone ? 22 : 10)}px, 0) translateY(-100%)`;
  }, [p, w, h]);
  useMotionValueEvent(p, "change", set);
  useLayoutEffect(() => { wide.current.a = 0; document.fonts.load('780 100px "Archivo"').finally(() => { wide.current.a = 0; set(); }); set(); }, [set]);
  const opacity = useTransform(p, [later(0.8845), later(0.9258), at(18.3), at(18.6)], [0, 1, 1, 0]), x = useTransform(p, (v) => (v > AT.join[0] ? -sixth(w, h, v).slide : 0));
  const c = view(w, h, 1);
  return (
    <>
      <p ref={el} className="head absolute left-0 top-0 m-0 whitespace-nowrap" style={{ letterSpacing: "-0.03em", lineHeight: 0.8, visibility: "hidden", willChange: "transform" }}>{LEAD.toFixed(1)} hours</p>
      <motion.p style={{ opacity, x, right: c.margin, top: c.laneTop(0) - (c.phone ? 62 : 70) }} className="absolute m-0 pr-3 text-right md:text-[19px]">Sepsis starts<br />17.6 h</motion.p>
      <motion.p style={{ opacity, x, left: c.margin + (c.phone ? 8 : 24), top: c.laneTop(3) }} className="absolute m-0 max-w-[46ch] pr-6 md:text-[19px]">From Prodrome's alert to the start of sepsis, for this one simulated patient.</motion.p>
    </>
  );
}

/** The menu: one night as a ruler. The marker is the hour you have scrolled to. */
function Hours({ p, jump }: { p: P | null; jump: (i: number) => void }) {
  const zero = useMotionValue(0), here = p ?? zero, left = useTransform(here, (v) => `${(rulerAt(v) / LAST_HOUR) * 100}%`), text = useTransform(here, (v) => (v >= AT.dawn[1] ? "Results" : `${rulerAt(v).toFixed(1)} h`)), nudge = useTransform(here, (v) => `${(-rulerAt(v) / LAST_HOUR) * 100}%`);
  return (
    <nav aria-label="Hours of the night" className="fixed inset-x-0 bottom-0 z-40 bg-[var(--bar,var(--bg))] px-5 pb-3 text-[var(--fg)] md:px-12">
      <div className="relative h-[52px]">
        <div aria-hidden="true" className="absolute inset-x-0 top-0 h-px bg-[var(--rule)]" />
        {Array.from({ length: LAST_HOUR + 1 }, (_, i) => <i key={i} aria-hidden="true" className="absolute top-0 w-px bg-[var(--tick)]" style={{ left: `${(i / LAST_HOUR) * 100}%`, height: i % 6 ? 6 : 12 }} />)}
        {STOPS.map((s, i) => (
          <button key={s.label} type="button" onClick={() => jump(i)} aria-label={`${s.label}: ${s.name}`} className={`absolute top-0 border-0 bg-transparent whitespace-nowrap px-1 pb-1 pt-[18px] text-[14px] text-[var(--mute)] hover:text-[var(--fg)] md:px-2 md:text-[15px] ${s.small ? "" : "max-md:hidden"} ${i === 0 ? "-translate-x-1 md:-translate-x-2" : i === STOPS.length - 1 ? "translate-x-1 md:translate-x-2" : "-translate-x-1/2"}`} style={i === STOPS.length - 1 ? { right: 0 } : { left: `${(s.hour / LAST_HOUR) * 100}%` }}>
            <span className="max-md:hidden">{s.label}</span><span className="md:hidden">{"short" in s ? s.short : i ? s.label.replace(" h", "") : s.label}</span>{s.word && <span className="ml-2 max-[1320px]:hidden">{s.word}</span>}
          </button>
        ))}
        {p && <motion.div aria-hidden="true" style={{ left }} className="absolute top-0"><span className="absolute -left-px -top-[10px] h-[24px] w-[3px] bg-[var(--fg)]" /><motion.span style={{ x: nudge }} className="absolute -top-[36px] whitespace-nowrap bg-[var(--fg)] px-2 text-[14px] leading-[24px] text-[var(--bg)]">{text}</motion.span></motion.div>}
      </div>
    </nav>
  );
}
