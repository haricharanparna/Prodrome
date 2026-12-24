// The planned bedside kit in 3D: a small computer, four sensors, and what they read travelling along the wires.
// Sizes follow the makers' outer sizes. The small parts are placed to look right; they are a drawing, not a wiring guide.
import { ACESFilmicToneMapping, BoxGeometry, CatmullRomCurve3, Color, CylinderGeometry, DirectionalLight, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, PMREMGenerator, Scene, SphereGeometry, TorusGeometry, TubeGeometry, Vector3, WebGLRenderer, type BufferGeometry, type Material } from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import type { Show } from "./scenes";

const clamp = (x: number) => Math.min(1, Math.max(0, x)), mix = (a: number, b: number, k: number) => a + (b - a) * k, ease = (x: number) => x * x * x * (x * (6 * x - 15) + 10), span = (k: number, a: number, b: number) => ease(clamp((k - a) / (b - a)));
export type Part = "jetson" | "heat" | "pulse" | "temp" | "motion" | "camera";
/** When things happen, as a share of the section's scroll. */
export const KIT = { spread: [0.04, 0.3], open: [0.32, 0.44], close: [0.56, 0.66], wires: [0.62, 0.8] } as const;

const std = (color: string, metalness = 0, roughness = 0.5) => new MeshStandardMaterial({ color, metalness, roughness });
const box = (g: Group, m: Material, w: number, h: number, d: number, x: number, y: number, z: number, r = 0.05) => { const e = new Mesh<BufferGeometry, Material>(r ? new RoundedBoxGeometry(w, h, d, 3, r) : new BoxGeometry(w, h, d), m); e.position.set(x, y, z); g.add(e); return e; };
const tube = (g: Group, m: Material, r: number, h: number, x: number, y: number, z: number, r2 = r) => { const e = new Mesh(new CylinderGeometry(r, r2, h, 56), m); e.position.set(x, y, z); g.add(e); return e; };

export class Kit implements Show {
  readonly seen: Record<Part, { x: number; y: number }> = { jetson: { x: 0, y: 0 }, heat: { x: 0, y: 0 }, pulse: { x: 0, y: 0 }, temp: { x: 0, y: 0 }, motion: { x: 0, y: 0 }, camera: { x: 0, y: 0 } };
  /** How far the reader has turned it, in radians. */
  spin = 0; private turn = 0; private clock = 0;
  private gl: WebGLRenderer; private scene = new Scene(); private cam = new PerspectiveCamera(26, 1, 1, 200); private all = new Group(); private w = 1; private h = 1;
  private part: Record<Part, Group>; private wires: { curve: CatmullRomCurve3; mesh: Mesh; count: number; dots: InstancedMesh; color: string }[] = []; private env;

  constructor(canvas: HTMLCanvasElement, private phone: boolean) {
    this.gl = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" }); this.gl.toneMapping = ACESFilmicToneMapping; this.gl.toneMappingExposure = 1.05;
    const pm = new PMREMGenerator(this.gl); this.env = pm.fromScene(new RoomEnvironment(), 0.03); this.scene.environment = this.env.texture; this.scene.environmentIntensity = 0.55; pm.dispose();
    const key = new DirectionalLight("#fff4ea", 2.6); key.position.set(-8, 16, 10); const rim = new DirectionalLight("#ff5a5f", 2.2); rim.position.set(10, 5, -14); this.scene.add(key, rim, this.all);
    const gold = std("#e2b65a", 1, 0.25), steel = std("#c9cdd1", 1, 0.28), alu = std("#a9afb5", 1, 0.38), black = std("#111214", 0.1, 0.45), white = std("#e9e6df", 0, 0.5), board = std("#8a0f17", 0.15, 0.38), red = std("#d9d3cb", 0.05, 0.45), navy = std("#15233f", 0.15, 0.4), glass = std("#0b1026", 0.9, 0.06);
    const make = () => { const g = new Group(); this.all.add(g); return g; }, pads = (g: Group, n: number, x: number, z: number, y: number, step = 0.254) => { for (let i = 0; i < n; i++) tube(g, gold, 0.085, 0.02, x + (i - (n - 1) / 2) * step, y, z); };
    const holes = (g: Group, x: number, z: number, y: number) => { for (const a of [-1, 1]) for (const b of [-1, 1]) { const t = new Mesh(new TorusGeometry(0.17, 0.05, 10, 32), gold); t.rotation.x = Math.PI / 2; t.position.set(a * x, y, b * z); g.add(t); } };

    // the computer: carrier board, processor module, ports along the front edge, two rows of pins at the back
    const j = make(); box(j, board, 10, 0.17, 8, 0, 0, 0, 0.06); holes(j, 4.65, 3.65, 0.1); box(j, board, 7, 0.14, 4.5, -0.4, 0.62, -0.5); box(j, black, 7.1, 0.42, 0.6, -0.4, 0.3, 1.9);
    box(j, black, 2.4, 0.12, 2.4, -0.4, 0.76, -0.7, 0.03); box(j, steel, 1.5, 0.08, 1.5, -0.4, 0.85, -0.7, 0.02); for (const [x, z] of [[-3, -1.7], [-3, 0.2], [2.2, -1.7], [2.2, 0.2]]) box(j, black, 1.2, 0.1, 1.1, x, 0.74, z, 0.02);
    const port = (x: number, w: number, h: number, d: number, inside: string) => { box(j, steel, w, h, d, x, 0.1 + h / 2, 4.1 - d / 2 + 0.25, 0.05); box(j, std(inside, 0, 0.6), w * 0.82, h * 0.74, 0.06, x, 0.1 + h / 2, 4.345, 0); };
    port(3.7, 1.6, 1.35, 2.1, "#0a0a0a"); port(1.75, 1.35, 1.5, 1.6, "#c4161c"); port(0.1, 1.35, 1.5, 1.6, "#0a0a0a"); port(-1.7, 1.5, 0.58, 1.1, "#0a0a0a"); port(-3.5, 0.95, 0.36, 0.8, "#0a0a0a");
    box(j, black, 5.1, 0.26, 0.5, 1.4, 0.22, -3.5, 0.02); const pins = new InstancedMesh(new BoxGeometry(0.064, 0.62, 0.064), gold, 40), m = new Matrix4(); for (let i = 0; i < 40; i++) pins.setMatrixAt(i, m.makeTranslation(1.4 + ((i % 20) - 9.5) * 0.254, 0.62, -3.5 + (i < 20 ? -0.127 : 0.127))); j.add(pins);
    box(j, black, 2.2, 0.5, 0.5, -3.6, 0.32, -3.4, 0.03); box(j, white, 2.1, 0.12, 0.3, -3.6, 0.6, -3.4, 0.02);
    const heat = make(); box(heat, alu, 5.9, 0.35, 3.9, 0, 0, 0, 0.04); for (let i = 0; i < 17; i++) box(heat, alu, 0.11, 1.35, 3.9, -2.85 + i * 0.356, 0.8, 0, 0);

    // small boards, with the plug-in sockets on both sides
    const small = (pcb: Material, w: number, d: number) => { const g = make(), plug = (x: number, r: number) => { const s = box(g, white, 0.62, 0.3, 0.42, x, 0.2, 0, 0.03); s.rotation.y = r; const b = box(g, black, 0.44, 0.16, 0.05, x + Math.sign(x) * 0.22, 0.2, 0, 0); b.rotation.y = r; }; box(g, pcb, w, 0.16, d, 0, 0, 0, 0.06); holes(g, w / 2 - 0.27, d / 2 - 0.27, 0.09); plug(w / 2 - 0.25, Math.PI / 2); plug(-w / 2 + 0.25, -Math.PI / 2); return g; };
    const pulse = small(red, 2.54, 2.54); box(pulse, black, 0.6, 0.18, 0.36, 0, 0.17, 0.35, 0.02); box(pulse, glass, 0.26, 0.04, 0.24, 0.12, 0.27, 0.35, 0); box(pulse, new MeshStandardMaterial({ color: "#ff2a2a", emissive: "#ff1a1a", emissiveIntensity: 3 }), 0.1, 0.05, 0.1, -0.17, 0.27, 0.35, 0); box(pulse, black, 0.42, 0.09, 0.42, 0, 0.13, -0.35, 0.01); pads(pulse, 6, 0, -1.02, 0.09);
    const temp = small(red, 2.54, 2.54); box(temp, black, 0.26, 0.1, 0.26, 0, 0.13, 0.2, 0.01); box(temp, white, 0.95, 0.012, 0.95, 0, 0.085, 0.2, 0); pads(temp, 6, 0, -1.02, 0.09);
    const motion = small(navy, 2.54, 1.8); box(motion, steel, 0.34, 0.12, 0.34, 0, 0.14, 0, 0.01); pads(motion, 8, 0, 0.68, 0.09);
    const cam = make(); box(cam, board, 3.8, 0.16, 3.8, 0, 0, 0, 0.06); holes(cam, 1.62, 1.62, 0.09); box(cam, black, 2.9, 0.4, 2.9, 0, 0.26, 0, 0.12); tube(cam, black, 1.36, 0.75, 0, 0.8, 0, 1.45); for (let i = 0; i < 48; i++) { const a = (i / 48) * Math.PI * 2, r = box(cam, black, 0.09, 0.4, 0.07, Math.cos(a) * 1.44, 0.8, Math.sin(a) * 1.44, 0); r.rotation.y = -a; } const ring = new Mesh(new TorusGeometry(1.3, 0.075, 16, 80), steel); ring.rotation.x = Math.PI / 2; ring.position.y = 1.18; cam.add(ring); tube(cam, std("#050505", 0.2, 0.7), 1.2, 0.03, 0, 1.172, 0); box(cam, glass, 1.0, 0.05, 0.78, 0, 1.2, 0, 0); box(cam, white, 2.1, 0.3, 0.45, 0, -0.02, 2.0, 0.03);
    this.part = { jetson: j, heat, pulse, temp, motion, camera: cam };

    // one wire per sensor, from its edge to the computer
    const P = this.home, wire = (from: V3, to: V3, rise: number, color: string, thick = 0.075) => { const a = new Vector3(...from), b = new Vector3(...to), d = b.clone().sub(a), curve = new CatmullRomCurve3([a, a.clone().addScaledVector(d, 0.14).setY(a.y + 0.05), a.clone().addScaledVector(d, 0.5).setY(Math.max(a.y, b.y) + rise), b.clone().addScaledVector(d, -0.08).setY(b.y + rise * 0.7), b]);
      const mesh = new Mesh(new TubeGeometry(curve, 110, thick, 10), std("#120204", 0, 0.55)), dots = new InstancedMesh(new SphereGeometry(0.13, 14, 10), new MeshBasicMaterial({ color: new Color(color).multiplyScalar(1.7), toneMapped: false }), 5); dots.frustumCulled = false; this.all.add(mesh, dots); this.wires.push({ curve, mesh, count: mesh.geometry.index!.count, dots, color }); };
    const pin = (i: number): V3 => [1.4 + (i - 9.5) * 0.254, 0.95, -3.5];
    wire([P.pulse[0] + 1.2, P.pulse[1] + 0.2, P.pulse[2] + 0.06], pin(3), 1.5, "#ff4d52"); wire([P.pulse[0] + 1.2, P.pulse[1] + 0.2, P.pulse[2] - 0.12], pin(4), 1.75, "#45d6ee");
    wire([P.temp[0] + 1.2, P.temp[1] + 0.2, P.temp[2]], pin(1), 3.0, "#e3b1ff"); wire([P.motion[0] - 1.2, P.motion[1] + 0.2, P.motion[2]], pin(16), 3.0, "#ffffff"); wire([P.camera[0] - 1.9, P.camera[1], P.camera[2]], [4.7, 0.6, -2.2], 1.1, "#f5e663", 0.1);
  }
  private home: Record<"pulse" | "temp" | "motion" | "camera", V3> = { pulse: [-9.4, 1.6, -4.2], temp: [-9.2, 0.2, 3.6], motion: [9.3, 0.2, 4.0], camera: [9.8, 1.2, -4.0] };
  /** Where each sensor waits before the kit opens out: stacked over the computer. */
  private stack = { pulse: [-1.6, 3.1, 1.5], temp: [1.6, 3.1, 1.5], motion: [-1.6, 3.1, -1.4], camera: [1.5, 3.1, -1.4] } as Record<string, V3>;

  fit(w: number, h: number) { this.w = w; this.h = h; this.gl.setPixelRatio(Math.min(devicePixelRatio || 1, 1.75)); this.gl.setSize(w, h, false); this.cam.aspect = w / h; }
  frame(k: number, dt: number, pointer: { x: number; y: number }) {
    this.clock += dt; const t = this.clock, out = span(k, ...KIT.spread), lift = span(k, ...KIT.open) * (1 - span(k, ...KIT.close)), join = span(k, ...KIT.wires), P = this.part;
    this.turn += (this.spin - this.turn) * Math.min(1, dt * 5); this.all.rotation.y = mix(-0.75, -0.28, out) + mix(0, 0.5, lift) + 0.2 * span(k, 0.66, 1) + this.turn + pointer.x * 0.07;
    (["pulse", "temp", "motion", "camera"] as const).forEach((n, i) => { const a = this.stack[n], b = this.home[n], e = ease(clamp(out * 1.3 - i * 0.1)), up = Math.sin(e * Math.PI) * 1.6, sway = Math.sin(t * 0.9 + i * 1.7) * 0.09 * (1 - join); P[n].position.set(mix(a[0], b[0], e), mix(a[1], b[1], e) + up + sway, mix(a[2], b[2], e)); P[n].rotation.set((1 - e) * 0.1 + lift * 0.1, (1 - e) * i * 0.4, 0); });
    P.camera.rotation.x += 0.5 * out; P.camera.rotation.z = 0.16 * out; P.heat.position.set(-0.4, 1.07 + lift * 2.5, -0.5); P.heat.rotation.z = lift * 0.12;
    this.wires.forEach((wire, i) => { const on = ease(clamp(join * 1.4 - i * 0.08)); wire.mesh.visible = on > 0.001; wire.mesh.geometry.setDrawRange(0, Math.floor((wire.count * on) / 6) * 6); wire.dots.visible = on > 0.98; for (let d = 0; d < 5; d++) { const u = (t * 0.26 + d / 5 + i * 0.07) % 1; wire.curve.getPointAt(u, V); M.makeTranslation(V.x, V.y, V.z); wire.dots.setMatrixAt(d, M); } wire.dots.instanceMatrix.needsUpdate = true; });
    const narrow = this.phone || this.w / this.h < 0.9, slim = Math.max(1, (narrow ? 1.18 : 1.5) / this.cam.aspect), far = mix(30, 47, out) * mix(1, 0.93, lift) * slim, high = mix(0.42, 0.62, out) - pointer.y * 0.05; this.cam.position.set(0, Math.sin(high) * far, Math.cos(high) * far); this.cam.lookAt(0, mix(1.2, 0, out) + lift * 1.1, 0); this.cam.updateProjectionMatrix();
    const e = this.cam.projectionMatrix.elements; e[9] -= narrow ? 0.12 : 0.13; e[8] -= narrow ? 0 : mix(0.3, 0, out); this.cam.updateMatrixWorld(); this.cam.projectionMatrixInverse.copy(this.cam.projectionMatrix).invert(); this.all.updateMatrixWorld();
    for (const n of Object.keys(this.seen) as Part[]) { V.set(...SPOT[n]).applyMatrix4(P[n].matrixWorld).project(this.cam); this.seen[n].x = ((V.x + 1) / 2) * this.w; this.seen[n].y = ((1 - V.y) / 2) * this.h; }
    this.gl.render(this.scene, this.cam);
  }
  dispose() { this.scene.traverse((o) => { const m = o as Mesh; m.geometry?.dispose(); }); this.env.dispose(); this.gl.dispose(); this.gl.forceContextLoss(); }
}
type V3 = [number, number, number];
const V = new Vector3(), M = new Matrix4(), SPOT: Record<Part, V3> = { jetson: [-0.4, 0.95, -0.7], heat: [2.6, 1.4, 0], pulse: [0, 0.3, 0.35], temp: [0, 0.2, 0.2], motion: [0, 0.2, 0], camera: [0, 1.2, 0] };
