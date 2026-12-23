import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { BLOW, blows, ease, GLASS, hold, PAGE } from "./acts";
import { fireMean, mirrors } from "./stage";

/** What the members work with, on the table before them. `job`: how much they are at it, `poke`: seconds since they were clicked, `t`: the same clock their hands follow. */
export interface Prop { group: THREE.Group; tick: (job: number, poke: number, t: number) => void }
type Make = () => Prop;
const TOP = 0.8, span = (x: number, a: number, b: number) => Math.min(1, Math.max(0, (x - a) / (b - a)));
/** Real things get a little of the firelight, as the rest of the furniture does. */
export function stuff(color: string, rough: number, metal = 0, shine = 0.6) { const m = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal }); mirrors(m, shine); m.userData.lit = m.color.clone().multiplyScalar(metal ? 0.10 : 0.16); return m; }
export const warm = (list: THREE.MeshStandardMaterial[]) => { const f = fireMean(); for (const m of list) { m.emissive.copy(m.userData.lit); m.emissiveIntensity = f; m.envMapIntensity = m.userData.mirror * f; } };
export const box = (w: number, h: number, d: number, x = 0, y = 0, z = 0, rz = 0) => new THREE.BoxGeometry(w, h, d).rotateZ(rz).translate(x, y, z);
export const pole = (r0: number, r1: number, h: number, x: number, y: number, z: number, n = 20) => new THREE.CylinderGeometry(r1, r0, h, n).translate(x, y, z);
export const join = (all: THREE.BufferGeometry[]) => mergeGeometries(all.map((g) => (g.index ? g.toNonIndexed() : g)))!;
/** A solid through rounded rectangles, one above the other: height, half as wide, half as deep, how far along z. The bend between them is smooth where they are close. */
const cast = (rows: [number, number, number, number][], n = 40, square = 0.32) => {
  const p: number[] = [], ix: number[] = [], sg = (v: number) => Math.sign(v) * Math.abs(v) ** square;
  for (const [y, w, d, z] of rows) for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2; p.push(sg(Math.cos(a)) * w, y, z + sg(Math.sin(a)) * d); }
  for (let j = 0; j < rows.length - 1; j++) for (let i = 0; i < n; i++) { const a = j * n + i, b = j * n + ((i + 1) % n); ix.push(a, a + n, b, b, a + n, b + n); }
  for (const j of [0, rows.length - 1]) { const at = p.length / 3, [y, w, d, z] = rows[j]; p.push(0, y, z); for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2; p.push(sg(Math.cos(a)) * w, y, z + sg(Math.sin(a)) * d); } for (let i = 0; i < n; i++) { const a = at + 1 + i, b = at + 1 + ((i + 1) % n); if (j) ix.push(at, b, a); else ix.push(at, a, b); } }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setIndex(ix); g.setAttribute("uv", new THREE.Float32BufferAttribute(new Float32Array((p.length / 3) * 2), 2)); g.computeVertexNormals(); return g;
};
const spun = (rows: [number, number][], n = 36) => new THREE.LatheGeometry(rows.map(([r, y]) => new THREE.Vector2(r, y)), n);
const group = (...o: THREE.Object3D[]) => { const g = new THREE.Group(); g.add(...o); g.traverse((c) => { if ((c as THREE.Mesh).isMesh) c.castShadow = !((c as THREE.Mesh).material as THREE.Material).transparent; }); return g; };
const glow = (fragmentShader: string, uniforms: Record<string, THREE.IUniform>, more: THREE.ShaderMaterialParameters = {}) => new THREE.ShaderMaterial({ uniforms, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, vertexShader: "varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader, ...more });

/* the reaper's hourglass */
const hourglass: Make = () => {
  const oak = stuff("#2a1a10", 0.55), brass = stuff("#9a6a2a", 0.3, 0.9, 1.6), H = 0.105;
  const glassAt = (y: number) => { const t = Math.abs(y) / 0.092, up = ease(Math.min(1, t / 0.62)); return 0.0042 + 0.0455 * up ** 0.85 * Math.sqrt(1 - 0.62 * Math.max(0, (t - 0.55) / 0.45) ** 2); }, rows = Array.from({ length: 65 }, (_, i) => -0.092 + (0.184 * i) / 64);
  const glass = new THREE.Mesh(new THREE.LatheGeometry(rows.map((y) => new THREE.Vector2(glassAt(y), y)), 48), new THREE.MeshPhysicalMaterial({ color: "#cfe0ea", roughness: 0.05, transparent: true, opacity: 0.20, side: THREE.DoubleSide, depthWrite: false })); mirrors(glass.material as THREE.Material, 1.4);
  const turnedPost: [number, number][] = [[0, -H], [0.0085, -H], [0.0085, -0.092], [0.0055, -0.088], [0.0072, -0.080], [0.0042, -0.070], [0.0058, -0.045], [0.0062, -0.020], [0.0046, -0.012], [0.0082, -0.005], [0.0088, 0], [0.0082, 0.005], [0.0046, 0.012], [0.0062, 0.020], [0.0058, 0.045], [0.0042, 0.070], [0.0072, 0.080], [0.0055, 0.088], [0.0085, 0.092], [0.0085, H], [0, H]];
  const posts = [...[0, 1, 2].map((i) => spun(turnedPost, 16).translate(Math.cos(i * 2.094 + 0.5) * 0.064, 0, Math.sin(i * 2.094 + 0.5) * 0.064)), ...[-1, 1].map((s) => new THREE.TorusGeometry(0.0445, 0.0030, 8, 48).rotateX(Math.PI / 2).translate(0, s * 0.0935, 0))];
  const caps = [-1, 1].map((s) => spun([[0, -0.011], [0.075, -0.011], [0.079, -0.008], [0.079, -0.003], [0.076, 0.002], [0.070, 0.005], [0.064, 0.006], [0.062, 0.010], [0.058, 0.012], [0, 0.012]], 48).rotateX(s < 0 ? 0 : Math.PI).translate(0, s * H, 0));
  // Sand: two bodies that fill and empty, and the thread between them. In the glass's own space, so "down" turns with it.
  const u = { uRun: { value: 0 }, uFlip: { value: 1 }, uGlow: { value: 0 } }, sand = new THREE.Mesh(new THREE.LatheGeometry(rows.map((y) => new THREE.Vector2(glassAt(y) * 0.92, y)), 28), new THREE.ShaderMaterial({ uniforms: u, side: THREE.DoubleSide,
    vertexShader: "varying vec3 vP; void main(){ vP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `uniform float uRun,uFlip,uGlow; varying vec3 vP; float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      void main(){ float y=vP.y*uFlip, r=length(vP.xz); bool top=y>0.0&&y<0.075*(1.0-uRun)-0.12*r*uRun+0.004, low=y<0.0&&y<-0.092+0.075*uRun-0.35*r*(1.0-uRun*0.6)+0.012; if(!top&&!low) discard;
      float g=0.8+0.35*h(floor(vP.xz*900.0)+floor(vP.y*900.0)); gl_FragColor=vec4(vec3(0.80,0.52,0.22)*g*(0.34+0.9*uGlow),1.0); }` }));
  const fall = new THREE.Mesh(new THREE.CylinderGeometry(0.0009, 0.0012, 0.09, 8), new THREE.MeshBasicMaterial({ color: "#e0a050" }));
  const turn = group(new THREE.Mesh(join(posts), brass), new THREE.Mesh(join(caps), oak), sand, glass), g = new THREE.Group(); g.add(turn, fall); g.scale.setScalar(1.3); g.position.set(0.02, TOP + 1.3 * (H + 0.011), 0.735); fall.position.y = -0.046;
  return { group: g, tick(job, _p, t) {
    const n = Math.floor(t / GLASS), v = t % GLASS, k = ease((v - 0.35) / 0.6); // turned once a round while at work; the sand goes on by itself
    const angle = (n + k) * Math.PI; turn.rotation.z = angle; turn.position.y = 0.05 * Math.sin(k * Math.PI);
    u.uFlip.value = Math.cos(angle) >= 0 ? 1 : -1; u.uRun.value = v < 0.65 ? 1 : span(v, 0.95, GLASS - 0.4);
    fall.visible = v > 0.95 && v < GLASS - 0.4; u.uGlow.value = 0.35 * job; warm([oak, brass]);
  } };
};

/* Codex's keyboard and screen of light */
const CODE = `async fn audit(entry: &Entry) -> Verdict {
    let claims = parse_metrics(&entry.body)?;
    let mut ledger = Ledger::open("council")?;
    for claim in claims.iter().filter(|c| c.unit.is_some()) {
        let sigma = residual(claim.value, recompute(claim)?);
        if sigma > TOLERANCE { return Verdict::Mismatch(sigma); }
        ledger.push(hash(claim) ^ nonce);
    }
    orb.pulse(Frequency::hz(432.0)).await?;
    Ok(Verdict::Verified)
}
#[derive(Clone, Debug, Serialize)]
struct Rune { id: u64, glyph: char, bound_to: Seat }
impl Drop for Rune {
    fn drop(&mut self) { FORGE.release(self.id); }
}
let mesh = tessellate(&nurbs, 1e-4)
    .par_iter().map(|q| q.normal().cross(wind))
    .reduce(|| Vec3::ZERO, |a, b| a + b);
while let Some(evt) = bus.recv().await {
    match evt.stage {
        Stage::Ingested => queue.push_back(evt.id),
        Stage::Auditing => spinlock.acquire(evt.id),
        _ => trace!("skip {:?}", evt),
    }
}
SELECT id, sha256(payload) FROM entries
  WHERE rating <> 'noise' ORDER BY created_at DESC;
unsafe { asm!("rdtsc", out("eax") lo, out("edx") hi); }
const K: [u32; 4] = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5];
git rebase --autosquash origin/main && cargo test -q
test result: ok. 128 passed; 0 failed; 0 ignored`.split("\n");
const terminal: Make = () => {
  const c = document.createElement("canvas"), PX = 36; c.width = 1024; c.height = PX * CODE.length; const g = c.getContext("2d")!; g.font = "600 25px Consolas, 'Cascadia Mono', monospace"; g.textBaseline = "middle";
  const tint = (w: string) => (/^(async|fn|let|mut|for|in|if|return|struct|impl|while|match|unsafe|const|SELECT|FROM|WHERE|ORDER|BY|DESC|Some|Ok)$/.test(w) ? "#c9a2ff" : /^["'].*/.test(w) ? "#9be7a8" : /^[\d.x]+[\da-f]*$/.test(w) ? "#ffc27a" : /^[A-Z]/.test(w) ? "#7fd4ff" : "#d8e4ff");
  CODE.forEach((l, i) => { let x = 24; for (const w of l.match(/"[^"]*"|'[^']*'|\w+|\s+|[^\w\s]/g) ?? []) { g.fillStyle = tint(w); g.fillText(w, x, i * PX + PX / 2); x += g.measureText(w).width; } });
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.NoColorSpace; tex.wrapT = THREE.RepeatWrapping; tex.anisotropy = 8;
  const u = { uOn: { value: 0 }, uTime: { value: 0 }, uTex: { value: tex }, uN: { value: CODE.length }, uHit: { value: 0 } };
  const keys = new THREE.Mesh(new THREE.PlaneGeometry(0.56, 0.17).rotateX(-Math.PI / 2 + 0.10), glow(`uniform float uOn,uTime,uHit; varying vec2 vUv; float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
    void main(){ vec2 g=vec2(vUv.x*14.0+floor((1.0-vUv.y)*5.0)*0.25,(1.0-vUv.y)*5.0), i=floor(g), f=fract(g)-0.5; if(i.y>3.5&&vUv.x>0.28&&vUv.x<0.72){ f.x=(vUv.x-0.5)*1.05; i.x=99.0; } vec2 q=abs(f)-vec2(0.36,0.33); float d=max(q.x,q.y);
      float edge=smoothstep(0.09,0.0,abs(d+0.03)), fill=smoothstep(0.02,-0.04,d), beat=floor(uTime*11.0), p=0.0; for(int k=0;k<4;k++){ float b=beat-float(k); if(h(vec2(i.x*3.1+b,i.y*7.7+b*1.3))>0.965) p=max(p,1.0-(uTime*11.0-b)/4.0); }
      float come=smoothstep(0.0,0.25,uOn*1.5-abs(vUv.x-0.5)*1.0); vec3 c=vec3(0.45,0.42,1.0); gl_FragColor=vec4((c*(edge*1.0+fill*0.16)+vec3(0.80,0.85,1.0)*fill*p*1.1+c*fill*uHit)*come,1.0); }`, u));
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(0.94, 0.57), glow(`uniform sampler2D uTex; uniform float uOn,uTime,uN,uHit; varying vec2 vUv;
    void main(){ vec2 uv=vUv; if(!gl_FrontFacing) uv.x=1.0-uv.x; float open=smoothstep(0.0,0.5,uOn), tall=smoothstep(0.3,1.0,uOn); if(abs(uv.x-0.5)>open*0.5||abs(uv.y-0.5)>max(0.006,tall*0.5)) discard;
      float rows=13.0, T=uTime*2.6, head=floor(T), y=(1.0-uv.y)*rows-0.35, r=floor(y); float line=head-(rows-2.0)+r; vec4 t=vec4(0.0); float len=fract(T)*1.25;
      if(r>=0.0&&line<=head){ float v=mod(line,uN); t=texture2D(uTex,vec2(uv.x*1.02,1.0-(v+fract(y))/uN)); if(line==head){ t*=step(uv.x,len); t+=vec4(vec3(1.0),1.0)*step(abs(uv.x-len-0.012),0.008)*step(abs(fract(y)-0.5),0.36); } }
      vec2 e=min(uv,1.0-uv)*vec2(0.94,0.57); float rim=smoothstep(0.006,0.0,min(e.x,e.y)), scan=0.92+0.08*sin(uv.y*420.0); vec3 c=vec3(0.45,0.42,1.0);
      gl_FragColor=vec4((c*(0.13+0.9*rim)+t.rgb*t.a*2.1)*scan*smoothstep(0.0,0.2,uOn)*(0.96+0.04*sin(uTime*37.0))+c*uHit*0.25,1.0); }`, u));
  keys.position.set(0, TOP + 0.045, 0.675); screen.position.set(0, 1.20, 1.0); screen.rotation.x = 0.16; keys.renderOrder = 3; screen.renderOrder = 4;
  const g2 = new THREE.Group(); g2.add(keys, screen); keys.raycast = screen.raycast = () => {};
  return { group: g2, tick(job, poke, t) { const on = Math.max(job, poke < 2.9 ? hold(poke, 0, 0.35, 2.3, 2.9) : 0); g2.visible = on > 0.01; if (!g2.visible) return; u.uOn.value = on; u.uTime.value = t * (poke < 2.9 ? 1.5 : 1); u.uHit.value = poke > 1.75 && poke < 2.6 ? Math.exp(-(poke - 1.75) * 5) : 0; } };
};

/* Claude's book */
const book: Make = () => {
  const hide = stuff("#4a1a12", 0.6), page = stuff("#d8c294", 0.85), W = 0.19, H = 0.27;
  const leaf = (bend: number) => { const g = new THREE.PlaneGeometry(W, H, 12, 1).rotateX(-Math.PI / 2).translate(W / 2, 0, 0), p = g.getAttribute("position"); for (let i = 0; i < p.count; i++) { const x = p.getX(i) / W; p.setY(i, bend * Math.sin(Math.min(1, x * 1.15) * Math.PI) * 0.6 + 0.010 * (1 - x)); } g.computeVertexNormals(); return g; };
  const c = document.createElement("canvas"); c.width = 256; c.height = 364; const g = c.getContext("2d")!; g.fillStyle = "#d8c294"; g.fillRect(0, 0, 256, 364);
  for (let i = 0; i < 21; i++) { const y = 34 + i * 14.6; if (i === 7 || i === 14) continue; g.fillStyle = "rgb(60 34 14 / 0.62)"; let x = 28; while (x < 224) { const w = 7 + ((x * 7 + i * 31) % 23); g.fillRect(x, y, Math.min(w, 226 - x), 3.2); x += w + 5; } } g.fillStyle = "#8e1d14"; g.fillRect(28, 32, 24, 26);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8; const print = stuff("#ffffff", 0.85); print.map = tex; print.emissiveMap = tex; print.side = THREE.DoubleSide; print.userData.lit.setScalar(0.13);
  const stack = join([-1, 1].flatMap((s) => [box(W, 0.018, H, (s * W) / 2, 0.013, 0)])), covers = join([-1, 1].map((s) => box(W + 0.012, 0.006, H + 0.02, (s * (W + 0.008)) / 2, 0.002, 0)));
  const right = new THREE.Mesh(leaf(0.016), print), left = new THREE.Mesh(leaf(0.016).scale(-1, 1, 1), print), flying = new THREE.Mesh(leaf(0.05), print); right.position.y = left.position.y = 0.024; flying.position.y = 0.026;
  const o = group(new THREE.Mesh(covers, hide), new THREE.Mesh(stack, page), right, left, flying); o.position.set(0, TOP + 0.05, 0.70); o.rotation.set(-0.30, Math.PI, 0, "YXZ"); // its foot towards the reader
  return { group: o, tick(job, _p, t) { const v = t % PAGE, k = ease((v - 0.2) / 0.8) * (job > 0.3 || Math.floor(t / PAGE) % 4 === 0 ? 1 : 0); flying.visible = k > 0.001 && k < 0.999; flying.rotation.z = k * Math.PI; warm([hide, page, print]); } };
};

/* Claude Code's anvil, on a block beside the chair */
const anvil: Make = () => {
  const iron = stuff("#2b2d31", 0.42, 0.85, 1.7), oak = stuff("#4a2e18", 0.75), hot = new THREE.MeshStandardMaterial({ color: "#3a1408", emissive: "#ff5a14", roughness: 0.6 }); mirrors(hot, 0.2);
  // As a smith's anvil is cast: feet drawn out at the corners, a narrow waist, a broad body, a steel face with its two holes, a step, and a horn that rises to its point.
  const Z = 0.36, body = cast([[0.735, 0.070, 0.100, Z], [0.742, 0.073, 0.103, Z], [0.752, 0.072, 0.101, Z], [0.762, 0.060, 0.082, Z], [0.774, 0.044, 0.064, Z], [0.790, 0.033, 0.053, Z], [0.804, 0.031, 0.052, Z], [0.818, 0.035, 0.062, Z], [0.830, 0.042, 0.080, Z + 0.002], [0.842, 0.046, 0.096, Z + 0.003], [0.872, 0.047, 0.101, Z + 0.004]]);
  const face = cast([[0.871, 0.0475, 0.098, Z - 0.006], [0.873, 0.0490, 0.099, Z - 0.006], [0.888, 0.0490, 0.099, Z - 0.006], [0.8895, 0.0478, 0.098, Z - 0.006]], 48, 0.18), step = cast([[0.845, 0.040, 0.020, Z + 0.104], [0.876, 0.041, 0.020, Z + 0.104], [0.878, 0.039, 0.019, Z + 0.104]], 32, 0.22);
  const horn = new THREE.CylinderGeometry(1, 1, 1, 28, 18).rotateX(Math.PI / 2), hp = horn.getAttribute("position"); for (let i = 0; i < hp.count; i++) { const k = hp.getZ(i) + 0.5, r = 0.039 * Math.sqrt(Math.max(0, 1 - k ** 1.7)) + 0.0015, x = hp.getX(i), y = hp.getY(i); hp.setXYZ(i, x * r, 0.8745 - r * 0.86 * (1 - y) + 0.006 * k * k, Z + 0.118 + k * 0.165); } horn.computeVertexNormals();
  const holes = [box(0.013, 0.0012, 0.013, 0.018, 0.8898, Z - 0.082), pole(0.0050, 0.0050, 0.0012, -0.020, 0.8898, Z - 0.084, 14)], dark = stuff("#050506", 0.9), bolts = [0, 1, 2, 3].map((i) => pole(0.0075, 0.0065, 0.008, (i % 2 ? 1 : -1) * 0.060, 0.758, Z + (i < 2 ? 1 : -1) * 0.086, 6));
  const log = new THREE.CylinderGeometry(0.115, 0.127, 0.735, 72, 12), lp = log.getAttribute("position"); for (let i = 0; i < lp.count; i++) { const a = Math.atan2(lp.getZ(i), lp.getX(i)), y = lp.getY(i), flat = Math.hypot(lp.getX(i), lp.getZ(i)); if (flat < 0.02) continue; const k = 1 + 0.012 * Math.sin(a * 23 + 2 * Math.sin(y * 9)) + 0.010 * Math.sin(a * 5 + 1) - 0.010 * Math.abs(Math.sin(a * 11.5 + y * 3)); lp.setX(i, lp.getX(i) * k); lp.setZ(i, lp.getZ(i) * k); } log.computeVertexNormals(); log.translate(0, 0.3675, Z);
  const hoop = (y: number, r: number) => [spun([[r, y - 0.016], [r + 0.0045, y - 0.015], [r + 0.0050, y], [r + 0.0045, y + 0.015], [r, y + 0.016]], 48).translate(0, 0, Z), ...[0, 1, 2, 3, 4, 5].map((i) => new THREE.SphereGeometry(0.0052, 8, 6).translate(Math.cos(i * 1.047) * (r + 0.004), y, Z + Math.sin(i * 1.047) * (r + 0.004)))];
  // The iron in the fire: brightest where the hammer falls, dark towards its cold end.
  const c = document.createElement("canvas"); c.width = 64; c.height = 4; const cg = c.getContext("2d")!, warmth = cg.createLinearGradient(0, 0, 64, 0); for (const [k, v] of [[0, "#ffffff"], [0.45, "#ffd9b0"], [0.72, "#a03c14"], [1, "#140402"]] as const) warmth.addColorStop(k, v); cg.fillStyle = warmth; cg.fillRect(0, 0, 64, 4); const heat = new THREE.CanvasTexture(c); heat.colorSpace = THREE.SRGBColorSpace; hot.emissiveMap = heat;
  const bar = cast([[-0.098, 0.0125, 0.0085, 0], [-0.096, 0.0142, 0.0100, 0], [0.060, 0.0142, 0.0100, 0], [0.095, 0.0110, 0.0088, 0], [0.098, 0.0095, 0.0070, 0]], 20, 0.4), bp = bar.getAttribute("position"), bu = bar.getAttribute("uv"); for (let i = 0; i < bp.count; i++) bu.setXY(i, 1 - (bp.getY(i) + 0.098) / 0.196, 0.5); bar.rotateX(Math.PI / 2).translate(0, 0.899, Z + 0.022);
  const o = group(new THREE.Mesh(join([body, face, step, horn, ...bolts, ...hoop(0.62, 0.119), ...hoop(0.14, 0.127)]), iron), new THREE.Mesh(join(holes), dark), new THREE.Mesh(log, oak), new THREE.Mesh(bar, hot));
  o.position.set(0.615, 0, 0);
  return { group: o, tick(job, poke, t) { const hit = Math.max(job * blows(t % BLOW, [0.55], 1)[1], poke < 2.4 ? blows(poke, [0.5, 1, 1.6], 1)[1] : 0); hot.emissiveIntensity = (0.35 + 1.1 * job + (poke < 2.4 ? 1 : 0) + 3.2 * hit) * fireMean(); warm([iron, oak, dark]); } };
};

/* Gemini's map of the stars */
const STARS: [number, number, number][] = Array.from({ length: 46 }, (_, i) => { const y = 1 - (2 * (i + 0.5)) / 46, r = Math.sqrt(1 - y * y), a = i * 2.39996; return [Math.cos(a) * r, y, Math.sin(a) * r]; });
const stars: Make = () => {
  const u = { uOn: { value: 0 }, uTime: { value: 0 }, uPx: { value: 1000 } }, at = new THREE.Float32BufferAttribute(STARS.flat(), 3), seed = new THREE.Float32BufferAttribute(STARS.map((_, i) => ((i * 0.618) % 1)), 1), g = new THREE.BufferGeometry(); g.setAttribute("position", at); g.setAttribute("aSeed", seed);
  const where = `attribute float aSeed; uniform float uOn,uTime; vec3 place(){ float a=uTime*0.35, c=cos(a), s=sin(a); vec3 p=vec3(position.x*c-position.z*s,position.y,position.x*s+position.z*c); return p*0.215*mix(0.15,1.0,uOn)*vec3(1.0,0.82,1.0); }`;
  const points = new THREE.Points(g, new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexShader: `${where} uniform float uPx; varying float vK; void main(){ vK=uOn*(0.55+0.45*sin(uTime*(1.5+3.0*aSeed)+aSeed*40.0)); vec4 mv=modelViewMatrix*vec4(place(),1.0); gl_Position=projectionMatrix*mv; gl_PointSize=uPx*(0.028+0.036*aSeed*aSeed)/-mv.z; }`, fragmentShader: "varying float vK; void main(){ vec2 q=abs(gl_PointCoord-0.5)*2.0; float r=length(q), star=exp(-r*r*14.0)+0.55*exp(-(q.x*q.y)*130.0)*smoothstep(1.0,0.1,r); gl_FragColor=vec4(vec3(0.62,0.80,1.0)*star*vK*2.2,1.0); }" }));
  const pairs: number[] = []; STARS.forEach((a, i) => { STARS.map((b, j) => [Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]), j] as const).sort((x, y) => x[0] - y[0]).slice(1, 3).forEach(([, j]) => { if ((i * 7 + j) % 3) pairs.push(i, j); }); });
  const lg = new THREE.BufferGeometry(); lg.setAttribute("position", at); lg.setAttribute("aSeed", seed); lg.setIndex(pairs);
  const lines = new THREE.LineSegments(lg, new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexShader: `${where} void main(){ gl_Position=projectionMatrix*modelViewMatrix*vec4(place(),1.0); }`, fragmentShader: "uniform float uOn; void main(){ gl_FragColor=vec4(vec3(0.24,0.42,0.95)*uOn*1.1,1.0); }" }));
  const o = new THREE.Group(); o.add(points, lines); o.position.set(0, 1.20, 0.72); points.raycast = lines.raycast = () => {}; points.frustumCulled = lines.frustumCulled = false; points.renderOrder = lines.renderOrder = 4;
  points.onBeforeRender = (r) => { u.uPx.value = r.domElement.height; };
  return { group: o, tick(job, poke, t) { const on = Math.max(job, poke > 1 && poke < 3.6 ? hold(poke, 1, 1.4, 2.8, 3.6) : 0); o.visible = on > 0.01; u.uOn.value = on; u.uTime.value = t; } };
};

const PROPS: Record<string, Make> = { scythe: hourglass, typing: terminal, hops: book, hammer: anvil, staff: stars };
export const propOf = (move: string): Prop | null => PROPS[move]?.() ?? null;
