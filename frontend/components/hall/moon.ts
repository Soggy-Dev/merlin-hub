import { HALL } from "./view";

/** Moonlight through the tall windows on the left. It is worked out where it falls, from the shape of the windows, so it needs no lamp and no shadow map. */
const f = (n: number) => n.toFixed(4), D = [0.838, -0.525, -0.150], long = Math.hypot(...D), [dx, dy, dz] = D.map((v) => v / long);
export const MOON_DIR = [dx, dy, dz] as const;
/** How much of the moon reaches this point, 0 to 1: two lights and a pointed head per window, leaded, and softer the further it has come. */
export const MOON_GLSL = /* glsl */ `
  const vec3 TO_MOON=vec3(${f(-dx)},${f(-dy)},${f(-dz)});
  float moonAt(vec3 p){
    float far=(p.x+${f(HALL.halfWidth)})/${f(dx)}; if(far<0.0) return 0.0;
    vec3 h=p+TO_MOON*far; float deep=-h.z-(${f(HALL.firstPier)}); if(deep<0.0||deep>${f(HALL.bay * HALL.bays)}) return 0.0;
    float u=mod(deep,${f(HALL.bay)})-${f(HALL.bay / 2)}, s=0.035+0.012*far, a=abs(u), up=max(h.y-5.6,0.0);
    float wide=0.85-up*up*0.42, m=smoothstep(wide+s,wide-s,a)*smoothstep(3.3-s,3.3+s,h.y)*smoothstep(0.03-s*0.4,0.05+s,a);
    vec2 q=vec2(u+h.y*0.62,u-h.y*0.62)*3.6; vec2 g=abs(fract(q)-0.5); float lead=smoothstep(0.5,0.40-0.02*far,max(g.x,g.y));
    m*=mix(1.0,lead,0.42);
    vec3 t=p+TO_MOON*max(0.0,(${f(HALL.tableTop)}-p.y)/TO_MOON.y); if(p.y<${f(HALL.tableTop - 0.1)}) m*=smoothstep(${f(HALL.tableRadius - 0.12)},${f(HALL.tableRadius + 0.12)},length(t.xz-vec2(0.0,${f(-HALL.tableDistance)}))); // the table's own shadow
    return m; }`;
