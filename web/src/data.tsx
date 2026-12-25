// The page's charts. Every number comes from the saved output of the app: two simulated beds and the Evidence page.
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as Pointer, type RefObject } from "react";
import { animate, motion, useInView, useMotionValueEvent, useReducedMotion, type MotionValue } from "motion/react";
import bed from "./saved/bed4.json";
import real from "./saved/real.json";
import { LANES } from "./night";

export const ALERT = bed.first_alert, ONSET = bed.onset;
const END = bed.t[bed.t.length - 1], at = (t: number) => Math.max(0, Math.min(bed.t.length - 1, Math.floor(t * 12 + 1e-3))), I = at(ALERT);
export const BREATH = bed.v.resp_rate[I] as number, LIMIT = bed.normal.resp_rate[I][1];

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
  const mark = (t: number, name: string, color: string, solid: boolean) => now >= t - 0.01 && <g><line x1={X(t)} x2={X(t)} y1={top - 6} y2={h - foot} stroke={color} strokeWidth={solid ? 3 : 2} strokeDasharray={solid ? undefined : "5 5"} />{solid ? <><rect x={X(t) - 74} y={top - 30} width={75.5} height={26} rx={6} fill={color} /><text x={X(t) - 36} y={top - 12} fill="#fff" textAnchor="middle" fontWeight={600} fontSize={15}>{name}</text></> : <text x={Math.min(X(t) + 6, w)} y={top - 12} fill="#fff" textAnchor={X(t) + 90 > w ? "end" : "start"} fontSize={14}>{name}</text>}</g>;
  return (
    <div ref={box} role="slider" tabIndex={0} aria-label="Hour of Bed 4's night" aria-valuemin={0} aria-valuemax={+now.toFixed(1)} aria-valuenow={+shown.toFixed(1)} aria-valuetext={`${shown.toFixed(1)} hours: ${LANES.map((l) => { const v = bed.v[l.f][i]; return `${l.name} ${v == null ? "no reading" : v.toFixed(l.d) + " " + l.unit}`; }).join(", ")}`}
      onPointerMove={point} onPointerDown={point} onPointerLeave={() => setAim(null)} onBlur={() => setAim(null)} onKeyDown={(e) => { const d = e.key === "ArrowLeft" ? -0.25 : e.key === "ArrowRight" ? 0.25 : 0; if (d) { e.preventDefault(); setAim(Math.max(0, Math.min(now, shown + d))); } }} className="relative h-full w-full cursor-crosshair touch-pan-y">
      {w > 0 && <svg width={w} height={h} className="absolute inset-0 overflow-visible" aria-hidden="true"><defs><clipPath id={id}><rect x={0} y={-10} width={Math.max(0, end)} height={h + 20} /></clipPath></defs>
        <g clipPath={`url(#${id})`}>{lanes.map((l, k) => <g key={k}><path d={l.band} fill="#1d1d1d" /><path d={l.lost} stroke={LANES[k].color} strokeWidth={1} opacity={0.55} fill="none" /><path d={l.line} stroke={LANES[k].color} strokeWidth={9} opacity={0.13} strokeLinejoin="round" fill="none" /><path d={l.line} stroke={LANES[k].color} strokeWidth={phone ? 1.75 : 2.25} strokeLinejoin="round" fill="none" /></g>)}</g>
        {[0, 6, 12, 18].map((t) => <text key={t} x={X(t)} y={h - 6} fill="#9a9a9a" fontSize={14} textAnchor={t ? "middle" : "start"}>{t} h</text>)}
        {mark(ALERT, "ALERT", "#d6222a", true)}{!phone && mark(ONSET, "Sepsis starts", "#fff", false)}{phone && now >= ONSET - 0.01 && <line x1={X(ONSET)} x2={X(ONSET)} y1={top - 6} y2={h - foot} stroke="#fff" strokeWidth={2} strokeDasharray="5 5" />}
        {aim != null && <line x1={X(shown)} x2={X(shown)} y1={top} y2={h - foot} stroke="#fff" strokeWidth={1} />}
        {lanes.map((l, k) => { const v = l.raw[i]; return v != null && <circle key={k} cx={X(shown)} cy={l.Y(v)} r={phone ? 4 : 5} fill={LANES[k].color} />; })}</svg>}
      {w > 0 && LANES.map((l, k) => { const v = bed.v[l.f][i]; return <div key={l.f} className="pointer-events-none absolute left-0" style={phone ? { top: lanes[k].y0 - 21, right: 0 } : { top: lanes[k].y0 + tall / 2 - 32, width: 170 }}>
        <p className="m-0 flex items-baseline justify-between text-[14px] text-mute md:block">{l.name}<span className="pl-2 leading-none md:mt-1 md:block md:pl-0" style={{ color: l.color }}>{v == null ? <span className="text-[16px]">No reading</span> : <><span className="text-[18px] md:text-[34px]">{v.toFixed(l.d)}</span> <span className="text-[14px]">{l.unit}</span></>}</span></p></div>; })}
    </div>
  );
}

type Share = { value: number; ci95: number[] };
export type Method = { name: string; caught: Share; luck: Share; beyond: Share; calls: number };
export const REAL = real as { patients: number; septic: number; quiet: Method[]; busy: Method[]; alarmed_without_sepsis: number };
const whole = (x: number) => `${Math.round(x * 100)}%`, span = (c: number[]) => `${Math.round(c[0] * 100)} to ${Math.round(c[1] * 100)}%`;
/** Patients caught, always beside the same hours in patients without sepsis. */
export function Caught({ title, text, rows }: { title: string; text: string; rows: Method[] }) {
  const el = useRef<HTMLDivElement>(null), seen = useInView(el, { once: true, amount: 0.35 }), still = useReducedMotion(), on = seen || !!still;
  const bar = (v: Share, dark: boolean) => <div aria-hidden="true" className="relative mt-2 h-4 bg-[#dde2e0]"><div className={`h-full origin-left ${dark ? "bg-[#111412]" : "bg-[#8b948f]"}`} style={{ width: `${v.value * 100}%`, transform: `scaleX(${on ? 1 : 0})`, transition: still ? "none" : "transform 1.1s cubic-bezier(.2,0,.1,1)" }} /><i className="absolute top-1/2 h-[2px] -translate-y-1/2 bg-[#5c6661]" style={{ left: `${v.ci95[0] * 100}%`, width: `${(v.ci95[1] - v.ci95[0]) * 100}%` }} /></div>;
  return (
    <div ref={el} className="grid gap-x-12 gap-y-7 border-t border-[#c3cac7] py-10 md:grid-cols-[5fr_7fr] md:py-14">
      <div><h3 className="head m-0 text-[clamp(26px,3vw,52px)]">{title}</h3><p className="mb-0 mt-3 max-w-[42ch] text-[#4a504d] md:text-[18px]">{text}</p></div>
      <div className="grid content-start gap-9">{rows.map((m) => <div key={m.name}><p className="m-0 mb-3 font-semibold">{m.name}<span className="font-normal text-[#4a504d]">, {m.calls.toFixed(1)} calls a day for each patient</span></p>
        <p className="m-0 flex items-baseline justify-between gap-4"><span>Had an alarm in the 12 hours before sepsis</span><span className="whitespace-nowrap text-right"><b className="text-[26px] font-semibold leading-none md:text-[34px]">{whole(m.caught.value)}</b> <span className="text-[15px] text-[#4a504d]">{span(m.caught.ci95)}</span></span></p>{bar(m.caught, true)}
        <p className="m-0 mt-4 flex items-baseline justify-between gap-4"><span>Luck: same hours, patients without sepsis</span><span className="whitespace-nowrap text-right"><b className="text-[26px] font-semibold leading-none md:text-[34px]">{whole(m.luck.value)}</b> <span className="text-[15px] text-[#4a504d]">{span(m.luck.ci95)}</span></span></p>{bar(m.luck, false)}</div>)}</div>
    </div>
  );
}
