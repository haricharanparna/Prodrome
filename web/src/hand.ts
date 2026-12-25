// One hand on a bedsheet, and the sensors beside it, as points of light. One draw call for the points; every movement happens on the graphics card.
// Shapes, light and shadow come from make_hand.py (hand: Blender's Human Base Meshes, CC0). Under the points lies the same surface, dimmer, so no zoom ever shows a gap.
import { BufferAttribute, BufferGeometry, Color, GLSL3, LineBasicMaterial, LineSegments, Mesh, DoubleSide, NormalBlending, PerspectiveCamera, Points, RawShaderMaterial, Scene, Vector2, Vector3, Vector4, WebGLRenderer } from "three";
import info from "./saved/hand.json";
import bed from "./saved/bed4.json";

export type Spot = "tip" | "chest" | "motion" | "camera";
export type Seen = Record<Spot, { x: number; y: number }>;
type V3 = [number, number, number];
const LO = new Vector3(...(info.lo as V3)), SPAN = new Vector3(...(info.hi as V3)).sub(LO), SPOTS: Spot[] = ["tip", "chest", "motion", "camera"];
const SPOT = Object.fromEntries(SPOTS.map((k) => [k, new Vector3(...(info.spots[k] as V3))])) as Record<Spot, Vector3>;
/** One heartbeat takes as long as Bed 4's first heart rate says. */
export const BEAT_S = 60 / (bed.v.hr[0] as number);
const clamp = (x: number) => Math.min(1, Math.max(0, x)), mix = (a: number, b: number, k: number) => a + (b - a) * k, ease = (x: number) => x * x * x * (x * (6 * x - 15) + 10);

/** The camera's path: the whole hand, then from the wrist to the fingertip, then back over the sensors on the sheet. `at` is where the middle of the view lands on the screen. */
type Shot = { s: number; to: V3; turn: number; high: number; far: number; at: [number, number] };
const hold = (a: number, b: number, q: Omit<Shot, "s">): Shot[] => [{ s: a, ...q }, { s: b, ...q }];
const WIDE: Shot[] = [
  ...hold(0, 0.2, { to: [-0.004, 0.012, 0.012], turn: 12, high: 42, far: 0.41, at: [0.16, -0.12] }),
  { s: 0.3, to: [-0.045, 0.026, 0.004], turn: 26, high: 34, far: 0.27, at: [0.16, -0.22] },
  ...hold(0.5, 0.6, { to: [0.06, 0.008, 0.042], turn: 34, high: 30, far: 0.15, at: [0.26, -0.24] }),
  ...hold(0.68, 0.75, { to: [0.178, 0.004, 0.032], turn: 12, high: 46, far: 0.2, at: [0.12, -0.24] }),
  ...hold(0.81, 0.87, { to: [0.262, 0.012, 0.034], turn: 4, high: 40, far: 0.19, at: [0.18, -0.2] }),
  ...hold(0.94, 1, { to: [0.09, 0, 0.012], turn: 8, high: 42, far: 0.72, at: [-0.47, -0.16] }),
];
const TALL: Shot[] = WIDE.map((q) => ({ ...q, at: [q.s > 0.9 ? -0.47 : 0.02, -0.08] as [number, number], far: q.far * (q.s > 0.9 ? 0.86 : q.s < 0.31 ? 0.62 : 0.74) }));

/** The colour of the room at step s: the page's red goes out, and only the lamp is left. */
export const roomAt = (s: number): V3 => { const k = ease(clamp(s / 0.16)); return [Math.round(mix(77, 17, k)), Math.round(mix(8, 2, k)), Math.round(mix(16, 5, k))]; };

export class Hand {
  readonly seen = Object.fromEntries(SPOTS.map((k) => [k, { x: 0, y: 0 }])) as Seen;
  ready = false;
  private gl: WebGLRenderer; private scene = new Scene(); private cam = new PerspectiveCamera(30, 1, 0.02, 6); private wall: LineSegments; private w = 1; private h = 1; private tmp = new Vector3();
  private u = {
    uLo: { value: LO }, uSpan: { value: SPAN }, uFront: { value: 0 }, uSolid: { value: 0 }, uSize: { value: new Vector2(1, 1) }, uDpr: { value: 1 }, uNear: { value: 0 }, uWords: { value: new Vector2(0, 0.42) }, uEye: { value: new Vector3() }, uMid: { value: new Vector3() }, uWide: { value: 0.2 },
    uLine: { value: new Vector4() }, uPhase: { value: 0 }, uBeat: { value: 0 }, uLit: { value: new Vector4() }, uAlpha: { value: 1 }, uNight: { value: new Vector3() }, uLamp: { value: new Vector2() }, uTip: { value: SPOT.tip },
    uGreen: { value: new Color().setStyle("#ff4d52", "") }, uPink: { value: new Color().setStyle("#e3b1ff", "") }, uYellow: { value: new Color().setStyle("#f5e663", "") },
  };

  constructor(readonly canvas: HTMLCanvasElement, private phone: boolean) {
    this.gl = new WebGLRenderer({ canvas, antialias: false, alpha: true, powerPreference: "high-performance" }); this.gl.setClearColor(0, 0); this.gl.sortObjects = true;
    // far behind the hand: the squares of a monitor's paper, 5 cm apart
    const p: number[] = [], z = -0.62; for (let x = -1.5; x <= 1.51; x += 0.05) p.push(x, -0.02, z, x, 1, z); for (let y = 0; y <= 1.01; y += 0.05) p.push(-1.5, y, z, 1.5, y, z);
    const g = new BufferGeometry(); g.setAttribute("position", new BufferAttribute(new Float32Array(p), 3)); this.wall = new LineSegments(g, new LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, depthWrite: false })); this.wall.renderOrder = 0; this.scene.add(this.wall);
  }

  async load() {
    const name = this.phone ? "hand-phone" : "hand", get = (f: string) => (files[f] ??= fetch(`/home/${f}.bin`).then((r) => { if (!r.ok) throw new Error(f); return r.arrayBuffer(); }));
    const [pts, solid] = await Promise.all([get(name), get("hand-solid")]), [nv, nt] = info.solid;
    const shape = (b: ArrayBuffer, n: number) => { const g = new BufferGeometry(); g.setAttribute("position", new BufferAttribute(new Uint16Array(b, 0, n * 4), 4, true)); g.setAttribute("aNormal", new BufferAttribute(new Int8Array(b, n * 8, n * 4), 4, true)); g.setAttribute("aBit", new BufferAttribute(new Uint8Array(b, n * 12, n * 4), 4, false)); return g; };
    const n = info.files[name][0], g = shape(pts, n), s = shape(solid, nv); g.setDrawRange(0, n); s.setIndex(new BufferAttribute(new Uint32Array(solid, nv * 16, nt * 3), 1));
    const under = new Mesh(s, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: SURFACE, fragmentShader: FLAT, transparent: true, side: DoubleSide, depthWrite: true, blending: NormalBlending, premultipliedAlpha: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 }));
    const points = new Points(g, new RawShaderMaterial({ glslVersion: GLSL3, uniforms: this.u, vertexShader: POINTS, fragmentShader: LIGHT, transparent: true, depthWrite: false, blending: NormalBlending, premultipliedAlpha: true }));
    under.frustumCulled = points.frustumCulled = false; under.renderOrder = 1; points.renderOrder = 2; this.scene.add(under, points);
    this.ready = true; await this.gl.compileAsync(this.scene, this.cam); this.warm();                                       // everything is on the graphics card before it is needed
  }

  fit(w: number, h: number) { const d = Math.min(devicePixelRatio || 1, 2); this.w = w; this.h = h; this.gl.setPixelRatio(d); this.gl.setSize(w, h, false); this.u.uSize.value.set(w, h); this.u.uDpr.value = d; this.cam.aspect = w / h; }

  /** Puts the camera where it belongs at step s (0 to 1) of the scene; `away` slides everything left, in screen widths. */
  private place(s: number, away: number) {
    const path = this.w < 760 ? TALL : WIDE; let i = 1; while (i < path.length - 1 && s > path[i].s) i++; const a = path[i - 1], b = path[i], k = ease(clamp((s - a.s) / (b.s - a.s)));
    const to = this.tmp.set(mix(a.to[0], b.to[0], k), mix(a.to[1], b.to[1], k), mix(a.to[2], b.to[2], k)), turn = (mix(a.turn, b.turn, k) * Math.PI) / 180, high = (mix(a.high, b.high, k) * Math.PI) / 180, slim = Math.max(1, 1.5 / this.cam.aspect), near = Math.exp(mix(Math.log(a.far), Math.log(b.far), k)), far = near * slim;
    this.cam.position.set(to.x + far * Math.cos(high) * Math.sin(turn), to.y + far * Math.sin(high), to.z + far * Math.cos(high) * Math.cos(turn)); this.cam.lookAt(to); this.cam.updateMatrixWorld(); this.cam.updateProjectionMatrix();
    const e = this.cam.projectionMatrix.elements; e[8] -= mix(a.at[0], b.at[0], k) - 2 * away; e[9] -= mix(a.at[1], b.at[1], k); this.cam.projectionMatrixInverse.copy(this.cam.projectionMatrix).invert();
    this.u.uNear.value = clamp((0.4 - near) / 0.25); this.u.uEye.value.copy(this.cam.position); this.u.uMid.value.copy(to); this.u.uWide.value = near * 0.62;
  }

  /** seconds: the clock for the heartbeat, or null for a still picture. */
  draw(o: { s: number; away: number; seconds: number | null; line: [number, number, number, number]; phase: number; lit: [number, number, number, number]; alpha: number }) {
    this.place(o.s, o.away); const u = this.u; u.uBeat.value = o.seconds == null ? 0.5 : (o.seconds / BEAT_S) % 1; u.uFront.value = clamp(o.s / 0.19); u.uSolid.value = ease(clamp((u.uFront.value - 0.6) / 0.4)); u.uWords.value.set(this.w < 760 ? 1 : mix(0.35, 0.1, ease(clamp((o.s - 0.4) / 0.08)) * (1 - ease(clamp((o.s - 0.62) / 0.05)))), this.w < 760 ? 0.42 : 0.44);
    const night = roomAt(o.s); u.uNight.value.set(night[0] / 255, night[1] / 255, night[2] / 255); u.uLamp.value.set(mix(-0.16, 0.075, ease(clamp((o.s - 0.12) / 0.36))), ease(clamp((o.s - 0.08) / 0.1)) * (1 - ease(clamp((o.s - 0.47) / 0.08))));
    u.uLine.value.set(...o.line); u.uPhase.value = o.phase; u.uLit.value.set(...o.lit); u.uAlpha.value = o.alpha; (this.wall.material as LineBasicMaterial).opacity = (this.w < 760 ? 0 : 0.1) * clamp((o.s - 0.08) / 0.12) * o.alpha;
    for (const k of SPOTS) { const q = _q.copy(SPOT[k]).project(this.cam), e = this.seen[k]; e.x = ((q.x + 1) / 2) * this.w; e.y = ((1 - q.y) / 2) * this.h; }
    if (this.ready) this.gl.render(this.scene, this.cam);
  }
  /** Draws the scene once from every camera place, unseen, and waits for the graphics card: the first real picture is then no slower than the rest. */
  warm() { const px = new Uint8Array(4), g = this.gl.getContext(); for (const s of [0.05, 0.12, 0.3, 0.55, 0.7, 0.84, 1]) this.draw({ s, away: 0, seconds: 0, line: [300, 200, 290, 0], phase: 0, lit: [1, 1, 1, 1], alpha: 1 }); g.readPixels(0, 0, 1, 1, g.RGBA, g.UNSIGNED_BYTE, px); }
  dispose() { this.gl.dispose(); }
}
const _q = new Vector3(), files: Record<string, Promise<ArrayBuffer>> = {};

/** The light on any place: saved light and shadow, a thin bright edge, the heartbeat passing through, and each sensor's own colour. */
const SHARED = `precision highp float; precision highp int;
#define NIGHT uNight
#define WARM vec3(1., .84, .82)
in vec4 position; in vec4 aNormal; in vec4 aBit;
uniform mat4 modelViewMatrix, projectionMatrix; uniform vec3 uLo, uSpan, uEye, uTip, uMid, uGreen, uPink, uYellow; uniform float uFront, uSolid, uDpr, uNear, uPhase, uAlpha, uBeat, uWide; uniform vec2 uSize, uWords, uLamp; uniform vec3 uNight; uniform vec4 uLine, uLit;
float is(float part, float k){ return float(abs(part - k) < .5); }
vec3 shine(vec3 p, vec3 n, float face, out float light){
  float part = aBit.x, a = aBit.w / 255.; light = a * a * 2.2; float hand = is(part, 0.);
  float back = max(0., dot(n, normalize(vec3(-.14, .42, -.90)))), edge = pow(1. - clamp(face, 0., 1.), 3.); light += hand * edge * back * .9 * min(1., light * 2.);
  vec3 h = normalize(normalize(uEye - p) + normalize(vec3(-.14, .42, -.90))); light += (1. - is(part, 6.)) * pow(max(0., dot(n, h)), 34.) * min(1., light * 3.) * mix(.8, .22, hand);
  // the wrist and the far sheet sink into the dark
  float dark = mix(1. - smoothstep(.55, 1.5, length((p.xz - uMid.xz) / vec2(1.25, .8)) / uWide), smoothstep(-.150, -.082, p.x), hand); if (part > 1.5 && part < 5.5) dark = 1.; if (is(part, 6.) > .5) dark *= smoothstep(-.19, -.05, p.x) * (1. - smoothstep(.34, .54, p.x)) * (1. - smoothstep(.20, .40, abs(p.z)));
  float pool = (p.x - uLamp.x) / .062; light *= dark * mix(1.08, .16 + 1.75 * exp(-pool * pool), uLamp.y);   // one lamp, moving from the wrist to the fingertip
  vec3 c = vec3(light) * mix(vec3(1.05, .20, .19), vec3(1.), smoothstep(.02, .62, light));   // shadows stay red, highlights turn warm white
  float at = aBit.y / 255., d = at - (uBeat * 1.5 - .2), wave = exp(-d * d / (d > 0. ? .0022 : .016)) * aBit.z / 255. * hand * uSolid; c = mix(c, uGreen * (.10 + light * 1.15), min(1., wave * .95));
  float lamp = .05 + light * 1.45, glow = exp(-dot(p - uTip, p - uTip) / .00011);
  c = mix(c, uGreen * lamp, uLit.x * max(is(part, 2.), .9 * glow)); c = mix(c, uPink * lamp, uLit.y * is(part, 3.)); c = mix(c, vec3(1.) * lamp * 1.25, uLit.z * is(part, 4.)); c = mix(c, uYellow * lamp, uLit.w * is(part, 5.));
  return c;
}
// nothing bright behind the words, top left
float words(vec4 c){ vec2 at = c.xy / c.w; return max(.96 * (1. - smoothstep(uWords.x, uWords.x + .5, at.x)) * smoothstep(uWords.y - .16, uWords.y + .06, at.y), 1.1 * max(smoothstep(.46, .72, at.y), 1. - smoothstep(-.86, -.70, at.y))); }
`;

const SURFACE = SHARED + `out vec4 vColor;
void main(){ vec3 p = uLo + position.xyz * uSpan, n = normalize(aNormal.xyz), e = uEye - p; float light; vec4 c = projectionMatrix * modelViewMatrix * vec4(p, 1.); vec3 col = shine(p, n, dot(n, normalize(e)), light);
  vColor = vec4(NIGHT + col * WARM * mix(.42, .60, uNear) * (1. - min(1., words(c))), uSolid * uAlpha); gl_Position = uSolid < .002 ? vec4(2., 2., 2., 1.) : c; }`;
const FLAT = "precision highp float; in vec4 vColor; out vec4 o; void main(){ o = vec4(min(vColor.rgb, 1.) * vColor.a, vColor.a); }";

const POINTS = SHARED + `out vec4 vColor; out float vSize;
float bump(float u, float c, float w, float h){ float d = (u - c) / w; return h * exp(-d * d); }
float beat(float u){ return bump(u, .2, .035, .13) + bump(u, .335, .011, -.16) + bump(u, .365, .0125, 1.) + bump(u, .397, .012, -.27) + bump(u, .6, .055, .23); }
void main(){
  vec3 p = uLo + position.xyz * uSpan, n = normalize(aNormal.xyz), e = uEye - p; float face = dot(n, normalize(e)), h1 = position.w, h2 = fract(h1 * 57.31), light; vec4 c = projectionMatrix * modelViewMatrix * vec4(p, 1.); vec3 col = shine(p, n, face, light);
  // flying in from the heartbeat line: wrist first, then the fingers, then the sheet beyond them
  float along = clamp((p.x + .20) / .50, 0., 1.), start = along * .56 + h1 * .10, k = clamp((uFront - start) / .34, 0., 1.); k = k * k * k * (k * (6. * k - 15.) + 10.);
  float px = (along * .94 + .03 + (h2 - .5) * .04) * uSize.x, py = uLine.x - uLine.y * beat(fract((px + uPhase) / uLine.z)); vec2 from = vec2(px / uSize.x * 2. - 1., 1. - py / uSize.y * 2.), ndc = c.xy / c.w; float arc = sin(k * 3.14159) * (h2 - .5) * .10;
  float shown = smoothstep(-.02, .025, uFront - start), settled = smoothstep(.72, 1., k), quiet = words(c);
  c.xy = (mix(from, ndc, k) + vec2(arc * .35, arc)) * c.w; c.z = mix(-c.w * .98, c.z, settled); col = mix(uGreen, col, smoothstep(.12, .8, k));
  if (is(aBit.x, 6.) + is(aBit.x, 1.) > .5) col *= mix(1., mix(.42, .60, uNear) * (.92 + .22 * h2), settled);                             // the sheet stays a quiet weave under the hand
  vSize = mix(1.5, mix(1.45, 1.9, uNear) + .35 * min(light, 1.), settled) * uDpr + .5; float turned = mix(1., smoothstep(-.02, .10, face), settled);
  vColor = vec4(mix(col, NIGHT + col * WARM, settled), uAlpha * shown * turned * (1. - min(1., quiet) * settled)); gl_PointSize = vSize; gl_Position = c; if (vColor.a < .004) gl_Position = vec4(2., 2., 2., 1.);
}`;
const LIGHT = `precision highp float; in vec4 vColor; in float vSize; out vec4 o;
void main(){ float d = length(gl_PointCoord - .5) * vSize, a = clamp(vSize * .5 - d + .15, 0., 1.); if (a <= 0.) discard; o = vec4(min(vColor.rgb, 1.), vColor.a * a); o.rgb *= o.a; }`;
