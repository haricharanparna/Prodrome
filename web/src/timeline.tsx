import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";

/** One named part of the film, in seconds. */
export type Chapter = { id: string; name: string; start: number; end: number };
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** Half the width of the handle. The slider's own handle stops this far from each end, so everything drawn does too. */
const R = 14, GAP = 4, TALL = 48;
const at = (f: number, w: number) => R + f * (w - 2 * R);

type Drop = { x: number; y: number; r: number; turn: number; spin: number; kind: "red" | "white" | "germ"; pace: number };
/** What flows past: mostly red cells, with a few white cells and a few yellow germs, the same colours as in the opening. */
function stream(w: number): Drop[] {
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  return Array.from({ length: Math.round(w / 11) }, (_, i) => { const kind = i % 17 === 9 ? "germ" : i % 13 === 5 ? "white" : "red"; return { kind, x: rnd() * w, y: rnd() * 2 - 1, r: kind === "white" ? 4 : kind === "germ" ? 2.2 : 2.6 + rnd() * 1.2, turn: rnd() * 6.3, spin: (rnd() - 0.5) * 2, pace: 0.75 + rnd() * 0.5 }; });
}
function drop(g: CanvasRenderingContext2D, d: Drop, y: number, lit: boolean) {
  g.save(); g.translate(d.x, y); g.rotate(d.turn); g.globalAlpha = lit ? 1 : 0.42;
  if (d.kind === "germ") { g.strokeStyle = g.fillStyle = "#f5e663"; g.lineWidth = 1; g.beginPath(); for (let i = 0; i < 6; i++) { const a = (i / 6) * 6.283; g.moveTo(0, 0); g.lineTo(Math.cos(a) * d.r * 1.8, Math.sin(a) * d.r * 1.8); } g.stroke(); g.beginPath(); g.arc(0, 0, d.r, 0, 7); g.fill(); }
  else if (d.kind === "white") { g.fillStyle = "#ffe9e6"; g.beginPath(); g.arc(0, 0, d.r, 0, 7); g.fill(); g.fillStyle = "#c9a3b8"; g.beginPath(); g.arc(-0.8, 0.4, d.r * 0.5, 0, 7); g.fill(); }
  else { const flat = 0.55 + 0.45 * Math.abs(Math.sin(d.turn * 0.7)); g.fillStyle = "#ff6d66"; g.beginPath(); g.ellipse(0, 0, d.r, d.r * flat, 0, 0, 7); g.fill(); g.fillStyle = "#b3141b"; g.beginPath(); g.ellipse(0, 0, d.r * 0.42, d.r * 0.42 * flat, 0, 0, 7); g.fill(); }
  g.restore();
}
/** The handle: one red blood cell, a disc with a hollow in the middle, rocking as it is carried along. */
function cell(g: CanvasRenderingContext2D, x: number, y: number, r: number, t: number) {
  g.save(); g.translate(x, y); g.shadowColor = "rgba(0,0,0,.7)"; g.shadowBlur = 6; g.rotate(Math.sin(t * 0.9) * 0.35); g.scale(1, 0.93 + 0.07 * Math.sin(t * 1.3));
  let f = g.createRadialGradient(-r * 0.3, -r * 0.4, r * 0.1, 0, 0, r); f.addColorStop(0, "#ff8078"); f.addColorStop(0.6, "#e8232b"); f.addColorStop(1, "#a30d14"); g.fillStyle = f; g.beginPath(); g.arc(0, 0, r, 0, 7); g.fill(); g.shadowBlur = 0;
  f = g.createRadialGradient(r * 0.08, r * 0.12, 0, 0, 0, r * 0.56); f.addColorStop(0, "#7d0910"); f.addColorStop(0.7, "#b8131b"); f.addColorStop(1, "rgba(226,34,42,0)"); g.fillStyle = f; g.beginPath(); g.arc(0, 0, r * 0.58, 0, 7); g.fill();
  g.strokeStyle = "#ffd9d6"; g.lineWidth = 1.5; g.beginPath(); g.arc(0, 0, r - 0.5, 0, 7); g.stroke(); g.restore();
}

/** The film's timeline: a blood vessel cut into one piece per part, as on a video player. The part under the pointer swells and shows its name and time.
    The real control is the range input on top, so the keyboard and screen readers work as usual; the vessel is only its picture. */
export function Timeline({ line, chapters, all, seek }: { line: RefObject<HTMLInputElement | null>; chapters: Chapter[]; all: number; seek: (f: number) => void }) {
  const cv = useRef<HTMLCanvasElement>(null), tip = useRef<HTMLDivElement>(null), names = useRef<HTMLDivElement>(null), over = useRef<number | null>(null), held = useRef(false);
  useEffect(() => {
    const c = cv.current!, g = c.getContext("2d")!, swell = chapters.map(() => 0); let id = 0, last = 0, w = 0, drops: Drop[] = [], big = 0, was = -1;
    const fit = () => { const d = Math.min(devicePixelRatio || 1, 2); w = c.clientWidth; c.width = Math.round(w * d); c.height = TALL * d; g.setTransform(d, 0, 0, d, 0, 0); drops = stream(w); };
    fit(); const see = new ResizeObserver(fit); see.observe(c);
    const tick = (t: number) => {
      id = requestAnimationFrame(tick); const dt = last ? Math.min(0.05, (t - last) / 1000) : 0, s = t / 1000, y = TALL / 2; last = t; if (!w || !line.current) return;
      const f = Math.min(1, (parseFloat(line.current.style.getPropertyValue("--at")) || 0) / 100), x = at(f, w), hover = over.current, now = f * all;
      const beat = Math.exp(-((s % 0.9) * 5)); for (const d of drops) { d.x += (16 + 46 * beat) * d.pace * dt; d.turn += d.spin * dt; if (d.x > w + 6) d.x = -6; } // pushed along by each heartbeat
      g.clearRect(0, 0, w, TALL);
      chapters.forEach((ch, i) => {
        const a = i ? at(ch.start / all, w) + GAP / 2 : 0, b = i < chapters.length - 1 ? at(ch.end / all, w) - GAP / 2 : w, on = hover != null && hover * all >= ch.start && (hover * all < ch.end || i === chapters.length - 1);
        swell[i] += ((on ? 1 : 0) - swell[i]) * Math.min(1, dt * 14); const h = 12 + 6 * swell[i], wide = Math.max(1, b - a);
        g.save(); g.beginPath(); g.roundRect(a, y - h / 2, wide, h, Math.min(h / 2, wide / 2)); g.fillStyle = "#3d0b11"; g.fill(); g.save(); g.clip();
        if (x > a) { const p = g.createLinearGradient(0, y - h / 2, 0, y + h / 2); p.addColorStop(0, "#7d0c13"); p.addColorStop(0.5, "#d11a22"); p.addColorStop(1, "#7d0c13"); g.fillStyle = p; g.fillRect(a, y - h / 2, Math.min(x, b) - a, h); }
        for (const d of drops) if (d.x > a - 6 && d.x < b + 6) drop(g, d, y + d.y * (h / 2 - 3), d.x < x);
        g.restore(); g.strokeStyle = on ? "#ffb3ae" : x > a ? "#ff6d66" : "#8a3038"; g.lineWidth = 1; g.stroke(); g.restore();
      });
      big += ((hover != null || held.current ? 1 : 0) - big) * Math.min(1, dt * 14); cell(g, x, y, 11 + 2.5 * big + beat * 0.8, s);
      let i = chapters.length - 1; while (i > 0 && now < chapters[i].start) i--; if (i !== was) { was = i; [...(names.current?.children ?? [])].forEach((k, j) => k.toggleAttribute("data-here", j === i)); }
    };
    id = requestAnimationFrame(tick); return () => { cancelAnimationFrame(id); see.disconnect(); };
  }, [chapters, all, line]);
  // the names: each sits where its part starts, and short parts push their names apart so they never overlap. If they can't all fit, none are shown
  useLayoutEffect(() => {
    const e = names.current!;
    const lay = () => {
      const kids = [...e.children] as HTMLElement[], wide = kids.map((k) => k.offsetWidth), room = e.clientWidth, x: number[] = [], gap = Math.min(14, (room - wide.reduce((a, b) => a + b, 0)) / Math.max(1, kids.length - 1));
      kids.forEach((_, i) => { x[i] = Math.max(i ? at(chapters[i].start / all, room) : 0, i ? x[i - 1] + wide[i - 1] + gap : 0); });
      for (let i = kids.length - 1, right = room; i >= 0; i--) { x[i] = Math.min(x[i], right - wide[i]); right = x[i] - gap; }
      kids.forEach((k, i) => { k.style.left = `${x[i]}px`; }); e.style.visibility = gap < 8 ? "hidden" : "visible";
    };
    lay(); const see = new ResizeObserver(lay); see.observe(e); for (const k of e.children) see.observe(k); return () => see.disconnect();
  }, [chapters, all]);
  const point = (clientX: number) => {
    const b = cv.current!.getBoundingClientRect(), f = Math.min(1, Math.max(0, (clientX - b.left - R) / (b.width - 2 * R))), ch = chapters.findLast((x) => f * all >= x.start) ?? chapters[0], e = tip.current!; if (!ch) return; over.current = f;
    e.firstElementChild!.textContent = ch.name; e.lastElementChild!.textContent = clock(f * all); e.style.opacity = "1"; const half = e.offsetWidth / 2; e.style.left = `${Math.min(b.width - half, Math.max(half, at(f, b.width)))}px`;
  };
  const away = () => { over.current = null; if (tip.current) tip.current.style.opacity = "0"; };
  // let go anywhere on the page, not only on the slider
  const release = (e: PointerEvent) => { removeEventListener("pointerup", release); removeEventListener("pointercancel", release); held.current = false; line.current?.blur(); if (cv.current && (e.pointerType !== "mouse" || e.target !== line.current)) away(); };
  return (
    <div className="relative min-w-0 flex-1">
      <canvas ref={cv} aria-hidden="true" className="pointer-events-none absolute inset-0 h-12 w-full" />
      <input ref={line} type="range" min={0} max={1} step={0.001} defaultValue={0} aria-label="Place in the film" onChange={(e) => seek(Number(e.target.value))}
        onPointerDown={(e) => { held.current = true; point(e.clientX); addEventListener("pointerup", release); addEventListener("pointercancel", release); }} onPointerMove={(e) => point(e.clientX)} onPointerLeave={() => { if (!held.current) away(); }} className="film relative block w-full" />
      <div ref={tip} aria-hidden="true" className="pointer-events-none absolute bottom-[calc(100%+6px)] left-0 flex -translate-x-1/2 items-baseline gap-2.5 whitespace-nowrap rounded-lg border border-[#8a3038] bg-[#1f0306] px-3.5 py-2 text-[15px] text-white opacity-0 transition-opacity duration-150"><span className="font-semibold" /><span className="text-mute" /></div>
      <div ref={names} className="absolute inset-x-0 top-[calc(50%+14px)] max-lg:hidden">{chapters.map((c) => <button key={c.id} type="button" tabIndex={-1} onClick={() => seek((c.start + 0.01) / all)} className="absolute whitespace-nowrap border-0 bg-transparent p-0 text-[13px] leading-5 text-mute hover:text-white data-here:text-white data-here:underline data-here:decoration-heart data-here:decoration-2 data-here:underline-offset-4">{c.name}</button>)}</div>
    </div>
  );
}
