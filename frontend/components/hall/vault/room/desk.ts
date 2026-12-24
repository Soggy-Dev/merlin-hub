import * as THREE from "three";
import { ease, spring } from "../../acts";
import { box, join, pole, stuff } from "../../Props";
import { fireMean } from "../../stage";

/** What the banker works with, on the counter before him. Everything is in his own space: he looks along +z, and the counter's top is at .80. No figure of the owner's is ever written here: the ledger holds strokes, not numbers. */
export const TOP = 0.803;
export const AT = {
  book: new THREE.Vector3(0, TOP, 0.58), page: 0.0265, well: new THREE.Vector3(-0.285, TOP + 0.038, 0.545), stack: new THREE.Vector3(0.315, TOP, 0.445), purse: new THREE.Vector3(-0.345, TOP, 0.465),
  scale: new THREE.Vector3(0.525, TOP, 0.545), arm: 0.112, stamp: new THREE.Vector3(0.268, TOP, 0.575), mark: new THREE.Vector3(0.095, TOP, 0.58),
};
export const COIN = { r: 0.021, h: 0.0066 }, PEN = 0.05, KNOB = 0.082; // from the nib to where the quill is held; from the stamp's foot to its knob
const W = 0.19, H = 0.27, UP = new THREE.Vector3(0, 1, 0);
/** Height of the page under a point: it rises a little towards its middle. */
export const paper = (x: number) => AT.page + TOP + 0.0095 * Math.sin(Math.min(1, (Math.abs(x) / W) * 1.15) * Math.PI) - 0.002 * (Math.abs(x) / W);

const strokes = (g: CanvasRenderingContext2D, w: number, h: number, blank: boolean) => {
  g.clearRect(0, 0, w, h); if (blank) return; g.lineCap = "round"; g.strokeStyle = "rgb(44 26 12 / 0.86)"; g.lineWidth = 2.6;
  for (let r = 0; r < 14; r++) { const y = h * ((r + 0.62) / 14); let x = w * 0.09; for (let n = 0; x < w * 0.9; n++) { const gap = x > w * 0.56 && x < w * 0.66; if (gap) { x = w * 0.67; continue; } const long = 16 + ((r * 37 + n * 53) % 34); g.beginPath(); g.moveTo(x, y); for (let i = 1; i <= 7; i++) g.lineTo(x + (long * i) / 7, y + Math.sin(i * 2.1 + r + n * 3) * (4 + ((n + r) % 3) * 1.6)); g.stroke(); x += long + 9; } }
};
function sheet(w: number, h: number, paint: (g: CanvasRenderingContext2D) => void) { const c = document.createElement("canvas"); c.width = w; c.height = h; paint(c.getContext("2d")!); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
const leaf = (bend: number) => { const g = new THREE.PlaneGeometry(W, H, 14, 1).rotateX(-Math.PI / 2).translate(W / 2, 0, 0), p = g.getAttribute("position"); for (let i = 0; i < p.count; i++) { const x = p.getX(i) / W; p.setY(i, bend * Math.sin(Math.min(1, x * 1.15) * Math.PI) - 0.002 * x); } g.computeVertexNormals(); return g; };

/** The same leaf for the other side of the book, with its faces still turned up. */
const other = (g: THREE.BufferGeometry, z = 1) => { g.scale(-1, 1, z); if (z > 0) { const i = g.index!; for (let n = 0; n < i.count; n += 3) { const t = i.getX(n); i.setX(n, i.getX(n + 1)); i.setX(n + 1, t); } } return g; };

export class Desk {
  group = new THREE.Group(); quill = new THREE.Group(); stamp = new THREE.Group(); scroll = new THREE.Group(); coin: THREE.Mesh; loose: THREE.Mesh[]; pans: THREE.Group[]; tilt = { x: 0, v: 0 }; swing = { x: 0, v: 0 };
  private beam = new THREE.Group(); private flying: THREE.Mesh; private made: THREE.MeshStandardMaterial[] = []; private trash: { dispose: () => void }[] = []; private ink = { uTex: { value: null as THREE.Texture | null }, uRow: { value: 6 } }; private old = { uTex: { value: null as THREE.Texture | null }, uRow: { value: 6 } }; private bent: [THREE.BufferGeometry, number][] = []; private seal = { uK: { value: 0 }, uHot: { value: 0 } };
  constructor() {
    const mat = (c: string, rough: number, metal = 0, shine = 0.6) => { const m = stuff(c, rough, metal, shine); this.made.push(m); return m; }, add = (g: THREE.BufferGeometry, m: THREE.Material, to: THREE.Object3D = this.group) => { const o = new THREE.Mesh(g, m); this.trash.push(g, m); to.add(o); return o; };
    const hide = mat("#3a1218", 0.55), edge = mat("#cdb482", 0.85), gold = mat("#e6b850", 0.27, 0.9, 1.9), dark = mat("#17181d", 0.35, 0.2, 1.1), white = mat("#e8e4da", 0.7), red = mat("#8e1420", 0.42, 0, 0.9), steel = mat("#9fb0c4", 0.3, 0.9, 1.5);

    // the ledger: ruled for accounts, half full, with a leaf that turns
    const ruled = sheet(256, 364, (g) => { g.fillStyle = "#e3d2a6"; g.fillRect(0, 0, 256, 364); g.strokeStyle = "rgb(70 100 130 / 0.35)"; g.lineWidth = 1; for (let i = 1; i < 14; i++) { g.beginPath(); g.moveTo(10, (364 * i) / 14); g.lineTo(246, (364 * i) / 14); g.stroke(); } g.strokeStyle = "rgb(160 40 30 / 0.5)"; g.lineWidth = 1.6; for (const x of [0.61, 0.8]) { g.beginPath(); g.moveTo(256 * x, 8); g.lineTo(256 * x, 356); g.stroke(); } });
    const print = mat("#ffffff", 0.85); print.map = print.emissiveMap = ruled; print.side = THREE.DoubleSide; print.userData.lit.setScalar(0.15); const lines = sheet(256, 364, (g) => strokes(g, 256, 364, false)); this.trash.push(ruled, lines); this.ink.uTex.value = lines;
    const book = new THREE.Group(); book.position.copy(AT.book); this.group.add(book);
    add(join([-1, 1].map((s) => box(W + 0.014, 0.006, H + 0.022, (s * (W + 0.008)) / 2, 0.003, 0))), hide, book); add(join([-1, 1].map((s) => box(W, 0.018, H, (s * W) / 2, 0.0155, 0))), edge, book); add(join([-1, 1].flatMap((x) => [-1, 1].map((z) => box(0.026, 0.0075, 0.026, x * (W - 0.004), 0.0032, z * (H / 2 - 0.004))))), gold, book);
    add(leaf(0.0095), print, book).position.y = AT.page; add(other(leaf(0.0095)), print, book).position.y = AT.page; this.flying = add(leaf(0.03), print, book); this.flying.position.y = AT.page + 0.002; (print as THREE.Material).name = "page";
    // He reads from the far side, so his lines run from the spine outwards on his right-hand page, and away from the viewer is up.
    const wrote = (u: Record<string, THREE.IUniform>, frag: string) => { const m = new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, side: THREE.DoubleSide, vertexShader: "varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: frag }); return m; };
    const pen = "vec2 p=vec2(vUv.x,1.0-vUv.y); vec4 t=texture2D(uTex,vec2(p.x,1.0-p.y));", mine = add(leaf(0.0095).scale(-1, 1, -1), wrote(this.ink, `uniform sampler2D uTex; uniform float uRow; varying vec2 vUv; void main(){ ${pen} float r=floor(p.y*14.0), now_=floor(uRow); if(r>now_||(r==now_&&p.x>0.09+0.82*fract(uRow))) discard; gl_FragColor=vec4(t.rgb/max(t.a,0.01),t.a);\n#include <colorspace_fragment>\n }`), book); mine.position.y = AT.page + 0.0006;
    const full = add(leaf(0.0095).scale(1, 1, -1), wrote({ uTex: this.ink.uTex }, `uniform sampler2D uTex; varying vec2 vUv; void main(){ vec2 p=vec2(1.0-vUv.x,1.0-vUv.y); vec4 t=texture2D(uTex,vec2(p.x,1.0-p.y)); gl_FragColor=vec4(t.rgb/max(t.a,0.01),t.a*0.8);\n#include <colorspace_fragment>\n }`), book); full.position.y = AT.page + 0.0006; mine.renderOrder = full.renderOrder = 1;
    // what is written on the leaf that turns: underneath the page he has just filled, on top the one before it
    const under = new THREE.Mesh(leaf(0.03).scale(1, 1, -1), (mine.material as THREE.ShaderMaterial).clone()), over = new THREE.Mesh(leaf(0.03).scale(1, 1, -1), (full.material as THREE.ShaderMaterial).clone()), um = under.material as THREE.ShaderMaterial, om = over.material as THREE.ShaderMaterial;
    um.uniforms = this.old; om.uniforms = { uTex: this.ink.uTex }; this.old.uTex = this.ink.uTex; um.side = THREE.FrontSide; om.side = THREE.BackSide; under.renderOrder = over.renderOrder = 1; this.flying.add(under, over); this.trash.push(under.geometry, over.geometry, um, om);
    this.bent = [[this.flying.geometry, 0], [under.geometry, -0.0006], [over.geometry, 0.0006]];
    const mark = add(new THREE.PlaneGeometry(0.085, 0.085).rotateX(-Math.PI / 2), wrote(this.seal, `uniform float uK,uHot; varying vec2 vUv; void main(){ vec2 p=(vUv-0.5)*2.0; float r=length(p); vec2 q=abs(fract(vec2(p.x+p.y,p.x-p.y)*1.55+0.5)-0.5); float net=smoothstep(0.13,0.09,min(q.x,q.y))*step(r,0.66), ring=smoothstep(0.05,0.02,abs(r-0.82)); float a=max(net,ring)*uK*(0.82+0.18*sin(p.x*41.0)*sin(p.y*37.0)); gl_FragColor=vec4(mix(vec3(0.42,0.03,0.04),vec3(2.6,1.5,0.4),uHot),a);\n#include <colorspace_fragment>\n }`)); mark.position.copy(AT.mark).setY(paper(AT.mark.x) + 0.0012); mark.renderOrder = 2;

    // inkwell and quill. The nib is the quill's origin, and it points up along y.
    add(new THREE.LatheGeometry([[0.001, 0], [0.031, 0], [0.033, 0.008], [0.027, 0.026], [0.015, 0.034], [0.016, 0.041], [0.011, 0.042], [0.01, 0.03]].map(([x, y]) => new THREE.Vector2(x, y)), 24), dark).position.set(AT.well.x, TOP, AT.well.z); add(new THREE.TorusGeometry(0.0155, 0.0024, 8, 24).rotateX(Math.PI / 2), gold).position.set(AT.well.x, TOP + 0.041, AT.well.z);
    const vane = new THREE.PlaneGeometry(0.052, 0.215, 8, 18).translate(0, 0.21, 0), v = vane.getAttribute("position"); for (let i = 0; i < v.count; i++) { const y = (v.getY(i) - 0.1025) / 0.215, x = v.getX(i) / 0.026, k = Math.sin(Math.min(1, y * 1.05 + 0.03) * Math.PI) ** 0.55 * (1 - 0.35 * y); v.setX(i, x * 0.026 * k * (x > 0 ? 1 : 0.62) + 0.05 * y * y); v.setZ(i, 0.012 * Math.abs(x) * k + 0.004 * Math.sin(y * 34 + x * 2) * Math.abs(x)); } vane.computeVertexNormals(); const plume = mat("#d9dfe8", 0.8); plume.side = THREE.DoubleSide; plume.userData.lit.multiplyScalar(1.5); add(vane, plume, this.quill);
    add(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([0, 0.1, 0.2, 0.315].map((y) => new THREE.Vector3(0.05 * Math.max(0, (y - 0.1025) / 0.215) ** 2, y, 0))), 18, 0.0026, 6), white, this.quill); add(new THREE.ConeGeometry(0.0028, 0.02, 8).rotateX(Math.PI).translate(0, 0.01, 0), dark, this.quill); this.group.add(this.quill);

    // coins: a few stacks that stay, three that are counted, and one that is thrown
    const disc = new THREE.CylinderGeometry(COIN.r, COIN.r, COIN.h * 0.94, 28), heap = (x: number, z: number, n: number) => Array.from({ length: n }, (_, i) => disc.clone().translate(x + 0.0016 * Math.sin(i * 2.7 + x * 90), (i + 0.5) * COIN.h, z + 0.0016 * Math.cos(i * 3.9)));
    const coin = mat("#f0c052", 0.32, 0.72, 1.9); coin.userData.lit.multiplyScalar(2.6); add(join([...heap(AT.stack.x, AT.stack.z, 5), ...heap(AT.purse.x, AT.purse.z, 7), ...heap(-0.405, 0.51, 12), ...heap(-0.35, 0.525, 4), ...heap(-0.455, 0.455, 6)]), coin).position.y = TOP; const silver = mat("#aab4c0", 0.28, 0.95, 1.6); add(join(heap(-0.40, 0.58, 5)), silver).position.y = TOP;
    this.loose = [0, 1, 2].map(() => add(disc.clone(), coin)); this.coin = add(new THREE.CylinderGeometry(0.027, 0.027, 0.005, 32), coin); disc.dispose();

    // the scales: a pillar, a beam that swings, and two pans that hang straight whatever the beam does. The widest gap between the cords faces him, so that a hand fits in
    const s = new THREE.Group(), high = 0.325; s.position.copy(AT.scale); this.group.add(s); add(join([pole(0.05, 0.042, 0.012, 0, 0.006, 0, 32), pole(0.036, 0.012, 0.018, 0, 0.021, 0, 28), pole(0.0065, 0.0055, high - 0.03, 0, high / 2 + 0.01, 0, 16), new THREE.SphereGeometry(0.0125, 18, 12).translate(0, high + 0.018, 0)]), gold, s); this.beam.position.y = high; s.add(this.beam);
    add(join([new THREE.CylinderGeometry(0.0042, 0.0042, AT.arm * 2, 12).rotateZ(Math.PI / 2), ...[-1, 1].map((k) => new THREE.SphereGeometry(0.008, 14, 10).translate(k * AT.arm, 0, 0)), new THREE.ConeGeometry(0.004, 0.05, 10).rotateX(Math.PI).translate(0, -0.028, 0)]), gold, this.beam);
    this.pans = [-1, 1].map(() => { const g = new THREE.Group(); s.add(g); const cords = [0, 1, 2].map((i) => { const a = (i * Math.PI * 2) / 3 + Math.PI / 2, from = new THREE.Vector3(), to = new THREE.Vector3(Math.cos(a) * 0.060, -0.184, Math.sin(a) * 0.060); return new THREE.TubeGeometry(new THREE.LineCurve3(from, to), 1, 0.0011, 5); }); add(join([...cords, new THREE.LatheGeometry([[0.001, -0.198], [0.030, -0.196], [0.052, -0.189], [0.062, -0.1815], [0.0605, -0.1805], [0.050, -0.187], [0.028, -0.1935], [0.001, -0.195]].map(([x, y]) => new THREE.Vector2(x, y)), 32)]), gold, g); return g; });
    add(join([pole(0.018, 0.0165, 0.026, 0, -0.1815, 0, 24), pole(0.006, 0.0045, 0.012, 0, -0.1625, 0, 12), new THREE.SphereGeometry(0.0065, 12, 8).translate(0, -0.155, 0)]), steel, this.pans[1]);

    // the stamp, and a scroll with a red seal that is only there when it is held up
    add(join([pole(0.036, 0.034, 0.013, 0, 0.0065, 0, 28), pole(0.0255, 0.013, 0.02, 0, 0.022, 0, 24)]), gold, this.stamp); add(join([pole(0.0115, 0.0085, 0.036, 0, 0.049, 0, 18), new THREE.SphereGeometry(0.0185, 20, 14).scale(1, 0.9, 1).translate(0, KNOB, 0)]), hide, this.stamp); this.group.add(this.stamp);
    const words = sheet(200, 260, (g) => { g.fillStyle = "#e6d5a8"; g.fillRect(0, 0, 200, 260); g.fillStyle = "rgb(60 36 14 / 0.7)"; for (let i = 0; i < 9; i++) { let x = 24; while (x < (i === 8 ? 100 : 170)) { const w = 9 + ((x * 7 + i * 29) % 22); g.fillRect(x, 32 + i * 21, Math.min(w, 176 - x), 4); x += w + 7; } } }), scroll = mat("#ffffff", 0.8); this.trash.push(words); scroll.map = scroll.emissiveMap = words; scroll.side = THREE.DoubleSide; scroll.userData.lit.setScalar(0.2);
    const open = new THREE.PlaneGeometry(0.20, 0.25, 1, 12).translate(0, -0.125, 0), op = open.getAttribute("position"); for (let i = 0; i < op.count; i++) op.setZ(i, 0.012 * Math.sin((-op.getY(i) / 0.25) * Math.PI)); open.computeVertexNormals(); add(open, scroll, this.scroll); add(join([0, -0.25].flatMap((y) => [new THREE.CylinderGeometry(0.0085, 0.0085, 0.225, 14).rotateZ(Math.PI / 2).translate(0, y, 0), ...[-1, 1].map((k) => new THREE.SphereGeometry(0.0125, 12, 8).translate(k * 0.116, y, 0))])), hide, this.scroll);
    add(join([new THREE.CylinderGeometry(0.027, 0.029, 0.009, 22).rotateX(Math.PI / 2).translate(0.055, -0.205, 0.012), new THREE.TorusGeometry(0.017, 0.0026, 8, 22).translate(0.055, -0.205, 0.0165)]), red, this.scroll); this.scroll.visible = false; this.group.add(this.scroll);
    this.reset();
  }
  /** Everything in its own place. What is in a hand is moved from there afterwards. */
  reset() { this.quill.position.copy(AT.well); this.quill.quaternion.setFromUnitVectors(UP, LEAN); this.stamp.position.copy(AT.stamp); this.stamp.quaternion.identity(); this.loose.forEach((c, i) => { c.position.set(AT.stack.x, TOP + (5.5 + i) * COIN.h, AT.stack.z); c.quaternion.identity(); }); this.coin.position.set(AT.purse.x, TOP + 7 * COIN.h + 0.0027, AT.purse.z); this.coin.quaternion.identity(); }
  /** `row`: how far the page is written, in lines. `leaf`: how far it is turned over, 0 to 1. */
  write(row: number, leaf: number) {
    const turning = leaf > 0.001 && leaf < 0.999; this.ink.uRow.value = turning ? -1 : row; this.flying.visible = turning; if (!turning) return; this.old.uRow.value = row; this.flying.rotation.z = Math.PI * (1 - leaf);
    const k = THREE.MathUtils.smoothstep(leaf, 0, 0.45), bend = -0.0095 + 0.0395 * k - 0.0205 * THREE.MathUtils.smoothstep(leaf, 0.7, 1); // it lies as flat as the page, bows as it is lifted, and lies flat again
    this.flying.position.y = AT.page + 0.0003 + 0.0017 * k;
    for (const [g, off] of this.bent) { const p = g.getAttribute("position"); for (let i = 0; i < p.count; i++) { const x = p.getX(i) / W; p.setY(i, bend * Math.sin(Math.min(1, x * 1.15) * Math.PI) - 0.002 * x * (2 * k - 1) + off); } p.needsUpdate = true; if (!off) g.computeVertexNormals(); }
  }
  /** `near`: how many coins lie in the pan on his side. The far one holds a weight of three. The beam has weight of its own, so it swings before it rests. */
  weigh(near: number, dt: number) {
    spring(this.tilt, -0.2 * (1 - near / 3), dt, 5.2, 0.16); const a = this.tilt.x; this.beam.rotation.z = a;
    this.pans.forEach((p, i) => { const k = i ? 1 : -1; p.position.set(k * AT.arm * Math.cos(a), this.beam.position.y + k * AT.arm * Math.sin(a), 0); p.rotation.z = -this.tilt.v * 0.05; });
  }
  /** Where coin `i` lies in the near pan. */
  pan(i: number, out: THREE.Vector3) { const p = this.pans[0]; return out.set(AT.scale.x + p.position.x + [0, 0.003, -0.002][i], AT.scale.y + p.position.y - 0.191 + (i + 0.5) * COIN.h, AT.scale.z + p.position.z); }
  /** The stamp's mark on the page: glowing when it is fresh, then red, then dry and gone. */
  press(since: number) { this.seal.uHot.value = since < 0 ? 0 : Math.exp(-since * 1.6); this.seal.uK.value = since < 0 ? 0 : ease(since / 0.05) * (1 - ease((since - 24) / 3)); }
  light(k: number) { for (const m of this.made) { m.emissive.copy(m.userData.lit); m.emissiveIntensity = k; m.envMapIntensity = m.userData.mirror * k * Math.max(0.4, fireMean()); } }
  dispose() { for (const t of this.trash) t.dispose(); this.group.removeFromParent(); }
}
/** How the quill leans in the well, and in the hand. */
export const LEAN = new THREE.Vector3(-0.28, 0.93, 0.10).normalize(), HELD = new THREE.Vector3(-0.36, 0.80, -0.36).normalize();
