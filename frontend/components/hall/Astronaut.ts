import * as THREE from "three";

/* What only the astronaut has: a screen inside the visor, and a flag that flies. */

/** The visor's own picture: a map of the stars and the radio waves coming in. uOn: 0 dark, 1 lit; uOff: 1 while it powers down; uSince: seconds since it woke. The mark hangs in front of it and stays. */
export function screen(m: THREE.MeshStandardMaterial) {
  const u = (m.userData.screen = { uOn: { value: 0 }, uOff: { value: 0 }, uSince: { value: 0 } });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = "varying vec3 vGlass;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vGlass = position;");
    sh.fragmentShader = `varying vec3 vGlass; uniform float uOn, uOff, uSince;
      float starHash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
      float link(vec2 p, vec2 a, vec2 b){ vec2 d = b - a; return length(p - a - d * clamp(dot(p - a, d) / dot(d, d), 0.0, 1.0)); }
      vec3 starMap(vec2 q){ // q in metres from the middle of the glass
        float px = max(fwidth(q.x), fwidth(q.y)), t = uSince; vec2 r = mat2(cos(t * 0.05), -sin(t * 0.05), sin(t * 0.05), cos(t * 0.05)) * q; vec3 c = vec3(0.010, 0.034, 0.105) * (1.25 - 9.0 * dot(q, q));
        for (int k = 0; k < 2; k++) { float s = k == 0 ? 0.030 : 0.017; vec2 g = r / s + float(k) * 7.3, i = floor(g); float h = starHash(i); vec2 at = vec2(starHash(i + 3.1), starHash(i + 5.7)) * 0.6 + 0.2; float d = length(fract(g) - at) * s;
          c += vec3(0.65, 0.85, 1.0) * step(0.62, h) * smoothstep(0.0011 + 0.0018 * h * h + px, 0.0, d) * (0.6 + 0.4 * sin(t * (2.0 + 5.0 * h) + h * 40.0)) * (k == 0 ? 1.3 : 0.7); }
        vec2 P[9]; P[0] = vec2(-0.185, 0.045); P[1] = vec2(-0.150, 0.108); P[2] = vec2(-0.092, 0.128); P[3] = vec2(-0.112, -0.095); P[4] = vec2(-0.172, -0.060); P[5] = vec2(0.090, 0.122); P[6] = vec2(0.160, 0.085); P[7] = vec2(0.186, 0.012); P[8] = vec2(0.138, -0.088);
        float l = 1.0; l = min(l, link(q, P[0], P[1])); l = min(l, link(q, P[1], P[2])); l = min(l, link(q, P[0], P[4])); l = min(l, link(q, P[4], P[3])); l = min(l, link(q, P[5], P[6])); l = min(l, link(q, P[6], P[7])); l = min(l, link(q, P[7], P[8]));
        c += vec3(0.20, 0.52, 0.85) * smoothstep(0.0011 + px, 0.0, l) * 1.5 * smoothstep(0.35, 0.9, t);
        for (int k = 0; k < 9; k++) { float d = length(q - P[k]); c += vec3(0.8, 0.93, 1.0) * (smoothstep(0.0052 + px, 0.0, d) * 2.0 + 0.45 * exp(-d * d * 7000.0)) * smoothstep(0.1 + 0.06 * float(k), 0.3 + 0.06 * float(k), t); }
        for (int s = -1; s < 2; s += 2) { float d = length(q - vec2(0.25 * float(s), -0.01)), wave = sin(d * 120.0 - t * 8.0); c += vec3(0.25, 0.80, 1.0) * smoothstep(0.86, 1.0, wave) * smoothstep(0.20, 0.04, d) * 0.8 * smoothstep(0.3, 0.8, t); }
        return c; }
    ` + sh.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      if (uOn > 0.0) {
        vec2 q = vec2(vGlass.x, vGlass.y - 0.287); float shown;
        if (uOff > 0.5) { float tall = 0.19 * uOn * uOn + 0.002, wide = 0.25 * min(1.0, uOn * 2.4); shown = step(abs(q.y), tall) * step(abs(q.x), wide) * (1.0 + 2.2 * (1.0 - uOn)); q.y *= 0.19 / tall; } // folds to a line and goes out
        else { float edge = uOn * 0.30 - length(q * vec2(0.9, 1.2)); shown = smoothstep(0.0, 0.03, edge); totalEmissiveRadiance += vec3(0.35, 0.80, 1.0) * smoothstep(0.02, 0.0, abs(edge)) * (1.0 - uOn) * 1.6; }
        totalEmissiveRadiance += starMap(q) * shown * (0.94 + 0.06 * sin(vGlass.y * 1500.0));
      }`);
  };
  m.customProgramCacheKey = () => "visor-screen";
}

/** The clock the flag waves by. */
export const flutter = { value: 0 };
let stars: THREE.CanvasTexture | null = null;
/** The flag of the United States in its proper proportions: 13 stripes, 50 stars in nine rows, a field seven stripes deep. */
function flag() {
  if (stars) return stars;
  const H = 780, W = Math.round(H * 1.9), c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d")!;
  for (let i = 0; i < 13; i++) { g.fillStyle = i % 2 ? "#f4f1ea" : "#b01c2e"; g.fillRect(0, (i * H) / 13, W, H / 13 + 1); }
  g.fillStyle = "#26305f"; g.fillRect(0, 0, 0.76 * H, (7 * H) / 13);
  g.fillStyle = "#ffffff";
  for (let row = 0; row < 9; row++) for (let i = 0; i < (row % 2 ? 5 : 6); i++) {
    const x = 0.063 * H * (row % 2 ? 2 + 2 * i : 1 + 2 * i), y = 0.0538 * H * (row + 1), r = 0.0308 * H; g.beginPath();
    for (let k = 0; k < 10; k++) { const a = -Math.PI / 2 + (k * Math.PI) / 5, d = k % 2 ? r * 0.382 : r; g.lineTo(x + d * Math.cos(a), y + d * Math.sin(a)); }
    g.closePath(); g.fill();
  }
  stars = new THREE.CanvasTexture(c); stars.colorSpace = THREE.SRGBColorSpace; stars.anisotropy = 8; return stars;
}
type P = [number, number, number];
/** Paints the cloth and lets it wave: still where it hangs from the rod and the pole, more towards the free corner. `edge`: both ends of the side at the pole, and how far it flies. */
export function fly(m: THREE.MeshStandardMaterial, mesh: THREE.Mesh, [a, b, wide]: [P, P, number]) {
  const pos = mesh.geometry.getAttribute("position"), uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) { const v = (a[1] - pos.getY(i)) / (a[1] - b[1]); uv[i * 2] = (pos.getX(i) - a[0] - (b[0] - a[0]) * v) / wide; uv[i * 2 + 1] = 1 - v; }
  mesh.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  m.map = m.emissiveMap = flag(); m.side = THREE.DoubleSide; m.color.set("#ffffff");
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uFlutter = flutter;
    sh.vertexShader = "uniform float uFlutter;\n" + sh.vertexShader.replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>
      float along = uv.x, down = 1.0 - uv.y, loose = 0.021 * pow(max(down, 0.0), 0.7) * smoothstep(0.0, 0.5, along) * (0.55 + 0.45 * along), turn = along * 9.5 - uFlutter * 2.1 + down * 1.3, small = along * 17.0 - uFlutter * 3.3 - down * 2.0;
      float wave = loose * (sin(turn) + 0.30 * sin(small));
      objectNormal = normalize(vec3(-loose * (9.5 * cos(turn) + 5.1 * cos(small)) / ${wide.toFixed(3)}, loose * (1.3 * cos(turn) - 0.6 * cos(small)) / 0.26, 1.0));`)
      .replace("#include <begin_vertex>", "#include <begin_vertex>\n transformed.z += wave;");
  };
  m.customProgramCacheKey = () => "flag-cloth";
}
