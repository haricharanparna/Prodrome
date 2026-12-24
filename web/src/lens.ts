// The camera the opening is filmed with: things out of focus go soft, bright things glow, and the edges darken a little.
import { Color, DepthTexture, GLSL3, HalfFloatType, Mesh, OrthographicCamera, PlaneGeometry, RawShaderMaterial, Scene, UnsignedByteType, UnsignedIntType, Vector2, WebGLRenderTarget, type PerspectiveCamera, type WebGLRenderer } from "three";

const V = "precision highp float; in vec3 position; out vec2 uv; void main(){ uv = position.xy * .5 + .5; gl_Position = vec4(position.xy, 0., 1.); }", F = "precision highp float; in vec2 uv; out vec4 o;\n";
/** Half size: how much each place is shut in by what stands close around it, which is where soft shadows gather. */
const SHADE = F + `uniform sampler2D uDepth; uniform vec2 uRange, uSize; uniform float uClose;
float at(vec2 p){ float d = texture(uDepth, p).r; return uRange.x * uRange.y / (uRange.y - (uRange.y - uRange.x) * d); }
float near(float gap){ return clamp(gap, -1.1, 1.1) * (1. - smoothstep(1.1, 2.6, abs(gap))); }
void main(){ float z = at(uv), turn = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056, .00583715)))) * 3.14159, sum = 0.; vec2 wide = vec2(uSize.y / uSize.x, 1.) * min(.16, .95 / z);
  for (int i = 0; i < 7; i++) { float r = (float(i) + .6) / 7., a = turn + float(i) * 2.399963; vec2 s = vec2(cos(a), sin(a)) * wide * r; float g = near(z - at(uv + s)) + near(z - at(uv - s)); sum += smoothstep(.03, .75, g) * (1.25 - .6 * r); }
  o = vec4(vec3(1. - clamp(sum / 7. * 1.25, 0., .86) * uClose), 1.); }`;
/** Half size: the picture, and how far out of focus each place is (below 0 is nearer than the focus, above 0 is farther). */
const FOCUS = F + `uniform sampler2D uPic, uDepth, uShade; uniform vec2 uRange, uPx; uniform float uAt, uSoft;
float shade(){ return (texture(uShade, uv + uPx * vec2(1.5, .5)).r + texture(uShade, uv + uPx * vec2(-.5, 1.5)).r + texture(uShade, uv + uPx * vec2(-1.5, -.5)).r + texture(uShade, uv + uPx * vec2(.5, -1.5)).r) * .25; }
void main(){ float d = texture(uDepth, uv).r, z = uRange.x * uRange.y / (uRange.y - (uRange.y - uRange.x) * d), k = 1. / uAt - 1. / z; k = sign(k) * max(0., abs(k) - .045) * 5.5; float s = shade(); o = vec4(min(texture(uPic, uv).rgb * vec3(s, s * s, s * s), vec3(5.)), clamp(k, -1., 1.) * uSoft); }`;
const SOFT = F + `uniform sampler2D uPic; uniform vec2 uPx; uniform float uWide; uniform int uN;
void main(){ vec4 me = texture(uPic, uv); vec3 sum = me.rgb; float all = 1., front = 0., n = float(uN); for (int i = 1; i <= uN; i++) { float r = sqrt(float(i) / n) * uWide, a = float(i) * 2.399963; vec4 s = texture(uPic, uv + vec2(cos(a), sin(a)) * r * uPx); float reach = abs(s.a) * uWide; if (s.a > me.a) reach = min(reach, abs(me.a) * uWide * 1.2); float w = smoothstep(r - 1.5, r + 1.5, reach); sum += s.rgb * w; all += w; if (s.a < -.05) front += w; }
  o = vec4(sum / all, clamp(max(abs(me.a), front / n * 2.2), 0., 1.)); }`;
const BRIGHT = F + "uniform sampler2D uPic; void main(){ vec3 c = texture(uPic, uv).rgb; float m = max(c.r, max(c.g, c.b)); o = vec4(c * smoothstep(.45, 1.5, m), 1.); }";
const SPREAD = F + "uniform sampler2D uPic; uniform vec2 uPx; void main(){ vec3 c = texture(uPic, uv).rgb * .204; for (int i = 1; i < 5; i++) { float w = i == 1 ? .180 : i == 2 ? .124 : i == 3 ? .066 : .028; c += (texture(uPic, uv + uPx * float(i) * 1.6).rgb + texture(uPic, uv - uPx * float(i) * 1.6).rgb) * w; } o = vec4(c, 1.); }";
const PRINT = F + `uniform sampler2D uPic, uBlur, uGlowMap, uDepth, uShade; uniform vec2 uRange, uSize, uPx; uniform float uFx, uSeed, uLight, uHurt; uniform vec2 uEnd;
float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233)) + uSeed) * 43758.5453); }
float shade(vec2 p){ return (texture(uShade, p + uPx * vec2(1.5, .5)).r + texture(uShade, p + uPx * vec2(-.5, 1.5)).r + texture(uShade, p + uPx * vec2(-1.5, -.5)).r + texture(uShade, p + uPx * vec2(.5, -1.5)).r) * .25; }
vec3 look(vec2 at){ vec4 b = texture(uBlur, at); float s = mix(1., shade(at), step(.001, uFx)); return mix(texture(uPic, at).rgb * vec3(s, s * s, s * s), b.rgb, smoothstep(.06, .30, b.a) * step(.001, uFx)); }
void main(){ vec2 q = uv - .5, m = q * vec2(uSize.x / uSize.y, 1.); float far = dot(m, m), split = uFx * (.0022 + .005 * uHurt) * far * 3.; vec3 c = vec3(look(uv + q * split).r, look(uv).g, look(uv - q * split).b);
  float d = texture(uDepth, uv).r, z = uRange.x * uRange.y / (uRange.y - (uRange.y - uRange.x) * d); vec2 e = m - uEnd; c += uLight * vec3(1.30, .25, .11) * exp(-dot(e, e) * 11.) * (1. - exp(-z * z * .0016));   // light far down the vessel
  vec2 hop = (uEnd * vec2(uSize.y / uSize.x, 1.) + .5 - uv) / 14.; vec3 ray = vec3(0.); float jig = hash(floor(uv * uSize)); for (int i = 0; i < 9; i++) ray += texture(uGlowMap, uv + hop * (float(i) + jig)).rgb * (1. - float(i) / 9.); c += ray * .055 * uFx * min(1., uLight * 2.);   // shafts of light between the cells
  c += texture(uGlowMap, uv).rgb * .70 * uFx; c *= 1. - uFx * .62 * smoothstep(.12, 1.05, far);
  c = c / (1. + max(0., max(c.r, max(c.g, c.b)) - .8) * .5); c = mix(c, c * c * (3. - 2. * min(c, vec3(1.))), .22 * uFx); c = pow(c, vec3(1. / 1.55)); c += (hash(floor(uv * uSize)) - .5) * .035 * uFx; o = vec4(c, 1.); }`;

export class Lens {
  /** Where it is focused, how soft the rest is, how strong the film look is, how much light comes from the far end and where that is. */
  at = 4; /** How dark the shadows are where things nearly touch. */ close = 1; soft = 1; fx = 1; light = 0; hurt = 0; end = new Vector2();
  private pic!: WebGLRenderTarget; private a!: WebGLRenderTarget; private b!: WebGLRenderTarget; private c!: WebGLRenderTarget; private d!: WebGLRenderTarget; private e!: WebGLRenderTarget; private quad = new Mesh(new PlaneGeometry(2, 2)); private room = new Scene(); private flat = new OrthographicCamera(-1, 1, 1, -1, 0, 1); private seed = 0; private made = false; taps = 36;
  private pass = Object.fromEntries(Object.entries({ SHADE, FOCUS, SOFT, BRIGHT, SPREAD, PRINT }).map(([k, fragmentShader]) => [k, new RawShaderMaterial({ glslVersion: GLSL3, vertexShader: V, fragmentShader, depthTest: false, depthWrite: false, uniforms: Object.fromEntries(["uPic", "uDepth", "uBlur", "uShade", "uGlowMap", "uRange", "uAt", "uSoft", "uPx", "uWide", "uN", "uFx", "uSeed", "uLight", "uHurt", "uSize", "uEnd", "uClose"].map((n) => [n, { value: null as unknown }])) })])) as Record<string, RawShaderMaterial>;
  constructor(private gl: WebGLRenderer) { this.quad.frustumCulled = false; this.room.add(this.quad); }
  fit(w: number, h: number, samples: number) {
    this.drop(); const make = (x: number, y: number, o = {}) => new WebGLRenderTarget(Math.max(2, Math.round(x)), Math.max(2, Math.round(y)), { type: HalfFloatType, depthBuffer: false, ...o }); this.pic = make(w, h, { samples, depthBuffer: true, depthTexture: new DepthTexture(Math.round(w), Math.round(h), UnsignedIntType) }); this.a = make(w / 2, h / 2); this.b = make(w / 2, h / 2); this.c = make(w / 6, h / 6); this.d = make(w / 6, h / 6); this.e = make(w / 2, h / 2, { type: UnsignedByteType }); this.made = true;
  }
  private run(name: string, to: WebGLRenderTarget | null, set: Record<string, unknown>) { const m = this.pass[name]; for (const k in set) m.uniforms[k].value = set[k]; this.quad.material = m; this.gl.setRenderTarget(to); this.gl.render(this.room, this.flat); }
  shoot(scene: Scene, cam: PerspectiveCamera) {
    const { gl, pic, a, b, c, d, e } = this, range = new Vector2(cam.near, cam.far), px = (t: WebGLRenderTarget, x = 1, y = 1) => new Vector2(x / t.width, y / t.height); this.seed = (this.seed + 0.37) % 7; gl.setRenderTarget(pic); gl.render(scene, cam);
    if (this.fx > 0.001) {
      this.run("SHADE", e, { uDepth: pic.depthTexture, uRange: range, uSize: new Vector2(pic.width, pic.height), uClose: this.close });
      this.run("FOCUS", a, { uShade: e.texture, uPx: px(e), uPic: pic.texture, uDepth: pic.depthTexture, uRange: range, uAt: this.at, uSoft: this.soft }); this.run("SOFT", b, { uPic: a.texture, uPx: px(a), uWide: a.height * 0.021, uN: this.taps });
      this.run("BRIGHT", c, { uPic: b.texture }); for (const s of [1, 2.4]) { this.run("SPREAD", d, { uPic: c.texture, uPx: px(c, s, 0) }); this.run("SPREAD", c, { uPic: d.texture, uPx: px(c, 0, s) }); }
    }
    this.run("PRINT", null, { uShade: e.texture, uPx: px(e), uPic: pic.texture, uBlur: b.texture, uGlowMap: c.texture, uDepth: pic.depthTexture, uRange: range, uSize: new Vector2(pic.width, pic.height), uFx: this.fx, uSeed: this.seed, uLight: this.light, uHurt: this.hurt, uEnd: this.end });
  }
  private drop() { if (this.made) for (const t of [this.pic, this.a, this.b, this.c, this.d, this.e]) { t.depthTexture?.dispose(); t.dispose(); } }
  dispose() { this.drop(); this.quad.geometry.dispose(); Object.values(this.pass).forEach((m) => m.dispose()); }
}
export const NIGHT = new Color(0.156, 0.0046, 0.0138);
