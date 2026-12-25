import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { animate, motion, useMotionValue, useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from "motion/react";
import { LANES, LIT, SCENE, WARD_HR, heartbeat, inScene, paint, part, rows, step } from "./night";
import { BEAT_S, Hand } from "./hand";
import { SoundButton, sound, useCues, useSound } from "./sound";
import { Blood, WHEN } from "./blood";
import { FiveCells, Morph, Picture, Stream } from "./scenes";
import { Kit, daylight, type Part } from "./kit";
import { ALERT, BREATH, Caught, LIMIT, Night, ONSET, REAL } from "./data";

const NEWS2 = "https://www.rcp.ac.uk/media/2acdezkd/news2-chart-2_news-thresholds-and-triggers_0.pdf", WHO = "https://www.who.int/news-room/detail/08-09-2020-who-calls-for-global-action-on-sepsis---cause-of-1-in-5-deaths-worldwide";
type P = MotionValue<number>;
/** How many screens of scrolling the opening takes. */
const BEFORE = 4;
/** The menu. */
const PARTS = [["signals", "Signals"], ["kit", "The kit"], ["why", "Why"], ["steps", "How it works"], ["night", "One night"], ["results", "Results"], ["limits", "Limits"]].map(([id, name]) => ({ id: `s-${id}`, name }));
const BIG = "text-[clamp(38px,5.6vw,100px)]", PAD = "mx-auto w-full max-w-[1500px] px-5 md:px-12";

export function Home() {
  const reduce = !!useReducedMotion(), track = useRef<HTMLDivElement>(null), before = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: track, offset: ["start start", "end end"] }), smooth = useSpring(scrollYProgress, { stiffness: 150, damping: 32, mass: 0.3, restDelta: 0.00005 });
  const { scrollYProgress: q0 } = useScroll({ target: before, offset: ["start start", "end start"] }), q = useSpring(q0, { stiffness: 120, damping: 30, mass: 0.35, restDelta: 0.0001 });
  const intro = useMotionValue(reduce ? 1 : 0), [opening, setOpening] = useState(!reduce), words = useRef<{ stop(): void } | null>(null), [no3d, setNo3d] = useState(false), flat = useRef(false);
  // the headline is written once the cells have become the line, and again after a trip back up
  const arrive = useCallback((v: number) => { if (flat.current) return; const on = v >= WHEN.hand[0]; setOpening(!on); if (on && !words.current) words.current = animate(intro, 1, { duration: 1.5, ease: [0.45, 0, 0.2, 1] }); if (v < 0.9 && words.current) { words.current.stop(); words.current = null; intro.set(0); } }, [intro]);
  useMotionValueEvent(q, "change", (v) => { if (!reduce) arrive(v); });
  const plain = useCallback(() => { if (flat.current) return; flat.current = true; setNo3d(true); setOpening(false); }, []);
  useEffect(() => { if (!opening) return; const key = (e: KeyboardEvent) => { const el = before.current; if (e.key !== "Escape" || !el) return; scrollTo({ top: el.offsetHeight, behavior: "instant" }); q.jump(1); arrive(1); }; addEventListener("keydown", key); return () => removeEventListener("keydown", key); }, [opening, q, arrive]);
  useSound(!reduce); useCues(q, [[0.15, () => sound.whoosh(1.3)], [WHEN.word[0] + 0.02, () => sound.whoosh(1.2)], [WHEN.word[1] - 0.01, sound.name], [WHEN.line[0], () => sound.whoosh()], [WHEN.line[1], () => sound.beep(1.4)]], !reduce);
  const [exit, setExit] = useState(false), [playing, setPlaying] = useState(false);
  useEffect(() => { const back = () => setExit(false); addEventListener("pageshow", back); return () => removeEventListener("pageshow", back); }, []);
  const toWard = useCallback((e: MouseEvent) => { if (reduce || e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); sound.whoosh(1.2); setExit(true); }, [reduce]);
  return (
    <>
      <a href="/app" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:px-4 focus:py-2 focus:text-black">Skip to the ward</a>
      <Menu shown={!opening} toWard={toWard} reduce={reduce} playing={playing} play={() => setPlaying(true)} />
      <main>
        <h1 className="sr-only">Prodrome: early warning for sepsis</h1>
        <section id="s-top" aria-label="The signals">
          {no3d ? <Plain /> : reduce ? <Stills /> : <div className="relative" style={{ height: `${(SCENE + 1 + BEFORE) * 100}vh` }}>
            <div ref={before} className="absolute inset-x-0 top-0" style={{ height: `${BEFORE * 100}vh` }} />
            <div ref={track} className="pointer-events-none absolute inset-x-0 bottom-0" style={{ height: `${(SCENE + 1) * 100}vh` }}><div id="s-signals" className="absolute top-[92vh]" /></div>
            <Stage p={smooth} intro={intro}><Opening q={q} failed={plain} /></Stage></div>}
        </section>
        <Bedside reduce={reduce} />
        <Why reduce={reduce} />
        <Steps reduce={reduce} />
        <OneNight reduce={reduce} />
        <Results />
        <Limits />
        <Close toWard={toWard} reduce={reduce} />
      </main>
      {!reduce && <Screening on={playing} setOn={setPlaying} />}
      {exit && <Exit />}
    </>
  );
}

/** Before the story starts: only the name and what this is. After it: one small floating menu that shows where you are. */
function Menu({ shown, toWard, reduce, playing, play }: { shown: boolean; toWard: (e: MouseEvent) => void; reduce: boolean; playing: boolean; play: () => void }) {
  const [here, setHere] = useState("");
  useEffect(() => {
    let id = 0; const look = () => { id = 0; let now = ""; for (const s of PARTS) { const e = document.getElementById(s.id); if (e && e.getBoundingClientRect().top <= innerHeight * 0.4) now = s.id; } setHere(now); };
    const on = () => { if (!id) id = requestAnimationFrame(look); }; on(); addEventListener("scroll", on, { passive: true }); addEventListener("resize", on); return () => { cancelAnimationFrame(id); removeEventListener("scroll", on); removeEventListener("resize", on); };
  }, []);
  const go = (e: MouseEvent, id: string) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: reduce ? "instant" : "smooth" }); };
  const label = here === "s-results" ? "Real past patients. Research prototype. Not a medical device." : "Simulated patient, research prototype. Not a medical device.";
  return (
    <header inert={playing} className={`fixed inset-x-0 top-0 z-40 text-white transition-transform duration-500 ${playing ? "-translate-y-full" : ""}`}>
      <div className={`flex h-11 items-center gap-7 border-b px-5 text-[15px] md:px-12 ${shown ? "border-[#2c2c2c] bg-black" : "border-transparent"}`}>
        <span className="font-semibold">Prodrome</span>
        <nav aria-label="Parts of this page" inert={!shown} className={`hidden h-full gap-6 transition-opacity duration-300 xl:flex ${shown ? "" : "opacity-0"}`}>{PARTS.map((s) => <a key={s.id} href={`#${s.id}`} onClick={(e) => go(e, s.id)} aria-current={here === s.id ? "true" : undefined} className={`flex items-center whitespace-nowrap border-y-2 border-transparent no-underline transition-colors ${here === s.id ? "border-b-white text-white" : "text-mute hover:text-white"}`}>{s.name}</a>)}</nav>
        <span className="ml-auto flex items-center gap-5 max-md:gap-3"><span className="hidden whitespace-nowrap text-[15px] text-mute 2xl:inline">{label}</span>{!reduce && <SoundButton words className="hover:underline max-md:[&_span]:hidden" />}{!reduce && <button type="button" onClick={play} className="inline-flex cursor-pointer items-center gap-2 whitespace-nowrap border-0 bg-transparent p-0 text-[15px] text-white hover:underline"><svg viewBox="0 0 16 16" width={13} height={13} fill="currentColor" aria-hidden="true"><path d="M3.5 1.8v12.4L14 8z" /></svg>Play<span className="-ml-1 max-md:hidden">the film</span></button>}<a href="/app" onClick={shown ? toWard : undefined} className="link whitespace-nowrap">Open the ward</a></span>
      </div>
      <p className={`m-0 px-5 py-1 text-[15px] text-mute md:px-12 2xl:hidden ${shown ? "bg-black" : ""}`}>{label}</p>
    </header>
  );
}

/** A sentence that lights up word by word as you read down. */
function Reading({ k, from, to, text, className = "" }: { k: P; from: number; to: number; text: string; className?: string }) {
  const all = text.split(" "); return <p className={className}>{all.map((w, i) => <Word key={i} k={k} a={from + ((to - from) * i) / all.length} b={from + ((to - from) * (i + 2)) / all.length} w={w} />)}</p>;
}
function Word({ k, a, b, w }: { k: P; a: number; b: number; w: string }) { return <motion.span style={{ opacity: useTransform(k, [a, b], [0.28, 1]) }}>{w} </motion.span>; }

/** The scroll through a tall section, 0 to 1; already finished when motion is reduced. */
function useThrough(reduce: boolean) { const el = useRef<HTMLElement>(null), { scrollYProgress } = useScroll({ target: el, offset: ["start start", "end end"] }), done = useMotionValue(1); return [el, reduce ? done : scrollYProgress] as const; }

const PARTS3D: { id: Part; name: string; text: string; at: [number, number]; on: [number, number] }[] = [
  { id: "camera", name: "Camera", text: "Watches the chest rise and fall", at: [90, -120], on: [0.24, 1.1] }, { id: "pulse", name: "Fingertip sensor", text: "Heart rate and oxygen", at: [-90, -110], on: [0.24, 1.1] },
  { id: "temp", name: "Temperature sensor", text: "Sits on the chest", at: [-70, 95], on: [0.27, 1.1] }, { id: "motion", name: "Movement sensor", text: "Spots shaky readings", at: [70, 95], on: [0.27, 1.1] },
  { id: "jetson", name: "Jetson Nano", text: "Where the AI is built to run", at: [-110, -45], on: [0.4, 0.58] }, { id: "heat", name: "Heatsink", text: "Keeps it cool, with no fan", at: [110, 20], on: [0.4, 0.58] }];
const KITS = [{ from: 0, title: "One small kit.", text: "A computer and four sensors, made to sit beside the bed." }, { from: 0.32, title: "The thinking stays here.", text: "The AI is built to run on this board, with no internet needed." }, { from: 0.6, title: "Every signal, one place.", text: "If a sensor drops out, Prodrome carries on with the rest." }];
/** The planned kit, taken apart and wired up as you scroll. Drag to turn it. */
function Bedside({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), kit = useRef<Kit | null>(null), tags = useRef<(HTMLDivElement | null)[]>([]), lines = useRef<(SVGPathElement | null)[]>([]), pick = (v: number) => KITS.reduce((a, t, i) => (v >= t.from ? i : a), 0), [i, setI] = useState(pick(k.get())), drag = useRef<number | null>(null), [none, setNone] = useState(false), [held, setHeld] = useState(false), release = () => { drag.current = null; setHeld(false); if (kit.current) kit.current.spin = 0; }; useMotionValueEvent(k, "change", (v) => setI(pick(v)));
  useCues(k, [[0.012, sound.lamp], [0.06, () => sound.whoosh()], [0.317, () => sound.braam(58.3)], [0.34, () => sound.metal(true)], [0.63, () => sound.metal(false)], ...[0, 1, 2, 3, 4].map((n) => [0.715 + n * 0.014, () => sound.link(n, n * 0.35 - 0.7)] as [number, () => void])], !reduce && !none);
  const drawn = useCallback((s: Kit) => { const v = k.get(), phone = innerWidth < 760, w = el.current?.clientWidth ?? 0; PARTS3D.forEach((x, n) => { const tag = tags.current[n], line = lines.current[n]; if (!tag || !line) return; const o = Math.min(part(v, [x.on[0], x.on[0] + 0.05]), 1 - part(v, [x.on[1], x.on[1] + 0.04])) * (x.id !== "jetson" && x.id !== "heat" ? 1 - part(v, [0.32, 0.36]) * (1 - part(v, [0.62, 0.68])) : 1), q = s.seen[x.id], u = phone ? 0.42 : 1, tw = tag.offsetWidth, th = tag.offsetHeight, left = x.at[0] < 0;
    const tx = Math.max(phone ? 10 : 32, Math.min(w - tw - (phone ? 10 : 32), q.x + x.at[0] * u - (left ? tw : 0))), ty = Math.max(phone ? 104 : 84, q.y + x.at[1] * (phone ? 0.75 : 1) - th / 2); tag.style.opacity = line.style.opacity = `${o}`; tag.style.transform = `translate3d(${tx}px,${ty}px,0)`; const ex = phone ? Math.max(tx + 10, Math.min(tx + tw - 10, q.x)) : left ? tx + tw : tx, ey = phone ? (x.at[1] < 0 ? ty + th : ty) : ty + th / 2; line.setAttribute("d", `M${q.x} ${q.y}L${phone ? ex : ex + (left ? 26 : -26)} ${ey}L${ex} ${ey}`); }); }, [k, el]);
  const bg = useTransform(k, (v) => tint([0, 0, 0], [242, 245, 244], daylight(v))), ink = useTransform(k, (v) => tint([255, 255, 255], [17, 20, 18], daylight(v))), pool = useTransform(k, (v) => part(v, [0.015, 0.09]) * (1 - daylight(v)) * (1 - 0.45 * part(v, [0.6, 0.72])));
  if (none) return <section id="s-kit" className="bg-black py-28"><div className={PAD}><h2 className="head m-0 text-[clamp(32px,4.6vw,84px)]">{KITS[0].title}</h2><p className="mb-0 mt-3 max-w-[44ch] md:text-[19px]">{KITS[0].text}</p><ul className="m-0 mt-12 grid list-none gap-x-12 gap-y-6 p-0 md:grid-cols-3">{PARTS3D.map((x) => <li key={x.id} className="border-t border-[#333] pt-4"><b className="block text-[19px]">{x.name}</b>{x.text}</li>)}</ul><p className="mb-0 mt-10 text-[15px] text-mute">The planned kit, not yet tested on a person.</p></div></section>;
  return (
    <motion.section ref={el} id="s-kit" className="relative" style={{ height: reduce ? undefined : "230vh", backgroundColor: bg, color: ink }}>
      <div className={`${reduce ? "relative h-[max(100vh,700px)]" : "sticky top-0 h-screen"} touch-pan-y select-none overflow-hidden ${reduce ? "" : "cursor-grab active:cursor-grabbing"}`} onPointerDown={(e) => { if (reduce) return; drag.current = e.clientX; setHeld(true); e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={(e) => { if (drag.current == null || !kit.current) return; kit.current.spin += (e.clientX - drag.current) * 0.006; drag.current = e.clientX; }} onPointerUp={release} onPointerCancel={release}>
        <motion.div aria-hidden="true" style={{ opacity: pool }} className="absolute inset-0 bg-[radial-gradient(ellipse_55%_50%_at_50%_44%,#1a1a1a_0%,transparent_100%)]" />
        <Picture make={(c, phone) => new Kit(c, phone)} k={k} hold={kit} drawn={drawn} failed={() => setNone(true)} />
        <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full" fill="none" stroke="currentColor" strokeWidth={1.25}><defs><marker id="spot" viewBox="0 0 10 10" refX={5} refY={5} markerWidth={8} markerHeight={8} markerUnits="userSpaceOnUse"><circle cx={5} cy={5} r={5} fill="currentColor" /></marker></defs>{PARTS3D.map((x, n) => <path key={x.id} markerStart="url(#spot)" ref={(e) => { lines.current[n] = e; }} style={{ opacity: 0 }} />)}</svg>
        {PARTS3D.map((x, n) => <div key={x.id} ref={(e) => { tags.current[n] = e; }} style={{ opacity: 0 }} className="pointer-events-none absolute left-0 top-0 bg-[#161616] px-3 py-2 leading-tight text-white max-md:px-2 max-md:py-1"><span className="block text-[14px] font-semibold md:text-[16px]">{x.name}</span><span className="block text-[15px] text-mute max-md:hidden">{x.text}</span></div>)}
        <div className={`${PAD} pointer-events-none absolute inset-x-0 bottom-[max(5vh,84px)] transition-opacity duration-300 ${held ? "opacity-0" : ""}`}><motion.div key={i} initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.2, 0, 0, 1] }}><h2 className="head m-0 text-[clamp(32px,4.6vw,84px)]">{KITS[i].title}</h2><p className="mb-0 mt-3 max-w-[44ch] md:text-[19px]">{KITS[i].text}</p></motion.div><p className="mb-0 mt-4 text-[15px] opacity-80">A drawing of the planned kit, not yet tested on a person.{reduce ? "" : " Drag to turn it."}</p></div>
      </div>
    </motion.section>
  );
}

function Why({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), beam = useTransform(k, (v) => `radial-gradient(ellipse ${26 + 95 * part(v, [0.12, 0.42])}% ${40 + 95 * part(v, [0.12, 0.42])}% at ${12 + 40 * part(v, [0, 0.3])}% 34%, transparent 0%, rgba(0,0,0,.55) 55%, rgba(0,0,0,.94) 100%)`);
  return (
    <section ref={el} id="s-why" className="relative bg-black" style={{ height: reduce ? undefined : "145vh" }}>
      <div className={`${reduce ? "relative py-32" : "sticky top-0 h-screen"} flex flex-col justify-end overflow-hidden pb-[max(9vh,84px)] ${reduce ? "min-h-[760px]" : ""}`}>
        <Picture make={(c, phone) => new FiveCells(c, phone)} k={k} />
        {!reduce && <motion.div aria-hidden="true" style={{ background: beam }} className="absolute inset-0" />}
        <div className={`${PAD} relative grid items-end gap-x-16 gap-y-6 md:grid-cols-[auto_1fr]`}>
          <h2 className="head m-0 whitespace-nowrap text-[clamp(72px,13.5vw,240px)]">1 in 5</h2>
          <div className="md:pb-[1.6vw]"><Reading k={k} from={0.05} to={0.6} className="m-0 max-w-[30ch] text-[clamp(20px,2vw,34px)] leading-[1.3]" text="deaths worldwide is linked to sepsis. The early signs are small, and easy to mistake for something else." />
            <p className="mb-0 mt-4 text-[15px] text-mute">Data for 2017. <a className="link" href={WHO}>World Health Organization</a></p></div>
        </div>
      </div>
    </section>
  );
}

const DOES = [["Listen.", "Four signals, from a fingertip, the chest and a camera."], ["Score.", "A small model turns the last few hours into one number: the risk of sepsis."], ["Warn.", "When the risk is high, it shows ALERT. A clinician decides what to do."]];
/** Mixes two colours, 0 to 255 each. */
const tint = (a: number[], b: number[], k: number) => `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(",")})`;
/** One set for each word: the wall, and the colour of the words in front of it. The pearls match (PEARLS in scenes.tsx). */
const SETS = [["#000", "#fff"], ["#f2f5f4", "#111412"], ["#000", "#fff"]];
/** What Prodrome does, one word at a time. */
function Steps({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), pick = (v: number) => Math.min(DOES.length - 1, Math.floor(v * DOES.length)), [set, setSet] = useState(pick(k.get())); useMotionValueEvent(k, "change", (v) => setSet(pick(v)));
  useCues(k, DOES.slice(1).map((_, i) => [(i + 1) / DOES.length, () => (i === 0 ? sound.braam(43.7) : sound.whoosh(0.9))]), !reduce);
  if (reduce) return <section id="s-steps" className="bg-black py-28"><div className={`${PAD} grid gap-12`}>{DOES.map(([w, t]) => <div key={w}><h2 className={`head m-0 ${BIG}`}>{w}</h2><p className="mb-0 mt-3 text-[19px]">{t}</p></div>)}</div></section>;
  return (
    <section ref={el} id="s-steps" className="relative" style={{ height: "210vh", backgroundColor: SETS[set][0], color: SETS[set][1] }}>
      <div className="sticky top-0 h-screen overflow-hidden">
        <Picture make={(c, phone) => new Morph(c, phone)} k={k} />
        {DOES.map((d, i) => <Verb key={d[0]} k={k} i={i} word={d[0]} text={d[1]} />)}
        <div aria-hidden="true" className={`${PAD} absolute inset-x-0 bottom-[max(6vh,84px)] flex gap-2`}>{DOES.map((d, i) => <Bar key={d[0]} k={k} i={i} name={d[0]} />)}</div>
      </div>
    </section>
  );
}
function Verb({ k, i, word, text }: { k: P; i: number; word: string; text: string }) {
  const n = DOES.length, a = i / n, b = (i + 1) / n, g = 0.03, last = i === n - 1, open = useTransform(k, [a - (i ? g : 1), a + (i ? g : 0.0001), last ? 1.1 : b - g, last ? 1.2 : b + g], [i ? 0 : 1, 1, 1, 2]);
  const clipPath = useTransform(open, (o) => (o <= 1 ? `inset(${(1 - o) * 100}% -5% -5% -5%)` : `inset(-5% -5% ${(o - 1) * 110}% -5%)`)), y = useTransform(open, (o) => `${(1 - o) * 22}%`), stretch = useTransform(open, (o) => `${125 - 50 * Math.abs(1 - o)}%`), visibility = useTransform(open, (o) => (o < 0.01 || o > 1.99 ? "hidden" : "visible"));
  return <motion.div style={{ clipPath, visibility }} className="absolute inset-0 flex items-end pb-[max(17vh,164px)]"><motion.div style={{ y }} className={PAD}><motion.h2 style={{ fontStretch: stretch }} className="head m-0 text-[clamp(52px,11.5vw,220px)]">{word}</motion.h2><p className="mb-0 mt-[2vh] max-w-[34ch] text-[clamp(20px,2vw,34px)] leading-[1.3]">{text}</p></motion.div></motion.div>;
}
function Bar({ k, i, name }: { k: P; i: number; name: string }) { const n = DOES.length, scaleX = useTransform(k, [i / n, (i + 1) / n], [0, 1]); return <div className="flex-1"><span className="mb-3 block text-[15px] max-md:hidden">{name.slice(0, -1)}</span><div className="h-[3px] overflow-hidden bg-current/30"><motion.div style={{ scaleX }} className="h-full origin-left bg-current" /></div></div>; }

const TALE = [
  { from: 0, hour: 9, stop: "Calm hours", title: "Nothing looks wrong.", text: "The grey bands are this simulated patient's own normal range." },
  { from: 0.3, hour: 12.2, stop: "12 h check", title: "The routine check looks fine.", text: "NEWS2, a score hospitals use, is 1. Urgent starts at 5." },
  { from: 0.52, hour: ALERT + 0.05, stop: `${ALERT.toFixed(1)} h alert`, title: "Prodrome shows ALERT.", text: `Breathing is ${BREATH.toFixed(1)} a minute. This patient's normal stops at ${LIMIT}. NEWS2 is still 1.` },
  { from: 0.68, hour: 18.5, stop: `${ONSET.toFixed(1)} h sepsis`, title: `${(Math.round((ONSET - ALERT) * 12) / 12).toFixed(1)} hours later, sepsis starts.`, text: "The alert came first, for this one simulated patient." },
];
const GAP = (Math.round((ONSET - ALERT) * 12) / 12).toFixed(1);
/** The space between ALERT and sepsis stretches across the screen. The words are drawn once at full size and only scaled, so they stay sharp and smooth. */
function Stretch({ k, still }: { k: P; still: boolean }) {
  const g = useTransform(k, [0.8, 0.95], [0, 1]), on = useTransform(g, (v) => (v <= 0.001 ? "hidden" : "visible")), e = (v: number) => v * v * (3 - 2 * v), scale = useTransform(g, (v) => 0.16 + 0.84 * e(v)), left = useTransform(g, (v) => `${72 - 72 * e(v)}%`), right = useTransform(g, (v) => `${10 - 10 * e(v)}%`), veil = useTransform(g, [0, 0.35], [0, 1]), note = useTransform(g, [0.75, 1], [0, 1]);
  if (still) return <div className={`${PAD} border-t border-[#2c2c2c] py-16`}><p className="head m-0 text-[clamp(60px,15vw,270px)]">{GAP} hours</p><p className="mb-0 mt-4 md:text-[19px]">from the ALERT to sepsis, for one simulated patient.</p></div>;
  return <motion.div style={{ visibility: on }} className="pointer-events-none absolute inset-0 z-10"><motion.div style={{ opacity: veil }} className="absolute inset-0 bg-black" />
    <div className="absolute inset-x-5 top-[26vh] bottom-[24vh] md:inset-x-12"><motion.div style={{ left, right }} className="absolute inset-y-0"><i className="absolute inset-y-0 left-0 w-[3px] bg-alert" /><i className="absolute inset-y-0 right-0 border-r-2 border-dashed border-white" /><span className="absolute left-0 top-0 whitespace-nowrap bg-alert px-3 py-1 text-[15px] font-semibold">ALERT, {ALERT.toFixed(1)} h</span><span className="absolute bottom-0 right-3 whitespace-nowrap text-[15px]">Sepsis, {ONSET.toFixed(1)} h</span>
      <div className="absolute inset-0 flex items-center justify-center"><motion.p style={{ scale, willChange: "transform" }} className="head m-0 whitespace-nowrap text-[clamp(52px,14.4vw,250px)]">{GAP} hours</motion.p></div></motion.div></div>
    <motion.p style={{ opacity: note }} className={`${PAD} absolute inset-x-0 bottom-[12vh] m-0 text-balance md:text-[19px]`}>The warning came this long before sepsis, for one simulated patient. Real patients vary, and many got no warning.</motion.p></motion.div>;
}
/** One simulated night. Scrolling moves the clock; pointing reads any hour that has passed. */
function OneNight({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), hour = useTransform(k, [0, 0.24, 0.3, 0.4, 0.52, 0.56, 0.68, 0.78], [2.5, 9, 10.5, 12.2, ALERT - 0.4, ALERT, ALERT, 18.5]), pick = (v: number) => TALE.reduce((a, t, i) => (v >= t.from ? i : a), 0), [i, setI] = useState(pick(k.get())); useMotionValueEvent(k, "change", (v) => setI(pick(v)));
  useCues(k, [[0.555, sound.alert], [0.77, sound.sink]], !reduce);
  const jump = (n: number) => { const e = el.current!; scrollTo({ top: e.offsetTop + (TALE[n].from + (n === 3 ? 0.1 : 0.08)) * (e.offsetHeight - innerHeight), behavior: reduce ? "instant" : "smooth" }); };
  return (
    <section ref={el} id="s-night" className="relative bg-black" style={{ height: reduce ? undefined : "330vh" }}>
      <div className={`${reduce ? "h-[max(100vh,760px)]" : "sticky top-0 h-screen"} ${PAD} relative flex flex-col pb-[max(4vh,76px)] pt-[112px] md:pt-[11vh]`}>
        <div className="relative min-h-[132px] md:min-h-[clamp(116px,17vh,190px)]" aria-live="polite"><motion.div key={i} initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.2, 0, 0, 1] }} className="grid items-end gap-x-12 gap-y-3 md:grid-cols-[1fr_minmax(0,36ch)]"><h2 className="head m-0 text-[clamp(28px,4vw,72px)]">{TALE[i].title}</h2><p className="m-0 md:text-[18px]">{TALE[i].text}</p></motion.div></div>
        <div className="mt-[3vh] min-h-0 flex-1"><Night hour={hour} /></div>
        {!reduce && <div className="mt-[2.5vh] grid grid-cols-4 gap-2 md:ml-[188px]">{TALE.map((t, n) => <button key={t.stop} type="button" onClick={() => jump(n)} aria-current={n === i ? "step" : undefined} className={`border-0 border-t-2 bg-transparent px-0 pt-2 text-left text-[14px] transition-colors md:text-[15px] ${n <= i ? "border-white" : "border-[#333]"} ${n === i ? "text-white" : "text-mute hover:text-white"}`}>{t.stop}</button>)}</div>}
        <p className="mb-0 mt-[1.5vh] text-[15px] text-mute">Bed 4 is a simulated patient. A thin line means a sensor gave no reading.<span className="max-lg:hidden"> Point at the chart to read any hour.</span></p>
        {!reduce && <Stretch k={k} still={false} />}
      </div>
      {reduce && <Stretch k={k} still />}
    </section>
  );
}

function Results() {
  return (
    <section id="s-results" className="bg-[#f2f5f4] pb-[max(5vh,90px)] pt-[14vh] text-[#111412]"><div className={PAD}>
      <h2 className={`head m-0 ${BIG}`}>Checked on {REAL.patients.toLocaleString("en-US")} real patients.</h2>
      <p className="mb-[7vh] mt-6 max-w-[64ch] md:text-[19px]">Past ICU patients from two US hospitals, {REAL.septic} with sepsis. This is a simple model, not our AI networks. These are validation results. <b className="font-semibold">The final test is not opened yet.</b></p>
      <Caught title="Half had an ALERT first." text="At the same number of calls, Prodrome and NEWS2 caught about the same share. Prodrome's alarms relied a little less on luck, but the difference isn't clear." rows={REAL.quiet} />
      <Caught title="More caught, mostly by more alarms." text={`At the number of calls hospitals get from NEWS2 today, Prodrome caught more. Take luck away and it is ${Math.round(REAL.busy[0].beyond.value * 100)}% against ${Math.round(REAL.busy[1].beyond.value * 100)}%, so the extra catches come from alarming on more patients.`} rows={REAL.busy} />
      <div className="grid gap-x-12 gap-y-4 border-t border-[#c3cac7] py-10 md:grid-cols-[5fr_7fr]"><h3 className="head m-0 text-[clamp(26px,3vw,52px)]">Too many false alarms.</h3><p className="m-0 max-w-[52ch] md:text-[21px]">Even at the quieter setting, {Math.round(REAL.alarmed_without_sepsis * 100)}% of patients without sepsis got at least one ALERT.</p></div>
      <p className="m-0 max-w-[80ch] border-t border-[#c3cac7] pt-6 text-[15px] text-[#4a504d]">Thin marks show the 95% range. Records: PhysioNet Challenge 2019. NEWS2 levels come from the <a className="link" href={NEWS2}>Royal College of Physicians chart</a>.</p>
    </div></section>
  );
}

function Limits() {
  return (
    <section id="s-limits" className="bg-[#f2f5f4] pb-[12vh] pt-[8vh] text-[#111412]"><div className={PAD}>
      <h2 className={`head m-0 mb-[5vh] ${BIG}`}>What it can't do yet.</h2>
      {[["It has never watched a patient live.", "The numbers above come from old hospital records."], ["It hasn't been tested on real sensors.", "The software is written. The bedside kit still has to be built and checked."], ["Two of our ideas didn't help.", "On real records, learning each patient's own normal didn't improve detection. Neither did asking for a second look."], ["It isn't a medical device.", "Never use it to make decisions about a real person."]].map(([a, b]) => <div key={a} className="grid items-baseline gap-x-12 gap-y-2 border-t border-[#c3cac7] py-6 md:grid-cols-[7fr_5fr] md:py-8"><h3 className="m-0 text-[clamp(21px,2.3vw,38px)] font-semibold leading-tight">{a}</h3><p className="m-0 text-[#4a504d] md:text-[18px]">{b}</p></div>)}
    </div></section>
  );
}

function Close({ toWard, reduce }: { toWard: (e: MouseEvent) => void; reduce: boolean }) {
  const line = "M0 " + WARD_HR.map((v, i) => `${((i / (WARD_HR.length - 1)) * 1000).toFixed(1)} ${(100 - v * 100).toFixed(1)}`).join("L");
  return (
    <section className="relative flex min-h-screen flex-col overflow-hidden bg-black" aria-label="Open the ward">
      <Picture make={(c, phone) => new Stream(c, phone)} k={useMotionValue(0)} /><div aria-hidden="true" className="absolute inset-0 bg-[linear-gradient(to_bottom,#000_0%,transparent_22%,transparent_50%,#000_82%),linear-gradient(to_right,rgba(0,0,0,.72),transparent_75%)]" />
      <div className={`${PAD} relative flex flex-1 flex-col justify-center pt-[10vh]`}><h2 className="head m-0 text-[clamp(46px,9.4vw,180px)]">See it running.</h2><p className="mb-0 mt-6 md:text-[19px]">This opens the simulated ward, with Bed 4 in it. Real past ICU patients are one tap away.</p>
        <p className="mb-0 mt-9"><a href="/app" onClick={toWard} className="inline-block bg-white px-8 py-4 text-[19px] font-semibold text-black no-underline hover:bg-[#dcdcdc]">Open the ward</a></p></div>
      <svg viewBox="0 -4 1000 108" preserveAspectRatio="none" className="relative mt-[6vh] block h-[18vh] w-full" aria-hidden="true" fill="none"><motion.path d={line.replace("M0 0", "M0")} stroke="#4be07a" strokeWidth={3} strokeLinejoin="round" vectorEffect="non-scaling-stroke" initial={{ clipPath: reduce ? "inset(-10% 0% -10% 0)" : "inset(-10% 100% -10% 0)" }} whileInView={{ clipPath: "inset(-10% 0% -10% 0)" }} viewport={{ once: true }} transition={{ duration: 2.2, ease: [0.4, 0, 0.2, 1] }} /></svg>
      <footer className={`${PAD} relative grid gap-x-16 gap-y-4 pb-24 pt-[6vh] text-[15px] text-mute md:grid-cols-[1fr_2fr]`}>
        <div><p className="m-0 text-[17px] font-semibold text-white">FutureMinds SI</p><p className="m-0 mt-1">A student research project, built with help from AI tools.</p></div>
        <p className="m-0 max-w-[90ch]">Bed 4 is a simulated patient, and every reading in One night is its saved output. The heartbeat, the hand, the kit and the blood cells are drawings. The hand is shaped from Blender's <a className="link" href="https://www.blender.org/download/demo-files/">Human Base Meshes</a> (CC0). Made with React, Motion, Three.js, Tailwind and Vite (MIT), and the fonts Archivo and IBM Plex Sans (OFL).</p>
      </footer>
    </section>
  );
}

/** Leaving for the ward: night closes in again from the right, and the line turns green. The ward page picks up the same line in the same place (app.js, arrive). */
function Exit() {
  const cv = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = cv.current!, w = innerWidth, h = innerHeight, d = Math.min(devicePixelRatio || 1, 2), phone = w < 760, g = c.getContext("2d")!; c.width = w * d; c.height = h * d; g.scale(d, d); g.lineJoin = g.lineCap = "round"; const r = rows(w), y = h * (phone ? 0.66 : 0.62), tall = h * 0.13;
    const run = animate(0, 1, { duration: 0.6, ease: [0.5, 0, 0.2, 1], onUpdate: (k) => { g.clearRect(0, 0, w, h); const x = w * (1 - k); g.fillStyle = "#000"; g.fillRect(x, 0, w - x, h); g.save(); g.beginPath(); g.rect(x, 0, w, h); g.clip(); g.strokeStyle = "#4be07a"; g.lineWidth = phone ? 2 : 3; g.beginPath(); g.moveTo(-4, y); WARD_HR.forEach((v, j) => g.lineTo(r.left + (j / (WARD_HR.length - 1)) * (r.right - r.left), y - tall * v)); g.stroke(); g.restore(); g.fillStyle = "#fff"; if (k < 1) g.fillRect(x, 0, 6, h); },
      onComplete: () => { try { sessionStorage.setItem("prodrome-line", JSON.stringify({ left: r.left / w, right: r.right / w, y: y / h, tall: tall / h, v: WARD_HR.map((v) => +v.toFixed(3)) })); } catch { /* the ward simply opens */ } location.assign("/app"); } });
    return () => run.stop();
  }, []);
  return <canvas ref={cv} aria-hidden="true" className="fixed inset-0 z-50 h-full w-full" />;
}

/** Reduced motion: the same scene, as still pictures one under another. */
function Stills() { return <>{[0, inScene(0.3), inScene(0.6), inScene(0.745), inScene(0.865)].map((p, i) => <div key={p} id={i === 1 ? "s-signals" : undefined} className="relative h-screen"><Fixed at={p} /></div>)}</>; }
/** No 3D on this device: the same words, without the pictures. */
function Plain() { return <><div className="relative h-screen"><Fixed at={0} /></div><div id="s-signals" className={`${PAD} grid gap-x-12 gap-y-14 py-[16vh] md:grid-cols-2`}>{WORDS.slice(1).map((x) => <div key={x.title} className="border-t border-[#333] pt-6"><h2 className="head m-0 whitespace-pre-line text-[clamp(26px,3vw,52px)]">{x.title}</h2>{x.text && <p className="mb-0 mt-3">{x.text}</p>}<p className="mb-0 mt-2 text-[15px] text-mute">{x.small}</p></div>)}</div></>; }
function Fixed({ at }: { at: number }) { return <Stage p={useMotionValue(at)} intro={useMotionValue(1)} still />; }

function Stage({ p, intro, still = false, children }: { p: P; intro: P; still?: boolean; children?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), size = useRef({ w: 0, h: 0 });
  const lit = useRef<HTMLCanvasElement>(null), figure = useRef<Hand | null>(null), clock = useRef(0);
  const draw = useCallback(() => {
    const c = cv.current, { w, h } = size.current; if (!c || !w) return; const v = p.get(), s = step(v), f = figure.current, on = !!f && s > 0;
    if (lit.current) lit.current.style.visibility = on ? "visible" : "hidden";
    if (on) { const b = heartbeat(w, h, v); f.draw({ s, away: 0, seconds: still ? null : clock.current, line: [b.mid, b.amp, b.pace, 0], phase: b.phase, lit: [ramp(s, LIT.finger), ramp(s, LIT.chest), ramp(s, LIT.motion), ramp(s, LIT.camera)], alpha: 1 }); }
    const d = c.width / w, g = c.getContext("2d")!; g.setTransform(d, 0, 0, d, 0, 0); paint(g, w, h, v, on ? f.seen : undefined);
  }, [p, still]);
  useLayoutEffect(() => {
    const fit = () => { const c = cv.current!, w = box.current!.clientWidth, h = box.current!.clientHeight, d = Math.min(devicePixelRatio || 1, 2); size.current = { w, h }; c.width = Math.round(w * d); c.height = Math.round(h * d); figure.current?.fit(w, h); draw(); };
    fit(); const ro = new ResizeObserver(fit); ro.observe(box.current!); document.fonts.ready.then(draw); return () => ro.disconnect();
  }, [draw]);
  // the figure: loaded as soon as the page opens, long before it is needed
  useEffect(() => {
    let gone = false, f: Hand | null = null; const { w, h } = size.current; if (still && step(p.get()) <= 0) return;
    try { f = new Hand(lit.current!, w < 760); f.fit(w, h); f.load().then(() => { if (gone) return; figure.current = f; draw(); }, () => {}); } catch { /* no 3D on this device: the words and lines still tell the story */ }
    return () => { gone = true; figure.current = null; f?.dispose(); };
  }, [draw, still, p]);
  // one picture per frame: when the page moves, and while the hand is on screen, because its pulse moves
  useEffect(() => {
    if (still) { const a = p.on("change", draw); return a; }
    let id = 0, last = 0, dirty = true; const mark = () => { dirty = true; if (!id) id = requestAnimationFrame(tick); };
    const tick = (t: number) => { id = 0; const s = step(p.get()), alive = !!figure.current && s > 0.02 && box.current!.getBoundingClientRect().bottom > 0; if (alive) { const was = (clock.current / BEAT_S) % 1; clock.current += last ? Math.min(0.05, (t - last) / 1000) : 0; const now = (clock.current / BEAT_S) % 1, r = box.current!.getBoundingClientRect(), near = Math.min(1, Math.max(0, r.bottom / innerHeight)) ** 2; sound.beat(was, now, 0.365, 0.6, 0.5 * near); if (s > LIT.finger[1] && was < 0.365 && now >= 0.365) sound.beep(near); } last = alive ? t : 0; if (alive || dirty) draw(); dirty = false; if (alive) id = requestAnimationFrame(tick); };
    const a = p.on("change", mark), b = intro.on("change", mark); mark(); return () => { a(); b(); cancelAnimationFrame(id); };
  }, [draw, p, intro, still]);
  useCues(p, [[inScene(LIT.finger[0]), () => sound.link(0)], [inScene(LIT.chest[0]), () => sound.link(1)], [inScene(LIT.motion[0]), () => sound.link(3)], [inScene(LIT.camera[0]), sound.breath]], !still);
  const wipe = useTransform(intro, (v) => `inset(-10% ${(1 - v) * 100}% -10% 0)`);
  const hint = useTransform(intro, [0.85, 1], [0, 1]);
  return (
    <div ref={box} className={`${still ? "relative" : "sticky top-0"} h-screen w-full overflow-hidden`}>
      <canvas ref={lit} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <canvas ref={cv} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <Say p={p} show={[-1, -1, 0.006, 0.05]} className="bottom-[max(9vh,84px)]">
        <motion.h2 style={{ clipPath: wipe }} className="head m-0 text-[clamp(46px,8.6vw,168px)]">The body{" "}<br />warns you first.</motion.h2>
        <motion.p style={{ opacity: hint }} className="mb-0 mt-5 md:text-[19px]">Scroll to see how Prodrome listens.</motion.p>
      </Say>
      {WORDS.map((x) => <Wipe key={x.title} p={p} {...x} />)}
      {children}
    </div>
  );
}

const ramp = (s: number, r: readonly [number, number]) => { const k = part(s, r); return k * k * (3 - 2 * k); };
type Words = { show: [number, number, number, number]; title: string; text?: string; small?: string; place?: string; size?: string };
const hand = (a: number, b: number, c: number, d: number) => [a, b, c, d].map(inScene) as Words["show"];
const WORDS: Words[] = [
  { show: hand(0.1, 0.16, 0.44, 0.475), title: "It starts with a fingertip.", text: "Every heartbeat reaches it." },
  { show: hand(0.49, 0.53, 0.605, 0.635), title: "One fingertip.\nHeart rate and oxygen.", small: "SparkFun SEN-15219" },
  { show: hand(0.65, 0.69, 0.755, 0.78), title: "Two for the chest.", text: "One reads skin temperature. One feels movement.", small: "SparkFun TMP117 and Adafruit LIS3DH" },
  { show: hand(0.79, 0.825, 1.2, 1.3), title: "A camera, for breathing.", text: "It saves numbers, never a picture.", small: "Raspberry Pi HQ Camera" },
];
/** A headline that is wiped on from the left while its letters widen, and wiped off the same way. */
function Wipe({ p, show, title, text, small, place = "inset-x-5 top-[max(146px,18vh)] md:inset-x-12 md:top-[max(112px,16vh)]", size = "text-[clamp(30px,4.6vw,84px)]", children }: Words & { p: P; children?: ReactNode }) {
  const open = useTransform(p, show, [0, 1, 1, 2]), clipPath = useTransform(open, (o) => (o <= 1 ? `inset(-20% ${(1 - o) * 102}% -20% -2%)` : `inset(-20% -2% -20% ${(o - 1) * 104 - 2}%)`)), fontStretch = useTransform(open, (o) => `${100 + 25 * Math.min(1, o)}%`), visibility = useTransform(open, (o) => (o <= 0.001 || o >= 1.999 ? "hidden" : "visible"));
  return <motion.div style={{ clipPath, visibility }} className={`absolute ${place}`}><motion.h2 style={{ fontStretch }} className={`head m-0 whitespace-pre-line ${size}`}>{title}</motion.h2>{text && <p className="mb-0 mt-3 max-w-[50ch] text-balance md:text-[19px]">{text}</p>}{small && <p className={`mb-0 mt-2 max-w-[60ch] text-balance text-[15px] text-mute`}>{small}</p>}{children}</motion.div>;
}

const OPENING: Words[] = [
  { show: [0.115, 0.14, 0.19, 0.215], title: "It starts with a beat.", text: "The heart's valve opens, and blood rushes out." },
  { show: [0.275, 0.3, 0.375, 0.4], title: "Then something gets in.", text: "An infection. It is small, and easy to miss. Tap the yellow germs." },
  { show: [0.425, 0.45, 0.525, 0.55], title: "The body fights back.", text: "The heart speeds up, and white cells rush in. Move, and they follow you." },
  { show: [0.575, 0.6, 0.665, 0.69], title: "Sometimes too hard.", text: "In sepsis, the body's own reaction harms its organs." },
];
/** Before the night: one red blood cell, the bloodstream, and the cells that become the first heartbeat. */
function Opening({ q, failed }: { q: P; failed: () => void }) {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), wake = useMotionValue(0), held = useMotionValue(0), show3d = useRef<Blood | null>(null), [germs, setGerms] = useState(0);
  const opacity = useTransform(q, [...WHEN.hand], [1, 0]), visibility = useTransform(q, (v) => (v >= WHEN.hand[1] ? "hidden" : "visible"));
  useEffect(() => {
    let blood: Blood, id = 0, last = 0, lost = false; const c = cv.current!, el = box.current!, pointer = { x: 0, y: 0, on: 0 }; let calm = 0;
    try { blood = new Blood(c, innerWidth < 760); show3d.current = blood; } catch { failed(); return; }
    const tick = (t: number) => { id = 0; if (lost || q.get() >= WHEN.hand[1]) { last = 0; return; } const dt = last ? Math.min(0.05, (t - last) / 1000) : 0; last = t; blood.hold = held.get(); blood.frame(q.get(), wake.get(), dt, pointer); id = requestAnimationFrame(tick); };
    const go = () => { if (!id) id = requestAnimationFrame(tick); }, fit = () => { blood.fit(el.clientWidth, el.clientHeight); go(); }; fit(); const ro = new ResizeObserver(fit); ro.observe(el);
    const move = (e: PointerEvent) => { pointer.x = (e.clientX / innerWidth) * 2 - 1; pointer.y = (e.clientY / innerHeight) * 2 - 1; pointer.on = 1; clearTimeout(calm); if (e.pointerType === "touch") calm = window.setTimeout(() => { pointer.on = 0; }, 900); };
    const tap = (e: globalThis.MouseEvent) => { const v = q.get(); if (v > 0.06 && v < WHEN.line[0] && blood.tap((e.clientX / innerWidth) * 2 - 1, (e.clientY / innerHeight) * 2 - 1)) setGerms((n) => n + 1); }, leave = () => { pointer.on = 0; }; el.addEventListener("click", tap); document.documentElement.addEventListener("pointerleave", leave);
    const drop = () => { lost = true; failed(); };
    addEventListener("pointermove", move, { passive: true }); addEventListener("pointerdown", move, { passive: true }); c.addEventListener("webglcontextlost", drop); const off = q.on("change", go);
    let gone = false, up: { stop(): void } | null = null; document.fonts.load('780 40px "Archivo"').finally(() => { if (gone) return; blood.type(); up = animate(wake, 1, { duration: 3, ease: [0.3, 0, 0.1, 1] }); });
    return () => { gone = true; up?.stop(); cancelAnimationFrame(id); ro.disconnect(); off(); removeEventListener("pointermove", move); removeEventListener("pointerdown", move); el.removeEventListener("click", tap); document.documentElement.removeEventListener("pointerleave", leave); clearTimeout(calm); show3d.current = null; c.removeEventListener("webglcontextlost", drop); blood.dispose(); };
  }, [q, wake, held, failed]);
  const over = useTransform(q, [0.05, 0.1, 0.7, 0.76], [0, 1, 1, 0]);                                              // keeps the bar at the top readable over the cells
  const under = useTransform([wake, q], ([a, v]: number[]) => Math.min(part(a, [0.75, 1]), 1 - part(v, [0.02, 0.07])));
  const shade = useTransform(q, [0.09, 0.14, 0.66, 0.72], [0, 1, 1, 0]);
  return (
    <motion.div ref={box} style={{ opacity, visibility }} className="absolute inset-0 bg-black">
      <canvas ref={cv} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <motion.div aria-hidden="true" style={{ opacity: shade }} className="absolute inset-0 bg-[linear-gradient(to_top,rgba(0,0,0,.92),rgba(0,0,0,.55)_28%,transparent_58%)]" />
      <motion.div aria-hidden="true" style={{ opacity: over }} className="absolute inset-x-0 top-0 h-36 bg-[linear-gradient(to_bottom,rgba(0,0,0,.88),rgba(0,0,0,.66)_50%,transparent)]" />
      <motion.div style={{ opacity: under }} className="absolute inset-x-5 bottom-[max(7vh,84px)] flex items-end justify-between gap-6 md:inset-x-12"><p className="m-0 max-w-[34ch] md:text-[19px]"><b className="font-semibold">Prodrome:</b> the early signs, before an illness shows itself.</p><p className="m-0 shrink-0 text-right md:text-[19px]"><b className="font-semibold">Hold the cell</b><br />or scroll</p></motion.div>
      <motion.p style={{ opacity: useTransform(q, [0.79, 0.82, 0.865, 0.885], [0, 1, 1, 0]) }} className="absolute inset-x-6 top-[63%] m-0 text-balance text-center text-[clamp(20px,2.1vw,36px)] leading-[1.3]">Sepsis shows small signs before it strikes.<br />Prodrome is built to catch them.</motion.p>
      <Hold held={held} q={q} wake={wake} />
      {OPENING.map((x) => <Wipe key={x.title} p={q} {...x} place="inset-x-5 bottom-[max(9vh,84px)] md:inset-x-12" size="text-[clamp(40px,7.4vw,140px)]">{x.show[0] > 0.2 && x.show[0] < 0.5 && germs > 0 && <p className="mb-0 mt-2 font-semibold text-[#f5e663]" aria-live="polite">{germs} {germs === 1 ? "germ" : "germs"} burst</p>}</Wipe>)}
    </motion.div>
  );
}

/** Press and hold the first cell: its heart races, blood rushes in from the dark, and at the end it lets go and carries you into the vessel. */
function Hold({ held, q, wake }: { held: P; q: P; wake: P }) {
  const run = useRef<{ stop(): void } | null>(null), ride = useRef<{ stop(): void } | null>(null), gone = useRef(false), down = useRef(false);
  const opacity = useTransform([wake, q], ([a, v]: number[]) => Math.min(part(a, [0.75, 1]), 1 - part(v, [0.02, 0.06]))), visibility = useTransform(q, (v) => (v > 0.06 ? "hidden" : "visible")), scale = useTransform(held, [0, 1], [1, 0.86]);
  useMotionValueEvent(q, "change", (v) => { if (v < 0.01) gone.current = false; });
  const go = () => { if (gone.current) return; gone.current = true; down.current = false; run.current?.stop(); sound.burst(); navigator.vibrate?.(60); run.current = animate(held, 0, { duration: 1.6, delay: 0.5 }); ride.current = animate(scrollY, innerHeight * BEFORE * 0.315, { duration: 6.5, ease: [0.5, 0, 0.15, 1], onUpdate: (y) => scrollTo({ top: y, behavior: "instant" }) }); };
  const press = () => { if (gone.current || down.current) return; down.current = true; run.current?.stop(); run.current = animate(held, 1, { duration: 1.5 * (1 - held.get()), ease: "linear", onComplete: go }); };
  const release = () => { if (!down.current) return; down.current = false; run.current?.stop(); run.current = animate(held, 0, { duration: 0.7, ease: "easeOut" }); };
  // the reader can take over the ride at any moment
  useEffect(() => { const stop = () => { ride.current?.stop(); ride.current = null; }, kinds = ["wheel", "touchmove", "keydown"] as const; kinds.forEach((x) => addEventListener(x, stop, { passive: true })); return () => { stop(); run.current?.stop(); kinds.forEach((x) => removeEventListener(x, stop)); }; }, []);
  return (
    <motion.button type="button" aria-label="Start: hold the cell, or press Enter" style={{ opacity, visibility, scale }} onPointerDown={(e) => { if (e.button === 0) press(); }} onPointerUp={release} onPointerCancel={release} onPointerLeave={release} onContextMenu={(e) => e.preventDefault()} onClick={(e) => { if (e.detail === 0) go(); }}
      className="absolute left-1/2 top-1/2 h-[min(57vh,66vw)] w-[min(57vh,66vw)] -translate-x-1/2 -translate-y-1/2 cursor-pointer touch-pan-y select-none rounded-full border-0 bg-transparent p-0 [-webkit-touch-callout:none]">
      <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90 overflow-visible" fill="none" aria-hidden="true"><circle cx={50} cy={50} r={49} stroke="#fff" strokeWidth={0.6} opacity={0.75} /><motion.circle cx={50} cy={50} r={49} stroke="#fff" strokeWidth={1.6} strokeLinecap="round" style={{ pathLength: held }} /></svg>
    </motion.button>
  );
}

/** Words that arrive, hold and leave with the scroll. Hidden words can't be reached or read out of turn. */
function Say({ p, show, className, children }: { p: P; show: [number, number, number, number]; className: string; children: ReactNode }) {
  const opacity = useTransform(p, show, [0, 1, 1, 0]), y = useTransform(p, show, [28, 0, 0, -28]), visibility = useTransform(opacity, (o) => (o < 0.01 ? "hidden" : "visible"));
  return <motion.div style={{ opacity, y, visibility }} className={`absolute inset-x-5 md:inset-x-12 ${className}`}>{children}</motion.div>;
}

/** In the film, a few words between two scenes. They add nothing to the length of the page. */
const CARDS: Record<string, [string, string]> = { "s-why": ["This is what", "it's up against."], "s-night": ["One night.", "One simulated patient."], "s-results": ["So we", "tested it."] };

/** How many screens go by each second while it plays, and the least time a scene stays up, in seconds. */
const PACE: Record<string, number> = { "s-top": 0.28, "s-kit": 0.095, "s-why": 0.07, "s-steps": 0.09, "s-night": 0.13 }, STAY: Record<string, number> = { "s-results": 20, "s-limits": 11, end: 9 };
/** Shown on the timeline. */
const NAMES: Record<string, string> = { "s-top": "Opening", ...Object.fromEntries(PARTS.map((x) => [x.id, x.name])), end: "The ward" };
type Scene = { id: string; top: number; end: number; start: number; long: number };
function film(): Scene[] { let start = 0; return [...document.querySelectorAll<HTMLElement>("main > section")].map((e) => { const id = e.id || "end", top = e.offsetTop, end = Math.max(top, top + e.offsetHeight - innerHeight), long = Math.max(STAY[id] ?? 0, (end - top) / innerHeight / (PACE[id] ?? 0.2)), x = { id, top, end, start, long }; start += long; return x; }); }
/** Scenes made of text finish moving early and hold, so the last lines can be read. */
const rest = (c: Scene) => (STAY[c.id] ? 0.62 : 1), clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`, CUT = 0.42;
/** Plays the page as a film: black bars, no menu, and scenes that cut instead of sliding. It starts again after the end. Scrolling, a key or a link hands it back to the reader. */
function Screening({ on, setOn }: { on: boolean; setOn: (v: boolean) => void }) {
  const bar = useRef<HTMLDivElement>(null), veil = useRef<HTMLDivElement>(null), words = useRef<HTMLParagraphElement>(null), kind = useRef<HTMLSpanElement>(null), line = useRef<HTMLInputElement>(null), time = useRef<HTMLSpanElement>(null), first = useRef<HTMLButtonElement>(null), seek = useRef<number | null>(null), [marks, setMarks] = useState<Scene[]>([]), [full, setFull] = useState(false);
  useEffect(() => { const f = () => setFull(!!document.fullscreenElement); document.addEventListener("fullscreenchange", f); return () => document.removeEventListener("fullscreenchange", f); }, []);
  useEffect(() => {
    if (!on) return;
    first.current?.focus({ preventScroll: true });
    let id = 0, last = 0, now = 0, put = scrollY, cut = -1, next = 0, warned = -1, scenes = film(), size = innerWidth * 1e5 + innerHeight; const stop = () => setOn(false), sum = () => { const z = scenes[scenes.length - 1]; return z.start + z.long; };
    const when = (y: number) => { let i = 0; while (i < scenes.length - 1 && y >= scenes[i + 1].top - innerHeight * 0.5) i++; const c = scenes[i]; return c.start + (c.end > c.top ? Math.min(0.999, Math.max(0, (y - c.top) / (c.end - c.top))) : 0) * c.long * rest(c); }, which = (t: number) => { let i = 0; while (i < scenes.length - 1 && t >= scenes[i + 1].start) i++; return i; };
    const go = (y: number) => { scrollTo({ top: y, behavior: "instant" }); put = scrollY; }, place = (i: number) => { const c = scenes[i]; go(c.top + (c.end - c.top) * Math.min(1, (now - c.start) / c.long / rest(c))); }, curtain = (v: number, light = false) => { const e = veil.current!; e.style.backgroundColor = light ? "#f2f5f4" : "#000"; e.style.color = light ? "#111412" : "#fff"; e.style.opacity = String(v); };
    now = when(scrollY); setMarks(scenes); let was = which(now);
    const tick = (t: number) => {
      const dt = last ? Math.min(0.05, (t - last) / 1000) : 0; last = t; id = requestAnimationFrame(tick);
      const s = innerWidth * 1e5 + innerHeight; if (s !== size) { const i = which(now), k = (now - scenes[i].start) / scenes[i].long; size = s; scenes = film(); now = scenes[i].start + k * scenes[i].long; setMarks(scenes); place(i); }
      if (seek.current != null) { now = seek.current * sum(); seek.current = null; cut = -1; curtain(0); was = which(now); place(was); }
      if (cut >= 0) { // between two scenes: the picture goes, the page moves, the picture comes back
        const before = cut; cut += dt / CUT; const id2 = scenes[next].id, light = id2 === "s-results", card = CARDS[id2], hold = card ? 6.4 : 1.15; if (before < 1 && cut >= 1) { now = scenes[next].start; was = next; go(scenes[next].top); if (card) sound.braam(light ? 43.7 : 36.7); }
        const w = words.current!; if (card && cut >= 1 && cut < hold) { if (w.dataset.at !== id2) { w.dataset.at = id2; w.replaceChildren(...card.map((l) => Object.assign(document.createElement("span"), { textContent: l, className: "block" }))); } const u = (cut - 1) / (hold - 1); w.style.opacity = String(Math.min(1, u * 6, (1 - u) * 8)); w.style.transform = `scale(${1.05 - 0.05 * u})`; } else w.style.opacity = "0"; curtain(cut < 1 ? cut : Math.min(1, Math.max(0, 1 - (cut - hold) * 0.8)), light); if (cut > hold + 1.35) { cut = -1; curtain(0); }
        if (cut < hold && cut >= 0) { show(); return; }
      } else if (Math.abs(scrollY - put) > 6) { now = when(scrollY); was = which(now); put = scrollY; } // the scroll bar was dragged
      const c = scenes[was]; now += dt; if (warned !== was && c.start + c.long - now < 1.5 && c.long > 3) { warned = was; sound.riser(1.5); }
      if (now >= c.start + c.long) { now = c.start + c.long; cut = 0; next = (was + 1) % scenes.length; warned = -1; }
      place(was); show();
    };
    const show = () => { const all = sum(); if (kind.current) kind.current.textContent = scenes[was].id === "s-results" ? "Real past patients. Research prototype. Not a medical device." : "Simulated patient, research prototype. Not a medical device."; if (line.current && document.activeElement !== line.current) line.current.value = String(now / all); if (line.current) line.current.style.setProperty("--at", `${(now / all) * 100}%`); if (time.current) time.current.textContent = `${clock(now)} / ${clock(all)}`; };
    const key = (e: KeyboardEvent) => { if (e.key !== "Tab" && !bar.current?.contains(e.target as Node)) stop(); }, tap = (e: Event) => { const x = e.target as Element; if (!bar.current?.contains(x) && x.closest?.('a, #s-night button, button[aria-label^="Start"]')) stop(); };
    id = requestAnimationFrame(tick); addEventListener("wheel", stop, { passive: true }); addEventListener("touchmove", stop, { passive: true }); addEventListener("keydown", key); addEventListener("pointerdown", tap); addEventListener("click", tap);
    return () => { cancelAnimationFrame(id); curtain(0); if (words.current) words.current.style.opacity = "0"; removeEventListener("wheel", stop); removeEventListener("touchmove", stop); removeEventListener("keydown", key); removeEventListener("pointerdown", tap); removeEventListener("click", tap); };
  }, [on, setOn]);
  const all = marks.length ? marks[marks.length - 1].start + marks[marks.length - 1].long : 1, round = "inline-flex h-11 cursor-pointer items-center gap-2.5 border border-[#6a6a6a] bg-black pl-4 pr-5 text-[16px] font-semibold text-white transition-colors hover:bg-[#2a2a2a]";
  return (
    <>
      <div ref={veil} aria-hidden="true" className="pointer-events-none fixed inset-0 z-20 grid place-items-center px-5 opacity-0"><p ref={words} className="head m-0 text-balance text-center text-[clamp(38px,5.8vw,124px)] opacity-0" /></div>
      <div className={`fixed inset-x-0 top-0 z-30 grid h-14 place-items-center bg-black px-4 text-center text-[15px] leading-tight text-mute transition-transform duration-700 ease-[cubic-bezier(.2,0,0,1)] ${on ? "" : "-translate-y-full"}`} aria-hidden={!on}><span ref={kind}>Simulated patient, research prototype. Not a medical device.</span></div>
      <div ref={bar} className={`fixed inset-x-0 bottom-0 z-30 flex h-[76px] items-center gap-4 px-5 bg-black transition-transform duration-700 md:gap-6 md:px-12 ${on ? "" : "translate-y-full"}`} inert={!on}>
        <button ref={first} type="button" onClick={() => setOn(false)} className={`${round} shrink-0`}><svg viewBox="0 0 16 16" className="h-4 w-4" fill="currentColor" aria-hidden="true"><path d="M3 2h3.5v12H3zM9.5 2H13v12H9.5z" /></svg>Pause</button>
        {on && <>
          <div className="relative min-w-0 flex-1"><input ref={line} type="range" min={0} max={1} step={0.001} defaultValue={0} aria-label="Place in the film" onChange={(e) => { seek.current = Number(e.target.value); }} onPointerUp={(e) => e.currentTarget.blur()} className="film block w-full" />
            <div className="absolute inset-x-0 top-[calc(50%+10px)] max-lg:hidden">{marks.filter((m) => NAMES[m.id]).map((m) => <button key={m.id} type="button" tabIndex={-1} onClick={() => { seek.current = (m.start + 0.01) / all; }} style={{ left: `${(m.start / all) * 100}%` }} className="absolute whitespace-nowrap border-0 bg-transparent p-0 text-[13px] text-mute hover:text-white">{NAMES[m.id]}</button>)}</div></div>
          <span ref={time} className="shrink-0 text-[15px] text-mute max-md:hidden" />
          <SoundButton />
          {document.fullscreenEnabled && <button type="button" onClick={() => { if (document.fullscreenElement) void document.exitFullscreen(); else void document.documentElement.requestFullscreen().catch(() => {}); }} aria-label={full ? "Leave full screen" : "Full screen"} title={full ? "Leave full screen" : "Full screen"} className="inline-flex min-h-10 min-w-10 items-center justify-center border-0 bg-transparent p-0 text-white max-md:hidden"><svg viewBox="0 0 24 24" width={20} height={20} fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true"><path d={full ? "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" : "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"} /></svg></button>}
        </>}
      </div>
    </>
  );
}
