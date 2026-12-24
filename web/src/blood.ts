// The opening: one red blood cell, then the bloodstream, then every cell flies into place and becomes the first heartbeat line.
// frame() depends on the scroll position and a clock, so scrolling back plays the journey backwards.
import { BackSide, CapsuleGeometry, Color, CylinderGeometry, DynamicDrawUsage, Euler, GLSL3, IcosahedronGeometry, InstancedBufferAttribute, InstancedMesh, LatheGeometry, Matrix4, Mesh, PerspectiveCamera, Quaternion, RawShaderMaterial, Scene, Vector2, Vector3, WebGLRenderer, type BufferGeometry } from "three";
import { START_HR, beat, heartbeat } from "./night";
import { sound } from "./sound";

const clamp = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a: number, b: number, k: number) => a + (b - a) * k, ease = (x: number) => x * x * (3 - 2 * x);
const span = (q: number, a: number, b: number) => ease(clamp((q - a) / (b - a)));
/** What happens when, as a share of the opening's scroll. */
export const WHEN = { swept: [0.05, 0.22], germs: [0.24, 0.36], fight: [0.42, 0.54], harm: [0.59, 0.7], line: [0.75, 0.95], hand: [0.95, 0.995] } as const;

const LONG = 70, DEEP = 11;                                               // how much of the vessel exists at once, and how far away the finished line is
/** The same numbers every visit. */
function dice(seed: number) { let s = seed; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

/** The real outline of a red cell (Evans and Fung 1972), as wide as 1 from the middle. */
export function redCell(round: number, fine: number) {
  const pts: Vector2[] = [], half = (x: number) => 2 * Math.sqrt(Math.max(0, 1 - x * x)) * (0.0518 + 0.50065 * x * x - 0.2807 * x ** 4);
  for (let i = 0; i <= fine * 2; i++) { const a = (i / (fine * 2)) * Math.PI, x = Math.sin(a); pts.push(new Vector2(Math.max(x, 1e-4), (a < Math.PI / 2 ? -1 : 1) * half(x))); }
  return new LatheGeometry(pts, round);
}

type Drop = { a: number; r: number; z: number; size: number; tilt: Quaternion; axis: Vector3; spin: number; late: number };
export class Blood {
  private gl: WebGLRenderer; private scene = new Scene(); private cam = new PerspectiveCamera(50, 1, 0.05, 90);
  private hero: InstancedMesh; private reds: InstancedMesh; private germs: InstancedMesh; private whites: InstancedMesh; private wall: Mesh;
  private drops: Drop[]; private rods: Drop[]; private guards: Drop[]; private route: { x: number; y: number }[] = [];
  private w = 1; private h = 1; private flow = 0; private pulse = 0; /** How loud its heartbeat is, 0 to 1. */ loud = 1; private tip = { x: 0, y: 0 };
  private u = { uClock: { value: 0 }, uLine: { value: 0 }, uHarm: { value: 0 }, uBeat: { value: 0 }, uFog: { value: 0.0012 }, uGreen: { value: new Color().setStyle("#4be07a", "") }, uWall: { value: new Vector2() } };

  constructor(readonly canvas: HTMLCanvasElement, phone: boolean) {
    this.gl = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" }); this.gl.setClearColor(0, 0);
    const rnd = dice(17), turn = () => new Quaternion().setFromEuler(new Euler(rnd() * 6.3, rnd() * 6.3, rnd() * 6.3));
    const make = (n: number, near: number, wide: number, size: () => number): Drop[] => Array.from({ length: n }, () => ({ a: rnd() * Math.PI * 2, r: near + (wide - near) * Math.sqrt(rnd()), z: rnd() * LONG, size: size(), tilt: turn(), axis: new Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).normalize(), spin: 0.15 + rnd() * 0.5, late: rnd() }));
    this.drops = make(phone ? 340 : 640, 1.5, 6.2, () => 0.52 + rnd() * 0.2); this.rods = make(phone ? 26 : 44, 1.1, 4.4, () => 0.2 + rnd() * 0.09); this.guards = make(phone ? 6 : 9, 2.4, 4.4, () => 1 + rnd() * 0.35);
    this.hero = this.many(redCell(160, 56), 1, () => new Color(0.8, 0.045, 0.05), 0); this.reds = this.many(redCell(phone ? 26 : 36, 9), this.drops.length, () => new Color(0.6 + rnd() * 0.24, 0.03 + rnd() * 0.03, 0.045), 0);
    this.germs = this.many(new CapsuleGeometry(0.42, 1.5, 6, 14), this.rods.length, () => new Color(0.86, 0.78, 0.2), 1); this.whites = this.many(new IcosahedronGeometry(1, phone ? 12 : 22), this.guards.length, () => new Color(0.8, 0.78, 0.74), 2);
    this.wall = new Mesh(new CylinderGeometry(7.6, 7.6, LONG, 72, 60, true).rotateX(Math.PI / 2).translate(0, 0, -LONG / 2 + 4), new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: WALL_V, fragmentShader: WALL_F, side: BackSide }));
    this.wall.frustumCulled = false; this.scene.add(this.wall);
  }
  /** kind: 0 red cell, 1 germ, 2 white cell. */
  private many(g: BufferGeometry, n: number, tint: () => Color, kind: number) {
    const c = new Float32Array(n * 3); for (let i = 0; i < n; i++) tint().toArray(c, i * 3); g.setAttribute("aTint", new InstancedBufferAttribute(c, 3));
    const m = new InstancedMesh(g, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: { ...this.u, uKind: { value: kind } }, vertexShader: CELL_V, fragmentShader: CELL_F }), n); m.instanceMatrix.setUsage(DynamicDrawUsage); m.frustumCulled = false; this.scene.add(m); return m;
  }

  fit(w: number, h: number) {
    this.w = w; this.h = h; this.gl.setPixelRatio(Math.min(devicePixelRatio || 1, 1.75)); this.gl.setSize(w, h, false); this.cam.aspect = w / h; this.cam.updateProjectionMatrix();
    // places along the heartbeat line, evenly spaced along the line itself so its steep parts have no gaps
    const b = heartbeat(w, h, 0), line = Array.from({ length: Math.ceil(w) + 13 }, (_, i) => ({ x: i - 6, y: b.mid - b.amp * beat((((i - 6) / b.pace) % 1 + 1) % 1) })), far = [0]; for (let i = 1; i < line.length; i++) far.push(far[i - 1] + Math.hypot(line[i].x - line[i - 1].x, line[i].y - line[i - 1].y));
    const n = this.drops.length; let j = 0; this.route = Array.from({ length: n }, (_, i) => { const at = (i / (n - 1)) * far[far.length - 1]; while (j < far.length - 2 && far[j + 1] < at) j++; const k = (at - far[j]) / (far[j + 1] - far[j] || 1); return { x: mix(line[j].x, line[j + 1].x, k), y: mix(line[j].y, line[j + 1].y, k) }; });
  }

  /** q: 0 to 1 through the opening. wake: 0 to 1 as the first cell appears. dt: seconds since the last picture. */
  frame(q: number, wake: number, dt: number, pointer: { x: number; y: number }) {
    const swept = span(q, ...WHEN.swept), ill = span(q, ...WHEN.germs), fight = span(q, ...WHEN.fight), harm = span(q, ...WHEN.harm), join = clamp((q - WHEN.line[0]) / (WHEN.line[1] - WHEN.line[0])), calm = span(join, 0, 0.35);
    // the heart speeds up as the body fights, then settles back to where the patient's night begins
    const was = this.pulse; this.pulse = (this.pulse + (dt * START_HR * mix(1, 1.75, (0.4 * fight + 0.6 * harm) * (1 - calm))) / 60) % 1; const f = this.pulse, thump = Math.exp(-(((f - 0.12) / 0.07) ** 2)) + 0.55 * Math.exp(-(((f - 0.36) / 0.08) ** 2));
    if (dt) { sound.beat(was, f, 0.12, 0.36, this.loud * wake * (0.75 + 0.25 * harm)); sound.flow(this.loud * swept * (1 - calm) * (0.45 + 0.55 * Math.min(1, thump))); sound.dread(this.loud * Math.max(0.35 * ill, harm) * (1 - calm)); }
    this.flow += dt * (0.7 + 3.4 * thump) * mix(1, 0.45, harm); this.u.uClock.value += dt; this.u.uBeat.value = thump; this.u.uHarm.value = harm * (1 - calm); this.tip.x += (pointer.x - this.tip.x) * Math.min(1, dt * 5); this.tip.y += (pointer.y - this.tip.y) * Math.min(1, dt * 5);
    const slim = clamp(this.cam.aspect / 1.1, 0.5, 1), sway = 1 - join; this.cam.position.set(this.tip.x * 0.35 * sway, -this.tip.y * 0.25 * sway, 0); this.cam.rotation.set(0, 0, Math.sin(q * 5) * 0.12 * swept * (1 - calm)); this.cam.updateMatrixWorld();

    // the first cell: it beats, turns toward the pointer, and is carried away down the vessel
    const size = slim * 0.76 * (0.72 + 0.28 * ease(wake)) * (1 + 0.045 * thump); P.set(swept * swept * 1.6, -swept * 0.5 + Math.sin(this.u.uClock.value * 0.7) * 0.03, mix(-3.3, -46, swept * swept)); E.set(1.02 + this.tip.y * 0.32 + swept * 3.2, swept * 2, -0.34 - this.tip.x * 0.38 + (1 - ease(wake)) * 1.1); Q.setFromEuler(E);
    this.hero.setMatrixAt(0, M.compose(P, Q, S.setScalar(join > 0 ? 0 : size))); this.hero.instanceMatrix.needsUpdate = true;

    const run = this.flow + swept * 9 + q * 46, here = clamp((swept - 0.12) / 0.5), tall = 2 * DEEP * Math.tan((this.cam.fov * Math.PI) / 360), px = tall / this.h, thick = (this.w < 760 ? 2.1 : 2.7) * px;
    this.drops.forEach((d, i) => {
      const z = 3 - ((((d.z - run * (0.86 + d.late * 0.28)) % LONG) + LONG) % LONG), near = 1 - 0.2 * harm, shake = harm * (1 - calm) * 0.08 * Math.sin(this.u.uClock.value * 21 + i); P.set(Math.cos(d.a) * d.r * near + shake, Math.sin(d.a) * d.r * near - shake, z);
      Q.setFromAxisAngle(d.axis, this.u.uClock.value * d.spin + run * 0.1).multiply(d.tilt); let s = d.size * here * (1 + harm * 0.18) * clamp((z + LONG - 3) / 8);
      if (join > 0) { const r = this.route[i], k = ease(clamp((join - (r.x / this.w) * 0.42 - d.late * 0.1) / 0.46)), up = Math.sin(k * Math.PI) * (d.late - 0.5) * 2.4; T.set((r.x - this.w / 2) * px, (this.h / 2 - r.y) * px + up, -DEEP); P.lerp(T, k); Q.slerp(FLAT, k); s = mix(s, thick, Math.pow(k, 0.7)); }
      this.reds.setMatrixAt(i, M.compose(P, Q, S.setScalar(s)));
    });
    this.reds.instanceMatrix.needsUpdate = true; this.u.uLine.value = join;
    const gone = 1 - span(join, 0, 0.3);
    this.rods.forEach((d, i) => { const z = 1 - ((((d.z - run * 0.62) % LONG) + LONG) % LONG), on = ease(clamp(ill * 1.7 - d.late * 0.7)) * gone, w = Math.sin(this.u.uClock.value * 2.2 + i) * 0.2; P.set(Math.cos(d.a) * d.r + w, Math.sin(d.a) * d.r, z); Q.setFromAxisAngle(d.axis, this.u.uClock.value * d.spin * 2.4).multiply(d.tilt); this.germs.setMatrixAt(i, M.compose(P, Q, S.setScalar(d.size * on))); });
    this.guards.forEach((d, i) => { const z = 1 - ((((d.z - run * 0.5) % LONG) + LONG) % LONG), on = ease(clamp(fight * 1.6 - d.late * 0.6)) * gone; P.set(Math.cos(d.a) * d.r, Math.sin(d.a) * d.r, z); Q.setFromAxisAngle(d.axis, this.u.uClock.value * d.spin * 0.5 + i); this.whites.setMatrixAt(i, M.compose(P, Q, S.setScalar(d.size * on))); });
    this.germs.instanceMatrix.needsUpdate = this.whites.instanceMatrix.needsUpdate = true;
    this.wall.visible = swept > 0.02 && join < 0.6; this.u.uWall.value.set(run, here * gone);
    this.gl.render(this.scene, this.cam);
  }
  dispose() { this.gl.dispose(); }
}
const P = new Vector3(), T = new Vector3(), S = new Vector3(), Q = new Quaternion(), E = new Euler(), M = new Matrix4(), FLAT = new Quaternion().setFromEuler(new Euler(Math.PI / 2, 0, 0));

export const CELL_V = `precision highp float; in vec3 position, normal, aTint; in mat4 instanceMatrix; uniform mat4 viewMatrix, projectionMatrix; uniform float uClock, uKind; out vec3 vN, vP, vTint;
void main(){ vec3 p = position, n = normal;
  if (uKind > 1.5) { float a = p.x * 5. + uClock * .8, b = p.y * 6. - uClock * .6, c = p.z * 5.5 + uClock * .5; p *= 1. + .07 * (sin(a) * sin(b) + sin(b * 1.7) * sin(c) * .7); n = normalize(n - .34 * vec3(cos(a) * sin(b), sin(a) * cos(b), sin(b * 1.7) * cos(c))); }
  vec4 w = viewMatrix * instanceMatrix * vec4(p, 1.); vP = w.xyz; vN = mat3(viewMatrix) * mat3(instanceMatrix) * n; vTint = aTint; gl_Position = projectionMatrix * w; }`;
/** Wet and slightly see-through: two long studio lights mirrored in the surface, and light bleeding through the thin edge. */
export const CELL_F = `precision highp float; in vec3 vN, vP, vTint; uniform float uLine, uHarm, uFog, uKind; uniform vec3 uGreen; out vec4 o;
float box(vec3 r, vec3 d, vec2 s){ d = normalize(d); vec3 x = normalize(cross(vec3(0., 1., 0.), d)), y = cross(d, x); float f = dot(r, d); if (f <= 0.) return 0.; vec2 q = abs(vec2(dot(r, x), dot(r, y)) / f); return (1. - smoothstep(s.x * .55, s.x, q.x)) * (1. - smoothstep(s.y * .55, s.y, q.y)); }
void main(){ vec3 n = normalize(vN), v = normalize(-vP); if (dot(n, v) < 0.) n = -n; vec3 r = reflect(-v, n); float face = clamp(dot(n, v), 0., 1.), edge = pow(1. - face, 3.), key = clamp(dot(n, normalize(vec3(-.35, .85, .45))) * .6 + .4, 0., 1.);
  vec3 c = vTint * (.10 + 1.05 * key * key); c += vTint * vec3(1.25, .55, .5) * edge * .75;
  float shine = box(r, vec3(-.5, .9, .55), vec2(.75, .20)) * .85 + box(r, vec3(.95, .15, .25), vec2(.16, .9)) * .5 + box(r, vec3(-.2, -.9, .4), vec2(.8, .22)) * .16; c += vec3(1., .93, .9) * shine * (.30 + .7 * pow(1. - face, 2.)) * (uKind > 1.5 ? .35 : .8);
  c *= mix(vec3(1.), vec3(.62, .5, .85), uHarm * (uKind < .5 ? 1. : 0.));
  float far = -vP.z, fog = exp(-far * far * uFog); c *= fog;
  float k = smoothstep(.55, .95, uLine) * (uKind < .5 ? 1. : 0.); c = mix(c, uGreen, k);
  c = c / (1. + max(0., max(c.r, max(c.g, c.b)) - .8) * .5); o = vec4(pow(c, vec3(1. / 1.55)), 1.); if (k > .0) o.rgb = mix(o.rgb, uGreen, k); }`;
const WALL_V = `precision highp float; in vec3 position; uniform mat4 viewMatrix, projectionMatrix; out vec3 vP; out vec3 vW; void main(){ vW = position; vec4 w = viewMatrix * vec4(position, 1.); vP = w.xyz; gl_Position = projectionMatrix * w; }`;
const WALL_F = `precision highp float; in vec3 vP, vW; uniform vec2 uWall; uniform float uBeat, uHarm; out vec4 o;
float hash(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 43758.5); }
float noise(vec2 p, float wrap){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); float a = mod(i.x, wrap), b = mod(i.x + 1., wrap); return mix(mix(hash(vec2(a, i.y)), hash(vec2(b, i.y)), f.x), mix(hash(vec2(a, i.y + 1.)), hash(vec2(b, i.y + 1.)), f.x), f.y); }
void main(){ float a = atan(vW.y, vW.x) / 6.28318 + .5, z = vW.z - mod(uWall.x, 640.); float n = noise(vec2(a * 14., z * .28), 14.) * .6 + noise(vec2(a * 42., z * .7), 42.) * .3; float far = -vP.z, fog = exp(-far * far * .0016) * smoothstep(-2., 9., far);
  vec3 c = mix(vec3(.10, .006, .012), vec3(.42, .028, .035), n) * (.55 + .5 * uBeat); c = mix(c, c * vec3(1.5, .55, 1.1), uHarm); o = vec4(pow(c * fog * uWall.y, vec3(1. / 1.5)), 1.) * smoothstep(0., .4, uWall.y); }`;
