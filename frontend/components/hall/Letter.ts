import * as THREE from "three";

/** A letter of aged parchment: one bent sheet with folded flaps and a wax seal, painted here. It flutters in the air and rolls up as it turns into light. */
export interface Letter { group: THREE.Group; u: { uCurl: { value: number }; uFlutter: { value: number }; uHeat: { value: number }; uTime: { value: number } } }
const W = 0.56, H = 0.38, PX = 1024, PY = 696;
const rnd = (n: number) => { const s = Math.sin(n * 127.1 + 3.7) * 43758.5453; return s - Math.floor(s); };
const X = (x: number) => (x / W + 0.5) * PX, Y = (y: number) => (0.5 - y / H) * PY;
type Pt = [number, number];
const BOTTOM: Pt[] = [[-W / 2, -H / 2], [-0.03, 0.012], [0.03, 0.012], [W / 2, -H / 2]], TOP: Pt[] = [[-W / 2, H / 2], [-0.045, -0.034], [0, -0.052], [0.045, -0.034], [W / 2, H / 2]];

/** `ink`: the colour; `rise`: how high the surface lies there. */
function paint(back: boolean, font: string) {
  const make = () => { const c = document.createElement("canvas"); c.width = PX; c.height = PY; return c.getContext("2d")!; }, ink = make(), rise = make();
  const line = (g: CanvasRenderingContext2D, p: Pt[], close = false) => { g.beginPath(); p.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y)))); if (close) g.closePath(); };
  ink.fillStyle = "#d9bd8b"; ink.fillRect(0, 0, PX, PY); rise.fillStyle = "#808080"; rise.fillRect(0, 0, PX, PY);
  for (let i = 0; i < 46; i++) { const x = rnd(i) * PX, y = rnd(i + 60) * PY, r = 40 + rnd(i + 120) * 210, g = ink.createRadialGradient(x, y, 0, x, y, r), d = rnd(i + 180) < 0.55; g.addColorStop(0, d ? "rgb(122 78 34 / 0.13)" : "rgb(255 236 196 / 0.16)"); g.addColorStop(1, "rgb(0 0 0 / 0)"); ink.fillStyle = g; ink.fillRect(0, 0, PX, PY); }
  for (let i = 0; i < 2600; i++) { const x = rnd(i * 3) * PX, y = rnd(i * 3 + 1) * PY, a = rnd(i * 3 + 2) * 6.3, l = 4 + rnd(i) * 22, dark = i % 3; for (const [g, s] of [[ink, dark ? "rgb(92 58 24 / 0.10)" : "rgb(255 244 214 / 0.14)"], [rise, dark ? "rgb(0 0 0 / 0.09)" : "rgb(255 255 255 / 0.09)"]] as const) { g.strokeStyle = s; g.lineWidth = 1.3; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); g.stroke(); } }
  const crease = (p: Pt[], hard: number) => { for (const [w, a] of [[16, 0.10], [7, 0.16], [2.2, 0.42]]) { ink.strokeStyle = `rgb(74 42 14 / ${a * hard})`; ink.lineWidth = w; line(ink, p); ink.stroke(); } rise.strokeStyle = `rgb(20 20 20 / ${0.8 * hard})`; rise.lineWidth = 5; line(rise, p); rise.stroke(); rise.save(); rise.translate(0, 5); rise.strokeStyle = `rgb(255 255 255 / ${0.5 * hard})`; rise.lineWidth = 4; line(rise, p); rise.stroke(); rise.restore(); };
  // folded once each way before it was sealed, and creased a little since
  crease([[-W / 2, 0.004], [-0.1, -0.002], [0.12, 0.003], [W / 2, 0]], 0.4); crease([[-0.004, -H / 2], [0.003, 0], [0, H / 2]], 0.28);
  for (let i = 0; i < 7; i++) { const x = (rnd(i + 5) - 0.5) * W, y = (rnd(i + 25) - 0.5) * H, a = rnd(i + 45) * 6.3, l = 0.03 + rnd(i + 65) * 0.08; crease([[x, y], [x + Math.cos(a) * l * 0.5, y + Math.sin(a) * l * 0.5 + 0.004], [x + Math.cos(a) * l, y + Math.sin(a) * l]], 0.16); }
  if (!back) { crease([[-W / 2, H / 2], [-0.05, 0.0], [-W / 2, -H / 2]], 0.55); crease([[W / 2, H / 2], [0.05, 0.0], [W / 2, -H / 2]], 0.55); }
  else {
    ink.fillStyle = "rgb(46 22 8 / 0.86)"; ink.textAlign = "center"; ink.font = `600 150px ${font}`; ink.fillText("Merlin", PX / 2, PY * 0.52); ink.font = `500 62px ${font}`; ink.fillText("at the great table", PX / 2, PY * 0.68);
    ink.strokeStyle = "rgb(46 22 8 / 0.6)"; ink.lineWidth = 3; ink.beginPath(); ink.moveTo(PX * 0.3, PY * 0.57); ink.bezierCurveTo(PX * 0.45, PY * 0.54, PX * 0.6, PY * 0.60, PX * 0.72, PY * 0.56); ink.stroke();
  }
  // worn and browned towards the edge
  for (const [w, a] of [[150, 0.05], [80, 0.08], [38, 0.13], [14, 0.26]]) { ink.strokeStyle = `rgb(84 44 14 / ${a})`; ink.lineWidth = w; ink.strokeRect(0, 0, PX, PY); }
  const tex = (g: CanvasRenderingContext2D, colour: boolean) => { const t = new THREE.CanvasTexture(g.canvas); t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.anisotropy = 8; return t; };
  return { map: tex(ink, true), bump: tex(rise, false) };
}

/** A sheet inside an outline: a grid pulled onto it, so that it can bend. `lift` raises it towards its point. */
function sheet(nx: number, ny: number, at: (u: number, v: number) => Pt, z: (u: number, v: number) => number, flip = false) {
  const g = new THREE.BufferGeometry(), p: number[] = [], uv: number[] = [], index: number[] = [];
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++) { const [x, y] = at(i / nx, j / ny); p.push(x, y, z(i / nx, j / ny)); uv.push(flip ? 0.5 - x / W : x / W + 0.5, y / H + 0.5); }
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const a = j * (nx + 1) + i, b = a + 1, c = a + nx + 1, d = c + 1; if (flip) index.push(a, c, b, b, c, d); else index.push(a, b, c, b, d, c); }
  g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(index); g.computeVertexNormals(); return g;
}
/** The whole sheet: soft corners and an edge that is not quite straight. */
const whole = (u: number, v: number): Pt => {
  const x = u * 2 - 1, y = v * 2 - 1, c = Math.max(0, Math.abs(x) + Math.abs(y) - 1.86) * 0.05, edge = Math.max(Math.abs(x), Math.abs(y)) > 0.99 ? 1 : 0;
  return [(x * W) / 2 - Math.sign(x) * c + edge * (rnd(Math.round(u * 40) + v * 77) - 0.5) * 0.0036, (y * H) / 2 - Math.sign(y) * c + edge * (rnd(Math.round(v * 40) + u * 91) - 0.5) * 0.0036];
};
/** A triangular flap, from its fold (v = 0) to its rounded point (v = 1). */
const flap = (fold: number, tip: number) => (u: number, v: number): Pt => { const wide = (W / 2 - 0.004) * Math.max(1 - v, 0.0) + 0.045 * Math.sin(Math.min(1, v * 1.02) * Math.PI * 0.5) * (1 - v ** 6), x = (u * 2 - 1) * wide; return [x, fold + (tip - fold) * v * (1 - 0.06 * (u * 2 - 1) ** 2 * v)]; };

let art: { front: THREE.MeshStandardMaterial[]; geo: THREE.BufferGeometry[] } | null = null;
function parts() {
  if (art) return art;
  const font = getComputedStyle(document.querySelector("main")!).getPropertyValue("--font-hand") || "cursive", a = paint(false, font), b = paint(true, font);
  const paper = (t: typeof a) => new THREE.MeshStandardMaterial({ map: t.map, bumpMap: t.bump, bumpScale: 2.2, roughness: 0.82, side: THREE.DoubleSide });
  const face = paper(a), back = paper(b), wax = new THREE.MeshPhysicalMaterial({ color: "#7d0b0d", roughness: 0.26, clearcoat: 0.8, clearcoatRoughness: 0.25 });
  // the seal: a poured edge, a pressed bowl, and an M standing in it
  const ring = 56, rows = [[0, 0.0052], [0.026, 0.0050], [0.034, 0.0056], [0.0385, 0.0098], [0.047, 0.0104], [0.053, 0.0070], [0.055, 0.0]], p: number[] = [], index: number[] = [];
  rows.forEach(([r, z], j) => { for (let i = 0; i < ring; i++) { const q = (i / ring) * Math.PI * 2, wob = j > 3 ? 1 + 0.07 * Math.sin(q * 3 + 0.6) + 0.05 * Math.sin(q * 5 + 2) + 0.03 * Math.sin(q * 9) : 1; p.push(Math.cos(q) * r * wob, Math.sin(q) * r * wob, z); if (j < rows.length - 1) { const n = (i + 1) % ring; index.push(j * ring + i, (j + 1) * ring + i, j * ring + n, j * ring + n, (j + 1) * ring + i, (j + 1) * ring + n); } } });
  const disc = new THREE.BufferGeometry(); disc.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); disc.setAttribute("uv", new THREE.Float32BufferAttribute(new Array((p.length / 3) * 2).fill(0), 2)); disc.setIndex(index); disc.computeVertexNormals(); disc.translate(0, -0.044, 0.0085);
  const m = new THREE.Shape(([[-0.017, -0.017], [-0.017, 0.017], [-0.010, 0.017], [0, 0.003], [0.010, 0.017], [0.017, 0.017], [0.017, -0.017], [0.0105, -0.017], [0.0105, 0.006], [0, -0.008], [-0.0105, 0.006], [-0.0105, -0.017]] as Pt[]).map((q) => new THREE.Vector2(...q)));
  const letter = new THREE.ExtrudeGeometry(m, { depth: 0.0022, bevelEnabled: true, bevelSize: 0.0008, bevelThickness: 0.0008, bevelSegments: 2 }); letter.translate(0, -0.044, 0.0135);
  const belly = (u: number, v: number) => 0.0035 * Math.sin(u * Math.PI) * Math.sin(v * Math.PI);
  return (art = { front: [face, back, wax], geo: [sheet(26, 20, whole, belly), sheet(26, 20, whole, (u, v) => belly(u, v) - 0.0045, true), sheet(18, 10, flap(-H / 2 + 0.002, 0.010), (_u, v) => 0.0042 + 0.0022 * v), sheet(18, 12, flap(H / 2 - 0.002, -0.050), (u, v) => 0.0062 + 0.0032 * Math.sin(v * Math.PI * 0.9) + 0.004 * (u * 2 - 1) ** 2 * v * (1 - v) * 4), disc, letter] });
}

export function makeLetter(mirror: (m: THREE.MeshStandardMaterial, k: number) => void): Letter {
  const { front, geo } = parts(), u = { uCurl: { value: 0 }, uFlutter: { value: 0 }, uHeat: { value: 0 }, uTime: { value: 0 } }, group = new THREE.Group();
  const own = front.map((f) => {
    const m = f.clone(); mirror(m, 1.4);
    m.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, u);
      sh.vertexShader = `uniform float uCurl,uFlutter,uTime; varying vec3 vSheet;
        float bendOf(float y){ return y/mix(1.6,0.036,uCurl); }\n` + sh.vertexShader
        .replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>
          float turn_=bendOf(position.y)+0.10*uFlutter*cos(position.x*10.0+uTime*9.0); if(uCurl>0.001||uFlutter>0.001){ float c_=cos(turn_), s_=sin(turn_); objectNormal=vec3(objectNormal.x,objectNormal.y*c_-objectNormal.z*s_,objectNormal.y*s_+objectNormal.z*c_); }`)
        .replace("#include <begin_vertex>", `#include <begin_vertex>
          vSheet=position; { float R=mix(1.6,0.036,uCurl), a=bendOf(position.y), r=R-position.z+abs(a)*0.0011; if(uCurl>0.001) transformed=vec3(position.x,sin(a)*r,R-cos(a)*r);
          transformed.z+=uFlutter*(1.0-uCurl)*(0.011*sin(position.x*10.0+uTime*9.0)+0.007*sin(position.y*15.0-uTime*12.0+position.x*6.0)); }`);
      sh.fragmentShader = `uniform float uHeat; varying vec3 vSheet;
        float ph(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); } float pn(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(ph(i),ph(i+vec2(1,0)),f.x),mix(ph(i+vec2(0,1)),ph(i+vec2(1,1)),f.x),f.y); }\n` + sh.fragmentShader
        .replace("#include <clipping_planes_fragment>", `#include <clipping_planes_fragment>
          float gone_=pn(vSheet.xy*26.0)*0.7+pn(vSheet.xy*70.0)*0.3-(uHeat*2.2-1.15); if(gone_<0.0) discard;`)
        .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
          totalEmissiveRadiance+=diffuseColor.rgb*(0.10+0.5*uHeat)+vec3(1.0,0.62,0.24)*(1.6*smoothstep(0.16,0.0,gone_)*step(0.01,uHeat)+0.9*uHeat*uHeat);`);
    };
    m.customProgramCacheKey = () => "letter"; return m;
  });
  geo.forEach((g, i) => { const o = new THREE.Mesh(g, own[i === 1 ? 1 : i > 3 ? 2 : 0]); o.frustumCulled = false; group.add(o); });
  group.visible = false;
  return { group, u };
}
