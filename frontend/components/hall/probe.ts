import * as THREE from "three";
import { HALL } from "./view";

export const OWN = "own";

/** /hall?probe: looks round the finished hall from above the table and offers the result as a file. tools/blender/pack_textures.py turns it into public/hall/probe.webp.
 * That file is public, so everything of one's own is left out: the characters, the boards with their entries, and the aircraft with its shadow. */
export function saveProbe(gl: THREE.WebGLRenderer, scene: THREE.Scene) {
  const own = scene.getObjectByName(OWN);
  if (!own) throw new Error("The parts to leave out were not found, so nothing was saved.");
  own.visible = false; gl.shadowMap.needsUpdate = true;
  const pm = new THREE.PMREMGenerator(gl), cube = new THREE.WebGLCubeRenderTarget(128, { type: THREE.HalfFloatType }), cam = new THREE.CubeCamera(0.3, 60, cube);
  cam.position.set(0, 2.2, -HALL.tableDistance + 1);
  scene.add(cam); cam.update(gl, scene); scene.remove(cam);
  own.visible = true; gl.shadowMap.needsUpdate = true;
  const rt = pm.fromCubemap(cube.texture), w = rt.width, h = rt.height, half = new Uint16Array(w * h * 4);
  gl.readRenderTargetPixels(rt, 0, 0, w, h, half);
  const c = document.createElement("canvas"); c.width = w; c.height = h * 2;
  const g = c.getContext("2d")!, img = g.createImageData(w, h * 2);
  for (let i = 0; i < w * h; i++) {
    const v = [0, 1, 2].map((j) => Math.max(0, THREE.DataUtils.fromHalfFloat(half[i * 4 + j]))), top = Math.max(...v, 1e-6), e = Math.ceil(Math.log2(top)), k = 255 / 2 ** e;
    for (let j = 0; j < 3; j++) { img.data[i * 4 + j] = Math.min(255, Math.round(v[j] * k)); img.data[(i + w * h) * 4 + j] = e + 128; }
    img.data[i * 4 + 3] = img.data[(i + w * h) * 4 + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  c.toBlob((b) => { const a = document.createElement("a"); a.href = URL.createObjectURL(b!); a.download = "probe.png"; a.click(); }, "image/png");
}
