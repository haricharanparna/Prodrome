// The living pictures behind the sections. Each one exists only while its section is near the screen.
import { useEffect, useRef, type MutableRefObject } from "react";
import { useReducedMotion, type MotionValue } from "motion/react";
import { BufferAttribute, BufferGeometry, Color, DynamicDrawUsage, Euler, GLSL3, InstancedBufferAttribute, InstancedMesh, Matrix4, PerspectiveCamera, Points, Quaternion, RawShaderMaterial, Scene, Vector3, WebGLRenderer } from "three";
import { Blood, CELL_F, CELL_V, noise, redCell } from "./blood";
import { Lens } from "./lens";
import { START_HR, beat } from "./night";
import { sound } from "./sound";

export interface Show { /** How much of it is on the screen, 0 to 1, which sets how loud it is. */ loud?: number; fit(w: number, h: number): void; frame(k: number, dt: number, pointer: { x: number; y: number }): void; dispose(): void }
const clamp = (x: number) => Math.min(1, Math.max(0, x)), ease = (x: number) => x * x * (3 - 2 * x);

/** Runs a picture: made when its section comes near, drawn only while it can be seen, thrown away when it is far. */
export function Picture<T extends Show>({ make, k, className = "", hold, drawn, failed: lost }: { failed?: () => void; make: (c: HTMLCanvasElement, phone: boolean) => T; k: MotionValue<number>; className?: string; hold?: MutableRefObject<T | null>; drawn?: (s: T) => void }) {
  const box = useRef<HTMLDivElement>(null), still = useReducedMotion(), live = useRef({ make, drawn, lost }); live.current = { make, drawn, lost };
  useEffect(() => {
    const el = box.current!; let show: T | null = null, c: HTMLCanvasElement | null = null, id = 0, last = 0, seen = false, failed = false; const pointer = { x: 0, y: 0 }, aim = { x: 0, y: 0 };
    const draw = (dt: number) => { if (!show) return; const r = el.getBoundingClientRect(); show.loud = clamp((Math.min(innerHeight, r.bottom) - Math.max(0, r.top)) / innerHeight); pointer.x += (aim.x - pointer.x) * Math.min(1, dt * 4); pointer.y += (aim.y - pointer.y) * Math.min(1, dt * 4); show.frame(k.get(), dt, pointer); live.current.drawn?.(show); };
    const tick = (t: number) => { id = 0; if (!seen || !show) { last = 0; return; } draw(last ? Math.min(0.05, (t - last) / 1000) : 0); last = t; if (!still) id = requestAnimationFrame(tick); }, go = () => { if (!id) id = requestAnimationFrame(tick); };
    const drop = () => { show?.dispose(); show = null; if (hold) hold.current = null; c?.remove(); c = null; };
    const start = () => { if (show || failed) return; c = document.createElement("canvas"); c.className = "absolute inset-0 h-full w-full"; c.setAttribute("aria-hidden", "true"); el.append(c); try { show = live.current.make(c, innerWidth < 760); show.fit(el.clientWidth, el.clientHeight); if (hold) hold.current = show; go(); } catch { failed = true; drop(); live.current.lost?.(); } };
    const near = new IntersectionObserver(([e]) => { if (e.isIntersecting) start(); else drop(); }, { rootMargin: "90% 0px" }), on = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) go(); });
    near.observe(el); on.observe(el); const size = new ResizeObserver(() => { show?.fit(el.clientWidth, el.clientHeight); go(); }); size.observe(el);
    const move = (e: PointerEvent) => { if (e.pointerType !== "touch" && !still) { aim.x = (e.clientX / innerWidth) * 2 - 1; aim.y = (e.clientY / innerHeight) * 2 - 1; } }; addEventListener("pointermove", move, { passive: true }); const off = k.on("change", go);
    return () => { near.disconnect(); on.disconnect(); size.disconnect(); off(); removeEventListener("pointermove", move); cancelAnimationFrame(id); drop(); };
  }, [k, still, hold]);
  return <div ref={box} aria-hidden="true" className={`absolute inset-0 ${className}`} />;
}

/** A field of cells, one for each few deaths. One in every five loses its colour and sinks out of the light. */
export class FiveCells implements Show {
  loud = 1; private clock = 0; private pulse = 0; private gone = 0;
  private gl: WebGLRenderer; private lens: Lens; private scene = new Scene(); private cam = new PerspectiveCamera(30, 1, 0.1, 60); private cells: InstancedMesh; private tint: InstancedBufferAttribute; private grain = noise(); private w = 1; private h = 1; private across: number; private n: number;
  private each: { x: number; y: number; z: number; a: number; b: number; r: number; s: number; lost: boolean; late: number }[];
  constructor(canvas: HTMLCanvasElement, phone: boolean) {
    this.across = phone ? 5 : 11; this.n = phone ? 40 : 55; let s = 41; const R = () => (s = (s * 16807) % 2147483647) / 2147483647, pick: number[] = []; for (let i = 0; i < this.n; i += 5) pick.push(i + Math.floor(R() * 5));
    this.each = Array.from({ length: this.n }, (_, i) => ({ x: R() - 0.5, y: R() - 0.5, z: R(), a: R() * 6.3, b: R() - 0.5, r: 0.6 + R() * 0.04, s: R(), lost: pick.includes(i), late: R() }));
    this.gl = new WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: "high-performance" }); this.gl.setClearColor(new Color(0.012, 0.0006, 0.0016), 1); this.lens = new Lens(this.gl); this.lens.taps = phone ? 16 : 24;
    const g = redCell(64, 22); this.tint = new InstancedBufferAttribute(new Float32Array(this.n * 3), 3); this.tint.setUsage(DynamicDrawUsage); g.setAttribute("aTint", this.tint);
    this.cells = new InstancedMesh(g, new RawShaderMaterial({ glslVersion: GLSL3, vertexShader: CELL_V, fragmentShader: CELL_F, uniforms: { uClock: { value: 0 }, uLine: { value: 0 }, uHarm: { value: 0 }, uFog: { value: 0.0009 }, uKind: { value: 0 }, uPost: { value: 0.4 }, uSpell: { value: 0 }, uNoise: { value: this.grain }, uGreen: { value: new Color() } } }), this.n); (this.cells.material as RawShaderMaterial).uniforms.uPost.value = 0.51; this.cells.frustumCulled = false; this.scene.add(this.cells);
  }
  fit(w: number, h: number) { const d = Math.min(devicePixelRatio || 1, 1.3); this.w = w; this.h = h; this.gl.setPixelRatio(d); this.gl.setSize(w, h, false); this.lens.fit(w * d, h * d, 2); this.cam.aspect = w / h; this.cam.position.z = 14; this.cam.updateProjectionMatrix(); }
  frame(k: number, dt: number, p: { x: number; y: number }) {
    this.clock += dt; const was = this.pulse; this.pulse = (this.pulse + (dt * START_HR) / 60) % 1; const thump = Math.exp(-(((this.pulse - 0.15) / 0.07) ** 2)) + 0.5 * Math.exp(-(((this.pulse - 0.4) / 0.08) ** 2)), all = clamp((k - 0.3) / 0.42), tall = 2 * 14 * Math.tan((15 * Math.PI) / 180), wide = tall * (this.w / this.h), rows = this.n / this.across, phone = this.across < 6;
    if (dt) { sound.beat(was, this.pulse, 0.15, 0.4, this.loud ** 2 * 0.8); if (this.gone < 0.4 && all >= 0.4) sound.sink(); this.gone = all; }
    const dx = (wide * 1.04) / this.across, dy = (tall * (phone ? 0.6 : 0.68)) / rows, size = Math.min(dx, dy * 1.35) * 0.47;
    this.each.forEach((c, i) => { const come = ease(clamp(k * 7 + 0.7 - c.late * 0.5)), lost = c.lost ? ease(clamp((all - c.late * 0.45) / 0.55)) : 0, col = i % this.across, row = Math.floor(i / this.across), z = (c.z - 0.5) * 3.4 - lost * 1.6;
      P.set((col + 0.5 - this.across / 2 + (row % 2 ? 0.22 : -0.22)) * dx + c.x * dx * 0.24 - p.x * 0.25 * (1 + z * 0.2), tall * 0.5 - dy * (row + 0.62) + c.y * dy * 0.24 - lost * dy * 0.42 + p.y * 0.18 + Math.sin(this.clock * 0.7 + c.a) * 0.05 - (1 - come) * 1.5, z);
      E.set(0.95 + c.b * 1.1 + lost * 0.7 + Math.sin(this.clock * 0.45 + c.a) * 0.13, 0, c.a * 0.22 - 0.7 + Math.cos(this.clock * 0.4 + c.a) * 0.1 + lost * 0.6); Q.setFromEuler(E); this.cells.setMatrixAt(i, M.compose(P, Q, S.setScalar(size * come * (1 + 0.06 * thump * (1 - lost)) * (1 - 0.14 * lost))));
      this.tint.setXYZ(i, (0.72 + c.s * 0.12) * (1 - lost) + 0.075 * lost, 0.04 * (1 - lost) + 0.05 * lost, 0.05 * (1 - lost) + 0.058 * lost); });
    this.tint.needsUpdate = this.cells.instanceMatrix.needsUpdate = true; const l = this.lens; l.at = 13.4; l.soft = 1; l.fx = 0.8; l.light = 0; l.shoot(this.scene, this.cam);
  }
  dispose() { this.cells.geometry.dispose(); (this.cells.material as RawShaderMaterial).dispose(); this.grain.dispose(); this.lens.dispose(); this.gl.dispose(); this.gl.forceContextLoss(); }
}
const P = new Vector3(), S = new Vector3(), Q = new Quaternion(), E = new Euler(), M = new Matrix4();

/** For each word: the dark side of a pearl, its bright side, and the far ones. They match the colours of SETS in Home.tsx. */
const PEARLS = [["#6d0d14", "#ffe9e2", "#2a0509"], ["#9e2b2d", "#ffede6", "#bd1a22"], ["#5d060c", "#ff4a44", "#e2b9b2"], ["#a50d14", "#ffffff", "#e0474a"], ["#6d0d14", "#ffe9e2", "#2a0509"]];
/** Thousands of points that become five shapes, one for each thing Prodrome does. */
export class Morph implements Show {
  loud = 1;
  private gl: WebGLRenderer; private scene = new Scene(); private cam = new PerspectiveCamera(32, 1, 0.1, 100); private pts: Points; private w = 1; private h = 1; private u = { uS: { value: 0 }, uT: { value: 0 }, uDpr: { value: 1 }, uBeat: { value: 0 }, uFar: { value: 1 }, uDark: { value: new Color() }, uLight: { value: new Color() }, uAway: { value: new Color() } };
  constructor(canvas: HTMLCanvasElement, phone: boolean) {
    this.gl = new WebGLRenderer({ canvas, antialias: false, alpha: true }); const n = phone ? 2400 : 3900, g = new BufferGeometry(), R = (() => { let s = 7; return () => (s = (s * 16807) % 2147483647) / 2147483647; })(), ball = () => { const z = R() * 2 - 1, a = R() * 6.2832, q = Math.sqrt(1 - z * z); return [q * Math.cos(a), z, q * Math.sin(a)]; };
    const put = (name: string, f: (i: number) => number[]) => { const a = new Float32Array(n * 3); for (let i = 0; i < n; i++) a.set(f(i), i * 3); g.setAttribute(name, new BufferAttribute(a, 3)); };
    put("position", (i) => { const r = 0.12 + 3 * Math.sqrt(i / n), a = i * 2.39996; return [r * Math.cos(a), 0, r * Math.sin(a)]; });   // listen: ripples spreading out
    put("aB", () => { const x = (R() * 2 - 1) * 3.4, tight = 1 / (1 + Math.exp((x + 0.6) * 2.2)); return [x, 0.35 * Math.sin(x * 2.1) + (R() + R() - 1) * (0.2 + 1.5 * tight), (R() * 2 - 1) * (0.55 + tight * 0.9)]; });   // learn: scatter settling into one steady band
    put("aC", (i) => { const c = i % 3, j = Math.floor(i / 3), m = n / 3, y = 1 - (2 * (j + 0.5)) / m, q = Math.sqrt(1 - y * y), t = j * 2.39996, a = (c / 3) * 6.2832 + 0.52, r = 1.12; return [q * Math.cos(t) * r + Math.cos(a) * 1.02, y * r + Math.sin(a) * 1.02, q * Math.sin(t) * r]; });   // compare: three round clouds that overlap
    const ridge: [number, number][] = [], far = [0]; for (let i = 0; i <= 900; i++) { const u = (i / 900) * 3; ridge.push([(u / 3) * 6.6 - 3.3, beat(u % 1) * 2.1 - 0.5]); if (i) far.push(far[i - 1] + Math.hypot(ridge[i][0] - ridge[i - 1][0], ridge[i][1] - ridge[i - 1][1])); } const rows = 7, each = Math.ceil(n / rows);
    put("aD", (i) => { const want = ((i % each) / (each - 1)) * far[900]; let a = 0, b = 900; while (b - a > 1) { const m = (a + b) >> 1; if (far[m] < want) a = m; else b = m; } const f = (want - far[a]) / (far[b] - far[a] || 1); return [ridge[a][0] + (ridge[b][0] - ridge[a][0]) * f, ridge[a][1] + (ridge[b][1] - ridge[a][1]) * f, Math.floor(i / each) * 0.27 - 0.81]; });   // warn: a ridge of heartbeats
    const mark = question(); put("aE", (i) => { const [x, y] = mark[Math.floor((i / n) * mark.length)]; return [x + R() * 0.03, y + R() * 0.03, (R() * 2 - 1) * 0.38]; });                                       // ask: a question
    const r = new Float32Array(n); for (let i = 0; i < n; i++) r[i] = R(); g.setAttribute("aR", new BufferAttribute(r, 1));
    this.pts = new Points(g, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: MORPH_V, fragmentShader: MORPH_F, transparent: true })); this.pts.frustumCulled = false; this.scene.add(this.pts);
  }
  fit(w: number, h: number) { const d = Math.min(devicePixelRatio || 1, 1.75); this.w = w; this.h = h; this.gl.setPixelRatio(d); this.gl.setSize(w, h, false); this.u.uDpr.value = d * Math.min(1.25, Math.max(0.8, h / 800)); this.cam.aspect = w / h; }
  frame(k: number, dt: number, p: { x: number; y: number }) {
    const x = clamp(k) * 5 - 0.5, i = Math.floor(x), f = x - i; this.u.uS.value = Math.min(4, Math.max(0, i + ease(clamp((f - 0.34) / 0.34)))); const was = (this.u.uT.value * 1.15) % 1; this.u.uT.value += dt; const b = (this.u.uT.value * 1.15) % 1; if (dt) sound.beat(was, b, 0.15, 0.42, this.loud * Math.max(0, 1 - 2 * Math.abs(this.u.uS.value - 3)) * 0.9); this.u.uBeat.value = Math.exp(-(((b - 0.15) / 0.08) ** 2));
    { const c = Math.min(4, Math.floor(clamp(k) * 5)); (["uDark", "uLight", "uAway"] as const).forEach((n, j) => this.u[n].value.setStyle(PEARLS[c][j], "")); }
    const wide = this.w > this.h * 1.1, far = wide ? 10.9 : 8.4 / Math.min(1, this.cam.aspect * 1.12); this.u.uFar.value = far / 10.9; this.cam.position.set(0, 0, far); this.cam.updateProjectionMatrix(); this.cam.projectionMatrix.elements[8] -= wide ? 0.3 : 0; this.cam.projectionMatrix.elements[9] -= wide ? 0.16 : 0.3; const s = this.u.uS.value, tilt = 0.62 * Math.max(0, 1 - s) + 0.16 * Math.max(0, 1 - Math.abs(s - 1)) + 0.28 * Math.max(0, 1 - Math.abs(s - 3));
    this.pts.rotation.set(tilt + p.y * 0.12, Math.sin(this.u.uT.value * 0.35) * 0.3 + p.x * 0.25 - 0.1, 0); this.gl.render(this.scene, this.cam);
  }
  dispose() { this.pts.geometry.dispose(); this.gl.dispose(); this.gl.forceContextLoss(); }
}
/** Points inside a question mark, in the page's own headline font. */
function question() { const c = document.createElement("canvas"); c.width = c.height = 220; const g = c.getContext("2d", { willReadFrequently: true })!; g.font = '800 210px "Archivo", Arial'; g.textAlign = "center"; g.fillText("?", 110, 185); const d = g.getImageData(0, 0, 220, 220).data, out: [number, number][] = []; for (let y = 0; y < 220; y += 2) for (let x = 0; x < 220; x += 2) if (d[(y * 220 + x) * 4 + 3] > 128) out.push([(x - 110) / 42, (112 - y) / 42]); return out.length ? out : [[0, 0] as [number, number]]; }
const MORPH_V = `precision highp float; in vec3 position, aB, aC, aD, aE; in float aR; uniform mat4 modelViewMatrix, projectionMatrix; uniform float uS, uT, uDpr, uBeat, uFar; out float vA;
void main(){ float i = floor(min(uS, 3.999)), f = uS - i, k = smoothstep(aR * .35, .65 + aR * .35, f); vec3 a = position; float r = length(a.xz); a.y += .16 * sin(r * 5. - uT * 3.6) * (1. - r * .22);
  vec3 b = aB; b.y += .05 * sin(b.x * 2. + uT * 1.4 + aR * 6.); vec3 c = aC * (1. + .02 * sin(uT * 1.6 + aR * 6.)), d = aD; d.y *= 1. + .16 * uBeat; vec3 e = aE;
  vec3 from = i < .5 ? a : i < 1.5 ? b : i < 2.5 ? c : d, to = i < .5 ? b : i < 1.5 ? c : i < 2.5 ? d : e; vec3 p = mix(from, to, k); float go = sin(k * 3.14159); p += go * .55 * vec3(sin(aR * 40. + p.y * 2.), cos(aR * 57. + p.x * 2.), sin(aR * 91.)); p += .012 * vec3(sin(uT + aR * 90.), cos(uT * 1.2 + aR * 70.), 0.);
  vec4 v = modelViewMatrix * vec4(p, 1.); gl_Position = projectionMatrix * v; float near = clamp((-v.z / uFar - 6.) / 8., 0., 1.); vA = mix(1., .28, near) * (.45 + .55 * aR); gl_PointSize = uDpr * (1.5 + .9 * aR) * 34. * uFar / -v.z + .6; }`;
const MORPH_F = "precision highp float; in float vA; uniform vec3 uDark, uLight, uAway; out vec4 o; void main(){ vec2 q = gl_PointCoord * 2. - 1.; float d = dot(q, q); if (d > 1.) discard; vec3 n = vec3(q.x, -q.y, sqrt(1. - d)); float l = clamp(dot(n, normalize(vec3(-.45, .8, .6))) * .6 + .4, 0., 1.), s = pow(clamp(dot(n, normalize(vec3(-.3, .55, .85))), 0., 1.), 30.), rim = pow(1. - n.z, 2.) * clamp(-n.y, 0., 1.); vec3 c = mix(uDark, uLight, l) + s * .25 + rim * vec3(.35, .02, .03); o = vec4(mix(uAway, c, smoothstep(.1, .75, vA)), 1. - smoothstep(.84, 1., d)); }";

/** The bloodstream once more, calm, behind the last words. */
export class Stream implements Show {
  loud = 1; private b: Blood; constructor(c: HTMLCanvasElement, phone: boolean) { this.b = new Blood(c, phone); }
  fit(w: number, h: number) { this.b.fit(w, h); } frame(_k: number, dt: number, p: { x: number; y: number }) { this.b.loud = this.loud ** 2 * 0.6; this.b.frame(0.25, 1, dt || 0.016, p); } dispose() { this.b.dispose(); }
}
