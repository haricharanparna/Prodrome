import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { animate, motion, useMotionValue, useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from "motion/react";
import { LANES, LIT, SCENE, WARD_HR, heartbeat, inScene, paint, part, rows, step } from "./night";
import { BEAT_S, Hand, roomAt } from "./hand";
import { SoundButton, sound, startSound, useCues, useSound } from "./sound";
import { Blood, WHEN, dark } from "./blood";
import { FiveCells, Morph, Picture, Stream } from "./scenes";
import { Kit, daylight, type Part } from "./kit";
import { Timeline, clock, type Chapter } from "./timeline";
import { AGREE, ALERT, BREATH, Compare, LIMIT, Models, Night, ONSET, RESULT, REVIEW } from "./data";

/** The logo: one line that starts flat, rises into a P and ends in the warning dot. */
const Mark = () => <svg viewBox="54 78 370 356" aria-hidden="true" style={{ display: "inline-block", width: "1.25em", height: "1.2em", marginRight: ".45em", verticalAlign: "-.22em" }}><path d="M84 404H140Q172 404 172 372V152Q172 108 216 108H292A96 96 0 0 1 292 300H262" fill="none" stroke="currentColor" strokeWidth="50" strokeLinecap="round" strokeLinejoin="round" /><circle cx="262" cy="300" r="44" fill="#ff3b45" /></svg>;

const NEWS2 = "https://www.rcp.ac.uk/media/2acdezkd/news2-chart-2_news-thresholds-and-triggers_0.pdf", CDC = "https://www.cdc.gov/sepsis/about/index.html";
type P = MotionValue<number>;
/** How many screens of scrolling the opening takes. */
const BEFORE = 9;
/** The menu. */
const PARTS = [["signals", "Signals"], ["kit", "The kit"], ["why", "Why"], ["steps", "How it works"], ["night", "One night"], ["unsure", "Second look"], ["results", "Results"], ["limits", "Limits"]].map(([id, name]) => ({ id: `s-${id}`, name }));
const BIG = "text-[clamp(38px,5.6vw,100px)]", PAD = "mx-auto w-full max-w-[1500px] px-5 md:px-12";

/** The wheel and the trackpad, slowed so one hard flick moves about one scene and can't fly past several. Keys, the scroll bar, touch and links are left alone. */
const TURN = 0.8, AHEAD = 0.4, FASTEST = 1.1; // how far a turn goes, and in screens: how much can be waiting, and the top speed each second
function useGentleWheel(on: boolean) {
  useEffect(() => {
    if (!on) return;
    let at = scrollY, goal = at, id = 0, last = 0;
    const step = (t: number) => {
      const dt = Math.min(0.05, last ? (t - last) / 1000 : 1 / 60), left = goal - at, most = FASTEST * innerHeight * dt; last = t;
      if (Math.abs(scrollY - at) > 3) { id = 0; return; } // something else moved the page: let it
      at = Math.abs(left) < 0.5 ? goal : at + Math.max(-most, Math.min(most, left * (1 - Math.exp(-dt * 11))));
      scrollTo({ top: at, behavior: "instant" }); id = at === goal ? 0 : requestAnimationFrame(step);
    };
    const wheel = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return; // zooming, or sideways
      e.preventDefault(); if (!id) { at = goal = scrollY; last = 0; }
      const by = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? innerHeight : 1) * TURN, room = AHEAD * innerHeight;
      if (by * (goal - at) < 0) goal = at; // turned round: go the other way at once
      goal = Math.max(0, Math.min(document.documentElement.scrollHeight - innerHeight, Math.max(at - room, Math.min(at + room, goal + by))));
      if (!id) id = requestAnimationFrame(step);
    };
    addEventListener("wheel", wheel, { passive: false }); return () => { cancelAnimationFrame(id); removeEventListener("wheel", wheel); };
  }, [on]);
}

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
  useSound(!reduce); useCues(q, [[0.04, () => sound.whoosh(1.1)], [0.15, sound.plunge], [WHEN.germs[0] + 0.02, () => sound.omen(0.8)], [WHEN.fight[0], sound.march], [WHEN.harm[0], () => sound.omen(1.1)], [0.648, sound.hush], [WHEN.word[0] + 0.035, () => sound.riser(1.3)], [WHEN.word[1] - 0.01, sound.name], [WHEN.line[0], () => sound.whoosh()], [WHEN.line[1], () => sound.beep(1.4)]], !reduce);
  useGentleWheel(!reduce);
  const [exit, setExit] = useState(false), [playing, setPlaying] = useState(false);
  const play = useCallback(() => setPlaying(true), []);
  useEffect(() => { const back = () => setExit(false); addEventListener("pageshow", back); return () => removeEventListener("pageshow", back); }, []);
  const toWard = useCallback((e: MouseEvent) => { if (reduce || e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); sound.whoosh(1.2); setExit(true); }, [reduce]);
  return (
    <>
      <a href="/app" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:px-4 focus:py-2 focus:text-black">Skip to the ward</a>
      <Menu shown={!opening} toWard={toWard} reduce={reduce} playing={playing} />
      <main>
        <h1 className="sr-only">Prodrome: early warning for sepsis</h1>
        <section id="s-top" aria-label="The signals">
          {no3d ? <Plain /> : reduce ? <Stills /> : <div className="relative" style={{ height: `${(SCENE + 1 + BEFORE) * 100}vh` }}>
            <div ref={before} className="absolute inset-x-0 top-0" style={{ height: `${BEFORE * 100}vh` }} />
            <div ref={track} className="pointer-events-none absolute inset-x-0 bottom-0" style={{ height: `${(SCENE + 1) * 100}vh` }}><div id="s-signals" className="absolute top-[140vh]" /></div>
            <Stage p={smooth} intro={intro}><Opening q={q} failed={plain} playing={playing} play={play} /></Stage></div>}
        </section>
        <Bedside reduce={reduce} />
        {!reduce && <Card id="c-why" lines={["This is what", "it's up against."]} />}
        <Why reduce={reduce} />
        <Steps reduce={reduce} />
        {!reduce && <Card id="c-night" lines={["One night.", "One example patient."]} />}
        <OneNight reduce={reduce} />
        <Unsure />
        {!reduce && <Card id="c-results" lines={["So we", "tested it."]} bright />}
        <Results />
        <Limits />
        <Close toWard={toWard} reduce={reduce} again={() => setPlaying(true)} />
      </main>
      {!reduce && <Screening on={playing} setOn={setPlaying} toWard={toWard} />}
      {exit && <Exit />}
    </>
  );
}

/** Before the story starts: only the name and what this is. After it: one small floating menu that shows where you are. */
function Menu({ shown, toWard, reduce, playing }: { shown: boolean; toWard: (e: MouseEvent) => void; reduce: boolean; playing: boolean }) {
  const [here, setHere] = useState(""), [top, setTop] = useState(true);
  useEffect(() => {
    let id = 0; const look = () => { id = 0; let now = ""; for (const s of PARTS) { const e = document.getElementById(s.id); if (e && e.getBoundingClientRect().top <= innerHeight * 0.4) now = s.id; } setHere(now); const w = document.getElementById("s-why"); setTop(!w || w.getBoundingClientRect().top > innerHeight * 0.9); };
    const on = () => { if (!id) id = requestAnimationFrame(look); }; on(); addEventListener("scroll", on, { passive: true }); addEventListener("resize", on); return () => { cancelAnimationFrame(id); removeEventListener("scroll", on); removeEventListener("resize", on); };
  }, []);
  const go = (e: MouseEvent, id: string) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: reduce ? "instant" : "smooth" }); };
  return (
    <>
      <header className={`fixed inset-x-0 top-0 z-30 px-5 pt-4 transition-opacity duration-300 md:px-12 md:pt-5 ${top && !playing ? "" : "pointer-events-none opacity-0"}`} inert={!top || playing}>
        <div className={`flex items-center justify-between gap-6 transition-opacity duration-300 ${shown ? "opacity-0" : ""}`} inert={shown}><span className="whitespace-nowrap font-semibold max-md:hidden"><Mark />Prodrome</span><span className="flex items-center gap-3 max-md:text-[14px] md:gap-5">{!reduce && <SoundButton words className="hover:underline" />}<a className="link whitespace-nowrap" href="/lab">Research</a><a className="link whitespace-nowrap" href="/app">Skip and open the ward</a></span></div>
        <p className={`m-0 text-balance text-[15px] text-mute transition-transform duration-500 md:text-[15px] ${shown ? "translate-y-9 text-center max-md:translate-y-10" : ""}`}><span className={`inline-block rounded-full transition-colors ${shown ? "bg-[#1f0306] px-3 py-0.5 max-md:rounded-lg" : ""}`}>Example patient, research prototype. Not a medical device.</span></p>
      </header>
      <nav aria-label="Parts of this page" inert={!shown || playing} className={`fixed left-1/2 top-3 z-40 flex -translate-x-1/2 items-center gap-1 rounded-full border border-[#8a3038] bg-[#1f0306] p-1 text-[15px] text-white transition-[transform,opacity] duration-500 max-md:w-[calc(100%-32px)] max-md:justify-between ${shown && !playing ? "" : "-translate-y-20 opacity-0"}`}>
        <span className="whitespace-nowrap px-4 font-semibold max-md:hidden"><Mark />Prodrome</span>
        <span className="hidden xl:flex">{PARTS.map((s) => <a key={s.id} href={`#${s.id}`} onClick={(e) => go(e, s.id)} aria-current={here === s.id ? "true" : undefined} className={`relative whitespace-nowrap rounded-full px-3 py-2 no-underline transition-colors ${here === s.id ? "text-white" : "text-mute hover:text-white"}`}>{here === s.id && <motion.span layoutId={reduce ? undefined : "here"} className="absolute inset-0 rounded-full bg-[#6e1a20]" transition={{ type: "spring", stiffness: 420, damping: 38 }} />}<span className="relative">{s.name}</span></a>)}</span>
        <span className="flex items-center gap-1">{!reduce && <SoundButton className="hover:bg-[#6e1a20]" />}<a href="/lab" className="whitespace-nowrap rounded-full px-3 py-2 text-white no-underline hover:bg-[#6e1a20]">Research</a><a href="/app" onClick={toWard} className="whitespace-nowrap rounded-full bg-white px-4 py-2 font-semibold text-black no-underline hover:bg-[#ffd9d6]">Skip and open the ward</a></span>
      </nav>
    </>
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
  { id: "pi", name: "Raspberry Pi 3", text: "Reads the sensors", at: [-110, -45], on: [0.4, 0.58] }, { id: "heat", name: "Heatsink", text: "Keeps it cool, with no fan", at: [110, 20], on: [0.4, 0.58] }];
const KITS = [{ from: 0, title: "One small kit.", text: "A computer and four sensors, made to sit beside the bed." }, { from: 0.32, title: "The readings start here.", text: "This board reads the sensors. The SI runs on a laptop nearby, with no internet needed." }, { from: 0.6, title: "Every signal, one place.", text: "If a sensor drops out, Prodrome carries on with the rest." }];
/** The planned kit, taken apart and wired up as you scroll. Drag to turn it. */
function Bedside({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), kit = useRef<Kit | null>(null), tags = useRef<(HTMLDivElement | null)[]>([]), lines = useRef<(SVGPathElement | null)[]>([]), pick = (v: number) => KITS.reduce((a, t, i) => (v >= t.from ? i : a), 0), [i, setI] = useState(pick(k.get())), drag = useRef<number | null>(null), [none, setNone] = useState(false), [held, setHeld] = useState(false), release = () => { drag.current = null; setHeld(false); if (kit.current) kit.current.spin = 0; }; useMotionValueEvent(k, "change", (v) => setI(pick(v)));
  useCues(k, [[0.012, sound.lamp], [0.06, () => sound.whoosh()], [0.317, () => sound.braam(58.3)], [0.34, () => sound.metal(true)], [0.63, () => sound.metal(false)], ...[0, 1, 2, 3, 4].map((n) => [0.715 + n * 0.014, () => sound.link(n, n * 0.35 - 0.7)] as [number, () => void])], !reduce && !none);
  const drawn = useCallback((s: Kit) => { const v = k.get(), phone = innerWidth < 760, w = el.current?.clientWidth ?? 0; PARTS3D.forEach((x, n) => { const tag = tags.current[n], line = lines.current[n]; if (!tag || !line) return; const o = Math.min(part(v, [x.on[0], x.on[0] + 0.05]), 1 - part(v, [x.on[1], x.on[1] + 0.04])) * (x.id !== "pi" && x.id !== "heat" ? 1 - part(v, [0.32, 0.36]) * (1 - part(v, [0.62, 0.68])) : 1), q = s.seen[x.id], u = phone ? 0.42 : 1, tw = tag.offsetWidth, th = tag.offsetHeight, left = x.at[0] < 0;
    const tx = Math.max(phone ? 10 : 32, Math.min(w - tw - (phone ? 10 : 32), q.x + x.at[0] * u - (left ? tw : 0))), ty = Math.max(phone ? 104 : 84, q.y + x.at[1] * (phone ? 0.75 : 1) - th / 2); tag.style.opacity = line.style.opacity = `${o}`; tag.style.transform = `translate3d(${tx}px,${ty}px,0)`; const ex = phone ? Math.max(tx + 10, Math.min(tx + tw - 10, q.x)) : left ? tx + tw : tx, ey = phone ? (x.at[1] < 0 ? ty + th : ty) : ty + th / 2; line.setAttribute("d", `M${q.x} ${q.y}L${phone ? ex : ex + (left ? 26 : -26)} ${ey}L${ex} ${ey}`); }); }, [k, el]);
  const bg = useTransform(k, (v) => tint([20, 2, 5], [246, 236, 232], daylight(v))), ink = useTransform(k, (v) => tint([255, 255, 255], [43, 5, 8], daylight(v))), pool = useTransform(k, (v) => part(v, [0.015, 0.09]) * (1 - daylight(v)) * (1 - 0.45 * part(v, [0.6, 0.72])));
  if (none) return <section id="s-kit" className="bg-night py-28"><div className={PAD}><h2 className="head m-0 text-[clamp(32px,4.6vw,84px)]">{KITS[0].title}</h2><p className="mb-0 mt-3 max-w-[44ch] md:text-[19px]">{KITS[0].text}</p><ul className="m-0 mt-12 grid list-none gap-x-12 gap-y-6 p-0 md:grid-cols-3">{PARTS3D.map((x) => <li key={x.id} className="border-t border-[#8a3038] pt-4"><b className="block text-[19px]">{x.name}</b>{x.text}</li>)}</ul><p className="mb-0 mt-10 text-[15px] text-mute">The planned kit. The webcam, movement and temperature sensors run on our Raspberry Pi. The pulse board comes next.</p></div></section>;
  return (
    <motion.section ref={el} id="s-kit" className="relative" style={{ height: reduce ? undefined : "460vh", backgroundColor: bg, color: ink }}>
      <div className={`${reduce ? "relative h-[max(100vh,700px)]" : "sticky top-0 h-screen"} touch-pan-y select-none overflow-hidden ${reduce ? "" : "cursor-grab active:cursor-grabbing"}`} onPointerDown={(e) => { if (reduce) return; drag.current = e.clientX; setHeld(true); e.currentTarget.setPointerCapture(e.pointerId); }} onPointerMove={(e) => { if (drag.current == null || !kit.current) return; kit.current.spin += (e.clientX - drag.current) * 0.006; drag.current = e.clientX; }} onPointerUp={release} onPointerCancel={release}>
        <motion.div aria-hidden="true" style={{ opacity: pool }} className="absolute inset-0 bg-[radial-gradient(ellipse_60%_60%_at_50%_44%,#a3141d_0%,#6a0b12_40%,transparent_100%)]" />
        <Picture make={(c, phone) => new Kit(c, phone)} k={k} hold={kit} drawn={drawn} failed={() => setNone(true)} />
        <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full" fill="none" stroke="currentColor" strokeWidth={1.25}><defs><marker id="spot" viewBox="0 0 10 10" refX={5} refY={5} markerWidth={8} markerHeight={8} markerUnits="userSpaceOnUse"><circle cx={5} cy={5} r={5} fill="currentColor" /></marker></defs>{PARTS3D.map((x, n) => <path key={x.id} markerStart="url(#spot)" ref={(e) => { lines.current[n] = e; }} style={{ opacity: 0 }} />)}</svg>
        {PARTS3D.map((x, n) => <div key={x.id} ref={(e) => { tags.current[n] = e; }} style={{ opacity: 0 }} className="pointer-events-none absolute left-0 top-0 rounded-lg bg-[#1f0306] px-3 py-2 leading-tight text-white max-md:px-2 max-md:py-1"><span className="block text-[14px] font-semibold md:text-[16px]">{x.name}</span><span className="block text-[15px] text-mute max-md:hidden">{x.text}</span></div>)}
        <div className={`${PAD} pointer-events-none absolute inset-x-0 bottom-[max(5vh,84px)] transition-opacity duration-300 ${held ? "opacity-0" : ""}`}><motion.div key={i} initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.2, 0, 0, 1] }}><h2 className="head m-0 text-[clamp(32px,4.6vw,84px)]">{KITS[i].title}</h2><p className="mb-0 mt-3 max-w-[44ch] md:text-[19px]">{KITS[i].text}</p></motion.div><p className="mb-0 mt-4 text-[15px] opacity-80">A drawing of the planned kit. The webcam, movement and temperature sensors run today. The pulse board comes next.{reduce ? "" : " Drag to turn it."}</p></div>
      </div>
    </motion.section>
  );
}

function Why({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), beam = useTransform(k, (v) => `radial-gradient(ellipse ${26 + 95 * part(v, [0.12, 0.42])}% ${40 + 95 * part(v, [0.12, 0.42])}% at ${12 + 40 * part(v, [0, 0.3])}% 34%, transparent 0%, rgba(16,1,4,.55) 55%, rgba(16,1,4,.94) 100%)`);
  return (
    <section ref={el} id="s-why" className="relative bg-[#1f0408]" style={{ height: reduce ? undefined : "280vh" }}>
      <div className={`${reduce ? "relative py-32" : "sticky top-0 h-screen"} flex flex-col justify-end overflow-hidden pb-[max(9vh,84px)] ${reduce ? "min-h-[760px]" : ""}`}>
        <Picture make={(c, phone) => new FiveCells(c, phone)} k={k} />
        {!reduce && <motion.div aria-hidden="true" style={{ background: beam }} className="absolute inset-0" />}
        <div className={`${PAD} relative grid items-end gap-x-16 gap-y-6 md:grid-cols-[auto_1fr]`}>
          <h2 className="head m-0 whitespace-nowrap text-[clamp(72px,13.5vw,240px)]">1 in 5</h2>
          <div className="md:pb-[1.6vw]"><Reading k={k} from={0.35} to={0.85} className="m-0 max-w-[30ch] text-[clamp(20px,2vw,34px)] leading-[1.3]" text="or more of the US adults who get sepsis die in the hospital or leave for hospice care. That is at least 350,000 people a year. The early signs are small, and easy to miss." />
            <p className="mb-0 mt-4 text-[15px] text-mute">About 1.7 million US adults get sepsis each year. <a className="link" href={CDC}>Centers for Disease Control and Prevention (CDC)</a></p></div>
        </div>
      </div>
    </section>
  );
}

const DOES = [["Listen.", "Four signals, from a fingertip, the chest and a camera."], ["Learn.", "The first hours show it what is normal for this one patient."], ["Compare.", "Three SI models check each new reading against that normal."], ["Warn.", "When the risk climbs, it shows ALERT. A clinician decides what to do."], ["Ask.", "When a sensor drops out, it asks you to check it instead of guessing."]];
/** Mixes two colours, 0 to 255 each. */
const tint = (a: number[], b: number[], k: number) => `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(",")})`;
/** One set for each word: the wall, and the colour of the words in front of it. The pearls match (PEARLS in scenes.tsx). */
const SETS = [["#1a0306", "#fff"], ["#b3151c", "#fff"], ["#f6ece8", "#2b0508"], ["#d4141c", "#fff"], ["#1a0306", "#fff"]];
/** What Prodrome does, one word at a time. */
function Steps({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), [set, setSet] = useState(0); useMotionValueEvent(k, "change", (v) => setSet(Math.min(4, Math.floor(v * 5))));
  useCues(k, DOES.slice(1).map((_, i) => [(i + 1) / DOES.length, () => (i === 2 ? sound.braam(43.7) : sound.whoosh(0.9))]), !reduce);
  if (reduce) return <section id="s-steps" className="bg-[#c4161c] py-28"><div className={`${PAD} grid gap-12`}>{DOES.map(([w, t]) => <div key={w}><h2 className={`head m-0 ${BIG}`}>{w}</h2><p className="mb-0 mt-3 text-[19px]">{t}</p></div>)}</div></section>;
  return (
    <section ref={el} id="s-steps" className="relative" style={{ height: "480vh", backgroundColor: SETS[set][0], color: SETS[set][1] }}>
      <div className="sticky top-0 h-screen overflow-hidden">
        <div aria-hidden="true" className={`absolute inset-0 ${set === 2 ? "bg-[radial-gradient(ellipse_75%_85%_at_64%_36%,#fff_0%,transparent_70%)]" : "bg-[radial-gradient(ellipse_62%_72%_at_66%_36%,rgba(255,70,72,.42)_0%,transparent_62%),radial-gradient(ellipse_100%_100%_at_60%_40%,transparent_45%,rgba(20,0,4,.6)_100%)]"}`} />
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
function Bar({ k, i, name }: { k: P; i: number; name: string }) { const n = DOES.length, scaleX = useTransform(k, [i / n, (i + 1) / n], [0, 1]); return <div className="flex-1"><span className="mb-3 block text-[15px] max-md:hidden">{name.slice(0, -1)}</span><div className="h-[3px] overflow-hidden rounded-full bg-current/30"><motion.div style={{ scaleX }} className="h-full origin-left bg-current" /></div></div>; }

const TALE = [
  { from: 0, hour: 9, stop: "Learning", title: "Nothing looks wrong.", text: "The shaded bands are what Prodrome has learned is normal for this patient." },
  { from: 0.3, hour: 12.2, stop: "12 h check", title: "The routine check looks fine.", text: "NEWS2, a score hospitals use, is 1. Urgent starts at 5." },
  { from: 0.52, hour: ALERT + 0.05, stop: `${ALERT.toFixed(1)} h alert`, title: "Prodrome shows ALERT.", text: `Breathing is ${BREATH.toFixed(1)} a minute. This patient's normal stops at ${LIMIT}. NEWS2 is still 1.` },
  { from: 0.76, hour: 18.5, stop: `${ONSET.toFixed(1)} h sepsis`, title: `${(Math.round((ONSET - ALERT) * 12) / 12).toFixed(1)} hours later, sepsis starts.`, text: "The alert came first, for this example patient." },
];
/** The room turns red behind the chart when the alert comes. */
function Wash({ k }: { k: P }) { return <motion.div aria-hidden="true" style={{ opacity: useTransform(k, [0.548, 0.556, 0.58, 0.66, 1], [0, 1, 0.45, 0.9, 0.6]) }} className="pointer-events-none absolute inset-0"><div className="sticky top-0 h-screen bg-[radial-gradient(ellipse_70%_60%_at_74%_56%,#c9151f_0%,transparent_100%)]" /></motion.div>; }
/** One example night. Scrolling moves the clock; pointing reads any hour that has passed. */
function OneNight({ reduce }: { reduce: boolean }) {
  const [el, k] = useThrough(reduce), hour = useTransform(k, [0, 0.24, 0.3, 0.4, 0.52, 0.56, 0.76, 0.9], [2.5, 9, 10.5, 12.2, ALERT - 0.4, ALERT, ALERT, 18.5]), pick = (v: number) => TALE.reduce((a, t, i) => (v >= t.from ? i : a), 0), [i, setI] = useState(pick(k.get())); useMotionValueEvent(k, "change", (v) => setI(pick(v)));
  useCues(k, [[0.555, sound.alert], [0.87, sound.sink]], !reduce);
  const jump = (n: number) => { const e = el.current!; scrollTo({ top: e.offsetTop + (TALE[n].from + (n === 3 ? 0.16 : 0.08)) * (e.offsetHeight - innerHeight), behavior: reduce ? "instant" : "smooth" }); };
  return (
    <section ref={el} id="s-night" className="relative bg-[#1f0408]" style={{ height: reduce ? undefined : "520vh" }}>
      <Wash k={k} />
      <div className={`${reduce ? "h-[max(100vh,760px)]" : "sticky top-0 h-screen"} ${PAD} relative flex flex-col pb-[max(4vh,76px)] pt-[11vh]`}>
        <div className="relative min-h-[132px] md:min-h-[clamp(116px,17vh,190px)]" aria-live="polite"><motion.div key={i} initial={reduce ? false : { opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45, ease: [0.2, 0, 0, 1] }} className="grid items-end gap-x-12 gap-y-3 md:grid-cols-[1fr_minmax(0,36ch)]"><h2 className="head m-0 text-[clamp(28px,4vw,72px)]">{TALE[i].title}</h2><p className="m-0 md:text-[18px]">{TALE[i].text}</p></motion.div></div>
        <div className="mt-[3vh] min-h-0 flex-1"><Night hour={hour} /></div>
        {!reduce && <div className="mt-[2.5vh] grid grid-cols-4 gap-2 md:ml-[188px]">{TALE.map((t, n) => <button key={t.stop} type="button" onClick={() => jump(n)} aria-current={n === i ? "step" : undefined} className={`border-0 border-t-2 bg-transparent px-0 pt-2 text-left text-[14px] transition-colors md:text-[15px] ${n <= i ? "border-white" : "border-[#8a3038]"} ${n === i ? "text-white" : "text-mute hover:text-white"}`}>{t.stop}</button>)}</div>}
        <p className="mb-0 mt-[1.5vh] text-[15px] text-mute">Bed 4 is an example patient, made by computer. A thin line means a sensor gave no reading.<span className="max-lg:hidden"> Point at the chart to read any hour.</span></p>
      </div>
    </section>
  );
}

function Unsure() {
  return (
    <section id="s-unsure" className="flex min-h-screen items-center bg-[#1f0408] py-[16vh]"><div className={`${PAD} grid items-center gap-x-20 gap-y-14 lg:grid-cols-[5fr_7fr]`}>
      <div><h2 className={`head m-0 ${BIG}`}>We tried a second look.</h2><p className="mb-0 mt-6 max-w-[42ch] md:text-[19px]">At {REVIEW.toFixed(1)} h one of the three models stops agreeing. Prodrome shows REVIEW and asks for one check: take a blood pressure. By {AGREE.toFixed(1)} h they agree again.</p>
        <p className="mb-0 mt-5 max-w-[42ch] font-semibold md:text-[19px]">On past ICU records it didn't help: it caught 23% of sepsis patients. Without it, 47%. So we switched it off, and only our example patients still show it.</p>
        <p className="mb-0 mt-5 max-w-[48ch] text-[15px] text-mute">The ICU numbers come from training patients the model hadn't seen, with a blood pressure check, at up to 0.5 calls per patient per day. They are not a final result. Bed 6 is also an example patient. Asking for a check is a prototype rule that hasn't been tested. Bed 6 had been on ALERT before, so it still needs a clinician.</p></div>
      <Models /></div></section>
  );
}

function Results() {
  return (
    <section id="s-results" className="bg-[#fdf3f1] pb-[max(12vh,120px)] pt-[18vh] text-[#2b0508]"><div className={PAD}>
      <h2 className={`head m-0 mb-[9vh] max-w-[16ch] ${BIG}`}>Tested on {RESULT.patients} real past patients.</h2>
      <Compare title={`It caught ${RESULT.usual[0]} of ${RESULT.septic}.`} text={`${RESULT.septic} of these ICU patients got sepsis. NEWS2 caught ${RESULT.usual[1]} of them, making about as many calls.`} values={RESULT.usual} most={RESULT.septic} say={(n) => `${n} of ${RESULT.septic}`} />
      <Compare title="With fewer calls, it leads by more." text={`At the Ward's quieter setting, both make about ${RESULT.calls} calls a day for every 100 patients.`} values={RESULT.quiet} most={RESULT.septic} say={(n) => `${n} of ${RESULT.septic}`} />
      <Compare title="Fewer false alarms." text="At that setting, how many of every 100 patients without sepsis got an alarm at some point." values={RESULT.alarmed} most={100} say={(n) => `${n} of 100`} marks="ticks" />
      <p className="m-0 max-w-[80ch] border-t border-[#e3c8c8] pt-6 text-[15px] text-[#6b4246]">Caught means an ALERT in the 12 hours before sepsis began. These are past records from the two hospitals it learned from. NEWS2 levels come from the <a className="link" href={NEWS2}>Royal College of Physicians chart</a>.</p>
    </div></section>
  );
}

function Limits() {
  return (
    <section id="s-limits" className="flex min-h-screen items-center bg-[#140205] bg-[radial-gradient(ellipse_70%_75%_at_28%_30%,#6a0b12_0%,transparent_100%)] pb-[18vh] pt-[16vh]"><div className={PAD}>
      <h2 className={`head m-0 mb-[7vh] ${BIG}`}>What it can't do yet.</h2>
      {[["It hasn't been used in a hospital yet.", "The numbers above come from past patient records."], ["Its sensors are not validated yet.", "The webcam runs on our Raspberry Pi 3. In one early check it read 64 beats a minute when we counted 60. The movement and temperature sensors run too, but nothing has been compared with a medical device."], ["It isn't a medical device.", "Never use it to make decisions about a real person."]].map(([a, b]) => <div key={a} className="grid items-baseline gap-x-12 gap-y-2 border-t border-[#6e2229] py-8 md:grid-cols-[7fr_5fr] md:py-10"><h3 className="m-0 text-[clamp(21px,2.3vw,38px)] font-semibold leading-tight">{a}</h3><p className="m-0 text-mute md:text-[18px]">{b}</p></div>)}
    </div></section>
  );
}

function Close({ toWard, reduce, again }: { toWard: (e: MouseEvent) => void; reduce: boolean; again: () => void }) {
  const line = "M0 " + WARD_HR.map((v, i) => `${((i / (WARD_HR.length - 1)) * 1000).toFixed(1)} ${(100 - v * 100).toFixed(1)}`).join("L");
  return (
    <section className="relative flex min-h-[115vh] flex-col overflow-hidden bg-night" aria-label="Open the ward">
      <Picture make={(c, phone) => new Stream(c, phone)} k={useMotionValue(0)} /><div aria-hidden="true" className="absolute inset-0 bg-[linear-gradient(to_bottom,#4d0810_0%,transparent_22%,transparent_50%,#4d0810_82%),linear-gradient(to_right,rgba(58,5,11,.82),transparent_75%)]" />
      <div className={`${PAD} relative flex flex-1 flex-col justify-center pt-[16vh]`}><h2 className="head m-0 text-[clamp(46px,9.4vw,180px)]">See it running.</h2><p className="mb-0 mt-6 md:text-[19px]">Six real past ICU patients, replayed hour by hour.</p>
        <div className="mt-9 flex flex-wrap items-center gap-x-5 gap-y-4"><a id="to-ward" href="/app" onClick={toWard} className="call inline-flex items-center gap-4 rounded-full bg-white px-8 py-5 text-[clamp(19px,2vw,26px)] font-semibold leading-tight text-black no-underline hover:bg-[#ffd9d6] md:px-10 md:py-6">Click here to open the live ward<svg viewBox="0 0 24 24" className="h-7 w-7 shrink-0" fill="none" stroke="#c4161c" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 12h15M13 6l6 6-6 6" /></svg></a>
          <a href="/lab" className="inline-flex items-center rounded-full border border-white bg-[#1f0306] px-6 py-4 text-[19px] font-semibold text-white no-underline hover:bg-[#6e1a20]">Explore the research</a>
          {!reduce && <button type="button" onClick={again} className="inline-flex items-center gap-3 rounded-full border border-white bg-[#1f0306] px-6 py-4 text-[19px] font-semibold text-white hover:bg-[#6e1a20]"><svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v5h5" /></svg>Watch again</button>}</div></div>
      <svg viewBox="0 -4 1000 108" preserveAspectRatio="none" className="relative mt-[6vh] block h-[18vh] w-full" aria-hidden="true" fill="none"><motion.path d={line.replace("M0 0", "M0")} stroke="#ff4d52" strokeWidth={3} strokeLinejoin="round" vectorEffect="non-scaling-stroke" initial={{ clipPath: reduce ? "inset(-10% 0% -10% 0)" : "inset(-10% 100% -10% 0)" }} whileInView={{ clipPath: "inset(-10% 0% -10% 0)" }} viewport={{ once: true }} transition={{ duration: 2.2, ease: [0.4, 0, 0.2, 1] }} /></svg>
      <footer className={`${PAD} relative grid gap-x-16 gap-y-4 pb-24 pt-[6vh] text-[15px] text-mute md:grid-cols-[1fr_2fr]`}>
        <div><p className="m-0 text-[17px] font-semibold text-white">FutureMinds SI</p><p className="m-0 mt-1">A student research project, built with help from AI tools.</p></div>
        <p className="m-0 max-w-[90ch]">Bed 4 and Bed 6 are example patients made by computer, not real people, and their readings above are saved output. The test results come from real past patients. The heartbeat, the hand, the kit and the blood cells are drawings. The hand is shaped from Blender's <a className="link" href="https://www.blender.org/download/demo-files/">Human Base Meshes</a> (CC0). Made with React, Motion, Three.js, Tailwind and Vite (MIT), and the fonts Archivo and IBM Plex Sans (OFL).</p>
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
function Plain() { return <><div className="relative h-screen"><Fixed at={0} /></div><div id="s-signals" className={`${PAD} grid gap-x-12 gap-y-14 py-[16vh] md:grid-cols-2`}>{WORDS.slice(1).map((x) => <div key={x.title} className="border-t border-[#8a3038] pt-6"><h2 className="head m-0 whitespace-pre-line text-[clamp(26px,3vw,52px)]">{x.title}</h2>{x.text && <p className="mb-0 mt-3">{x.text}</p>}<p className="mb-0 mt-2 text-[15px] text-mute">{x.small}</p></div>)}</div></>; }
function Fixed({ at }: { at: number }) { return <Stage p={useMotionValue(at)} intro={useMotionValue(1)} still />; }

function Stage({ p, intro, still = false, children }: { p: P; intro: P; still?: boolean; children?: ReactNode }) {
  const box = useRef<HTMLDivElement>(null), cv = useRef<HTMLCanvasElement>(null), size = useRef({ w: 0, h: 0 });
  const lit = useRef<HTMLCanvasElement>(null), figure = useRef<Hand | null>(null), clock = useRef(0);
  const draw = useCallback(() => {
    const c = cv.current, { w, h } = size.current; if (!c || !w) return; const v = p.get(), s = step(v), f = figure.current, on = !!f && s > 0;
    { const [a, b, e] = roomAt(on ? s : 0); box.current!.style.backgroundColor = `rgb(${a},${b},${e})`; }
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
  { show: hand(0.79, 0.825, 1.2, 1.3), title: "A camera, for breathing.", text: "It saves numbers, never a picture.", small: "USB webcam" },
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
  { show: [0.57, 0.59, 0.638, 0.655], title: "Sometimes too hard.", text: "In sepsis, the body's own reaction harms its organs." },
];
/** Before the night: one red blood cell, the bloodstream, and the cells that become the first heartbeat. */
function Opening({ q, failed, playing, play }: { q: P; failed: () => void; playing: boolean; play: () => void }) {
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
    let gone = false, up: { stop(): void } | null = null; document.fonts.load('780 40px "Archivo"').finally(() => { if (gone) return; blood.type(); up = animate(wake, 1, { duration: 5, ease: [0.45, 0, 0.25, 1] }); });
    return () => { gone = true; up?.stop(); cancelAnimationFrame(id); ro.disconnect(); off(); removeEventListener("pointermove", move); removeEventListener("pointerdown", move); el.removeEventListener("click", tap); document.documentElement.removeEventListener("pointerleave", leave); clearTimeout(calm); show3d.current = null; c.removeEventListener("webglcontextlost", drop); blood.dispose(); };
  }, [q, wake, held, failed]);
  const over = useTransform(q, [0.05, 0.1, 0.7, 0.76], [0, 1, 1, 0]);                                              // keeps the bar at the top readable over the cells
  const under = useTransform([wake, q], ([a, v]: number[]) => Math.min(part(a, [0.75, 1]), 1 - part(v, [0.02, 0.07])));
  const shade = useTransform(q, [0.09, 0.14, 0.66, 0.72], [0, 1, 1, 0]);
  const night = useTransform([wake, q], ([a, v]: number[]) => Math.max(1 - part(a, [0, 0.55]), 0.985 * dark(v))), bars = useTransform(q, (v) => 1 - part(v, [0.8, 0.9]));
  return (
    <motion.div ref={box} style={{ opacity, visibility }} className="absolute inset-0 bg-night">
      <canvas ref={cv} aria-hidden="true" className="absolute inset-0 h-full w-full" />
      <motion.div aria-hidden="true" style={{ opacity: shade }} className="absolute inset-0 bg-[linear-gradient(to_top,rgba(58,5,11,.92),rgba(58,5,11,.55)_28%,transparent_58%)]" />
      <motion.div aria-hidden="true" style={{ opacity: over }} className="absolute inset-x-0 top-0 h-36 bg-[linear-gradient(to_bottom,rgba(58,5,11,.88),rgba(58,5,11,.66)_50%,transparent)]" />
      <motion.div aria-hidden="true" style={{ opacity: night }} className="pointer-events-none absolute inset-0 bg-[#080001]" />
      <motion.div aria-hidden="true" style={{ scaleY: bars }} className="pointer-events-none absolute inset-x-0 top-0 h-[max(7vh,76px)] origin-top max-md:h-[108px] bg-black" /><motion.div aria-hidden="true" style={{ scaleY: bars }} className="pointer-events-none absolute inset-x-0 bottom-0 h-[max(7vh,76px)] origin-bottom bg-black" />
      <motion.div style={{ opacity: under }} className="absolute inset-x-5 bottom-[max(7vh,84px)] flex items-end justify-between gap-6 md:inset-x-12"><p className="m-0 max-w-[34ch] md:text-[19px]"><b className="font-semibold">Prodrome:</b> the early signs, before an illness shows itself.</p><p className="m-0 shrink-0 text-right md:text-[19px]"><b className="font-semibold">Press play</b><br />or scroll</p></motion.div>
      <motion.p style={{ opacity: useTransform(q, [0.79, 0.82, 0.865, 0.885], [0, 1, 1, 0]) }} className="absolute inset-x-6 top-[63%] m-0 text-balance text-center text-[clamp(20px,2.1vw,36px)] leading-[1.3]">Sepsis shows small signs before it strikes.<br />Prodrome is built to catch them.</motion.p>
      <PlayCell held={held} q={q} wake={wake} playing={playing} play={play} />
      {OPENING.map((x) => <Wipe key={x.title} p={q} {...x} place="inset-x-5 bottom-[max(9vh,84px)] md:inset-x-12" size="text-[clamp(40px,7.4vw,140px)]">{x.show[0] > 0.2 && x.show[0] < 0.5 && germs > 0 && <p className="mb-0 mt-2 font-semibold text-[#f5e663]" aria-live="polite">{germs} {germs === 1 ? "germ" : "germs"} burst</p>}</Wipe>)}
    </motion.div>
  );
}

/** The first cell is the film's play button. One click starts it at once: the cell's heart jumps, blood rushes in, and the page is already moving. */
function PlayCell({ held, q, wake, playing, play }: { held: P; q: P; wake: P; playing: boolean; play: () => void }) {
  const run = useRef<{ stop(): void } | null>(null), ready = useTransform([wake, q], ([a, v]: number[]) => Math.min(part(a, [0.2, 0.4]), 1 - part(v, [0.02, 0.06]))), visibility = useTransform(q, (v) => (v > 0.06 ? "hidden" : "visible"));
  const start = () => { startSound(); sound.burst(); navigator.vibrate?.(40); run.current?.stop(); run.current = animate(held, [held.get(), 0.9, 0], { duration: 1.5, times: [0, 0.2, 1], ease: "easeOut" }); play(); };
  useEffect(() => () => run.current?.stop(), []);
  return (
    <motion.div style={{ opacity: ready, visibility }} className="absolute left-1/2 top-1/2 h-[min(57vh,66vw)] w-[min(57vh,66vw)] -translate-x-1/2 -translate-y-1/2">
      <button type="button" aria-label="Play the film" disabled={playing} onClick={start} className={`group grid h-full w-full cursor-pointer place-items-center rounded-full border-0 bg-transparent p-0 transition-[opacity,scale] duration-200 ${playing ? "pointer-events-none scale-125 opacity-0" : ""}`}>
        <span className="grid h-[clamp(84px,13vh,128px)] w-[clamp(84px,13vh,128px)] place-items-center rounded-full bg-white text-[#b5121b] shadow-[0_10px_40px_rgba(20,0,2,.55)] transition-transform duration-200 group-hover:scale-110 group-active:scale-95 group-focus-visible:outline group-focus-visible:outline-4 group-focus-visible:outline-offset-4 group-focus-visible:outline-white"><svg viewBox="0 0 24 24" className="ml-[8%] h-[48%] w-[48%]" fill="currentColor" stroke="currentColor" strokeWidth={2} strokeLinejoin="round" aria-hidden="true"><path d="M6 4v16l13-8z" /></svg></span>
      </button>
    </motion.div>
  );
}

/** Words that arrive, hold and leave with the scroll. Hidden words can't be reached or read out of turn. */
function Say({ p, show, className, children }: { p: P; show: [number, number, number, number]; className: string; children: ReactNode }) {
  const opacity = useTransform(p, show, [0, 1, 1, 0]), y = useTransform(p, show, [28, 0, 0, -28]), visibility = useTransform(opacity, (o) => (o < 0.01 ? "hidden" : "visible"));
  return <motion.div style={{ opacity, y, visibility }} className={`absolute inset-x-5 md:inset-x-12 ${className}`}>{children}</motion.div>;
}

/** A title card between two scenes: a few words in the dark, or on a bright wall, while a light passes over them. */
function Card({ id, lines, bright = false }: { id: string; lines: string[]; bright?: boolean }) {
  const [el, k] = useThrough(false), at = useTransform(k, [0.1, 0.92], [118, -18]), backgroundPosition = useTransform(at, (v) => `${v}% 0`), scale = useTransform(k, [0, 1], [1.1, 1]), letterSpacing = useTransform(k, [0, 1], ["0.03em", "-0.022em"]), opacity = useTransform(k, [0, 0.12, 0.9, 1], [0, 1, 1, bright ? 1 : 0.15]), x = useTransform(k, [0.1, 0.92], ["-65%", "65%"]), flare = useTransform(k, [0.05, 0.3, 0.75, 0.95], [0, 1, 1, 0]);
  useCues(k, [[0.02, () => sound.braam(bright ? 43.7 : 36.7)]]);
  return (
    <section ref={el} id={id} className={`relative ${bright ? "bg-[#fdf3f1]" : "bg-[#0c0103]"}`} style={{ height: "200vh" }}>
      <div className="sticky top-0 grid h-screen place-items-center overflow-hidden px-5">
        {!bright && <motion.div aria-hidden="true" style={{ x, opacity: flare }} className="absolute inset-x-0 top-1/2 h-[46vh] -translate-y-1/2 bg-[radial-gradient(ellipse_42%_50%_at_50%_50%,rgba(196,22,28,.42)_0%,transparent_100%),radial-gradient(ellipse_50%_1.1%_at_50%_50%,rgba(255,190,180,.9)_0%,transparent_100%)]" />}
        <motion.h2 style={{ scale, opacity, letterSpacing, backgroundPosition }} className={`head relative m-0 bg-[length:300%_100%] bg-clip-text py-[0.1em] text-center text-[clamp(40px,8.4vw,170px)] text-transparent ${bright ? "bg-[linear-gradient(100deg,#2b0508_0%,#2b0508_42%,#e01b24_50%,#2b0508_58%,#2b0508_100%)]" : "bg-[linear-gradient(100deg,#d99a96_0%,#d99a96_40%,#fff_50%,#d99a96_60%,#d99a96_100%)]"}`}>{lines.map((l) => <span key={l} className="block">{l}</span>)}</motion.h2>
      </div>
    </section>
  );
}

/** How many screens go by each second while it plays, and the least time a scene stays up, in seconds. */
const PACE: Record<string, number> = { "s-top": 0.36, "s-kit": 0.27, "c-why": 0.3, "s-why": 0.24, "s-steps": 0.25, "c-night": 0.28, "s-night": 0.27, "c-results": 0.34 }, STAY: Record<string, number> = { "s-unsure": 13, "s-results": 20, "s-limits": 8, end: 9 };
/** How fast the film can play. */
const SPEEDS = [0.5, 1, 2];
/** Shown on the timeline. A title card has no name of its own. */
const NAMES: Record<string, string> = { "s-top": "Opening", ...Object.fromEntries(PARTS.map((x) => [x.id, x.name])), end: "The ward" };
type Scene = { id: string; top: number; end: number; start: number; long: number };
function film(): Scene[] { let start = 0; return [...document.querySelectorAll<HTMLElement>("main > section")].map((e) => { const id = e.id || "end", top = e.offsetTop, end = id === "end" ? top : Math.max(top, top + e.offsetHeight - innerHeight), long = Math.max(STAY[id] ?? 0, (end - top) / innerHeight / (PACE[id] ?? 0.2)), x = { id, top, end, start, long }; start += long; return x; }); }
/** Scenes made of text finish moving early and hold, so the last lines can be read. */
const rest = (c: Scene) => (STAY[c.id] ? 0.62 : 1), CUT = 0.42;
/** The parts on the timeline. A title card belongs to the part it introduces. */
function chaptersOf(marks: Scene[]): Chapter[] { const out: Chapter[] = []; let from: number | null = null; for (const m of marks) { from ??= m.start; if (NAMES[m.id]) { out.push({ id: m.id, name: NAMES[m.id], start: from, end: m.start + m.long }); from = null; } } return out; }
/** Plays the page as a film: black bars, no menu, and scenes that cut instead of sliding. It stops on the last scene, where the ward's button is, and playing from there starts it over. Scrolling, a key or a link hands it back to the reader. */
function Screening({ on, setOn, toWard }: { on: boolean; setOn: (v: boolean) => void; toWard: (e: MouseEvent) => void }) {
  const bar = useRef<HTMLDivElement>(null), veil = useRef<HTMLDivElement>(null), line = useRef<HTMLInputElement>(null), time = useRef<HTMLSpanElement>(null), first = useRef<HTMLButtonElement>(null), seek = useRef<number | null>(null), rate = useRef(1), [speed, setSpeed] = useState(1), pace = (v: number) => { rate.current = v; setSpeed(v); }, [marks, setMarks] = useState<Scene[]>([]), [full, setFull] = useState(false);
  useEffect(() => { const f = () => setFull(!!document.fullscreenElement); document.addEventListener("fullscreenchange", f); return () => document.removeEventListener("fullscreenchange", f); }, []);
  useEffect(() => {
    if (!on) return;
    let id = 0, last = 0, now = 0, kick = scrollY < innerHeight * 0.1 ? 1 : 0, put = scrollY, cut = -1, next = 0, warned = -1, scenes = film(), size = innerWidth * 1e5 + innerHeight; const stop = () => setOn(false), sum = () => { const z = scenes[scenes.length - 1]; return z.start + z.long; };
    const when = (y: number) => { let i = 0; while (i < scenes.length - 1 && y >= scenes[i + 1].top - innerHeight * 0.5) i++; const c = scenes[i]; return c.start + (c.end > c.top ? Math.min(0.999, Math.max(0, (y - c.top) / (c.end - c.top))) : 0) * c.long * rest(c); }, which = (t: number) => { let i = 0; while (i < scenes.length - 1 && t >= scenes[i + 1].start) i++; return i; };
    const go = (y: number) => { scrollTo({ top: y, behavior: "instant" }); put = scrollY; }, place = (i: number) => { const c = scenes[i]; go(c.top + (c.end - c.top) * Math.min(1, (now - c.start) / c.long / rest(c))); }, curtain = (v: number, light = false) => { const e = veil.current!; e.style.backgroundColor = light ? "#fff6f2" : "#080001"; e.style.opacity = String(v); };
    now = when(scrollY); setMarks(scenes); let was = which(now);
    if (was === scenes.length - 1) { now = was = 0; cut = 1; go(0); curtain(1); } // from the end: start over
    const tick = (t: number) => {
      const dt = (last ? Math.min(0.05, (t - last) / 1000) : 0) * rate.current * (1 + 5 * kick); kick = Math.max(0, kick - (last ? (t - last) / 1300 : 0)); last = t; id = requestAnimationFrame(tick); // it sets off quickly from the first cell
      const s = innerWidth * 1e5 + innerHeight; if (s !== size) { const i = which(now), k = (now - scenes[i].start) / scenes[i].long; size = s; scenes = film(); now = scenes[i].start + k * scenes[i].long; setMarks(scenes); place(i); }
      if (seek.current != null) { now = seek.current * sum(); seek.current = null; cut = -1; curtain(0); was = which(now); place(was); }
      if (cut >= 0) { // between two scenes: the picture goes, the page moves, the picture comes back
        const before = cut; cut += dt / CUT; const light = scenes[next].id === "c-results"; if (before < 1 && cut >= 1) { now = scenes[next].start; was = next; go(scenes[next].top); } curtain(cut < 1 ? cut : Math.max(0, 1 - (cut - 1.15) * (light ? 0.6 : 0.8)), light); if (cut > (light ? 2.9 : 2.5)) { cut = -1; curtain(0); }
        if (cut < 1.15 && cut >= 0) { show(); return; }
      } else if (Math.abs(scrollY - put) > 6) { now = when(scrollY); was = which(now); put = scrollY; } // the scroll bar was dragged
      const c = scenes[was]; now += dt; if (warned !== was && c.start + c.long - now < 1.5 && c.long > 3) { warned = was; sound.riser(1.5); }
      if (now >= c.start + c.long && was === scenes.length - 1) { now = c.start + c.long; place(was); show(); stop(); document.getElementById("to-ward")?.focus({ preventScroll: true }); return; }
      if (now >= c.start + c.long) { now = c.start + c.long; cut = 0; next = was + 1; warned = -1; }
      place(was); show();
    };
    const show = () => { const all = sum(); if (line.current && document.activeElement !== line.current) line.current.value = String(now / all); if (line.current) line.current.style.setProperty("--at", `${(now / all) * 100}%`); if (time.current) time.current.textContent = `${clock(now)} / ${clock(all)}`; };
    const ward = (x: EventTarget | null) => !!(x as Element | null)?.closest?.('a[href="/app"]'); // pausing would move the link away before the click lands
    const key = (e: KeyboardEvent) => { if (e.key !== "Tab" && !bar.current?.contains(e.target as Node) && !ward(e.target)) stop(); }, tap = (e: Event) => { const x = e.target as Element; if (!bar.current?.contains(x) && !ward(x) && x.closest?.('a, #s-night button, button[aria-label^="Start"]')) stop(); };
    id = requestAnimationFrame(tick); addEventListener("wheel", stop, { passive: true }); addEventListener("touchmove", stop, { passive: true }); addEventListener("keydown", key); addEventListener("pointerdown", tap); addEventListener("click", tap);
    return () => { cancelAnimationFrame(id); curtain(0); removeEventListener("wheel", stop); removeEventListener("touchmove", stop); removeEventListener("keydown", key); removeEventListener("pointerdown", tap); removeEventListener("click", tap); };
  }, [on, setOn]);
  const all = marks.length ? marks[marks.length - 1].start + marks[marks.length - 1].long : 1, chapters = useMemo(() => chaptersOf(marks), [marks]), round = "inline-flex h-11 cursor-pointer items-center gap-2.5 rounded-full border border-[#8a3038] bg-[#1f0306] pl-4 pr-5 text-[16px] font-semibold text-white transition-colors hover:bg-[#4d0810]";
  return (
    <>
      <div ref={veil} aria-hidden="true" className="pointer-events-none fixed inset-0 z-20 opacity-0" />
      <div inert={!on} className={`fixed inset-x-0 top-0 z-30 flex h-14 items-center justify-between gap-4 bg-black px-4 text-[15px] md:justify-center md:text-center leading-tight text-mute transition-transform duration-700 ease-[cubic-bezier(.2,0,0,1)] ${on ? "" : "-translate-y-full"}`} aria-hidden={!on}><span className="max-md:text-[13px]">Example patient, research prototype. Not a medical device.</span><a href="/app" onClick={toWard} className="shrink-0 whitespace-nowrap rounded-full bg-white px-4 py-2 font-semibold text-black no-underline hover:bg-[#ffd9d6] md:absolute md:right-12">Skip and open the ward</a></div>
      <div ref={bar} className={`fixed inset-x-0 bottom-0 z-30 flex h-[76px] items-center gap-4 px-5 transition-colors duration-700 md:gap-6 md:px-12 ${on ? "bg-black" : "pointer-events-none"}`}>
        <button ref={first} type="button" onClick={() => setOn(!on)} className={`${round} pointer-events-auto shrink-0`}><svg viewBox="0 0 16 16" className="h-4 w-4" fill="currentColor" aria-hidden="true">{on ? <path d="M3 2h3.5v12H3zM9.5 2H13v12H9.5z" /> : <path d="M3.5 1.8v12.4L14 8z" />}</svg><span className={on ? "max-md:sr-only" : ""}>{on ? "Pause" : "Play"}</span></button>
        {on && <>
          <Timeline line={line} chapters={chapters} all={all} seek={(f) => { seek.current = f; }} />
          <span ref={time} className="shrink-0 text-[15px] text-mute max-md:hidden" />
          <div role="group" aria-label="Speed" className="flex shrink-0 rounded-full border border-[#8a3038] bg-[#1f0306] p-0.5 max-md:hidden">{SPEEDS.map((v) => <button key={v} type="button" aria-pressed={speed === v} onClick={() => pace(v)} className={`h-8 min-w-10 rounded-full border-0 px-2 text-[14px] font-semibold ${speed === v ? "bg-white text-black" : "bg-transparent text-mute hover:text-white"}`}>{v}x</button>)}</div>
          <button type="button" onClick={() => pace(SPEEDS[(SPEEDS.indexOf(speed) + 1) % SPEEDS.length])} aria-label={`Speed ${speed}x. Change speed`} className="h-10 min-w-12 shrink-0 rounded-full border border-[#8a3038] bg-[#1f0306] px-2 text-[14px] font-semibold text-white md:hidden">{speed}x</button>
          <SoundButton />
          {document.fullscreenEnabled && <button type="button" onClick={() => { if (document.fullscreenElement) void document.exitFullscreen(); else void document.documentElement.requestFullscreen().catch(() => {}); }} aria-label={full ? "Leave full screen" : "Full screen"} title={full ? "Leave full screen" : "Full screen"} className="inline-flex min-h-10 min-w-10 items-center justify-center border-0 bg-transparent p-0 text-white max-md:hidden"><svg viewBox="0 0 24 24" width={20} height={20} fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true"><path d={full ? "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" : "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"} /></svg></button>}
        </>}
      </div>
    </>
  );
}
