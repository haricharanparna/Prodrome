// The opening: one red blood cell in the heart, out through the valve, along the bloodstream and through an infection. Then the cells spell the name, and become the first heartbeat line.
// frame() depends on the scroll position and a clock, so scrolling back plays the journey backwards.
import { DataTexture, LinearMipmapLinearFilter, Data3DTexture, DataUtils, HalfFloatType, LinearFilter, RedFormat, RepeatWrapping, BackSide, BufferAttribute, BufferGeometry, CanvasTexture, CapsuleGeometry, DoubleSide, PlaneGeometry, Points, Color, CylinderGeometry, DynamicDrawUsage, Euler, GLSL3, IcosahedronGeometry, InstancedBufferAttribute, InstancedMesh, LatheGeometry, Matrix4, Mesh, PerspectiveCamera, Quaternion, RawShaderMaterial, Scene, Vector2, Vector3, WebGLRenderer } from "three";
import { Lens, NIGHT as DEEP_RED } from "./lens";
import { START_HR, beat, heartbeat } from "./night";
import { sound } from "./sound";

const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a: number, b: number, k: number) => a + (b - a) * k, ease = (x: number) => x * x * (3 - 2 * x);
const span = (q: number, a: number, b: number) => ease(clamp((q - a) / (b - a)));
/** What happens when, as a share of the opening's scroll. */
export const WHEN = { swept: [0.03, 0.15], valve: [0.07, 0.24], germs: [0.26, 0.36], fight: [0.42, 0.52], harm: [0.57, 0.66], word: [0.7, 0.81], line: [0.875, 0.965], hand: [0.965, 0.997] } as const;

/** Just before the name: 1 when everything has gone dark. */
export const dark = (q: number) => span(q, 0.645, 0.668) * (1 - span(q, 0.7, 0.722));
const LONG = 70, DEEP = 11;                                               // how much of the vessel exists at once, and how far away the finished line is
/** The same numbers every visit. */
function dice(seed: number) { let s = seed; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

/** The real outline of a red cell (Evans and Fung 1972), as wide as 1 from the middle. */
export function redCell(round: number, fine: number) {
  const pts: Vector2[] = [], half = (x: number) => 2 * Math.sqrt(Math.max(0, 1 - x * x)) * (0.0518 + 0.50065 * x * x - 0.2807 * x ** 4);
  for (let i = 0; i <= fine * 2; i++) { const a = (i / (fine * 2)) * Math.PI, x = Math.sin(a); pts.push(new Vector2(Math.max(x, 1e-4), (a < Math.PI / 2 ? -1 : 1) * half(x))); }
  return new LatheGeometry(pts, round);
}

type Drop = { a: number; r: number; z: number; size: number; tilt: Quaternion; axis: Vector3; spin: number; late: number; hit?: number; at?: Vector3 };
export class Blood {
  private gl: WebGLRenderer; private scene = new Scene(); private cam = new PerspectiveCamera(50, 1, 0.05, 90);
  private lens: Lens; private valve: Mesh; private sign: Mesh; private dust: Points; private word: { x: number; y: number }[] = []; private dot = 4; private best = 2; private slow = 0; private count = 0;
  private hero: InstancedMesh; private reds: InstancedMesh; private germs: InstancedMesh; private whites: InstancedMesh; private wall: Mesh;
  private drops: Drop[]; private rods: Drop[]; private guards: Drop[]; private route: { x: number; y: number }[] = [];
  private w = 1; private h = 1; private flow = 0; private pulse = 0; /** The flash and jolt of a big moment, dying away. */ private shock = 0; private last = 0; /** How loud its heartbeat is, 0 to 1. */ loud = 1; private tip = { x: 0, y: 0 }; private finger = { x: 0, y: 0, on: 0 }; private waves: { x: number; y: number; t: number }[] = []; /** How far the first cell has been held, 0 to 1. */ hold = 0; private ill = 0;
  private u = { uClock: { value: 0 }, uLine: { value: 0 }, uHarm: { value: 0 }, uBeat: { value: 0 }, uFog: { value: 0.0012 }, uGreen: { value: new Color().setStyle("#ff4d52", "") }, uWall: { value: new Vector2() }, uPost: { value: 1 }, uOpen: { value: 0 }, uShow: { value: 0 }, uSign: { value: 0 }, uTip: { value: new Vector2() }, uName: { value: null as CanvasTexture | null }, uDpr: { value: 1 }, uSpell: { value: 0 }, uNoise: { value: noise() }, uTile: { value: null as DataTexture | null } };

  constructor(readonly canvas: HTMLCanvasElement, phone: boolean) {
    this.gl = new WebGLRenderer({ canvas, antialias: false, alpha: true, powerPreference: "high-performance" }); this.gl.setClearColor(DEEP_RED, 1); this.lens = new Lens(this.gl); const info = this.gl.getContext().getExtension("WEBGL_debug_renderer_info"), card = info ? String(this.gl.getContext().getParameter(info.UNMASKED_RENDERER_WEBGL)) : ""; this.best = !phone && /NVIDIA|Radeon RX|Apple M/.test(card) ? 2 : 1; /* it steps down by itself on a slow computer */ this.u.uTile.value = lining(this.gl);
    const rnd = dice(17), turn = () => new Quaternion().setFromEuler(new Euler(rnd() * 6.3, rnd() * 6.3, rnd() * 6.3));
    const make = (n: number, near: number, wide: number, size: () => number): Drop[] => Array.from({ length: n }, () => ({ a: rnd() * Math.PI * 2, r: near + (wide - near) * Math.sqrt(rnd()), z: rnd() * LONG, size: size(), tilt: turn(), axis: new Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).normalize(), spin: 0.15 + rnd() * 0.5, late: rnd() }));
    this.drops = make(phone ? 620 : 1300, 1.5, 6.2, () => 0.52 + rnd() * 0.2); this.rods = make(phone ? 26 : 44, 1.1, 4.4, () => 0.27 + rnd() * 0.12); this.guards = make(phone ? 6 : 9, 2.4, 4.4, () => 1 + rnd() * 0.35);
    this.hero = this.many(redCell(160, 56), 1, () => new Color(0.80058, 0.044457, 0.05), 0); /* these two set how a cell is bent: this one is the even, textbook shape */ this.reds = this.many(redCell(phone ? 26 : 36, 9), this.drops.length, () => new Color(0.6 + rnd() * 0.24, 0.03 + rnd() * 0.03, 0.045), 0);
    this.germs = this.many(new CapsuleGeometry(0.42, 1.5, 6, 14), this.rods.length, () => new Color(0.8 + rnd() * 0.12, 0.7 + rnd() * 0.08, 0.16), 1); this.whites = this.many(new IcosahedronGeometry(1, phone ? 12 : 22), this.guards.length, () => new Color(0.8, 0.78, 0.74), 2);
    this.wall = new Mesh(new CylinderGeometry(7.6, 7.6, LONG, 72, 60, true).rotateX(Math.PI / 2).translate(0, 0, -LONG / 2 + 4), new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: WALL_V, fragmentShader: WALL_F, side: BackSide }));
    this.wall.frustumCulled = false; this.scene.add(this.wall);
    // the valve at the way out of the heart: three thin leaflets that meet in the middle, and fold back to the wall when it opens
    const nu = 56, nv = 28, at: number[] = [], ix: number[] = []; for (let l = 0; l < 3; l++) for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) { at.push((i / nu) * 2 - 1, j / nv, l); if (i < nu && j < nv) { const a = l * (nu + 1) * (nv + 1) + j * (nu + 1) + i, b = a + nu + 1; ix.push(a, a + 1, b, b, a + 1, b + 1); } }
    const leaf = new BufferGeometry(); leaf.setAttribute("position", new BufferAttribute(new Float32Array(at), 3)); leaf.setIndex(ix); this.valve = new Mesh(leaf, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: VALVE_V, fragmentShader: VALVE_F, side: DoubleSide })); this.valve.frustumCulled = false; this.scene.add(this.valve); this.hero.renderOrder = -2; this.valve.renderOrder = -1; this.wall.renderOrder = 1; // nearest first, so what they hide is not drawn
    // the name, standing behind the first cell
    this.sign = new Mesh(new PlaneGeometry(1, 1), new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: SIGN_V, fragmentShader: SIGN_F, transparent: true })); this.sign.frustumCulled = false; this.sign.renderOrder = 3; this.scene.add(this.sign);
    // specks drifting in the plasma
    const specks = new Float32Array((phone ? 260 : 620) * 3); for (let i = 0; i < specks.length; i += 3) { const a = rnd() * 6.3, d = 0.5 + rnd() * 6; specks[i] = Math.cos(a) * d; specks[i + 1] = Math.sin(a) * d; specks[i + 2] = rnd() * 34; } const sg = new BufferGeometry(); sg.setAttribute("position", new BufferAttribute(specks, 3)); this.dust = new Points(sg, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: DUST_V, fragmentShader: DUST_F, transparent: true, depthWrite: false })); this.dust.frustumCulled = false; this.dust.renderOrder = 2; this.scene.add(this.dust);
  }
  /** kind: 0 red cell, 1 germ, 2 white cell. */
  private many(g: BufferGeometry, n: number, tint: () => Color, kind: number) {
    const c = new Float32Array(n * 3); for (let i = 0; i < n; i++) tint().toArray(c, i * 3); g.setAttribute("aTint", new InstancedBufferAttribute(c, 3));
    const m = new InstancedMesh(g, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: { ...this.u, uKind: { value: kind } }, vertexShader: CELL_V, fragmentShader: CELL_F }), n); m.instanceMatrix.setUsage(DynamicDrawUsage); m.frustumCulled = false; this.scene.add(m); return m;
  }

  fit(w: number, h: number) {
    this.w = w; this.h = h; const d = Math.min(devicePixelRatio || 1, [1, 1.15, 1.6][this.best]); this.gl.setPixelRatio(d); this.gl.setSize(w, h, false); this.lens.fit(w * d, h * d, [0, 2, 4][this.best]); this.lens.taps = [14, 24, 40][this.best]; this.u.uDpr.value = d * h; this.gl.domElement.dataset.quality = String(this.best); this.cam.aspect = w / h; this.cam.updateProjectionMatrix();
    this.spell();
    // places along the heartbeat line, evenly spaced along the line itself so its steep parts have no gaps
    const b = heartbeat(w, h, 0), line = Array.from({ length: Math.ceil(w) + 13 }, (_, i) => ({ x: i - 6, y: b.mid - b.amp * beat((((i - 6) / b.pace) % 1 + 1) % 1) })), far = [0]; for (let i = 1; i < line.length; i++) far.push(far[i - 1] + Math.hypot(line[i].x - line[i - 1].x, line[i].y - line[i - 1].y));
    const n = this.drops.length; let j = 0; this.route = Array.from({ length: n }, (_, i) => { const at = (i / (n - 1)) * far[far.length - 1]; while (j < far.length - 2 && far[j + 1] < at) j++; const k = (at - far[j]) / (far[j + 1] - far[j] || 1); return { x: mix(line[j].x, line[j + 1].x, k), y: mix(line[j].y, line[j + 1].y, k) }; });
  }

  /** The name: as a sign for the first screen, and as a place for every cell at the end. */
  private spell() {
    const phone = this.w < 760, write = (c: HTMLCanvasElement, rows: string[], px: number) => { const g = c.getContext("2d", { willReadFrequently: true })!; try { (g as unknown as { fontStretch: string }).fontStretch = "expanded"; } catch { /* the normal width will do */ } g.clearRect(0, 0, c.width, c.height); g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "alphabetic"; let size = px; const face = () => { g.font = `800 ${size}px "Archivo", "Arial Black", Arial`; }; face(); const wide = Math.max(...rows.map((t) => g.measureText(t).width)); size *= (c.width * 0.98) / wide; face(); rows.forEach((t, i) => g.fillText(t, c.width / 2, (c.height * (i + 0.5)) / rows.length + size * 0.36)); return g; };
    const c = document.createElement("canvas"); c.width = 2048; c.height = 400; write(c, ["Prodrome"], 300); this.u.uName.value?.dispose(); this.u.uName.value = new CanvasTexture(c); this.u.uName.value.anisotropy = 4;
    const rows = phone ? ["PRO", "DROME"] : ["PRODROME"], W = Math.round(this.w * (phone ? 0.86 : 0.84)), H = Math.round(W * (phone ? 0.5 : 0.16)), k = document.createElement("canvas"); k.width = W; k.height = H; const bits = write(k, rows, 100).getImageData(0, 0, W, H).data, x0 = (this.w - W) / 2, y0 = this.h * (phone ? 0.4 : 0.45) - H / 2;
    for (this.dot = 3; this.dot < 40; this.dot += 0.25) { const s = this.dot, out: { x: number; y: number }[] = []; for (let j = 0, y = s / 2; y < H; j++, y += s * 0.87) for (let x = s / 2 + (j % 2) * s * 0.5; x < W; x += s) if (bits[(Math.floor(y) * W + Math.floor(x)) * 4 + 3] > 120) out.push({ x: x0 + x, y: y0 + y }); if (out.length <= this.drops.length) { this.word = out; break; } }
    // shuffled, always the same way, so neighbours come from different places
    const rnd = dice(5); for (let i = this.word.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [this.word[i], this.word[j]] = [this.word[j], this.word[i]]; }
  }
  /** Where the name is ready to be read again, once its font has arrived. */
  type() { this.spell(); }

  /** q: 0 to 1 through the opening. wake: 0 to 1 as the first cell appears. dt: seconds since the last picture. */
  frame(q: number, wake: number, dt: number, pointer: { x: number; y: number; on?: number }) {
    if (dt) { this.count++; this.slow += (dt - this.slow) * 0.06; if (this.count > 40 && this.slow > 0.021 && this.best > 0) { this.best--; this.count = 0; this.slow = 0; this.fit(this.w, this.h); } }
    const swept = span(q, ...WHEN.swept), through = clamp((q - WHEN.valve[0]) / (WHEN.valve[1] - WHEN.valve[0])), named = clamp((q - WHEN.word[0]) / (WHEN.word[1] - WHEN.word[0])), ill = span(q, ...WHEN.germs), fight = span(q, ...WHEN.fight), harm = span(q, ...WHEN.harm), join = clamp((q - WHEN.line[0]) / (WHEN.line[1] - WHEN.line[0])), calm = span(named, 0, 0.35), empty = 1 - span(named, 0, 0.5);
    const hush = dark(q); if (dt) this.shock = q > this.last ? Math.max(this.shock * Math.exp(-dt * 2.1), this.last < 0.15 && q >= 0.15 ? 0.7 : 0, this.last < WHEN.word[1] - 0.01 && q >= WHEN.word[1] - 0.01 ? 1 : 0) : this.shock * Math.exp(-dt * 2.1); this.last = q; const jar = this.shock * this.shock;
    // the heart speeds up as the body fights, then settles back to where the patient's night begins
    const was = this.pulse; this.pulse = (this.pulse + (dt * START_HR * mix(1, 1.75, (0.4 * fight + 0.6 * harm) * (1 - calm)) * (1 + 1.5 * this.hold) * (1 - 0.35 * hush)) / 60) % 1; const f = this.pulse, thump = Math.exp(-(((f - 0.12) / 0.07) ** 2)) + 0.55 * Math.exp(-(((f - 0.36) / 0.08) ** 2));
    if (dt) { sound.beat(was, f, 0.12, 0.36, this.loud * wake * (0.75 + 0.25 * harm + 0.3 * hush)); sound.flow(this.loud * swept * (1 - calm) * (0.45 + 0.55 * Math.min(1, thump)) * (1 - hush)); sound.dread(this.loud * Math.max(0.35 * ill, harm) * (1 - calm) * (1 - hush)); }
    const pull = this.hold * (1 - swept); this.ill = ill * (1 - calm); if (dt && pull > 0) sound.hold(pull); this.finger.x += (pointer.x - this.finger.x) * Math.min(1, dt * 14); this.finger.y += (pointer.y - this.finger.y) * Math.min(1, dt * 14); this.finger.on += ((pointer.on ?? 0) - this.finger.on) * Math.min(1, dt * 6);
    this.flow += dt * pull * pull * 26; this.flow += dt * (0.7 + 3.4 * thump) * mix(1, 0.45, harm); this.u.uClock.value += dt; this.u.uBeat.value = thump; this.u.uHarm.value = harm * (1 - calm); this.tip.x += (pointer.x - this.tip.x) * Math.min(1, dt * 5); this.tip.y += (pointer.y - this.tip.y) * Math.min(1, dt * 5);
    const fov = 50 + 16 * Math.sin(Math.PI * clamp((q - 0.05) / 0.19)) + 5 * pull * pull; if (Math.abs(fov - this.cam.fov) > 0.01) { this.cam.fov = fov; this.cam.updateProjectionMatrix(); }
    const slim = clamp(this.cam.aspect / 1.1, 0.5, 1), sway = 1 - span(named, 0.3, 1); const rock = (0.05 * harm * thump * (1 - calm) + 0.16 * jar), clock = this.u.uClock.value; this.cam.position.set(this.tip.x * 0.35 * sway + rock * Math.sin(clock * 47), -this.tip.y * 0.25 * sway + rock * Math.cos(clock * 41), 0); this.cam.rotation.set(0, 0, (Math.sin(q * 9) * 0.16 * swept + Math.sin(this.u.uClock.value * 0.31) * 0.02) * (1 - calm)); this.cam.updateMatrixWorld();

    // the first cell: it beats, turns toward the pointer, and is carried away down the vessel
    const size = slim * 0.76 * (0.72 + 0.28 * ease(wake)) * (1 + (0.045 + 0.05 * pull) * thump - 0.2 * pull * pull); const jolt = pull * pull * 0.035; P.set(this.cam.position.x * (1 - swept) + swept * swept * 1.6 + jolt * Math.sin(this.u.uClock.value * 57), this.cam.position.y * (1 - swept) + jolt * Math.cos(this.u.uClock.value * 49) - swept * 0.5 + Math.sin(this.u.uClock.value * 0.7) * 0.015, mix(-3.3, -46, swept * swept)); E.set(0.86 + this.tip.y * 0.32 + swept * 3.2, swept * 2, -0.34 - this.tip.x * 0.38 + (1 - ease(wake)) * 1.1); Q.setFromEuler(E);
    this.hero.setMatrixAt(0, M.compose(P, Q, S.setScalar(swept > 0.995 ? 0 : size))); this.hero.instanceMatrix.needsUpdate = true; this.lens.close = swept;

    const run = this.flow + swept * 9 + q * 46, here = Math.max(clamp((swept - 0.12) / 0.5), 0.9 * ease(clamp((pull - 0.12) / 0.88))), tall = 2 * DEEP * Math.tan((this.cam.fov * Math.PI) / 360), px = tall / this.h, thick = (this.w < 760 ? 2.1 : 2.7) * px;
    // where the finger points, and every push still spreading, as slopes from the eye
    const ty = Math.tan((this.cam.fov * Math.PI) / 360), tx = ty * this.cam.aspect, fx = this.finger.x * tx, fy = -this.finger.y * ty, few = 0.85 * ease(clamp(wake * 1.4 - 0.4)), on = this.finger.on * (1 - 0.6 * join) * Math.max(here, few), now = this.u.uClock.value; this.waves = this.waves.filter((v) => now - v.t < 1.6);
    const shove = () => { const z = -P.z; if (z < 0.8) return; let x = P.x / z, y = P.y / z; if (on > 0.02) { const dx = x - fx, dy = y - fy, l = Math.hypot(dx, dy) || 1, k = 1 - l / 0.3; if (k > 0) { x += (dx / l) * k * k * 0.2 * on; y += (dy / l) * k * k * 0.2 * on; } } for (const v of this.waves) { const dx = x - v.x, dy = y - v.y, l = Math.hypot(dx, dy) || 1, age = now - v.t, k = Math.exp(-(((l - age * 0.95) / 0.15) ** 2)) * Math.exp(-age * 2.1) * 0.3; x += (dx / l) * k; y += (dy / l) * k; } P.x = x * z; P.y = y * z; };
    this.drops.forEach((d, i) => {
      const z = 3 - ((((d.z - run * (0.86 + d.late * 0.28)) % LONG) + LONG) % LONG), near = 1 - 0.2 * harm, shake = harm * (1 - calm) * 0.08 * Math.sin(this.u.uClock.value * 21 + i); P.set(Math.cos(d.a) * d.r * near + shake, Math.sin(d.a) * d.r * near - shake, z); if (named <= 0) shove();
      Q.setFromAxisAngle(d.axis, this.u.uClock.value * d.spin + run * 0.1).multiply(d.tilt); let s = d.size * here * (1 + harm * 0.18) * clamp((z + LONG - 3) / 8);
      if (i >= MOST) s = 0; else if (here < 1 && d.late < 0.2) s = Math.max(s, d.size * few * clamp((-z - 2.5) / 3) * clamp((z + LONG - 3) / 8));
      if (named > 0) {
        const at = this.word[i % this.word.length], spare = i >= this.word.length, k = ease(clamp((named - (at.x / this.w) * 0.34 - d.late * 0.16) / 0.5)), turn = Math.sin(k * Math.PI);
        T.set((at.x - this.w / 2) * px + turn * (d.late - 0.5) * 5, (this.h / 2 - at.y) * px + turn * Math.sin(d.a) * 3.2, -DEEP + turn * 3); P.lerp(T, k); Q.slerp(E2.setFromEuler(E.set(Math.PI / 2 + 0.28 * Math.sin(now * 1.3 + at.x * 0.012), 0, 0.28 * Math.cos(now * 1.1 + at.y * 0.02))), k); s = mix(s, spare ? 0 : this.dot * px * 0.56 * (1 + 0.16 * thump * Math.max(0, Math.cos(at.x * 0.006))), k); if (join < 1) { shove(); }
        if (join > 0) { const r = this.route[i], l = ease(clamp((join - (r.x / this.w) * 0.42 - d.late * 0.1) / 0.46)), up = Math.sin(l * Math.PI) * (d.late - 0.5) * 2.4; T.set((r.x - this.w / 2) * px, (this.h / 2 - r.y) * px + up, -DEEP); P.lerp(T, l); Q.slerp(FLAT, l); s = mix(s, thick, Math.pow(l, 0.7)); }
      }
      this.reds.setMatrixAt(i, M.compose(P, Q, S.setScalar(s)));
    });
    this.reds.instanceMatrix.needsUpdate = true; this.u.uLine.value = join; this.u.uSpell.value = span(named, 0.45, 1);
    const gone = 1 - span(named, 0, 0.3);
    this.rods.forEach((d, i) => { const z = 1 - ((((d.z - run * 0.62) % LONG) + LONG) % LONG), on = ease(clamp(ill * 1.7 - d.late * 0.7)) * gone, w = Math.sin(now * 2.2 + i) * 0.2; P.set(Math.cos(d.a) * d.r + w, Math.sin(d.a) * d.r, z); d.at = z < -1.5 && on > 0.4 ? (d.at ?? new Vector3()).copy(P) : undefined; const age = now - (d.hit ?? -99), burst = age < 0.3 ? (1 - age / 0.3) * (1 + 5 * age) : clamp((age - 7) / 2); Q.setFromAxisAngle(d.axis, this.u.uClock.value * d.spin * 2.4).multiply(d.tilt); this.germs.setMatrixAt(i, M.compose(P, Q, S.setScalar(d.size * on * burst))); });
    this.guards.forEach((d, i) => { const z = 1 - ((((d.z - run * 0.5) % LONG) + LONG) % LONG), on = ease(clamp(fight * 1.6 - d.late * 0.6)) * gone; P.set(Math.cos(d.a) * d.r, Math.sin(d.a) * d.r, z); const lean = 0.5 * this.finger.on * clamp((-z - 4) / 5) * clamp((24 + z) / 10) * (1 - harm); P.x += (fx * -z - P.x) * lean * (0.5 + 0.5 * d.late); P.y += (fy * -z - P.y) * lean * (0.5 + 0.5 * d.late); Q.setFromAxisAngle(d.axis, now * d.spin * 0.5 + i); this.whites.setMatrixAt(i, M.compose(P, Q, S.setScalar(d.size * on))); });
    this.germs.instanceMatrix.needsUpdate = this.whites.instanceMatrix.needsUpdate = true;
    // the heart around it, the valve ahead, and the light beyond
    const lit = Math.max(0.42 * wake, clamp(swept * 2), 0.9 * pull) * empty; this.wall.visible = lit > 0.004; this.u.uWall.value.set(run, lit); this.u.uShow.value = lit;
    this.valve.position.z = mix(-15, 9, Math.pow(through, 1.35)); this.valve.visible = through < 1 && lit > 0.004; this.u.uOpen.value = clamp(Math.max(ease(clamp(through / 0.42)), 0.42 * thump * (0.35 + 0.65 * pull) + 0.03, 0.5 * pull * pull));
    const name = ease(clamp((wake - 0.25) / 0.6)) * (1 - span(q, 0.02, 0.09)) * (1 - 0.92 * span(pull, 0.2, 0.9)), signW = 2 * 4.5 * ty * this.cam.aspect * 0.93, low = this.w < 760 ? 1.08 : 0; this.sign.visible = name > 0.004; this.sign.position.set(0, low, -4.5); this.sign.scale.set(signW, (signW * 400) / 2048, 1); this.u.uTip.value.set(fx * 4.5 * this.finger.on, fy * 4.5); this.u.uSign.value = name;
    this.dust.position.z = 0; this.dust.visible = lit > 0.004;
    const lens = this.lens; lens.at = mix(3.95, 8.5, span(q, 0.05, 0.2)); lens.soft = (1 - span(named, 0.35, 0.8)); lens.fx = 1 - span(join, 0.45, 0.9); lens.light = (0.3 * wake + 0.35 * swept + 0.45 * pull + (0.22 + 0.5 * wake * (1 - wake) * 4) * Math.min(1, thump)) * empty * (1 - 0.45 * harm) + 0.75 * jar; lens.hurt = harm * (1 - calm); lens.end.set(-this.tip.x * 0.05, this.tip.y * 0.04);
    lens.shoot(this.scene, this.cam);
  }
  /** A tap at x, y (-1 to 1). It pushes the cells away, and bursts the nearest germ if one is close enough. Says whether it did. */
  tap(x: number, y: number) {
    const ty = Math.tan((this.cam.fov * Math.PI) / 360); let best: Drop | null = null, least = Math.max(34, this.w * 0.03); if (this.ill > 0.15) for (const d of this.rods) { if (!d.at) continue; T.copy(d.at).project(this.cam); const l = Math.hypot((T.x - x) * this.w, (T.y + y) * this.h) / 2 - (d.size * 0.9 * this.h) / (-2 * d.at.z * ty); if (l < least) { least = l; best = d; } }
    if (best) { best.hit = this.u.uClock.value; best.at = undefined; sound.germ(x); } else sound.push(x); if (this.waves.length > 3) this.waves.shift(); this.waves.push({ x: x * ty * this.cam.aspect, y: -y * ty, t: this.u.uClock.value }); return !!best;
  }
  dispose() { this.lens.dispose(); this.u.uName.value?.dispose(); this.u.uNoise.value.dispose(); this.u.uTile.value?.dispose(); this.gl.dispose(); }
}
const P = new Vector3(), T = new Vector3(), S = new Vector3(), Q = new Quaternion(), E = new Euler(), M = new Matrix4(), E2 = new Quaternion(), MOST = 640, FLAT = new Quaternion().setFromEuler(new Euler(Math.PI / 2, 0, 0));

export const CELL_V = `precision highp float; in vec3 position, normal, aTint; in mat4 instanceMatrix; uniform mat4 viewMatrix, projectionMatrix; uniform float uClock, uKind; out vec3 vN, vP, vTint, vL;
void main(){ vec3 p = position, n = normal; vL = position;
  if (uKind < .5) { float s = fract(aTint.r * 173.), q = fract(aTint.g * 911.), cup = (s - .5) * .34, fold = (q - .5) * .42; vec2 g = 2. * cup * p.xz + vec2(2. * fold * p.x, .10 * cos(p.z * 3. + s * 9.)); p.y += cup * dot(p.xz, p.xz) + fold * p.x * p.x + .033 * sin(p.z * 3. + s * 9.); n = normalize(n - vec3(g.x, 0., g.y) * n.y); }
  if (uKind > .5 && uKind < 1.5) { float s = fract(aTint.r * 173.) - .5; p.x += .34 * (s + .35) * (p.y * p.y - .5); p *= 1. + .05 * sin(p.y * 7.); }   // rods, slightly bent
  if (uKind > 1.5) { float a = p.x * 5. + uClock * .8, b = p.y * 6. - uClock * .6, c = p.z * 5.5 + uClock * .5; p *= 1. + .07 * (sin(a) * sin(b) + sin(b * 1.7) * sin(c) * .7); n = normalize(n - .34 * vec3(cos(a) * sin(b), sin(a) * cos(b), sin(b * 1.7) * cos(c))); }
  vec4 w = viewMatrix * instanceMatrix * vec4(p, 1.); vP = w.xyz; vN = mat3(viewMatrix) * mat3(instanceMatrix) * n; vTint = aTint; gl_Position = projectionMatrix * w; }`;
const GRAIN = `precision highp sampler3D; uniform sampler3D uNoise;
float lump(vec3 x){ vec3 i = floor(x), f = fract(x); return texture(uNoise, (i + f * f * (3. - 2. * f) + .5) / 32.).r; }
`;
/** Lumps for every surface, worked out once instead of for every point of every picture. */
export function noise() { const rnd = dice(23), n = 32 ** 3, d = new Uint16Array(n); for (let i = 0; i < n; i++) d[i] = DataUtils.toHalfFloat(rnd()); const t = new Data3DTexture(d, 32, 32, 32); t.format = RedFormat; t.type = HalfFloatType; t.minFilter = t.magFilter = LinearFilter; t.wrapS = t.wrapT = t.wrapR = RepeatWrapping; t.unpackAlignment = 1; t.needsUpdate = true; return t; }
/** Soft and slightly see-through: a finely pebbled skin, a wide wet highlight, and light from down the vessel bleeding through the thin middle and the edge. */
export const CELL_F = `#define NIGHT vec3(.156, .0046, .0138)
precision highp float; in vec3 vN, vP, vTint, vL; uniform float uLine, uHarm, uFog, uKind, uPost, uSpell; uniform vec3 uGreen; out vec4 o;
` + GRAIN + `float box(vec3 r, vec3 d, vec2 s){ d = normalize(d); vec3 x = normalize(cross(vec3(0., 1., 0.), d)), y = cross(d, x); float f = dot(r, d); if (f <= 0.) return 0.; vec2 q = abs(vec2(dot(r, x), dot(r, y)) / f); return (1. - smoothstep(s.x * .15, s.x * 1.25, q.x)) * (1. - smoothstep(s.y * .15, s.y * 1.25, q.y)); }
void main(){ float far = -vP.z; vec3 n = normalize(vN), v = normalize(-vP); if (dot(n, v) < 0.) n = -n;
  float near = 1. - smoothstep(5., 15., far); if (near > 0.) { vec3 g = vL * (uKind < .5 ? 15. : uKind < 1.5 ? 12. : 7.); float a = lump(g), b = lump(g * 2.7); vec3 bend = vec3(lump(g + vec3(.35, 0, 0)) - a, lump(g + vec3(0, .35, 0)) - a, lump(g + vec3(0, 0, .35)) - a) + .5 * vec3(lump(g * 2.7 + vec3(.35, 0, 0)) - b, lump(g * 2.7 + vec3(0, .35, 0)) - b, lump(g * 2.7 + vec3(0, 0, .35)) - b); n = normalize(n - bend * near * (uKind < .5 ? .34 : .7)); }
  vec3 r = reflect(-v, n); float face = clamp(dot(n, v), 0., 1.), edge = pow(1. - face, 2.6), key = clamp(dot(n, normalize(vec3(-.45, .8, .42))) * .62 + .38, 0., 1.), under = clamp(dot(n, normalize(vec3(.7, -.5, -.35))) * .6 + .3, 0., 1.);
  // light from down the vessel passes through the thin middle and the far edge; the rest is shaded like damp skin
  float through = uKind < .5 ? .25 + .75 * smoothstep(.95, .35, abs(length(vL.xz) - .62) * 2.2) : .6, back = clamp(dot(-n, normalize(vec3(-vP.x * .12, -vP.y * .12, 1.))) * .5 + .62, 0., 1.), mott = .80 + .40 * lump(vL * 3.1 + vTint * 40.);
  vec3 deep = vTint * vTint * vec3(1.15, .6, .6), c = mix(deep * .22, vTint * mott, key * key) * (.18 + 1.05 * key) + vTint * vec3(1.05, .30, .34) * under * under * .42; c += vTint * vec3(1.35, 2.0, 1.2) * (1. - through) * back * .16; c += vTint * vec3(1.5, 1.7, 1.3) * edge * (.28 + .5 * key);
  float shine = box(r, vec3(-.5, .9, .55), vec2(.8, .35)) * .60 + box(r, vec3(.95, .15, .1), vec2(.3, 1.)) * .26, wet = .55 + .75 * lump(vL * 6.); c += vec3(1., .82, .74) * shine * wet * (.13 + .85 * pow(1. - face, 3.)) * (uKind > 1.5 ? .5 : 1.); if (uKind > .5 && uKind < 1.5) { float coat = lump(vL * 9.) * .6 + lump(vL * 21.) * .4; c = c * (.45 + .8 * coat) + vTint * vec3(.62, .46, .2) * (.16 + .75 * edge); }
  if (uKind < .5 && uPost > .55) { c *= mix(.42, 1., smoothstep(.5, 3.2, far + uSpell * 9.)); c /= 1. + max(0., c.r - .42) * 1.1 * (1. - uSpell); }   // cells close to the camera are lit from behind, so darker
  c *= mix(1., .55, smoothstep(3.6, 7., length(vP.xy)) * step(uKind, .5) * step(.5, uPost));   // darker where the wall shades them
  c *= mix(vec3(1.), vec3(.62, .5, .85), uHarm * (uKind < .5 ? 1. : 0.));
  float fog = exp(-far * far * uFog); c = mix(NIGHT, c, fog);
  if (uKind < .5) c = mix(c, c * 2.1 + vec3(.52, .065, .06), uSpell);
  float k = smoothstep(.55, .95, uLine) * (uKind < .5 ? 1. : 0.);
  if (uPost > .5) { o = vec4(mix(c, pow(uGreen, vec3(1.55)) * 1.2, k), 1.); return; }
  c = c / (1. + max(0., max(c.r, max(c.g, c.b)) - .8) * .5); o = vec4(pow(c, vec3(1. / 1.55)), 1.); }`;
const WALL_V = `precision highp float; in vec3 position; in vec2 uv; uniform mat4 viewMatrix, projectionMatrix; out vec3 vP, vW; out float vA; void main(){ vW = position; vA = uv.x; vec4 w = viewMatrix * vec4(position, 1.); vP = w.xyz; gl_Position = projectionMatrix * w; }`;
/** The lining of a blood vessel: flat, damp cells, longer along the flow, each bulging a little over its nucleus. uTile holds slope, height and a shade for each cell. */
const WALL_F = `#define NIGHT vec3(.156, .0046, .0138)
precision highp float; in vec3 vP, vW; in float vA; uniform sampler2D uTile; uniform vec2 uWall; uniform float uBeat, uHarm; out vec4 o;
` + GRAIN + `float bulk(vec3 p){ return lump(p * vec3(.42, .42, .20)) * .7 + lump(p * vec3(1.1, 1.1, .5)) * .3; }
void main(){ vec3 p = vec3(vW.xy, vW.z - mod(uWall.x, 640.)); vec4 t = texture(uTile, vec2(vA * 4., p.z / 20.)); float m = bulk(p), e = .25; vec3 inward = normalize(vec3(-vW.xy, 0.)), side = vec3(inward.y, -inward.x, 0.), g = vec3(bulk(p + vec3(e, 0, 0)) - m, bulk(p + vec3(0, e, 0)) - m, bulk(p + vec3(0, 0, e)) - m) / e; vec2 slope = (t.xy - .5) * 2.;
  vec3 N = normalize(inward - g * 1.7 - side * slope.x * .58 - vec3(0., 0., slope.y * .58)), v = normalize(-vP), L = normalize(vec3(0., 1.5, 3.) - vP), B = normalize(vec3(0., 0., -34.) - vP);
  float far = -vP.z, d = max(0., dot(N, L)), b = max(0., dot(N, B)), wet = pow(max(0., dot(N, normalize(v + B))), 42.) + .45 * pow(max(0., dot(N, normalize(v + L))), 60.), fog = exp(-far * far * .0011) * smoothstep(-3., 7., far), seam = smoothstep(.02, .30, t.z);
  vec3 base = mix(vec3(.20, .008, .018), vec3(.60, .055, .055), .35 * m + .65 * t.z) * (.72 + .56 * t.w) * mix(.55, 1., seam); vec3 c = base * (.07 + .60 * d + 1.5 * b) * (.7 + .5 * uBeat) * (.55 + .75 * m) + vec3(1., .40, .32) * wet * .30 * seam; c = mix(c, c * vec3(1.35, .5, 1.25), uHarm); o = vec4(mix(NIGHT, c, fog * uWall.y), 1.); }`;
/** Draws that lining once: 12 by 8 cells that repeat without a join. */
function lining(gl: WebGLRenderer) {
  const W = 384, H = 256, nx = 12, ny = 8, rnd = dice(31), at = Array.from({ length: nx * ny }, () => [rnd() * 0.8 + 0.1, rnd() * 0.8 + 0.1, rnd()]), high = new Float32Array(W * H), shade = new Float32Array(W * H), out = new Uint8Array(W * H * 4);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const wob = Math.sin((y / H) * 6.2832 * 6 + Math.sin((x / W) * 12.566) * 2) * 0.10, u = (x / W) * nx + wob, v = (y / H) * ny, cu = Math.floor(u), cv = Math.floor(v); let one = 9, two = 9, who = 0; for (let j = -1; j < 2; j++) for (let i = -1; i < 2; i++) { const c = (((cv + j) % ny) + ny) % ny * nx + ((((cu + i) % nx) + nx) % nx), d = Math.hypot(cu + i + at[c][0] - u, cv + j + at[c][1] - v); if (d < one) { two = one; one = d; who = c; } else if (d < two) two = d; } const edge = Math.min(1, (two - one) * 2.2), k = y * W + x; high[k] = edge * (2 - edge) * 0.7 + 0.3 * Math.exp(-one * one * 9); shade[k] = at[who][2]; }
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const k = y * W + x, h = (i: number, j: number) => high[((y + j + H) % H) * W + ((x + i + W) % W)], q = k * 4; out[q] = 128 + clamp((h(1, 0) - h(-1, 0)) * 3.2, -1, 1) * 127; out[q + 1] = 128 + clamp((h(0, 1) - h(0, -1)) * 2.4, -1, 1) * 127; out[q + 2] = high[k] * 255; out[q + 3] = shade[k] * 255; }
  const t = new DataTexture(out, W, H); t.wrapS = t.wrapT = RepeatWrapping; t.magFilter = LinearFilter; t.minFilter = LinearMipmapLinearFilter; t.generateMipmaps = true; t.anisotropy = Math.min(8, gl.capabilities.getMaxAnisotropy()); t.needsUpdate = true; return t;
}
const VALVE_V = `precision highp float; in vec3 position; uniform mat4 modelViewMatrix, projectionMatrix; uniform float uOpen, uClock; out vec3 vP, vN; out vec2 vU;
vec3 leaf(float u, float v, float l){ float w = 1.0472, mid = l * 2. * w + .5236, a = mid + u * w, s = u < 0. ? -1. : 1., b = mid + s * w, R = 7.7, o = uOpen;
  vec3 hem = vec3(cos(a) * R, sin(a) * R, 2.4 * (1. - u * u)), shut = vec3(cos(b) * R * abs(u), sin(b) * R * abs(u), -1.1 * (1. - abs(u))), wide = vec3(cos(a) * R * .87, sin(a) * R * .87, -4.6 + 2.2 * u * u);
  vec3 p = mix(hem, mix(shut, wide, o), v); p.z += sin(v * 3.1416) * (1. - u * u) * mix(1.9, -.5, o); float flap = sin(u * 8. + uClock * 5.) * .10 * v * o + sin(u * 3. - uClock * 2.3) * .10 * v; p.xy *= 1. - flap * .10; p.z += flap; return p; }
void main(){ vec3 p = leaf(position.x, position.y, position.z), du = leaf(position.x + .01, position.y, position.z) - leaf(position.x - .01, position.y, position.z), dv = leaf(position.x, position.y + .01, position.z) - leaf(position.x, position.y - .01, position.z);
  vec4 w = modelViewMatrix * vec4(p, 1.); vP = w.xyz; vN = mat3(modelViewMatrix) * normalize(cross(du, dv) + 1e-6); vU = vec2(position.x + position.z * 7., position.y); gl_Position = projectionMatrix * w; }`;
const VALVE_F = `#define NIGHT vec3(.156, .0046, .0138)
precision highp float; in vec3 vP, vN; in vec2 vU; uniform float uShow, uBeat; out vec4 o;
` + GRAIN + `void main(){ vec3 v = normalize(-vP), n = normalize(vN); if (dot(n, v) < 0.) n = -n; float bow = vU.y + .16 * sin(vU.x * 2.), thread = lump(vec3(vU.x * 3., bow * 46., 1.)) * .6 + lump(vec3(vU.x * 9., bow * 110., 4.)) * .4, m = lump(vec3(vU.x * 5., vU.y * 7., 9.)), vein = smoothstep(.52, .60, m) * (1. - smoothstep(.60, .70, m));
  n = normalize(n + vec3(0., (thread - .5) * .5, 0.)); float d = max(0., dot(n, normalize(vec3(-.35, .7, .6)))), edge = pow(1. - abs(dot(n, v)), 2.5), lip = smoothstep(.955, .985, vU.y), thinness = mix(.35, 1., vU.y); float far = -vP.z;
  vec3 c = vec3(.58, .15, .12) * (.16 + .95 * d) * (.72 + .5 * thread); c += vec3(1.15, .16, .08) * thinness * (.30 + .5 * uBeat) * (.55 + .7 * thread); c -= vec3(.10, .09, .06) * vein; c += vec3(1., .50, .38) * (edge * .55 + lip * .55) + vec3(1., .8, .7) * pow(max(0., dot(n, normalize(v + normalize(vec3(-.35, .7, .6))))), 40.) * .5;
  o = vec4(mix(NIGHT, c, uShow * exp(-far * far * .0018) * smoothstep(.6, 3.5, far)), 1.); }`;
const SIGN_V = "precision highp float; in vec3 position; in vec2 uv; uniform mat4 modelMatrix, modelViewMatrix, projectionMatrix; out vec2 vU; out vec3 vW; void main(){ vU = uv; vec4 w = modelMatrix * vec4(position, 1.); vW = w.xyz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }";
const SIGN_F = "precision highp float; in vec2 vU; in vec3 vW; uniform sampler2D uName; uniform float uSign, uBeat; uniform vec2 uTip; out vec4 o; void main(){ float a = texture(uName, vU).a * smoothstep(0., .25, uSign * 1.6 - abs(vU.x - .5) * 1.2); if (a * uSign < .01) discard; float l = exp(-dot(vW.xy - uTip, vW.xy - uTip) * .35), core = exp(-dot(vW.xy, vW.xy) * .5); o = vec4(mix(vec3(1.02, .80, .76), vec3(1.1, .30, .24), core * .75) + l * .16, a * uSign); }";
const DUST_V = "precision highp float; in vec3 position; uniform mat4 modelViewMatrix, projectionMatrix; uniform vec2 uWall; uniform float uClock, uDpr; out float vA; void main(){ vec3 p = position; float s = fract(p.x * 91.7); p.z = -mod(position.z - uWall.x * .9, 34.); p.xy += .22 * vec2(sin(uClock * .5 + s * 40.), cos(uClock * .4 + s * 70.)); vec4 v = modelViewMatrix * vec4(p, 1.); gl_Position = projectionMatrix * v; vA = (.25 + .75 * s) * smoothstep(.8, 3., -v.z) * (1. - smoothstep(18., 33., -v.z)) * uWall.y; gl_PointSize = max(1.2, uDpr * .022 * (.5 + s) / -v.z); }";
const DUST_F = "precision highp float; in float vA; out vec4 o; void main(){ float d = length(gl_PointCoord - .5); o = vec4(vec3(2.2, .85, .6), (1. - smoothstep(.12, .5, d)) * vA * .8); }";
