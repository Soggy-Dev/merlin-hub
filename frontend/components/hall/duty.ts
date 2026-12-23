import * as THREE from "three";
import { arc, blows, BLOW, bring, drum, ease, hold, JOBS, lift5, PAGE, type Act, type Arms, type Rig, type V3 } from "./acts";
import { gripOf, pinchOf, turned, type Hand } from "./hands";
import { box, join, pole, stuff, warm } from "./Props";
import { glare, send, spray } from "./Sparks";

/**
 * What everyone does while Merlin audits: real work, each with a tool of their own, and what they finish goes up to the orb as a mote of light.
 *   scythe  lays the scythe across the arms of the chair and whets the blade     typing  types, then takes a block out of the screen and throws it
 *   hops    reads with a large magnifying glass; the words come off the page     hammer  forges; every blow throws sparks
 *   staff   draws a constellation, star by star, and lets it go                  float   welds a satellite, folds its wings and turns it on its stand
 * `u` is how long they have been at it, `t` the clock their things on the table follow, `k` how much of it (0 to 1).
 */
export interface Duty { /** Where they look, in their own space. */ eyes: V3; /** After so many seconds they can stop without leaving something half done. */ beat: number; pace: number; group: THREE.Group; act: (a: Act, k: number, u: number, t: number) => void }
type Make = (rig: Rig, arms: Arms | null, hands: { L: Hand | null; R: Hand | null }, hue: string, model: THREE.Object3D) => Duty;
const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), HOLD = [0.62, 0.95, 1.05, 1.05, 0.62];
const world = (act: Act, v: THREE.Vector3) => act.root.parent!.localToWorld(v);
/** True once, in the frame in which a clock passes a moment. */
const passes = (x: number, dt: number, when: number, every: number) => { const v = (((x - when) % every) + every) % every; return x >= when && v < dt; };
const quiet = (g: THREE.Object3D) => { g.traverse((o) => { o.raycast = () => {}; if ((o as THREE.Mesh).isMesh) o.castShadow = !((o as THREE.Mesh).material as THREE.Material).transparent; }); return g; };
/** A tool that comes into the hand as the work begins. */
const shown = (o: THREE.Object3D, k: number) => { o.visible = k > 0.02; o.scale.setScalar(Math.max(0.001, ease(k * 1.5))); };
const glowing = (color: string, power: number) => new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(power), transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });

/* ---------- the reaper whets the scythe ---------- */
const STROKE = 1.15, LIE = new THREE.Vector3(0, 0.49, 0.872).normalize(), TANG = new THREE.Vector3(-0.50, 1.15, 0.50);
const whet: Make = (rig, _arms, hands, hue) => {
  const group = new THREE.Group(), grit = stuff("#8d8f94", 0.9), stone = quiet(new THREE.Mesh(new THREE.CapsuleGeometry(0.0165, 0.148, 8, 28).rotateZ(Math.PI / 2).scale(1, 0.62, 1), grit)) /* a scythe stone, slim at both ends */, o = rig.Scythe!, edge: THREE.Vector3[] = [], from = new THREE.Vector3(), turn = new THREE.Quaternion();
  const ends = (JSON.parse(o.userData.pole ?? "[[0,0,0],[0,1,0]]") as V3[]).map((v) => new THREE.Vector3(...v)), along = ends[1].clone().sub(ends[0]).normalize(); turn.setFromUnitVectors(along, LIE); from.copy(TANG).addScaledVector(LIE, -2.32);
  // The ground edge, read from the blade itself: in each step along it, the point nearest the foot.
  o.updateMatrixWorld(true); const into = o.matrixWorld.clone().invert(), low = new Map<number, THREE.Vector3>();
  o.traverse((x) => { const m = x as THREE.Mesh; if (!m.isMesh || (m.material as THREE.Material).name !== "edge") return; const pos = m.geometry.getAttribute("position"); for (let i = 0; i < pos.count; i++) { a.fromBufferAttribute(pos, i).applyMatrix4(m.matrixWorld).applyMatrix4(into); const n = Math.round(a.x / 0.04), was = low.get(n); if (!was || a.dot(along) < was.dot(along)) low.set(n, a.clone()); } });
  for (const n of [...low.keys()].sort((x, y) => x - y)) edge.push(low.get(n)!.applyQuaternion(turn).add(from)); const path = edge.filter((v) => v.x > -0.12 && v.x < 0.36); if (path.length < 2) path.splice(0, 9, new THREE.Vector3(-0.1, 1.1, 0.45), new THREE.Vector3(0.36, 1.08, 0.47));
  const line = new THREE.CatmullRomCurve3(path), grip = hands.R ? gripOf(hands.R, 0.0125) : null; if (grip && rig.HandR) { rig.HandR.add(stone); stone.position.copy(grip.at); stone.position.x -= 0.045; stone.visible = false; }
  return { eyes: [0.1, 1.08, 0.5], beat: STROKE, pace: 5, group, act(act, k, u) {
    const arms = act.arms; if (!arms || !hands.L || !hands.R || !grip) return; const at = ease(k); warm([grit]);
    o.position.lerp(from, at); o.position.x -= 0.10 * Math.sin(Math.PI * at); o.quaternion.slerp(turn, at);
    const g = gripOf(hands.L, 0.0262), come = ease(k * 1.15), v = u % STROKE, n = Math.floor(u / STROKE), try_ = n % 6 === 5 ? hold(v, 0, 0.3, 0.8, STROKE) : 0;
    turned(-1, [-1, -0.05, 0.05], [0, LIE.y, LIE.z], q); a.copy(from).addScaledVector(LIE, 2.06).sub(b.copy(g.at).applyQuaternion(q)); arms.L.to.lerp(a, come); arms.L.turn.slerp(q, come); for (let i = 0; i < 5; i++) arms.L.bend[i] *= 1 - come; hands.L.pole = g; hands.L.wrap = ease((k - 0.6) / 0.4);
    // Out along the edge with the stone on it, back a little above it. Every sixth time the edge is looked at instead.
    const run = ease(v / 0.62), back = ease((v - 0.62) / 0.5), s = n % 6 === 5 ? 0.5 * try_ : run * (1 - back), up = (n % 6 === 5 ? 0 : 0.06 * Math.sin(Math.PI * back)) + 0.10 * try_; line.getPoint(THREE.MathUtils.clamp(s, 0, 1), c); a.copy(c); a.y += up;
    turned(1, [0.45, -0.25, 0.85], [-0.85, 0.06, 0.5], q); d.set(-0.120, 0.012, 0.006).add(grip.at).applyQuaternion(q); a.sub(d); arms.R.to.lerp(a, come); arms.R.turn.slerp(q, come); hands.R.pole = grip; hands.R.wrap = ease((k - 0.4) / 0.4); shown(stone, k);
    act.rig.Head!.rotation.x += 0.10 * k + 0.08 * try_ * k; act.rig.Head!.rotation.y += 0.16 * (s - 0.5) * k;
    if (k > 0.85 && act.dt && n % 6 !== 5 && v > 0.05 && v < 0.58) { world(act, c); spray(c, { hue: "#ffb45a", n: 3, speed: 1.5, wide: 0.55, life: 0.5, size: 0.0050, to: d.set(0.8, 0.55, 0.5).applyQuaternion(act.root.parent!.quaternion) }); glare(c, "#ffa04a", 1.7, 7); }
    if (k > 0.85 && n % 6 === 5 && passes(v, act.dt, 0.5, 99)) { line.getPoint(0.9, c); send(world(act, c), hue); }
  } };
};

/* ---------- Codex: windows of light, and blocks of code thrown to the orb ---------- */
const BLOCK = 6.4;
const program: Make = (_rig, _arms, hands, hue) => {
  const group = new THREE.Group(), u_ = { uOn: { value: 0 }, uTime: { value: 0 } }, sheets = [-1, 1].map((s) => { const g = new THREE.PlaneGeometry(0.30, 0.40).rotateY(-s * 0.75).translate(s * 0.60, 1.17, 0.88); g.setAttribute("aSide", new THREE.Float32BufferAttribute([s, s, s, s], 1)); return g; });
  const panes = new THREE.Mesh(join(sheets), new THREE.ShaderMaterial({ uniforms: u_, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, vertexShader: "attribute float aSide; varying vec2 vUv; varying float vS; void main(){ vUv=uv; vS=aSide; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `uniform float uOn,uTime; varying vec2 vUv; varying float vS; float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      void main(){ vec2 uv=vUv; float open=smoothstep(0.35,1.0,uOn); if(abs(uv.y-0.5)>open*0.5) discard; vec2 e=min(uv,1.0-uv)*vec2(0.30,0.40); float rim=smoothstep(0.005,0.0,min(e.x,e.y)); vec3 c=vec3(0.45,0.42,1.0), o=c*(0.12+0.8*rim);
        if(vS<0.0){ float n=floor(uv.y*13.0), T=uTime*1.6, f=fract(uv.y*13.0), row=n+floor(T), done=step(n,10.0-0.0*T); float w=0.25+0.5*h(vec2(row,3.0)); float bar=step(0.16,uv.x)*step(uv.x,0.16+w)*step(abs(f-0.5),0.16), tick=step(length((vec2(uv.x-0.09,(f-0.5)/13.0*1.33))),0.022); o+=vec3(0.75,0.85,1.0)*bar*0.7+vec3(0.35,1.0,0.6)*tick*1.4*done; }
        else { vec2 p=(uv-vec2(0.5,0.62))*vec2(1.0,1.33); float r=length(p), a=atan(p.x,p.y)/6.28318+0.5, k=fract(uTime/6.4); o+=vec3(0.55,0.75,1.0)*smoothstep(0.022,0.0,abs(r-0.27))*(0.25+1.4*step(a,k)); o+=c*smoothstep(0.010,0.0,abs(r-0.19))*step(0.5,fract(a*24.0+uTime*0.5)); float x=floor(uv.x*16.0), b=0.05+0.17*h(vec2(x,floor(uTime*5.0))); o+=vec3(0.50,0.70,1.0)*step(uv.y,b)*step(0.05,uv.y)*step(0.2,fract(uv.x*16.0))*0.9; }
        gl_FragColor=vec4(o*uOn*(0.93+0.07*sin(uv.y*300.0)),1.0); }` })); panes.renderOrder = 4;
  const block = new THREE.Mesh(new THREE.PlaneGeometry(0.13, 0.08), glowing(hue, 1.4)); block.renderOrder = 5; group.add(panes, block); quiet(group); const g = hands.R ? pinchOf(hands.R, HOLD) : null;
  return { eyes: [0, 1.12, 0.9], beat: BLOCK, pace: 7, group, act(act, k, u, t) {
    u_.uOn.value = k; u_.uTime.value = t; panes.visible = k > 0.01; block.visible = false; JOBS.typing(act, k, t * 1.25); if (!act.arms || !g) return;
    const v = u % BLOCK, out = k * hold(v, 3.9, 4.5, 5.55, 6.2), pull = ease((v - 4.7) / 0.35), fling = ease((v - 5.12) / 0.26); // to the screen, back towards the shoulder, and away
    a.set(0.20, 1.17, 0.70).lerp(b.set(0.33, 1.27, 0.46), pull).lerp(c.set(0.20, 1.52, 0.60), fling); turned(1, [-0.15, 0.35 + 0.3 * fling, 0.9], [-0.75, 0.6, 0.1], q); d.copy(g.at).applyQuaternion(q); a.sub(d);
    bring(act.arms, "R", out, [a.x, a.y, a.z], [-0.15, 0.35 + 0.3 * fling, 0.9], [-0.75, 0.6, 0.1]); const shut = ease((v - 4.45) / 0.2) * (1 - ease((v - 5.26) / 0.1)); lift5(act.arms, "R", out, (i) => HOLD[i] * (0.35 + 0.65 * shut));
    act.rig.Head!.rotation.x -= 0.16 * out * fling; const has = v > 4.55 && v < 5.32 && k > 0.8; block.visible = has; if (has) { block.position.copy(a).add(d); block.position.y += 0.035; block.rotation.set(-0.2, 0.3 * pull, 0.12 * pull); }
    if (k > 0.8 && act.dt && passes(v, act.dt, 5.32, 99)) { a.copy(block.position); world(act, a); spray(a, { hue, n: 16, speed: 0.8, wide: 1, life: 0.5, fall: 1 }); glare(a, hue, 2.4, 5); send(a, hue); }
  } };
};

/* ---------- Claude reads with a magnifying glass ---------- */
const LENS = new THREE.Vector3(0.02, 1.00, 0.66);
const lens: Make = (rig, _arms, _hands, hue) => {
  const brass = stuff("#b07a2c", 0.3, 0.9, 1.6), wood = stuff("#5a2c16", 0.5), glass = new THREE.MeshPhysicalMaterial({ color: "#ffe6c4", emissive: "#ffb870", emissiveIntensity: 0.10, roughness: 0.04, transparent: true, opacity: 0.24, side: THREE.DoubleSide, depthWrite: false }), group = new THREE.Group(), tool = new THREE.Group(), arm = rig.ArmR!;
  // Made along +x, its handle at 0; the lens lies flat over the page.
  tool.add(new THREE.Mesh(new THREE.TorusGeometry(0.115, 0.012, 12, 48).rotateX(Math.PI / 2).translate(0.46, 0, 0), brass), new THREE.Mesh(join([new THREE.CylinderGeometry(0.011, 0.014, 0.12, 14).rotateZ(Math.PI / 2).translate(0.30, 0, 0)]), brass), new THREE.Mesh(new THREE.CapsuleGeometry(0.022, 0.25, 6, 16).rotateZ(Math.PI / 2).translate(0.10, 0, 0), wood), new THREE.Mesh(new THREE.SphereGeometry(0.111, 32, 12).scale(1, 0.12, 1).translate(0.46, 0, 0), glass)); quiet(tool); arm.add(tool);
  const AIM = new THREE.Euler(0.10, -1.05, 0.02), held = new THREE.Vector3(0.21, 0.02, 0.02), rest = new THREE.Quaternion(), bodyAt = new THREE.Vector3(0, 0.8, 0.03), armAt = new THREE.Vector3(0.46, 1.06, 0.08); { // so that the lens is over the page when the arm points at it and the body leans in
    q.setFromEuler(AIM); q2.setFromEuler(new THREE.Euler(0.14, 0, 0)); a.copy(armAt).sub(bodyAt).applyQuaternion(q2).add(bodyAt); b.copy(LENS).sub(a).applyQuaternion(q2.clone().invert()).applyQuaternion(q.clone().invert()).sub(held); rest.setFromUnitVectors(new THREE.Vector3(1, 0, 0), b.clone().normalize()); tool.userData.k = b.length() / 0.46; tool.position.copy(held); tool.quaternion.copy(rest); }
  return { eyes: [0, 0.95, 0.75], beat: PAGE, pace: 6, group, act(act, k, _u, t) {
    const v = t % PAGE, w = ease((v - 1.0) / 0.3) * (1 - ease((v - PAGE + 0.35) / 0.35)), row = ((v - 1.1) / 0.72) % 1, line = Math.floor((v - 1.1) / 0.72), x = (Math.max(0, row) < 0.78 ? ease(Math.max(0, row) / 0.78) - 0.5 : 0.5 - ease((row - 0.78) / 0.22)) * 2 * w, { ArmL, ArmR, Body, Eyes } = act.rig; // along the lines, one after the other
    ArmR!.rotation.x += k * AIM.x; ArmR!.rotation.y += k * (AIM.y - 0.12 * Math.sin((x * Math.PI) / 2) * w); ArmR!.rotation.z += k * (AIM.z + 0.05 * (1 - w)); Body!.rotation.x += 0.14 * k; Body!.rotation.y *= 1 - 0.8 * k; if (Eyes) Eyes.position.x += 0.035 * k * x;
    ArmL!.rotation.x -= 0.5 * k * arc(v, 0, 0.95); ArmL!.rotation.y += k * (0.55 + 0.45 * arc(v, 0.05, 0.95)); tool.visible = k > 0.02; tool.scale.setScalar(Math.max(0.001, ease(k * 1.4)) * tool.userData.k); warm([brass, wood]); glass.emissiveIntensity = 0.10 + 0.25 * w * k;
    if (k < 0.8 || !act.dt) return; a.set(0.02 - 0.05 * x, 0.885, 0.62 + 0.035 * Math.max(0, line));
    if (w > 0.5 && Math.random() < act.dt * 34) spray(world(act, a), { hue: "#ffb070", n: 1, speed: 0.30, wide: 0.35, life: 1.5, size: 0.0085, fall: -0.25 }); // the words come off the page
    if (passes(v, act.dt, 0.55, 99)) { a.set(0, 0.99, 0.70); world(act, a); spray(a, { hue: "#ff9a62", n: 12, speed: 0.5, wide: 0.9, life: 0.9, fall: -0.3 }); send(a, hue); }
  } };
};

/* ---------- Claude Code forges ---------- */
const forge: Make = (_rig, _arms, _hands, hue) => ({ eyes: [0.45, 0.95, 0.45], beat: BLOW, pace: 8, group: new THREE.Group(), act(act, k, u, t) {
  const v = t % BLOW, [up, hit] = blows(v, [0.55], 1.15), { Body, ArmL, Eyes } = act.rig; JOBS.hammer(act, k, t); act.rig.ArmR!.rotation.x -= 0.22 * up * k; Body!.position.y += k * (0.035 * up - 0.022 * hit * ease((v - 0.55) / 0.05)); Body!.rotation.y -= 0.12 * k * up; Body!.rotation.z -= k * 0.05 * up; ArmL!.rotation.z -= k * 0.35 * up; ArmL!.rotation.y += 0.4 * k; if (Eyes) Eyes.position.x += 0.025 * k;
  if (k > 0.7 && act.dt && passes(v, act.dt, 0.55, 99)) { const big = Math.floor(t / BLOW) % 4 === 3; a.set(0.615, 0.915, 0.41); world(act, a); spray(a, { hue: "#ffa040", n: big ? 44 : 24, speed: big ? 2.7 : 2.1, wide: 1.1, life: 0.75, size: 0.0062, fall: 7.5 }); glare(a, "#ff8a30", big ? 7 : 4.5, 6); if (big && u > 1) send(a, hue); }
} });

/* ---------- Gemini draws a constellation ---------- */
const DRAW = 7, NODES: V3[] = [[-0.09, 1.10, 0.585], [-0.03, 1.27, 0.60], [0.07, 1.17, 0.575], [0.17, 1.30, 0.60], [0.23, 1.14, 0.61], [0.13, 1.04, 0.585]];
const chart: Make = (_rig, _arms, hands, hue) => {
  const group = new THREE.Group(), pts = NODES.map((n) => new THREE.Vector3(...n)), parts: THREE.BufferGeometry[] = [], u_ = { uRun: { value: 0 }, uOut: { value: 0 }, uHue: { value: new THREE.Color("#8fc0ff") } };
  const mark = (g: THREE.BufferGeometry, f: (v: THREE.Vector3) => number) => { const p = g.getAttribute("position"), s = new Float32Array(p.count); for (let i = 0; i < p.count; i++) s[i] = f(a.fromBufferAttribute(p, i)); g.setAttribute("aRun", new THREE.BufferAttribute(s, 1)); return g; };
  pts.forEach((p, i) => { parts.push(mark(new THREE.OctahedronGeometry(0.0125, 1).translate(p.x, p.y, p.z), () => i)); if (!i) return; const from = pts[i - 1], len = from.distanceTo(p), g = new THREE.CylinderGeometry(0.0026, 0.0026, len, 6, 12); g.translate(0, len / 2, 0).applyQuaternion(q.setFromUnitVectors(b.set(0, 1, 0), c.subVectors(p, from).normalize())).translate(from.x, from.y, from.z); parts.push(mark(g, (v) => i - 1 + v.distanceTo(from) / len)); });
  const lines = new THREE.Mesh(join(parts), new THREE.ShaderMaterial({ uniforms: u_, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, vertexShader: "attribute float aRun; uniform float uOut; varying float vR; void main(){ vR=aRun; vec3 m=vec3(0.07,1.17,0.59); gl_Position=projectionMatrix*modelViewMatrix*vec4(m+(position-m)*(1.0+0.45*uOut),1.0); }", fragmentShader: "uniform float uRun,uOut; uniform vec3 uHue; varying float vR; void main(){ if(vR>uRun) discard; float tip=exp(-(uRun-vR)*2.2); gl_FragColor=vec4((uHue*(1.1+2.0*tip)+vec3(1.0)*tip*0.8)*(1.0+2.5*uOut)*(1.0-uOut),1.0); }" })); lines.renderOrder = 5; group.add(lines); quiet(group);
  const POINT = [0.05, 0.85, 1, 1, 0.65], tip = new THREE.Vector3(); if (hands.R) { const h = hands.R, c0 = h.chains[0]; tip.copy(c0[c0.length - 1]); tip.y += 0.012; }
  return { eyes: [0.06, 1.17, 0.62], beat: DRAW, pace: 6, group, act(act, k, u, t) {
    const v = u % DRAW, n = NODES.length - 1, x = THREE.MathUtils.clamp((v - 0.5) / 0.72, 0, n), i = Math.min(n - 1, Math.floor(x)), run = i + ease(x - i), drawn = v > 0.45 ? run : -1, gather = hold(v, 4.35, 4.9, 5.05, 5.5), open = hold(v, 5.05, 5.4, 6.1, DRAW), out = ease((v - 5.15) / 0.9), arms = act.arms;
    u_.uRun.value = k > 0.5 ? drawn + 0.001 : -1; u_.uOut.value = out; lines.visible = k > 0.5 && drawn >= 0 && out < 1; JOBS.staff(act, k, t); if (!arms) return;
    a.copy(pts[i]).lerp(pts[i + 1], ease(x - i)); const draw = k * hold(v, 0.02, 0.45, 4.15, 4.7), f: V3 = [-0.30, 0.18, 0.93], th: V3 = [-0.85, 0.35, -0.2]; turned(1, f, th, q); b.copy(a).sub(d.copy(tip).applyQuaternion(q)); b.z -= 0.008;
    bring(arms, "R", draw, [b.x, b.y, b.z], f, th); lift5(arms, "R", draw, (j) => POINT[j]);
    for (const s of ["L", "R"] as const) { bring(arms, s, k * gather, [0.13, 1.10, 0.40], [-0.35, 0.45, 0.8], [0.2, 0.9, -0.3], 0.25); bring(arms, s, k * open, [0.36, 1.23, 0.42], [0.30, 0.75, 0.6], [-0.3, 0.6, -0.75], 0); }
    act.rig.Head!.rotation.x -= 0.14 * open * k; act.rig.Head!.rotation.y += 0.5 * a.x * draw;
    if (k < 0.8 || !act.dt) return; if (v > 0.5 && x < n) spray(world(act, c.copy(a)), { hue: "#9ec8ff", n: 1, speed: 0.22, wide: 1, life: 0.7, size: 0.0065, fall: 0.5 });
    for (let j = 1; j <= n; j++) if (passes(v, act.dt, 0.5 + 0.72 * j, 99)) spray(world(act, c.copy(pts[j])), { hue: "#cfe0ff", n: 9, speed: 0.6, wide: 1.2, life: 0.5, fall: 0.6 });
    if (passes(v, act.dt, 5.25, 99)) { world(act, c.set(0.07, 1.20, 0.60)); spray(c, { hue: "#8fb4ff", n: 34, speed: 1.0, wide: 1.6, life: 0.9, size: 0.008, fall: 0.4 }); glare(c, "#7aa7ff", 4, 4); send(c, hue); }
  } };
};

/* ---------- Grok welds a satellite ---------- */
/** Made by tools/blender/satellite.py. The seam runs along x at the top edge on Grok's side; the wings hinge at the body. */
export const SATELLITE = "/models/satellite.glb";
const JOINT = 1.5, SEAM = { y: 0.3275, z: -0.0475 }, SPOTS = [0.062, 0.018, -0.026], RUN = 0.030, WELD = SPOTS.length * JOINT, ROUND = WELD + 3.7;
/** The cells of a wing: deep blue, cut corners, gold lines between them. */
function cells() {
  const c = document.createElement("canvas"), W = 384; c.width = c.height = W; const g = c.getContext("2d")!; g.fillStyle = "#c8953a"; g.fillRect(0, 0, W, W);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const x = i * 96 + 3, y = j * 96 + 3, s = 90, k = 12, f = g.createLinearGradient(x, y, x + s, y + s); f.addColorStop(0, "#1d4f9e"); f.addColorStop(0.5 + 0.1 * ((i + j) % 3), "#0f2c68"); f.addColorStop(1, "#1a3f88"); g.fillStyle = f; g.beginPath(); g.moveTo(x + k, y); g.lineTo(x + s - k, y); g.lineTo(x + s, y + k); g.lineTo(x + s, y + s - k); g.lineTo(x + s - k, y + s); g.lineTo(x + k, y + s); g.lineTo(x, y + s - k); g.lineTo(x, y + k); g.fill();
    g.fillStyle = "rgba(214,164,74,.85)"; for (const b of [0.33, 0.67]) g.fillRect(x + s * b - 1.5, y, 3, s); g.fillStyle = "rgba(200,170,110,.35)"; for (let n = 1; n < 9; n++) g.fillRect(x, y + (s * n) / 9, s, 1); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
const weld: Make = (rig, _arms, hands, hue, model) => {
  const group = new THREE.Group(), u_ = { uHot: { value: [0, 1, 2].map((i) => new THREE.Vector2(SPOTS[i], 0)) } }, GLOW = "#include <emissivemap_fragment>\n totalEmissiveRadiance*=vColor.rgb;", own = (m: THREE.MeshStandardMaterial) => { m.vertexColors = true; m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace("#include <emissivemap_fragment>", GLOW); }; m.customProgramCacheKey = () => "own-glow"; return m; }; // firelight on a dark part is dark
  const foil = own(stuff("#e2a63c", 0.27, 1, 2.6)), metal = own(stuff("#ffffff", 0.34, 0.85, 1.9)), paint = own(stuff("#ffffff", 0.5, 0, 0.8)), panel = own(stuff("#ffffff", 0.22, 0.35, 1.7)), bead = own(stuff("#8d8f94", 0.38, 0.9, 1.5)), dark = stuff("#23262b", 0.6), steel = stuff("#b9c2cc", 0.35, 0.8, 1.6), mats = [foil, metal, paint, panel, bead, dark, steel];
  foil.flatShading = true; panel.side = THREE.DoubleSide; panel.map = panel.emissiveMap = cells(); panel.userData.lit.set("#7fa8ff").multiplyScalar(0.55);
  // What was welded is white, then yellow, orange, a dull red, and steel again.
  bead.onBeforeCompile = (sh) => { Object.assign(sh.uniforms, u_); sh.vertexShader = "varying float vAlong;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vAlong=position.x;"); sh.fragmentShader = "varying float vAlong; uniform vec2 uHot[3];\n" + sh.fragmentShader.replace("#include <emissivemap_fragment>", GLOW + "\n float hot=0.0; for(int i=0;i<3;i++){ float d=(vAlong-uHot[i].x)/0.017; hot=max(hot,uHot[i].y*exp(-d*d)); } diffuseColor.rgb*=1.0-0.8*smoothstep(0.05,0.4,hot); totalEmissiveRadiance+=vec3(5.0,0.25,0.02)*smoothstep(0.05,0.6,hot)+vec3(1.5,2.6,0.15)*smoothstep(0.3,0.9,hot)+vec3(0.6,1.4,2.6)*smoothstep(0.7,1.2,hot);"); };
  bead.customProgramCacheKey = () => "bead";
  const by: Record<string, THREE.Material> = { foil, metal, paint, cells: panel, bead }, sat = model.clone(true), part = (n: string) => sat.getObjectByName(n)!, turn = part("Turn"), wings = [part("WingL"), part("WingR")], seam = part("Seam"), lamp = new THREE.Mesh(new THREE.SphereGeometry(0.0050, 12, 8), new THREE.MeshBasicMaterial({ color: "#ff5a3c" }));
  sat.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) m.material = by[(m.material as THREE.Material).name] ?? metal; }); lamp.position.set(0.080, 0.4585, 0.070); turn.add(lamp, ...wings, seam); sat.position.set(0.02, 0.80, 0.72); group.add(sat); quiet(group);
  const torch = new THREE.Group(), g = hands.R ? pinchOf(hands.R, HOLD) : null, AXIS = new THREE.Vector3(0, -0.80, 0.60).normalize(), REACH = 0.082;
  if (g && rig.HandR) { const flame = new THREE.Mesh(new THREE.ConeGeometry(0.0045, 0.024, 10).rotateX(Math.PI).translate(0, -REACH - 0.006, 0), glowing("#9fd0ff", 2.4)), core = new THREE.Mesh(new THREE.ConeGeometry(0.0018, 0.012, 8).rotateX(Math.PI).translate(0, -REACH, 0), glowing("#ffffff", 3)), hot = new THREE.Group(); hot.add(flame, core);
    torch.add(new THREE.Mesh(join([pole(0.0090, 0.0090, 0.115, 0, 0.045, 0, 16), pole(0.0060, 0.0085, 0.018, 0, 0.110, 0, 12)]), dark), new THREE.Mesh(join([new THREE.CylinderGeometry(0.0085, 0.0060, 0.030, 16).translate(0, -0.028, 0), new THREE.CylinderGeometry(0.0055, 0.0030, 0.034, 14).translate(0, -REACH + 0.021, 0), pole(0.0102, 0.0102, 0.008, 0, -0.010, 0, 16), pole(0.0102, 0.0102, 0.005, 0, 0.088, 0, 16), pole(0.0040, 0.0040, 0.016, 0.0115, 0.080, 0, 8)]), steel), hot); quiet(torch); torch.userData.flame = hot; torch.position.copy(g.at); torch.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), AXIS); rig.HandR.add(torch); torch.visible = false; }
  const heat = [0, 0, 0], tip = new THREE.Vector3(), F: V3 = [-0.34, -0.30, 0.89], TH: V3 = [-0.8, 0.35, -0.1];
  /** Where the torch burns, `w` seconds into joint `i`: along the seam, with a small weave. */
  const along = (i: number, w: number, o: THREE.Vector3) => o.set(SPOTS[i] + RUN * (0.5 - THREE.MathUtils.clamp((w - 0.45) / 0.8, 0, 1)), SEAM.y + 0.0025, SEAM.z + 0.0012 * Math.sin(w * 34)).add(sat.position);
  return { eyes: [0.02, 1.12, 0.67], beat: ROUND, pace: 6.5, group, act(act, k, u) {
    const v = u % ROUND, i = Math.min(SPOTS.length - 1, Math.floor(v / JOINT)), w = v - i * JOINT, spin = v - WELD, arms = act.arms, on = spin < 0 && w > 0.42 && w < 1.28; warm(mats);
    group.visible = k > 0.02; sat.scale.setScalar(Math.max(0.001, ease(k * 1.3)));
    // The joints are done: the hands go back, the wings fold up, it is given a turn on its stand, and the wings open again.
    const fold = spin > 0 ? hold(spin, 0.35, 0.95, 2.35, 3.0) : 0, round = spin > 0 ? ease((spin - 0.95) / 1.4) : 0; turn.rotation.y = round * Math.PI * 2; wings[0].rotation.z = -(0.10 + 1.40 * fold); wings[1].rotation.z = 0.10 + 1.40 * fold;
    (lamp.material as THREE.MeshBasicMaterial).color.set(spin > 2.8 ? "#7dffb0" : "#ff5a3c").multiplyScalar(spin > 2.8 || (u * 1.6) % 1 < 0.5 ? 2.2 : 0.4);
    for (let n = 0; n < 3; n++) { if (on && n === i && k > 0.85) heat[n] = 1.3; else heat[n] *= Math.exp(-act.dt * 0.62); u_.uHot.value[n].set(on && n === i ? along(i, w, a).x - sat.position.x : SPOTS[n] - RUN / 2, heat[n]); }
    if (!arms || !g) return;
    along(i, w, tip); if (i && w < 0.38) tip.lerpVectors(along(i - 1, 1.4, b), c.copy(tip), ease(w / 0.38)); const lift = i ? 0.035 * Math.sin(Math.PI * ease(w / 0.40)) : 0; tip.y += lift;
    const work = k * hold(v, 0, 0.42, WELD, WELD + 0.40); turned(1, F, TH, q); d.copy(AXIS).multiplyScalar(REACH + 0.004).add(g.at).applyQuaternion(q); b.subVectors(tip, d);
    bring(arms, "R", k, [0.34, 1.19, 0.34], F, TH); bring(arms, "R", work, [b.x, b.y, b.z], F, TH); lift5(arms, "R", k, (j) => HOLD[j]); shown(torch, k); if (torch.userData.flame) torch.userData.flame.visible = on && Math.random() < 0.88;
    // The left hand rests beside the stand and sets it turning by its knurled rim.
    const push = spin > 0 ? hold(spin, 0.55, 1.05, 1.2, 1.8) : 0, up = ease(push * 2), near = ease(push * 2 - 1); bring(arms, "L", k, [0.280 - 0.062 * near, 0.862 + 0.082 * up, 0.458 + 0.034 * near], [-0.10, -0.12 + 0.20 * up, 0.98], [-0.9, 0.1, 0.1], 0.22); drum(arms, "L", 0.22 * k * (on || push ? 0 : 1), u);
    act.rig.Head!.rotation.x += 0.06 * k - 0.10 * k * hold(spin, 2.4, 2.9, 3.3, 3.7); act.rig.Head!.rotation.z += 0.06 * k * (0.4 + 0.6 * (spin < 0 ? hold(w, 0.25, 0.45, 1.25, JOINT) : 0));
    if (k < 0.85 || !act.dt) return;
    if (on) { a.copy(tip); world(act, a); spray(a, { hue: Math.random() < 0.5 ? "#cfe6ff" : "#ffd9a0", n: Math.random() < 0.6 ? 2 : 1, speed: 1.3, wide: 1.1, life: 0.55, size: 0.0048, fall: 6 }); glare(a, "#a8d0ff", 1.2 + 2.6 * Math.random(), 14); }
    if (passes(spin, act.dt, 2.85, 99)) { a.copy(sat.position); a.y += 0.47; world(act, a); spray(a, { hue: "#9fffc8", n: 14, speed: 0.6, wide: 1.4, life: 0.6, fall: 0.2 }); send(a, hue); }
  } };
};

const DUTIES: Record<string, Make> = { scythe: whet, typing: program, hops: lens, hammer: forge, staff: chart, float: weld };
/** The blank figure has no hands to work with; it keeps its nod. */
export const dutyOf = (move: string, rig: Rig, arms: Arms | null, hands: { L: Hand | null; R: Hand | null }, hue: string, model: THREE.Object3D): Duty | null => { const d = DUTIES[move]?.(rig, arms, hands, hue, model) ?? null; if (d) d.group.visible = true; return d; };
/** They begin one after the other: how long after the audit starts each of them does. */
export const LATE = [0.9, 0.2, 1.6, 0.5, 2.0, 1.25];
