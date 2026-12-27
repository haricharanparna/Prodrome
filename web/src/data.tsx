// The page's charts. Every number comes from the saved output of the app: two example beds made by computer, and the final test on real past patients.
import { sound } from "./sound";
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as Pointer, type RefObject } from "react";
import { animate, motion, useInView, useMotionValueEvent, useReducedMotion, type MotionValue } from "motion/react";
import bed from "./saved/bed4.json";
import six from "./saved/bed6.json";
import tested from "./saved/evidence.json";
import { LANES } from "./night";

export const ALERT = bed.first_alert, ONSET = bed.onset, REVIEW = six.t[six.status.indexOf("REVIEW")], AGREE = six.t[six.status.lastIndexOf("REVIEW") + 1];
const END = bed.t[bed.t.length - 1], at = (t: number) => Math.max(0, Math.min(bed.t.length - 1, Math.floor(t * 12 + 1e-3))), I = at(ALERT);
export const BREATH = bed.v.resp_rate[I] as number, LIMIT = bed.normal.resp_rate[I][1];
const U = tested.usual, Q = tested.quiet, both = (f: (r: typeof U.prodrome) => number, from: typeof U) => [f(from.prodrome), f(from.news2)];
/** The one final test: real past ICU patients the model had never seen. */
export const RESULT = { septic: tested.septic, patients: tested.patients.toLocaleString("en-US"), usual: both((r) => Math.round(r.caught * tested.septic), U), quiet: both((r) => Math.round(r.caught * tested.septic), Q), alarmed: both((r) => Math.round(r.false * 100), Q), calls: Math.round(Q.prodrome.calls_per_day * 100) };

function useSize(el: RefObject<HTMLElement | null>) {
  const [s, set] = useState({ w: 0, h: 0 }); useLayoutEffect(() => { const e = el.current!, f = () => set({ w: e.clientWidth, h: e.clientHeight }); f(); const o = new ResizeObserver(f); o.observe(e); return () => o.disconnect(); }, [el]); return s;
}

/** Bed 4's four lines up to an hour. Point at the chart, or use the arrow keys, to read an earlier hour. */
export function Night({ hour }: { hour: MotionValue<number> }) {
  const box = useRef<HTMLDivElement>(null), { w, h } = useSize(box), id = useId(), [now, setNow] = useState(hour.get()), [aim, setAim] = useState<number | null>(null); useMotionValueEvent(hour, "change", setNow);
  const phone = w < 700, left = phone ? 0 : 188, right = phone ? 0 : 8, gap = phone ? 30 : 18, foot = 30, top = phone ? 24 : 30, tall = Math.max(10, (h - top - foot - gap * 3) / 4), wide = Math.max(10, w - left - right), X = useCallback((t: number) => left + (t / END) * wide, [left, wide]);
  const lanes = useMemo(() => LANES.map(({ f }, i) => {
    const raw = bed.v[f] as (number | null)[], norm = bed.normal[f], all = [...raw.filter((x) => x != null), ...norm.flat()] as number[], lo = Math.min(...all), hi = Math.max(...all), y0 = top + i * (tall + gap), Y = (v: number) => y0 + ((hi - v) / (hi - lo)) * tall;
    let line = "", lost = "", last = -1; raw.forEach((v, j) => { if (v == null) return; const xy = `${X(bed.t[j]).toFixed(1)} ${Y(v).toFixed(1)}`; if (last < 0) line += `M${xy}`; else if (j - last > 1) { lost += `M${X(bed.t[last]).toFixed(1)} ${Y(raw[last]!).toFixed(1)}L${xy}`; line += `M${xy}`; } else line += `L${xy}`; last = j; });
    const band = "M" + norm.map((n, j) => `${X(bed.t[j]).toFixed(1)} ${Y(n[1]).toFixed(1)}`).join("L") + "L" + norm.map((n, j) => `${X(bed.t[j]).toFixed(1)} ${Y(n[0]).toFixed(1)}`).reverse().join("L") + "Z"; return { raw, Y, y0, line, lost, band };
  }), [X, tall, gap, top]);
  const shown = aim == null ? now : Math.min(aim, now), i = at(shown), end = X(now), point = (e: Pointer) => { const r = box.current!.getBoundingClientRect(); setAim(Math.max(0, Math.min(now, ((e.clientX - r.left - left) / wide) * END))); };
  const mark = (t: number, name: string, color: string, solid: boolean) => now >= t - 0.01 && <g><line x1={X(t)} x2={X(t)} y1={top - 6} y2={h - foot} stroke={color} strokeWidth={solid ? 3 : 2} strokeDasharray={solid ? undefined : "5 5"} />{solid ? <><rect x={X(t) - 74} y={top - 30} width={75.5} height={26} rx={6} fill={color} /><text x={X(t) - 36} y={top - 12} fill="#a50f17" textAnchor="middle" fontWeight={600} fontSize={15}>{name}</text></> : <text x={Math.min(X(t) + 6, w)} y={top - 12} fill="#fff" textAnchor={X(t) + 90 > w ? "end" : "start"} fontSize={14}>{name}</text>}</g>;
  return (
    <div ref={box} role="slider" tabIndex={0} aria-label="Hour of Bed 4's night" aria-valuemin={0} aria-valuemax={+now.toFixed(1)} aria-valuenow={+shown.toFixed(1)} aria-valuetext={`${shown.toFixed(1)} hours: ${LANES.map((l) => { const v = bed.v[l.f][i]; return `${l.name} ${v == null ? "no reading" : v.toFixed(l.d) + " " + l.unit}`; }).join(", ")}`}
      onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAim(null)} onBlur={() => setAim(null)} onKeyDown={(e) => { const d = e.key === "ArrowLeft" ? -0.25 : e.key === "ArrowRight" ? 0.25 : 0; if (d) { e.preventDefault(); setAim(Math.max(0, Math.min(now, shown + d))); } }} className="relative h-full w-full cursor-crosshair touch-pan-y">
      {w > 0 && <svg width={w} height={h} className="absolute inset-0 overflow-visible" aria-hidden="true"><defs><clipPath id={id}><rect x={0} y={-10} width={Math.max(0, end)} height={h + 20} /></clipPath></defs>
        <g clipPath={`url(#${id})`}>{lanes.map((l, k) => <g key={k}><path d={l.band} fill="#741720" /><path d={l.lost} stroke={LANES[k].color} strokeWidth={1} opacity={0.55} fill="none" /><path d={l.line} stroke={LANES[k].color} strokeWidth={9} opacity={0.13} strokeLinejoin="round" fill="none" /><path d={l.line} stroke={LANES[k].color} strokeWidth={phone ? 1.75 : 2.25} strokeLinejoin="round" fill="none" /></g>)}</g>
        {[0, 6, 12, 18].map((t) => <text key={t} x={X(t)} y={h - 6} fill="#e0b9b9" fontSize={14} textAnchor={t ? "middle" : "start"}>{t} h</text>)}
        {mark(ALERT, "ALERT", "#fff", true)}{!phone && mark(ONSET, "Sepsis starts", "#fff", false)}{phone && now >= ONSET - 0.01 && <line x1={X(ONSET)} x2={X(ONSET)} y1={top - 6} y2={h - foot} stroke="#fff" strokeWidth={2} strokeDasharray="5 5" />}
        {aim != null && <line x1={X(shown)} x2={X(shown)} y1={top} y2={h - foot} stroke="#fff" strokeWidth={1} />}
        {lanes.map((l, k) => { const v = l.raw[i]; return v != null && <circle key={k} cx={X(shown)} cy={l.Y(v)} r={phone ? 4 : 5} fill={LANES[k].color} />; })}</svg>}
      {w > 0 && LANES.map((l, k) => { const v = bed.v[l.f][i]; return <div key={l.f} className="pointer-events-none absolute left-0" style={phone ? { top: lanes[k].y0 - 21, right: 0 } : { top: lanes[k].y0 + tall / 2 - 32, width: 170 }}>
        <p className="m-0 flex items-baseline justify-between text-[14px] text-mute md:block">{l.name}<span className="pl-2 leading-none md:mt-1 md:block md:pl-0" style={{ color: l.color }}>{v == null ? <span className="text-[16px]">No reading</span> : <><span className="text-[18px] md:text-[34px]">{v.toFixed(l.d)}</span> <span className="text-[14px]">{l.unit}</span></>}</span></p></div>; })}
    </div>
  );
}

/** Bed 6: what each of the three models said. Amber is where they stopped agreeing. */
export function Models() {
  const box = useRef<HTMLDivElement>(null), { w, h } = useSize(box), seen = useInView(box, { once: true, amount: 0.5 }), still = useReducedMotion(), [aim, setAim] = useState<number | null>(null), t = six.t, a = t[0], z = t[t.length - 1], left = 44, X = (v: number) => left + ((v - a) / (z - a)) * (w - left), Y = (m: number) => 30 + (1 - m) * (h - 64), i = aim ?? t.findIndex((v) => v >= REVIEW + 0.2);
  useEffect(() => { if (!seen || still) return; const id = setTimeout(sound.review, 900); return () => clearTimeout(id); }, [seen, still]);
  const point = (e: Pointer) => { const r = box.current!.getBoundingClientRect(); setAim(Math.max(0, Math.min(t.length - 1, Math.round(((e.clientX - r.left - left) / (w - left)) * (t.length - 1))))); }, pct = (m: number) => `${Math.min(99, Math.round(m * 100))}%`;
  return (
    <div><div ref={box} onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAim(null)} role="img" aria-label={`Three model lines for Bed 6. They agree, split at ${REVIEW.toFixed(1)} hours, and agree again at ${AGREE.toFixed(1)} hours.`} className="relative h-[46vh] min-h-[280px] w-full cursor-crosshair touch-pan-y">
      {w > 0 && <svg width={w} height={h} className="absolute inset-0" aria-hidden="true"><rect x={X(REVIEW)} width={X(AGREE) - X(REVIEW)} y={26} height={h - 58} fill="#ffb000" opacity={0.2} /><rect x={X(REVIEW)} y={0} width={82} height={26} rx={6} fill="#ffb000" /><text x={X(REVIEW) + 41} y={18} textAnchor="middle" fontSize={15} fontWeight={600} fill="#000">REVIEW</text>
        {[0, 0.5, 1].map((m) => <g key={m}><line x1={left} x2={w} y1={Y(m)} y2={Y(m)} stroke="#8a3038" /><text x={0} y={Y(m) + 5} fontSize={14} fill="#e0b9b9">{m * 100}%</text></g>)}
        {six.models.map((m, k) => <motion.path key={k} d={"M" + m.map((v, j) => `${X(t[j]).toFixed(1)} ${Y(v).toFixed(1)}`).join("L")} stroke="#fff" strokeWidth={2.25} fill="none" strokeLinejoin="round" initial={{ pathLength: still ? 1 : 0 }} animate={{ pathLength: seen || still ? 1 : 0 }} transition={{ duration: 1.6, ease: [0.4, 0, 0.2, 1] }} />)}
        <line x1={X(t[i])} x2={X(t[i])} y1={30} y2={h - 34} stroke="#fff" strokeWidth={1} opacity={aim == null ? 0 : 1} />{aim != null && six.models.map((m, k) => <circle key={k} cx={X(t[i])} cy={Y(m[i])} r={5} fill="#fff" />)}
        {[24, 25, 26].map((v) => <text key={v} x={X(v)} y={h - 6} fontSize={14} fill="#e0b9b9" textAnchor="middle">{v} h</text>)}</svg>}
    </div>
      <dl className="m-0 mt-5 grid grid-cols-4 gap-3 border-t border-[#8a3038] pt-4">{[["Hour", t[i].toFixed(1)], ...six.models.map((m, k) => [`Model ${k + 1}`, pct(m[i])])].map(([k, v]) => <div key={k}><dt className="text-[14px] text-mute">{k}</dt><dd className="m-0 text-[22px] md:text-[28px]">{v}</dd></div>)}</dl></div>
  );
}

/** One mark for every patient or alarm, filled up to n. */
function Marks({ n, of, k, color, tall }: { n: number; of: number; k: number; color: string; tall?: boolean }) {
  return <div aria-hidden="true" className={`mt-3 flex ${tall ? "gap-[2px] md:gap-1" : "flex-wrap gap-[5px] md:gap-[6px]"}`}>{Array.from({ length: of }, (_, i) => { const on = i < n && k * of * 1.05 > i; return <i key={i} className={tall ? "h-9 flex-1 rounded-[2px]" : "h-[13px] w-[13px] rounded-full md:h-[clamp(14px,1.45vw,24px)] md:w-[clamp(14px,1.45vw,24px)]"} style={{ background: on ? color : "transparent", boxShadow: on ? "none" : tall ? "none" : "inset 0 0 0 1.5px #cdb0b0", transform: on || !tall ? "none" : "scaleY(0)", transformOrigin: "bottom", transition: "transform .3s, background .2s" }} />; })}</div>;
}
/** One result: Prodrome's bar and NEWS2's, counted up together when they come into view. */
export function Compare({ title, text, values, most, say, digits = 0, marks }: { marks?: "dots" | "ticks"; title: string; text: string; values: number[]; most: number; say: (n: string) => string; digits?: number }) {
  const el = useRef<HTMLDivElement>(null), seen = useInView(el, { once: true, amount: 0.45 }), still = useReducedMotion(), [k, setK] = useState(still ? 1 : 0);
  useEffect(() => { if (!seen || still) return; let n = 0; const a = animate(0, 1, { duration: 1.3, ease: [0.2, 0, 0.1, 1], onUpdate: (v) => { if (marks && Math.floor(v * values[0]) > n) { n = Math.floor(v * values[0]); sound.tick(v); } setK(v); } }); return () => a.stop(); }, [seen, still]);
  return (
    <div ref={el} className="grid gap-x-12 gap-y-7 border-t border-[#e3c8c8] py-10 md:grid-cols-[5fr_7fr] md:py-16">
      <div><h3 className="head m-0 text-[clamp(26px,3vw,52px)]">{title}</h3><p className="mb-0 mt-3 max-w-[40ch] text-[#6b4246]">{text}</p></div>
      <div className="grid content-center gap-6">{["Prodrome", "NEWS2"].map((n, i) => <div key={n} className={i ? "text-[#6b4246]" : ""}><p className="m-0 flex items-baseline justify-between"><span>{n}</span><span className="text-[26px] leading-none md:text-[38px]"><span aria-hidden="true">{say((values[i] * k).toFixed(digits))}</span><span className="sr-only">{say(values[i].toFixed(digits))}</span></span></p>
        {marks ? <Marks n={values[i]} of={most} k={k} color={i ? "#9a8083" : "#c4161c"} tall={marks === "ticks"} /> : <div aria-hidden="true" className="mt-3 h-5 overflow-hidden rounded-full bg-[#eedbda]"><div className={`h-full origin-left rounded-full ${i ? "bg-[#9a8083]" : "bg-[#c4161c]"}`} style={{ transform: `scaleX(${(values[i] / most) * k})` }} /></div>}</div>)}</div>
    </div>
  );
}
