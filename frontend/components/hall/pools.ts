import * as THREE from "three";

/** The workshop at the far end. Where a piece stands: x, y, z, and which way it faces; then how far it leans. */
export type Spot = [x: number, y: number, z: number, turn: number, lean?: number, size?: number];
export const HEARTH: Spot = [-4.74, 0, -27.98, 0], BENCH: Spot = [4.95, 0, -20.3, -1.1], TABLE: Spot = [0, 0, -24.5, 0], ORRERY: Spot = [-4, 0, -23.75, 0];
/** Hangs over the map table: x, y and how far down the hall, like the ones in hall-dims.json. */
export const LAMP_AT = [0, 6.5, 23.4];
/** A point on a piece, in Blender's axes, as it stands in the hall. */
export function on([x, y, z, turn]: Spot, a: number, b: number, c: number): [number, number, number] {
  const s = Math.sin(turn), k = Math.cos(turn); return [x + a * k - b * s, y + c, z - a * s - b * k];
}
/** Candles on the bookcases' ledges. */
export const LEDGES: [number, number, number][] = [[5.82, 0.87, -25.4], [4.1, 0.85, -27.24], [5.4, 0.87, -27.24], [-5.82, 0.87, -20.2], [-5.82, 0.83, -20.36]];
/** Threads of steam and smoke: over the two flasks that boil, the pot and the chimney's fire. */
export const STEAM = [[...on(BENCH, -0.42, -0.06, 1.4), 0.3, 0.75, 0.7], [...on(BENCH, 0.1, -0.02, 1.34), 0.26, 0.6, 0.6], [...on(HEARTH, 0, -0.72, 0.86), 0.4, 0.55, 0.5]];

/**
 * Pools of light without lamps. A real lamp is counted by every surface in the hall; these are added only where the workshop is,
 * by the materials that stand in it and by the stones around it. Each is a place and a strength; the strength wavers with its flame.
 */
const AT: [number, number, number, number][] = [[...on(HEARTH, 0, -0.95, 0.62), 4.2], [LAMP_AT[0], LAMP_AT[1] - 0.1, -LAMP_AT[2], 17], [...on(BENCH, -0.2, -0.35, 1.5), 1.1], [...on(TABLE, 0.6, 0.3, 1.25), 0.75], [...on(BENCH, -0.2, -0.3, 1.08), 0.2], [4.9, 1.7, -25.9, 2.1], [-4.9, 1.7, -20.2, 2.1]];
export const POOLS = { uPools: { value: AT.map((p) => new THREE.Vector4(...p)) } };
const POWER = AT.map((p) => p[3]);
export const setPools = (each: (i: number) => number) => { POOLS.uPools.value.forEach((v, i) => { v.w = POWER[i] * each(i); }); };
/** glow: light that falls on a point facing n. shine: what a polished one sends back to the eye. */
export const POOL_GLSL = /* glsl */ `
  uniform vec4 uPools[${AT.length}];
  vec3 poolHue(int i){ return i==0?vec3(1.0,0.40,0.12):i==1?vec3(1.0,0.58,0.27):i==4?vec3(0.18,1.0,0.42):vec3(1.0,0.56,0.24); }
  vec3 pools(vec3 p, vec3 n, vec3 eye, float tight, out vec3 shine){ vec3 sum=vec3(0.0); shine=vec3(0.0);
    for(int i=0;i<${AT.length};i++){ vec3 to=uPools[i].xyz-p; float d=dot(to,to); vec3 l=to*inversesqrt(d); vec3 c=poolHue(i)*uPools[i].w/(0.22+d)*smoothstep(80.0,20.0,d);
      sum+=c*max(dot(n,l)*0.86+0.14,0.0); if(tight>0.0) shine+=c*pow(max(dot(n,normalize(l+eye)),0.0),tight); }
    return sum; }`;
