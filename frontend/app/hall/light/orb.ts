import { add, AMBER, cross, curve, dice, GOLD, HOT, len, mix, norm, pathsOf, sub, WIDE, type Node, type Strands, type V3, type Web } from "@/components/hall/web";

/**
 * The amber orb from inside, in plain WebGL: the approved mockup's own drawing code. Three things are drawn one over the other: the amber air (very small, then stretched), the strands, and the lights.
 * What it costs is mostly not the drawing but bringing each picture to the screen, since the screen of a laptop hangs on the other graphics chip. So the canvas has a surface of its own (`desynchronized`): then only its own, smaller picture is carried over, not the whole window.
 */
const R = 14, F = 1.92, MOST = 0.7e6, SHARP = 2.4e6; // the orb's radius, the lens, the pixels of a picture at most, and those of the mockup
const GAP = 1000 / 30 - 1.4, IDLE = 14_000; // ms between two pictures (30 a second at most), and after which it comes to rest
export type Mood = "Ready" | "Listening" | "Thinking" | "Speaking";
export const MOODS: Record<Mood, { core: number; flow: number; pulse: number; pull: number }> = { Ready: { core: 1, flow: 0.045, pulse: 0.42, pull: 0 }, Listening: { core: 1.25, flow: -0.16, pulse: 0.8, pull: 1 }, Thinking: { core: 1.1, flow: 0.42, pulse: 1.5, pull: 0.35 }, Speaking: { core: 1.7, flow: 0.2, pulse: 1, pull: -0.5 } };

/* ---------- the viewer ---------- */
export interface View { c: V3; x: V3; y: V3; z: V3; asp: number; lens: number; off: number } // `off`: how far the picture is moved to the left, in half windows
/** `zoom` 0 is outside, before the flight; 1 is inside. `px` and `py`: where the mouse is, -1 to 1. `aside`, 0 to 1: it makes room for a list on the right. */
export function viewOf(asp: number, t: number, zoom: number, px: number, py: number, aside = 0): View {
  const home = Math.max(10.9, (9.7 * F) / asp), dist = home + (1 - zoom) ** 4 * 30, yaw = Math.sin(t * 0.07) * 0.1 + px * 0.1, pit = Math.sin(t * 0.05 + 1) * 0.04 - py * 0.06;
  const c: V3 = [Math.sin(yaw) * Math.cos(pit) * dist, Math.sin(pit) * dist, -Math.cos(yaw) * Math.cos(pit) * dist], z = norm([-c[0], -c[1], -c[2]]), x = norm(cross([0, 1, 0], z)); return { c, x, y: cross(z, x), z, asp, lens: F * (1 - 0.28 * aside), off: 0.29 * aside };
}
const dot = (a: V3, b: V3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
/** Where a point is in a window of w by h. */
export function where(v: View, p: V3, w: number, h: number): [number, number] { const a = sub(p, v.c), z = dot(a, v.z); return [((dot(a, v.x) * v.lens) / v.asp / z * 0.5 + 0.5 - v.off * 0.5) * w, (0.5 - (dot(a, v.y) * v.lens) / z * 0.5) * h]; }
/** What is under the mouse: the nearest light, or the middle of a topic. A little generous, since some are small. */
export function near(web: Web, v: View, x: number, y: number, w: number, h: number): { node: Node | null; topic: number } | null {
  let best: Node | null = null, least = 30;
  for (const n of web.nodes) { const s = where(v, n.p, w, h), d = Math.hypot(s[0] - x, s[1] - y); if (d < least) { least = d; best = n; } }
  if (best) return { node: best, topic: best.topic };
  const t = web.topics.findIndex((q) => { const s = where(v, q.p, w, h); return Math.hypot(s[0] - x, s[1] - y) < 34; }); return t < 0 ? null : { node: null, topic: t };
}

/* ---------- the orb itself: sparks, their web, and rays off the core ---------- */
const SPARKS = 900, OUTER = 560;
function shellOf(): { strands: Strands; points: number[] } {
  const d = dice(7), strands: Strands = { data: [], own: [] }, at: V3[] = [], points: number[] = [];
  for (let i = 0; i < SPARKS; i++) { const v = norm(d.ball()), r = R * (i < OUTER ? d.from(0.72, 0.98) : d.from(0.12, 0.7)); at.push([v[0] * r, v[1] * r, v[2] * r]); }
  for (let i = 0; i < OUTER; i += 2) { let b = -1, m = 1e9; for (let j = 0; j < OUTER; j++) if (j !== i) { const q = len(sub(at[i], at[j])); if (q < m && q > 0.7) { m = q; b = j; } } curve(strands, d, at[i], at[b], { c0: AMBER, c1: AMBER, a0: 0.22, a1: 0.22, w0: 0.013, w1: 0.013, d0: 0, seed: d.one(), own: -1, seg: 3, bend: 0.05 }); }
  for (let i = 0; i < 150; i++) { const v = norm(d.ball()), l = i < 110 ? d.from(1, 3.4) : d.from(5, 12); curve(strands, d, [0, 0, 0], [v[0] * l, v[1] * l, v[2] * l], { c0: HOT, c1: AMBER, a0: i < 110 ? 0.6 : 0.32, a1: 0, w0: 0.022, w1: 0.004, d0: 0, seed: d.one(), own: -1, seg: 9, bend: 0.05 }); }
  for (const s of at) points.push(...s, ...mix(AMBER, HOT, d.one()), d.from(0.1, 0.34) * (d.one() < 0.08 ? 1.9 : 1), 0, 1, d.one());
  return { strands, points };
}
const DOT = 10; // numbers of a light: place, colour, size, whether it breathes, whether it is a spark, seed
const lightsOf = (w: Web) => [...w.nodes.flatMap((n) => [...n.p, ...(n.needs ? mix(w.topics[n.topic].hue, GOLD, 0.8) : w.topics[n.topic].hue), n.size * (n.needs ? 1.75 : 1.05), n.needs ? 1 : 0, 0, n.seed]), ...w.topics.flatMap((t) => [...t.p, ...t.hue, 1.9, 0, 0, t.r % 1])];

/* ---------- shaders ---------- */
const CAM = `uniform vec3 uC,uX,uY,uZ;uniform vec3 uS;uniform float uQ,uO;vec3 cam(vec3 p){p-=uC;return vec3(dot(p,uX),dot(p,uY),dot(p,uZ));}vec4 prj(vec3 v){float w=max(v.z,.01);return vec4(v.x*uS.x/uS.y-uO*w,v.y*uS.x,0.,w);}`;
/** 1. The amber air inside the orb, for `n` topics. */
const AIR = (n: number) => [`attribute vec2 a;varying vec2 v;void main(){v=a;gl_Position=vec4(a,0,1);}`, `varying vec2 v;uniform vec3 uC,uX,uY,uZ,uS;uniform float uT,uCore,uO;uniform vec3 uP[${n}],uK[${n}];uniform float uR[${n}];
float h(vec3 p){p=fract(p*.3183+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float n(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fb(vec3 p){return n(p)*.55+n(p*2.1+3.)*.28+n(p*4.3+7.)*.17;}
void main(){vec3 d=normalize(uX*(v.x+uO)*uS.y/uS.x+uY*v.y/uS.x+uZ);float b=dot(uC,d),q=dot(uC,uC)-${R * R}.,D=b*b-q;vec3 c=vec3(.012,.005,.003);
if(D>0.){float s=sqrt(D),t1=-b+s,t0=max(0.,-b-s);if(t1>0.){vec3 e=(uC+d*t1);float m=fb(e*.34+vec3(0,uT*.05,0)),m2=fb((uC+d*mix(t0,t1,.45))*.5-uT*.04);float ch=(t1-t0)/${2 * R}.;
float ed=q>0.?smoothstep(0.,.10,ch):1.;c+=ed*vec3(.20,.058,.012)*ch*(.35+1.1*m*m2*2.);c+=ed*vec3(.42,.13,.025)*pow(max(0.,m-.42)*2.2,2.)*.55;
if(q>0.){float f=1.-s/${R}.;c+=ed*vec3(1.,.42,.1)*pow(f,4.)*1.1;}}}
float cd=length(cross(uC,d));c+=vec3(1.,.40,.10)*(.34*uCore/(1.+cd*cd*.55)+.10*uCore/(1.+cd*cd*.07));
for(int i=0;i<${n};i++){vec3 o=uP[i]-uC;float g=length(cross(o,d))/uR[i];c+=uK[i]*exp(-g*g*1.5)*.15*(.6+.8*fb(uP[i]+d*7.));}
gl_FragColor=vec4(c,1);}`];
const COPY = [`attribute vec2 a;varying vec2 v;void main(){v=a*.5+.5;gl_Position=vec4(a,0,1);}`, `varying vec2 v;uniform sampler2D s;void main(){vec2 p=v-.5;float g=fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5);vec3 c=texture2D(s,v).rgb*(1.-dot(p,p)*.85);gl_FragColor=vec4(c+(g-.5)/160.,1);}`];
/** 2. The strands. uQ keeps them as fine as in a picture of full size. */
const STRANDS = [`attribute vec3 p,t;attribute vec2 w;attribute vec4 c;attribute vec2 d;attribute float h;${CAM}varying vec4 vc;varying vec3 vd;varying float vh;void main(){vec3 a=cam(p),b=cam(p+t*.05);vec4 q=prj(a),r=prj(b);vec2 s=normalize(vec2((r.x/r.w-q.x/q.w)*uS.y,r.y/r.w-q.y/q.w)+1e-6);float px=max(w.y*uS.x*uS.z*.5/q.w,.75*uQ);vec2 o=vec2(-s.y,s.x)*w.x*(px*1.5+.8*uQ)*2./uS.z;q.xy+=vec2(o.x/uS.y,o.y)*q.w;gl_Position=a.z<.4?vec4(2,2,2,1):q;float f=clamp((a.z-2.5)*.3,0.,1.)*mix(1.,.35,clamp((a.z-9.)/12.,0.,1.));vc=vec4(c.rgb,c.a*f);vd=vec3(w.x*(px*1.5+.8*uQ),px,d.x*.105+d.y);vh=h;}`,
  `varying vec4 vc;varying vec3 vd;varying float vh;uniform float uFl,uPu,uHi,uDm,uQf;void main(){float g=vd.x/(vd.y+.35*uQf),e=exp(-g*g*2.2);float z=fract(vd.z-uFl),y=z-.5,pu=exp(-y*y*900.)+.25*exp(-y*y*90.);float k=mix(1.,mix(uDm,2.1,vh),uHi);vec3 c=vc.rgb*(.75+uPu*pu*2.6)+vec3(1.,.8,.55)*pu*uPu*.8;gl_FragColor=vec4(c*vc.a*e*k,1);}`];
/** 3. The lights: entries, the middles of the topics, sparks and the core. */
const LIGHTS = [`attribute vec3 p;attribute vec3 c;attribute vec4 s;attribute float h;${CAM}uniform float uT,uPull;varying vec4 vc;varying float vk,vh;void main(){vec3 q=p*(1.-uPull*s.z*.12);vec3 a=cam(q);gl_Position=a.z<.5?vec4(2,2,2,1):prj(a);float br=1.+s.y*.30*sin(uT*1.5+s.w*40.);gl_PointSize=clamp(s.x*uS.x*uS.z*.5/a.z*(s.y>.5?br:1.),2.,900.);float tw=.72+.28*sin(uT*(.5+s.w)+s.w*90.);vc=vec4(c,clamp((a.z-.6)*.4,0.,1.)*mix(1.,.4,clamp((a.z-9.)/14.,0.,1.))*mix(1.,tw,s.z));vk=s.z;vh=h;}`,
  `varying vec4 vc;varying float vk,vh;uniform float uHi,uDm;void main(){vec2 o=gl_PointCoord*2.-1.;float d=length(o);if(d>1.)discard;float f=1.-d;float k=mix(1.,mix(uDm,1.5,vh),uHi);vec3 c;if(vk>.5)c=vc.rgb*(exp(-d*d*9.)*.9+f*f*.12);else{float core=exp(-d*d*150.),in1=exp(-d*d*26.);c=vec3(1.,.97,.92)*core*1.5+vc.rgb*(in1*1.05+f*f*f*.36);}gl_FragColor=vec4(c*vc.a*k,1);}`];

/* ---------- drawing ---------- */
interface Program { p: WebGLProgram; u: (n: string) => WebGLUniformLocation | null; a: (n: string) => number }
type Part = { rib: WebGLBuffer; dots: WebGLBuffer; ribs: number; count: number; hot: Float32Array; hotDots: Float32Array; hotRib: WebGLBuffer | null; hotPts: WebGLBuffer | null };
/** Everything on the graphics chip. Made again when the chip has lost it. */
function painter(gl: WebGLRenderingContext) {
  const program = ([v, f]: string[]): Program => {
    const p = gl.createProgram()!; for (const [k, s] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, "precision highp float;" + f]] as const) { const h = gl.createShader(k)!; gl.shaderSource(h, s); gl.compileShader(h); if (!gl.getShaderParameter(h, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(h) ?? "shader"); gl.attachShader(p, h); }
    gl.linkProgram(p); const u = new Map<string, WebGLUniformLocation | null>(), a = new Map<string, number>();
    return { p, u: (n) => { if (!u.has(n)) u.set(n, gl.getUniformLocation(p, n)); return u.get(n)!; }, a: (n) => { if (!a.has(n)) a.set(n, gl.getAttribLocation(p, n)); return a.get(n)!; } };
  };
  const buffer = (d: number[] | Float32Array, how: number = gl.STATIC_DRAW) => { const b = gl.createBuffer()!; gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, d instanceof Float32Array ? d : new Float32Array(d), how); return b; };
  const copy = program(COPY), str = program(STRANDS), pts = program(LIGHTS), quad = buffer([-1, -1, 3, -1, -1, 3]), core = buffer([0, 0, 0, ...AMBER, 8, 0, 0, 0, 0, 0, 0, ...HOT, 3.6, 0, 0, 0], gl.DYNAMIC_DRAW);
  let air: Program | null = null, airs = 0;
  const part = (s: Strands, dots: number[], lit: boolean): Part => { const hot = new Float32Array(lit ? s.own.length : 0), hotDots = new Float32Array(lit ? dots.length / DOT : 0); return { rib: buffer(s.data), dots: buffer(dots), ribs: s.own.length, count: dots.length / DOT, hot, hotDots, hotRib: lit ? buffer(hot, gl.DYNAMIC_DRAW) : null, hotPts: lit ? buffer(hotDots, gl.DYNAMIC_DRAW) : null }; };
  const drop = (p: Part) => { for (const b of [p.rib, p.dots, p.hotRib, p.hotPts]) if (b) gl.deleteBuffer(b); };
  const shell = shellOf(), orb = part(shell.strands, shell.points, false); let tree: Part | null = null, web: Web | null = null;
  const tex = gl.createTexture()!, fbo = gl.createFramebuffer()!; let AW = 0, AH = 0;
  const airSize = (w: number, h: number) => { if (w === AW) return; AW = w; AH = h; gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); };
  airSize(384, 216); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
  const at = (g: Program, n: string, size: number, stride: number, o: number) => { const l = g.a(n); if (l < 0) return; gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, size, gl.FLOAT, false, stride * 4, o * 4); }, off = () => { for (let i = 0; i < 8; i++) gl.disableVertexAttribArray(i); };
  /** Which of it is lit: from a buffer, or nothing of it. */
  const lit = (g: Program, b: WebGLBuffer | null) => { if (b) { gl.bindBuffer(gl.ARRAY_BUFFER, b); at(g, "h", 1, 1, 0); } else gl.vertexAttrib1f(g.a("h"), 0); };

  return {
    load(w: Web) { if (tree) drop(tree); web = w; tree = part(w.strands, lightsOf(w), true); if (airs !== Math.max(1, w.topics.length)) { if (air) gl.deleteProgram(air.p); airs = Math.max(1, w.topics.length); air = program(AIR(airs)); } },
    /** Lights these and their ways to the core. */
    light(list: Node[]) {
      if (!tree || !web) return; const on = pathsOf(web, list), n = web.nodes.length, s = web.strands.own;
      for (let i = 0; i < s.length; i++) tree.hot[i] = on.own.has(s[i]) ? 1 : 0; tree.hotDots.fill(0); for (const i of on.nodes) tree.hotDots[i] = 1; for (const t of on.topics) tree.hotDots[n + t] = 1;
      gl.bindBuffer(gl.ARRAY_BUFFER, tree.hotRib); gl.bufferSubData(gl.ARRAY_BUFFER, 0, tree.hot); gl.bindBuffer(gl.ARRAY_BUFFER, tree.hotPts); gl.bufferSubData(gl.ARRAY_BUFFER, 0, tree.hotDots);
    },
    draw(view: View, W: number, H: number, fine: number, t: number, flow: number, core_: number, now: { pulse: number; pull: number }, hi: number) {
      if (!web || !tree || !air) return; const topics = web.topics.length ? web.topics : [{ p: [0, 0, 0] as V3, hue: [0, 0, 0] as V3, r: 1 }];
      const put = (g: Program) => { const u = g.u; gl.useProgram(g.p); gl.uniform3fv(u("uC"), view.c); gl.uniform3fv(u("uX"), view.x); gl.uniform3fv(u("uY"), view.y); gl.uniform3fv(u("uZ"), view.z); gl.uniform3f(u("uS"), view.lens, view.asp, H); gl.uniform1f(u("uO"), view.off); gl.uniform1f(u("uQ"), fine); gl.uniform1f(u("uQf"), fine); gl.uniform1f(u("uHi"), hi); gl.uniform1f(u("uDm"), 0.22); gl.uniform1f(u("uT"), t); };
      if (len(view.c) > R) airSize(1152, 648); else airSize(384, 216); // from outside its edge has to be sharp
      gl.disable(gl.BLEND); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, AW, AH); put(air); gl.uniform1f(air.u("uCore"), core_); gl.uniform3fv(air.u("uP"), topics.flatMap((q) => q.p)); gl.uniform3fv(air.u("uK"), topics.flatMap((q) => q.hue)); gl.uniform1fv(air.u("uR"), topics.map((q) => q.r)); off(); gl.bindBuffer(gl.ARRAY_BUFFER, quad); at(air, "a", 2, 2, 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H); gl.useProgram(copy.p); off(); at(copy, "a", 2, 2, 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      put(str); gl.uniform1f(str.u("uFl"), flow); gl.uniform1f(str.u("uPu"), now.pulse);
      for (const p of [orb, tree]) { if (!p.ribs) continue; off(); gl.bindBuffer(gl.ARRAY_BUFFER, p.rib); at(str, "p", 3, WIDE, 0); at(str, "t", 3, WIDE, 3); at(str, "w", 2, WIDE, 6); at(str, "c", 4, WIDE, 8); at(str, "d", 2, WIDE, 12); lit(str, p.hotRib); gl.drawArrays(gl.TRIANGLE_STRIP, 0, p.ribs); }
      put(pts); gl.uniform1f(pts.u("uPull"), now.pull);
      const dots = (b: WebGLBuffer, hot: WebGLBuffer | null, n: number) => { if (!n) return; off(); gl.bindBuffer(gl.ARRAY_BUFFER, b); at(pts, "p", 3, DOT, 0); at(pts, "c", 3, DOT, 3); at(pts, "s", 4, DOT, 6); lit(pts, hot); gl.drawArrays(gl.POINTS, 0, n); };
      dots(tree.dots, tree.hotPts, tree.count); dots(orb.dots, null, orb.count);
      gl.uniform1f(pts.u("uHi"), 0); gl.bindBuffer(gl.ARRAY_BUFFER, core); gl.bufferSubData(gl.ARRAY_BUFFER, 24, new Float32Array([7 * core_])); gl.bufferSubData(gl.ARRAY_BUFFER, 64, new Float32Array([3.4 * Math.sqrt(core_)])); dots(core, null, 2);
    },
  };
}

/** What the page wants to see. `rest`: something is being read, or listed, over it, so it comes to a halt. `still`: the owner wants little motion. `aside`: a list stands on the right. `go`: the entries are here, so the flight may begin. */
export interface Wish { web: Web; lit: Node[] | null; rest: boolean; aside: boolean; still: boolean; go: boolean }
export interface Orb { wake: (again?: boolean) => void; point: (x: number, y: number) => void; under: (x: number, y: number) => ReturnType<typeof near>; at: (p: V3) => [number, number]; end: () => void }
/** Runs it. `mood` and `voice` are asked once for each picture: what Merlin does, and how loud he is, 0 to 1. `drawn` is told after each. Null where there is no graphics chip to draw with. */
export function orbOn(canvas: HTMLCanvasElement, wish: () => Wish, mood: () => Mood, voice: (dt: number) => number, drawn: () => void): Orb | null {
  const gl = canvas.getContext("webgl", { alpha: false, antialias: false, depth: false, powerPreference: "low-power", desynchronized: true }); if (!gl) return null;
  let paint: ReturnType<typeof painter> | null = painter(gl), W = 1, H = 1, fine = 1, raf = 0, timer: ReturnType<typeof setTimeout> | undefined, gone = false;
  let last = 0, woken = performance.now(), T = 0, flow = 0, zoom = wish().still ? 1 : 0, cool = 1, hi = 0, aside = 0, mx = 0, my = 0, px = 0, py = 0, view = viewOf(1.6, 0, 1, 0, 0), web: Web | null = null, lit: Node[] | null = null;
  const now = { ...MOODS.Ready }, count = window as unknown as { __drawn?: number }; // counted for the tests
  const size = () => { const area = window.innerWidth * window.innerHeight, dpr = window.devicePixelRatio || 1, k = Math.min(dpr, Math.sqrt(MOST / area)); W = canvas.width = Math.max(1, Math.floor(window.innerWidth * k)); H = canvas.height = Math.max(1, Math.floor(window.innerHeight * k)); fine = Math.max(0.5, k / Math.min(dpr, Math.sqrt(SHARP / area))); wake(); };
  const draw = (dt: number) => {
    const w = wish(), m = mood(), g = MOODS[m], k = Math.min(1, dt * 3.2), rest = w.rest || (m === "Ready" && performance.now() - woken > IDLE);
    if (w.web !== web) { web = w.web; paint!.load(web); lit = null; } if (w.lit && w.lit !== lit) paint!.light(w.lit); lit = w.lit;
    cool += ((rest || w.still ? 0 : 1) - cool) * Math.min(1, dt * 2.2); T += dt * cool; for (const q of ["core", "flow", "pulse", "pull"] as const) now[q] += (g[q] - now[q]) * k; flow += dt * now.flow * cool;
    if (w.go && zoom < 1) zoom = w.still ? 1 : Math.min(1, zoom + dt / 3.4); px += (mx - px) * k * cool; py += (my - py) * k * cool; hi += ((w.lit ? 1 : 0) - hi) * Math.min(1, dt * 9);
    const to = w.aside && window.innerWidth > 900 ? 1 : 0; aside = w.still || Math.abs(to - aside) < 0.004 ? to : aside + (to - aside) * Math.min(1, dt * 5);
    const loud = voice(dt), beat = m === "Speaking" ? 0.72 + 0.6 * loud : 1 + 0.05 * Math.sin(T * 1.1); // the core follows his voice
    view = viewOf(W / H, T, zoom, px, py, aside); paint!.draw(view, W, H, fine, T, flow, now.core * beat, now, hi); count.__drawn = (count.__drawn ?? 0) + 1; drawn();
    const settled = Math.abs(now.core - g.core) < 0.01 && (hi < 0.01 || hi > 0.99);
    return !((rest || (w.still && m === "Ready")) && zoom >= 1 && aside === to && performance.now() - woken > 700 && (hi < 0.01 || hi > 0.99) && (cool < 0.02 && (w.rest || settled))); // whether another picture is needed
  };
  const tick = () => { timer = undefined; raf = requestAnimationFrame((t) => { raf = 0; if (gone || document.hidden || !paint) return; if (t - last < GAP) return tick(); const dt = Math.min(0.05, (t - last) / 1000); last = t; if (draw(dt)) timer = setTimeout(tick, GAP - 9); }); }; // between two pictures nothing runs at all
  function wake(again = true) { if (again) woken = performance.now(); if (!gone && paint && !raf && !timer && !document.hidden) tick(); }
  const seen = () => { if (!document.hidden) wake(); }, lost = (e: Event) => { e.preventDefault(); paint = null; web = null; }, found = () => { paint = painter(gl); wake(); };
  window.addEventListener("resize", size); document.addEventListener("visibilitychange", seen); canvas.addEventListener("webglcontextlost", lost); canvas.addEventListener("webglcontextrestored", found); size();
  return {
    wake, at: (p) => where(view, p, window.innerWidth, window.innerHeight), under: (x, y) => near(wish().web, view, x, y, window.innerWidth, window.innerHeight),
    point: (x, y) => { mx = (x / window.innerWidth) * 2 - 1; my = (y / window.innerHeight) * 2 - 1; wake(); },
    end: () => { gone = true; clearTimeout(timer); cancelAnimationFrame(raf); window.removeEventListener("resize", size); document.removeEventListener("visibilitychange", seen); canvas.removeEventListener("webglcontextlost", lost); canvas.removeEventListener("webglcontextrestored", found); },
  };
}
