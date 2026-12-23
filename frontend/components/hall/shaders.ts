/** Shared by the network's nodes and links. Every node drifts a little; links use the same drift at both ends, so they stay attached. */
const NET_COMMON = /* glsl */ `
  uniform float uTime; uniform float uPick; uniform float uPickAmt; uniform float uFocus; uniform float uInside; uniform float uBusy; uniform float uBurst;
  vec3 drift(vec3 p, float s){ return p+0.022*vec3(sin(uTime*0.7+s*41.0),sin(uTime*0.6+s*73.0),cos(uTime*0.8+s*29.0)); }
  float face(vec3 p){ return mix(0.20,1.0,smoothstep(-1.1,0.9,normalize(normalMatrix*p).z)); }
  // A thought leaves the core every few seconds and crosses one layer at a time. 1 where the front is now.
  float front(float layer){ float d=layer-mod(uTime*1.15,7.0); float b=layer-uBurst*4.2; return max(exp(-d*d*9.0),exp(-b*b*3.0)*1.6); }
  uniform float uWake; float wake(float layer){ return smoothstep(layer*0.17,layer*0.17+0.30,uWake); } // the orb comes alive from its core outwards
  float spark(float s){ return uBusy*step(0.80,fract(sin(floor(uTime*2.2+s*7.0)*12.9898+s*78.233)*43758.5453)); }
`;

/** Links between layers: one screen-widened quad each, with signals running outward. */
export const LINK_VERT = /* glsl */ `
  attribute vec3 aA; attribute vec3 aB; attribute vec4 aInfo; attribute vec2 aIds; // info: seed A, seed B, layer of A, strength
  uniform vec2 uRes; varying float vSide; varying float vT; varying float vPow; varying float vLayer; varying float vSeed; varying float vOn; ${NET_COMMON}
  void main(){ vec3 a=drift(aA,aInfo.x), b=drift(aB,aInfo.y);
    vec4 ca=projectionMatrix*modelViewMatrix*vec4(a,1.0), cb=projectionMatrix*modelViewMatrix*vec4(b,1.0);
    vec2 d=normalize((cb.xy/cb.w-ca.xy/ca.w)*uRes+vec2(1e-5)); vec4 c=mix(ca,cb,position.x);
    vOn=max(1.0-step(0.5,abs(aIds.x-uPick)),1.0-step(0.5,abs(aIds.y-uPick)))*uPickAmt;
    float w=max((0.010+0.008*vOn)*uRes.y/c.w,2.6); c.xy+=vec2(-d.y,d.x)*position.y*w/uRes*c.w;
    vSide=position.y; vT=position.x; vLayer=aInfo.z; vSeed=fract(aInfo.x*7.1+aInfo.y*3.7);
    vPow=mix(face(a),face(b),position.x)*aInfo.w*wake(aInfo.z+position.x)*(1.0-0.62*uInside); gl_Position=c; }`;
export const LINK_FRAG = /* glsl */ `
  uniform float uTime; uniform float uPickAmt; uniform float uFocus; uniform float uBusy; uniform float uBurst;
  varying float vSide; varying float vT; varying float vPow; varying float vLayer; varying float vSeed; varying float vOn;
  void main(){ float d=abs(vSide); float line=smoothstep(0.40,0.10,d)+pow(1.0-d,2.5)*0.25;
    float wave=vLayer+vT-mod(uTime*1.15,7.0); wave=exp(-wave*wave*26.0)*step(0.45,vSeed);           // the shared front
    float own=fract(uTime*(0.16+0.12*vSeed)+vSeed*9.0)*2.6-vT; own=exp(-own*own*160.0)*step(vSeed,0.55); // stray signals
    float blast=vLayer+vT-uBurst*4.2; blast=exp(-blast*blast*7.0)*1.5;                                     // a letter landing, or a verdict
    float hot=max(max(max(wave,own),blast),vOn*(0.55+0.45*sin(vT*9.0-uTime*7.0)));
    vec3 c=mix(vec3(1.0,0.38,0.06),vec3(1.0,0.84,0.52),clamp(hot,0.0,1.0));
    float rest=(0.36+0.08*uFocus)*(1.0-0.55*uPickAmt)+0.6*vOn+0.20*uBusy;
    gl_FragColor=vec4(c*line*vPow*(rest+hot*1.05),1.0); }`;

/** Nodes: camera-facing discs with a bright centre and a thin ring. */
export const NODE_VERT = /* glsl */ `
  attribute vec3 aPos; attribute vec4 aInfo; // seed, layer, size, id
  varying vec2 vQ; varying float vPow; varying float vHot; varying float vPx; uniform vec2 uRes; ${NET_COMMON}
  void main(){ vec3 p=drift(aPos,aInfo.x); float on=(1.0-step(0.5,abs(aInfo.w-uPick)))*uPickAmt;
    vHot=max(max(front(aInfo.y)*max(step(0.25,fract(aInfo.x*5.3)),step(uBurst,2.0)),spark(aInfo.x)),on); float blink=0.75+0.25*sin(uTime*(0.8+aInfo.x)+aInfo.x*50.0);
    vPow=face(p)*blink*(1.0-0.45*uPickAmt*(1.0-on))+on*0.4; vPow*=wake(aInfo.y)*(1.0-0.86*uInside); float size=aInfo.z*(1.0+0.35*vHot+0.5*on)*(1.0-0.5*uInside);
    vec4 mv=modelViewMatrix*vec4(p,1.0); mv.xy+=position.xy*size*3.0; vQ=position.xy*3.0; gl_Position=projectionMatrix*mv; vPx=size*uRes.y/gl_Position.w; }`;
export const NODE_FRAG = /* glsl */ `
  varying vec2 vQ; varying float vPow; varying float vHot; varying float vPx;
  void main(){ float r=length(vQ), w=1.2/max(vPx,1.0); float disc=smoothstep(0.52+w,0.52-w,r); float ring=smoothstep(0.10+w,w*0.4,abs(r-0.92));
    float glow=exp(-r*r*1.1)*0.30*smoothstep(3.0,2.0,r);
    vec3 c=mix(vec3(1.0,0.55,0.16),vec3(1.0,0.93,0.76),clamp(disc*0.6+vHot*0.6,0.0,1.0));
    gl_FragColor=vec4(c*(disc*1.0+ring*0.55+glow*(1.0+2.0*vHot))*vPow,1.0); }`;

/** A clear sphere that catches the pointer; it dims the hall a little behind the light and rims it in amber. */
export const GLOBE_VERT = /* glsl */ `varying vec3 vN; varying vec3 vV; void main(){ vec4 mv=modelViewMatrix*vec4(position,1.0); vN=normalize(normalMatrix*normal); vV=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
export const GLOBE_FRAG = /* glsl */ `uniform float uWake; varying vec3 vN; varying vec3 vV;
  void main(){ float f=1.0-max(dot(normalize(vN),normalize(vV)),0.0); float rim=pow(f,4.0)*smoothstep(1.0,0.93,f); gl_FragColor=vec4(mix(vec3(0.085,0.026,0.006),vec3(0.24,0.075,0.012),pow(1.0-f,2.0))+vec3(1.0,0.42,0.08)*rim*0.75,mix(0.90,0.55,f*f*f)*smoothstep(1.0,0.90,f)*uWake); }`;

/** The bright heart of the orb. */
export const CORE_FRAG = /* glsl */ `
  uniform float uTime; uniform float uBusy; uniform float uBurst; uniform float uWake; varying vec2 vQ;
  void main(){ float r=length(vQ)/(1.0+0.30*uBusy+0.9*exp(-uBurst*3.0)); float a=atan(vQ.y,vQ.x); float beat=1.0+0.06*sin(uTime*1.3)+0.03*sin(uTime*3.1);
    float rays=0.75+0.25*sin(a*9.0+uTime*0.4)*sin(a*5.0-uTime*0.27);
    float g=exp(-r*r*70.0)*0.95+exp(-r*6.5)*0.62*rays+exp(-r*2.6)*0.24; g*=beat*smoothstep(1.0,0.6,r); g*=max(smoothstep(0.0,0.35,uWake),0.0)+(1.0-smoothstep(0.0,0.35,uWake))*exp(-r*r*30.0)*(0.10+0.07*sin(uTime*1.6)); // asleep, one ember is left
    gl_FragColor=vec4(mix(vec3(1.0,0.40,0.07),vec3(1.0,0.90,0.68),smoothstep(0.25,1.1,g))*g,1.0); }`;

export const HALO_VERT = /* glsl */ `varying vec2 vQ; void main(){ vQ=position.xy; vec4 mv=modelViewMatrix*vec4(0.0,0.0,0.0,1.0); mv.xy+=position.xy; gl_Position=projectionMatrix*mv; }`;
export const HALO_FRAG = /* glsl */ `
  uniform float uR; uniform float uPower; uniform float uWake; varying vec2 vQ;
  void main(){ float r=length(vQ)/uR; float o=max(r-1.0,0.0);
    float a=(exp(-o*11.0)*0.14+exp(-o*3.6)*0.13)*smoothstep(0.96,1.02,r)*smoothstep(1.95,1.2,r);
    gl_FragColor=vec4(vec3(1.0,0.42,0.10)*a*uPower*uWake,1.0); }`;

/** Projection beam between the brass ring and the orb. */
export const BEAM_VERT = /* glsl */ `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
  void main(){ vUv=uv; vec4 mv=modelViewMatrix*vec4(position,1.0); vN=normalize(normalMatrix*normal); vV=normalize(-mv.xyz); gl_Position=projectionMatrix*mv; }`;
export const BEAM_FRAG = /* glsl */ `
  uniform float uPower; uniform float uTime; uniform float uWake; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
  void main(){ float f=abs(dot(normalize(vN),normalize(vV)));
    float a=pow(f,1.6)*pow(1.0-vUv.y,1.3)*0.24; a*=0.88+0.12*sin(vUv.y*46.0-uTime*0.9);
    gl_FragColor=vec4(vec3(1.0,0.44,0.11)*a*uPower*uWake*0.42,1.0); }`;

/** Camera-facing flames, instanced. aPos = foot of the flame, aInfo = size, seed. */
export const FLAME_VERT = /* glsl */ `
  attribute vec3 aPos; attribute vec2 aInfo; uniform float uTime; uniform float uLit[12]; varying vec2 vQ; varying float vSeed; varying float vGust; varying float vLit;
  void main(){ vQ=position.xy; vSeed=aInfo.y; vGust=sin(uTime*1.7+aInfo.y*9.0)*0.5+sin(uTime*3.9+aInfo.y*4.0)*0.3;
    vec4 mv=modelViewMatrix*vec4(aPos,1.0); vLit=uLit[min(gl_InstanceID,11)]; mv.xy+=vec2(position.x,position.y+0.55)*aInfo.x*(vLit<=0.0?0.0:0.35+0.65*vLit); gl_Position=projectionMatrix*mv; }`;
export const FLAME_FRAG = /* glsl */ `
  uniform float uTime; varying vec2 vQ; varying float vSeed; varying float vGust; varying float vLit;
  float h2(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453); }
  float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y); }
  float fb(vec2 p){ return n2(p)*0.55+n2(p*2.1+3.0)*0.3+n2(p*4.3+7.0)*0.15; }
  void main(){
    // quad spans -3..3; the flame body fills roughly -0.5..0.5 across and -0.5..1.1 up
    float y=vQ.y+0.55; float up=clamp(y/1.5,0.0,1.0); float t=uTime*1.9+vSeed*31.0;
    float sway=(fb(vec2(vSeed*7.0,y*1.4-t*1.1))-0.5)*0.75*up+vGust*0.10*up*up;
    float x=vQ.x+sway;
    float w=0.34*pow(1.0-up,0.65)*smoothstep(-0.03,0.20,y)*(0.80+0.45*fb(vec2(x*2.2+vSeed,y*2.0-t*1.8)));
    float tongue=fb(vec2(x*3.2+vSeed*5.0,y*2.3-t*2.1));
    float d=1.0-abs(x)/max(w,0.001); float body=smoothstep(0.0,0.55,d-(tongue-0.35)*up*1.7);
    body*=smoothstep(0.0,max(0.03,fwidth(vQ.x)*1.5),w); // where the flame has no width there is no flame: without this its axis shows as a hairline above and below it
    vec3 c=mix(vec3(1.0,0.28,0.04),vec3(1.0,0.66,0.20),smoothstep(0.05,0.6,body)); c=mix(c,vec3(1.0,0.93,0.70),smoothstep(0.55,1.0,body)*(1.0-up*0.75));
    float r=length(vec2(vQ.x,y-0.45)); float glow=exp(-r*r*0.9)*0.16+exp(-r*r*5.0)*0.20; glow*=(0.9+0.14*vGust)*smoothstep(3.0,2.0,r);
    gl_FragColor=vec4((c*body*1.05+vec3(1.0,0.45,0.14)*glow)*min(vLit*vLit,1.6),1.0); }`;

/** Leaded glass with cool night light behind it. */
/** All windows in one draw: where each hangs, which way it faces, its size and its pattern. */
export const WINDOW_VERT = /* glsl */ `attribute vec4 aAt; attribute vec3 aPane; varying vec2 vUv; flat varying vec2 uSize; flat varying float uSeed;
  void main(){ vUv=uv; uSize=aPane.xy; uSeed=aPane.z; vec2 p=position.xy*aPane.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(aAt.xyz+vec3(p.x*cos(aAt.w),p.y,-p.x*sin(aAt.w)),1.0); }`;
export const GLASS_VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const GLASS_FRAG = /* glsl */ `
  flat varying vec2 uSize; flat varying float uSeed; uniform float uHall; varying vec2 vUv;
  float h(vec2 p){ return fract(sin(dot(p,vec2(12.9898,78.233))+uSeed)*43758.5453); }
  void main(){ vec2 p=vUv*uSize; vec2 q=vec2(p.x+p.y*0.62,p.x-p.y*0.62)/0.17; vec2 c=floor(q),f=fract(q);
    float w=max(fwidth(q.x),0.001)*0.8; float lead=smoothstep(0.05+w,0.05,min(min(f.x,1.0-f.x),min(f.y,1.0-f.y)));
    float pane=0.62+0.42*h(c); vec3 col=mix(vec3(0.16,0.24,0.40),vec3(0.52,0.68,0.92),smoothstep(0.0,1.0,vUv.y))*pane;
    gl_FragColor=vec4(col*(1.0-lead*0.88)*uHall,1.0); }`;

/** Moonlight through a window: a few parallel sheets that read as one soft volume. */
export const SHAFT_VERT = /* glsl */ `attribute vec4 aAt; attribute float aSeed; varying vec2 vUv; flat varying float uSeed;
  void main(){ vUv=uv; uSeed=aSeed; gl_Position=projectionMatrix*modelViewMatrix*vec4(vec3(position.x*aAt.w,position.yz)+aAt.xyz,1.0); }`;
export const SHAFT_FRAG = /* glsl */ `
  uniform float uTime; flat varying float uSeed; uniform float uHall; uniform sampler2D uNoise; varying vec2 vUv;
  float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return texture2D(uNoise,(i+f+0.5)/64.0).r; } // the chip blends the four random corners itself
  void main(){ float e=smoothstep(0.0,0.24,vUv.y)*smoothstep(1.0,0.76,vUv.y); float along=pow(1.0-vUv.x,1.5)*smoothstep(0.0,0.05,vUv.x);
    float s=n2(vec2(vUv.x*5.0-uTime*0.035,vUv.y*4.0+uTime*0.05+uSeed))*0.6+n2(vec2(vUv.x*13.0+uTime*0.05,vUv.y*9.0-uTime*0.03+uSeed*2.0))*0.4;
    gl_FragColor=vec4(vec3(0.34,0.50,0.82)*e*along*(0.25+s*1.1)*0.054*uHall,1.0); }`;

export const DUST_VERT = /* glsl */ `
  attribute vec4 aSeed; uniform float uTime; uniform float uPx; uniform float uHall; varying float vA; varying float vNear;
  void main(){ vec3 p=position; float t=uTime*(0.05+aSeed.x*0.06);
    p+=vec3(sin(t+aSeed.y*6.28)*0.5,sin(t*0.7+aSeed.z*6.28)*0.35,cos(t*0.8+aSeed.w*6.28)*0.4);
    vec4 mv=modelViewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*mv;
    float tw=0.55+0.45*sin(uTime*(0.25+aSeed.z*0.4)+aSeed.w*6.28);
    vNear=smoothstep(3.0,1.3,distance(p,vec3(0.0,3.4,-6.0)));
    vA=tw*(0.18+0.55*aSeed.x*aSeed.x)*uHall; gl_PointSize=uPx*(0.007+0.013*aSeed.y)/-mv.z; }`;
export const DUST_FRAG = /* glsl */ `varying float vA; varying float vNear;
  void main(){ float r=length(gl_PointCoord-0.5)*2.0; float a=exp(-r*r*3.5)*smoothstep(1.0,0.7,r); gl_FragColor=vec4(mix(vec3(1.0,0.70,0.42),vec3(1.0,0.60,0.24),vNear)*a*vA,1.0); }`;


/** Motes: kind 0 climbs from the table into the orb, kind 1 flows from the author of the entry. */
export const STREAM_VERT = /* glsl */ `
  attribute vec4 aSeed; uniform float uTime; uniform float uBusy; uniform float uPx; uniform vec3 uOrb; uniform float uTop; uniform float uR; uniform vec3 uFrom[10]; uniform vec3 uBend[10]; uniform vec3 uHue[10]; uniform float uOn[10]; varying float vA; varying vec3 vC;
  void main(){ vec3 p; float t, size;
    if(aSeed.w<0.0){ t=fract(uTime*(0.16+0.14*aSeed.y)+aSeed.x); float a=aSeed.z*6.283+t*5.0+uTime*0.4; float r=mix(0.95,0.18,t*t)*(0.75+0.25*aSeed.y); vC=vec3(1.0,0.50,0.14); size=0.026+0.022*aSeed.y;
      p=vec3(uOrb.x+cos(a)*r,mix(uTop+0.03,uOrb.y-0.15,t),uOrb.z+sin(a)*r); vA=0.7*uBusy*smoothstep(0.0,0.10,t)*smoothstep(1.0,0.75,t); }
    else { int i=int(aSeed.w+0.5); t=fract(uTime*0.21+aSeed.x); vec3 to=uOrb-vec3(0.0,0.55*uR,0.0); p=mix(mix(uFrom[i],uBend[i],t),mix(uBend[i],to,t),t); vC=uHue[i]; size=0.040+0.030*aSeed.y;
      float w=0.055*sin(t*3.14159); p+=w*vec3(sin(aSeed.z*40.0+uTime),cos(aSeed.y*50.0+uTime*1.3),sin(aSeed.x*60.0)); vA=1.25*uBusy*smoothstep(0.0,0.16,uOn[i]*1.16-t)*smoothstep(0.0,0.06,t)*smoothstep(1.0,0.80,t); }
    vec4 mv=modelViewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*mv; gl_PointSize=max(uPx*size/-mv.z,2.0)*step(0.001,vA); }`;
export const STREAM_FRAG = /* glsl */ `varying float vA; varying vec3 vC; void main(){ float r=length(gl_PointCoord-0.5)*2.0; float a=exp(-r*r*5.0)*smoothstep(1.0,0.7,r)+smoothstep(0.35,0.1,r)*0.7; gl_FragColor=vec4(mix(vC,vC*0.45+vec3(0.55),smoothstep(0.4,0.0,r))*a*vA,1.0); }`;

/** Broken rings with tick marks and a bright runner. */
export const RING_VERT = /* glsl */ `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const RING_FRAG = /* glsl */ `
  uniform float uTime; uniform float uBusy; uniform float uMid; uniform float uHalf; uniform float uSeed; varying vec2 vP;
  void main(){ float a=atan(vP.y,vP.x)/6.28318+0.5; float r=(length(vP)-uMid)/uHalf; float w=fwidth(r);
    float line=1.0-smoothstep(0.10,0.10+w,abs(r)); float gap=step(0.22,fract(a*(3.0+uSeed)+uSeed*0.3));
    float n=72.0+24.0*uSeed; float tick=step(fract(a*n),0.22)*step(abs(r-0.45),0.35)*step(0.4,fract(a*(2.0+uSeed)+0.2));
    float run=pow(fract(a-uTime*(0.30+0.12*uSeed)),7.0);
    gl_FragColor=vec4(mix(vec3(1.0,0.45,0.09),vec3(1.0,0.86,0.56),run)*(line*gap*(0.45+1.3*run)+tick*0.5)*uBusy,1.0); }`;

/** A named node: dark lens, bright heart, turning tick ring. Alpha darkens what is behind it. */
export const GLYPH_VERT = /* glsl */ `varying vec2 vQ; void main(){ vQ=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const GLYPH_FRAG = /* glsl */ `
  uniform float uTime; uniform float uIn; uniform float uHot; uniform float uSeed; uniform float uBig; uniform float uNeed; uniform vec3 uTone; varying vec2 vQ;
  float band(float r,float at,float w){ float f=fwidth(r); return 1.0-smoothstep(w,w+f*1.5,abs(r-at)); }
  void main(){ float r=length(vQ), a=atan(vQ.y,vQ.x)/6.28318+0.5; vec3 white=mix(uTone,vec3(1.0,0.95,0.86),0.7); vec3 c=vec3(0.0);
    float dark=0.78*smoothstep(1.25,0.75,r);
  #ifdef EYE
    float beat=0.5+0.5*sin(uTime*1.5);
    c+=uTone*exp(-max(r-0.8,0.0)*4.2)*smoothstep(0.72,0.84,r)*(0.55+0.55*beat+0.6*uHot);
    float wave=fract(uTime*0.24); c+=uTone*band(r,0.85+wave*0.95,0.012)*(1.0-wave)*(1.0-wave)*1.2;
    vec2 q=mat2(0.94,-0.34,0.34,0.94)*vQ; float e=length(q*vec2(1.0,3.4)); float front=step(q.y,0.0)+step(0.8,r);
    float sat=pow(fract(atan(q.y*3.4,q.x)/6.28318-uTime*0.16),14.0);
    c+=mix(uTone,vec3(1.0),0.4)*band(e,1.22,0.018)*min(front,1.0)*(0.35+2.2*sat);
  #else
    float call=uNeed*(0.62+0.38*sin(uTime*2.3)); // something in it waits for the owner
    c+=white*exp(-r*r*16.0)*(1.0-uBig)*(1.0+0.7*uHot);
    c+=uTone*exp(-r*3.0)*(0.30+0.5*uHot)+uTone*exp(-max(r-0.92,0.0)*3.6)*smoothstep(0.80,0.94,r)*(0.22+0.35*uHot+1.9*call);
    c+=uTone*band(r,0.92,0.03)*(0.75+0.7*uHot);
    float spin=a+uTime*0.03*(1.0+2.0*uHot)+uSeed;
    c+=uTone*uBig*step(fract(spin*48.0),0.3)*band(r,0.78,0.05)*0.8;
    c+=white*uBig*band(r,1.10,0.022)*step(0.42,fract((a-uTime*0.05+uSeed)*3.0))*(0.45+0.6*uHot);
  #endif
    c*=smoothstep(2.0,1.4,r);
    gl_FragColor=vec4(c*uIn,dark*uIn); }`;

/** One point per entry, and the line it hangs on. They grow out of their division. */
const DOT_COMMON = /* glsl */ `attribute vec3 aAt; attribute vec3 aFrom; attribute vec3 aTone; attribute vec3 aInfo; uniform float uTime; uniform float uIn; uniform float uHot; uniform float uHotAmt; // info: number, waits, seed
  float hotOf(){ return (1.0-step(0.5,abs(aInfo.x-uHot)))*uHotAmt; }`;
export const DOT_VERT = /* glsl */ `${DOT_COMMON}
  uniform float uPxAt; varying vec2 vQ; varying vec3 vC; varying float vHot; varying float vNeed; varying float vPx;
  void main(){ vHot=hotOf(); vNeed=aInfo.y*(0.62+0.38*sin(uTime*2.3)); float size=0.0215*(1.0+0.25*aInfo.y+0.55*vHot)*(0.94+0.06*sin(uTime*(0.8+aInfo.z)+aInfo.z*50.0))*uIn;
    vec4 mv=modelViewMatrix*vec4(mix(aFrom,aAt,uIn),1.0); mv.xy+=position.xy*size*4.0; vQ=position.xy*4.0; vC=aTone; gl_Position=projectionMatrix*mv; vPx=size*uPxAt/gl_Position.w; }`;
export const DOT_FRAG = /* glsl */ `varying vec2 vQ; varying vec3 vC; varying float vHot; varying float vNeed; varying float vPx; uniform float uIn;
  void main(){ float r=length(vQ), w=1.2/max(vPx,1.0); float disc=smoothstep(0.58+w,0.58-w,r), ring=smoothstep(0.10+w,w*0.4,abs(r-1.02)), glow=exp(-r*r*0.55)*smoothstep(4.0,2.4,r);
    vec3 c=mix(vC*1.25,vec3(1.0,0.96,0.90),0.62)*disc*1.25+vC*ring*(0.85+0.9*vHot)+vC*glow*(0.30+0.9*vHot+1.5*vNeed); gl_FragColor=vec4(c*uIn,1.0); }`;
export const TWIG_VERT = /* glsl */ `${DOT_COMMON} varying vec3 vC; varying float vT;
  void main(){ vT=position.x; vC=aTone*(0.20+0.9*hotOf()+0.45*aInfo.y); gl_Position=projectionMatrix*modelViewMatrix*vec4(mix(aFrom,mix(aFrom,aAt,uIn),position.x),1.0); }`;
export const TWIG_FRAG = /* glsl */ `varying vec3 vC; varying float vT; uniform float uIn; void main(){ gl_FragColor=vec4(vC*uIn*smoothstep(0.0,0.2,vT),1.0); }`;

/** The thread from the core to a node, with a pulse running out along it. */
export const THREAD_VERT = /* glsl */ `varying float vT; void main(){ vT=position.y+0.5; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const THREAD_FRAG = /* glsl */ `
  uniform float uTime; uniform float uIn; uniform float uHot; uniform float uSeed; uniform float uNeed; uniform vec3 uTone; varying float vT;
  void main(){ float d=fract(uTime*0.45+uSeed)*1.3-0.15-vT; float run=exp(-d*d*160.0); gl_FragColor=vec4(uTone*(0.42+0.5*uHot+0.7*uNeed+1.6*run)*smoothstep(0.0,0.15,vT)*uIn,1.0); }`;

/** The small globe: procedural land drawn as dots of light, a graticule and an atmosphere. */
export const EYE_VERT = /* glsl */ `varying vec3 vP; varying vec3 vN; void main(){ vP=normalize(position); vN=normalize(normalMatrix*normal); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const EYE_FRAG = /* glsl */ `
  uniform float uTime; uniform float uIn; uniform float uHot; uniform vec3 uTone; varying vec3 vP; varying vec3 vN;
  float h(vec3 p){ return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5453); }
  float n(vec3 p){ vec3 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f);
    return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z); }
  void main(){ float rim=pow(1.0-max(vN.z,0.0),2.6); float lat=asin(clamp(vP.y,-1.0,1.0)), lon=atan(vP.z,vP.x);
    float land=smoothstep(0.50,0.54,n(vP*2.1+4.0)*0.62+n(vP*4.6)*0.27+n(vP*9.5)*0.11);
    vec2 g=vec2(lon*cos(lat),lat)*17.0; float dots=smoothstep(0.42,0.22,length(fract(g)-0.5));
    vec2 k=abs(fract(vec2(lon,lat)*(6.0/3.14159))-0.5); vec2 w=fwidth(vec2(lon,lat)*(6.0/3.14159)); float grid=max(1.0-smoothstep(0.0,w.x*1.3,0.5-k.x),1.0-smoothstep(0.0,w.y*1.3,0.5-k.y));
    float beat=0.5+0.5*sin(uTime*1.5);
    vec3 c=vec3(0.010,0.035,0.090)+uTone*(land*(0.30+1.0*dots)*(0.75+0.25*beat)+min(grid,1.0)*0.16)*(0.45+0.55*vN.z)+uTone*rim*(1.2+0.5*beat+uHot);
    gl_FragColor=vec4(c,uIn); }`;

/** Burning through to the other side. Alpha is how much of the hall is left. */
export const WIPE_VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.0,1.0); }`;
export const WIPE_FRAG = /* glsl */ `
  uniform float uT; uniform float uTime; uniform float uAspect; uniform vec2 uAt; uniform float uHold; varying vec2 vUv;
  float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float n(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
  void main(){ vec2 q=(vUv-uAt)*vec2(uAspect,1.0); float r=length(q);
    float rough=n(q*3.2+uTime*0.12)*0.55+n(q*8.0-uTime*0.2)*0.29+n(q*21.0)*0.16;
    float far=length(vec2(max(uAt.x,1.0-uAt.x)*uAspect,max(uAt.y,1.0-uAt.y)));
    float d=r+(rough-0.5)*0.42-(uT*(far+0.62)-0.30);              // below zero: burnt through
    float keep=smoothstep(0.0,0.012,d);
    float edge=exp(-max(d,0.0)*24.0), ember=exp(-max(d,0.0)*6.0);
    float on=smoothstep(0.0,0.06,uT)*smoothstep(1.0,0.93,uT);
    float spark=step(0.988,h(floor(q*150.0)+floor(uTime*14.0)))*ember;
    vec3 c=(mix(vec3(0.16,0.42,1.0),vec3(0.86,0.96,1.0),edge)*edge*1.5+vec3(1.0,0.42,0.10)*ember*0.42+vec3(1.0,0.7,0.3)*spark*1.4)*keep*on;
    float left=keep;
    if(uHold>0.0){ // waiting for the other side: energy turning round the node, without a beginning or an end
      float a=atan(q.y,q.x)+1.5/(r+0.22)-uTime*0.85; vec2 way=vec2(cos(a),sin(a)); float deep=log(r+0.05);
      float s1=n(way*2.3+vec2(deep*2.2+uTime*0.9,-deep*1.4)), s2=n(way*5.1+vec2(-deep*3.1,deep*4.0+uTime*1.7)); float arm=pow(s1*0.65+s2*0.35,2.6)*2.6;
      float reach=smoothstep(0.03,0.16,r)*exp(-r*1.15); vec3 hue=mix(vec3(0.20,0.50,1.0),vec3(1.0,0.60,0.22),smoothstep(0.35,0.75,s2)); c+=hue*arm*reach*uHold*keep; left*=1.0-uHold*(0.30+0.45*smoothstep(0.15,0.9,r)); }
    gl_FragColor=vec4(c,uT>=1.0?0.0:left); }`;

/** Runes burnt into the table: dark in the wood, with an ember that wanders round the ring and gathers in front of whoever is being read. */
export const RUNE_VERT = RING_VERT;
export const RUNE_FRAG = /* glsl */ `
  uniform sampler2D uRunes; uniform float uTime; uniform float uBusy; uniform float uBurst; uniform float uWork; uniform float uAngle; uniform float uMid; uniform float uHalf; uniform float uWake; varying vec2 vP;
  float turn(float a){ return abs(mod(a+3.14159265,6.2831853)-3.14159265); }
  void main(){ float a=atan(vP.x,vP.y), r=length(vP), k=(a/6.2831853+0.5)*36.0, id=floor(k);
    vec2 uv=vec2((mod(id*7.0,24.0)+clamp((0.5-fract(k))*1.45+0.5,0.0,1.0))/24.0,(uMid+uHalf-r)/(2.0*uHalf));
    vec2 run=vec2(-k*1.45/24.0,uv.y); vec2 g=textureGrad(uRunes,uv,dFdx(run)*0.7,dFdy(run)*0.7).rg; // slopes taken from the unbroken ring, so cell edges leave no seams
    float at=(id+0.5)/36.0*6.2831853-3.14159265;
    float d1=turn(at-uTime*0.21), d2=turn(at+uTime*0.13+2.0), d3=turn(at-uAngle);
    float lit=0.42+0.12*sin(uTime*0.9+id*2.4)+0.75*exp(-d1*d1*5.0)+0.55*exp(-d2*d2*7.0)+uBusy*(0.25+0.25*sin(uTime*4.0-id*0.7))+uWork*1.1*exp(-d3*d3*9.0)+1.5*exp(-uBurst*1.7)*smoothstep(0.0,0.12,uBurst); lit*=smoothstep(float(int(id)%9)*0.06,float(int(id)%9)*0.06+0.4,uWake);
    vec3 c=mix(vec3(1.0,0.34,0.05),vec3(1.0,0.80,0.46),clamp(lit*0.62,0.0,1.0))*g.r*lit+vec3(1.0,0.38,0.08)*g.g*lit*0.42;
    gl_FragColor=vec4(c,g.r*0.55); }`;

/** Behind the door: nothing but light. */
export const WHITE_FRAG = /* glsl */ `uniform float uOpen; varying vec2 vUv; void main(){ gl_FragColor=vec4(vec3(0.94,0.97,1.0)*min(uOpen*1.6,1.0)+0.06*uOpen,1.0); }`;
/** That light on the floor, fanning out from the doorway. x runs into the hall, y across. */
export const SPILL_FRAG = /* glsl */ `
  uniform float uOpen; uniform float uTime; varying vec2 vUv;
  void main(){ float x=vUv.x*8.6, y=(vUv.y-0.5)*9.0; float w=0.92+x*0.40; float soft=0.05+x*0.16; float e=smoothstep(w+soft,w-soft,abs(y));
    float far=exp(-x*0.36)*smoothstep(8.6,5.0,x); float ray=0.86+0.14*sin(y/w*11.0+uTime*0.7)*smoothstep(0.4,2.5,x);
    gl_FragColor=vec4(vec3(0.90,0.95,1.0)*e*far*ray*uOpen*0.95,1.0); }`;
/** The same light in the air: slices of the arch, wider and fainter with distance. */
export const HAZE_VERT = /* glsl */ `attribute float aK; varying vec2 vUv; varying float vK; void main(){ vUv=uv; vK=aK; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const HAZE_FRAG = /* glsl */ `
  uniform float uOpen; uniform float uTime; varying vec2 vUv; varying float vK;
  void main(){ vec2 p=vec2(abs(vUv.x-0.5)*2.0,vUv.y); float s=0.06+0.30*vK; float top=1.0-0.42*p.x*p.x-0.12*p.x;
    float m=smoothstep(1.0,1.0-s-0.10,p.x)*smoothstep(top,top-s-0.08,p.y)*smoothstep(0.0,0.03+0.1*vK,p.y);
    float n=0.75+0.25*sin(p.x*7.0+vK*5.0+uTime*0.6)*sin(p.y*5.0-uTime*0.5);
    gl_FragColor=vec4(vec3(0.88,0.94,1.0)*m*n*uOpen*0.040*pow(1.0-vK,1.4),1.0); }`;
export const BLOOM_VERT = /* glsl */ `varying vec2 vQ; uniform float uSize; void main(){ vQ=position.xy; vec4 mv=modelViewMatrix*vec4(0.0,0.0,0.0,1.0); mv.xy+=position.xy*uSize; gl_Position=projectionMatrix*mv; }`;
export const BLOOM_FRAG = /* glsl */ `uniform float uPower; uniform vec3 uColor; varying vec2 vQ; void main(){ float r=length(vQ); float a=(exp(-r*r*5.0)*0.55+exp(-r*r*26.0)*0.7)*smoothstep(1.0,0.6,r); gl_FragColor=vec4(uColor*a*uPower,1.0); }`;
/** A ring that leaves the orb when a letter goes in. */
export const SHOCK_FRAG = /* glsl */ `uniform float uAge; varying vec2 vQ; void main(){ float r=length(vQ), at=0.36+0.60*(1.0-exp(-uAge*2.6)); float d=(r-at)/(0.012+0.05*uAge); float a=exp(-d*d)*exp(-uAge*2.9)+exp(-uAge*7.0)*exp(-r*r*9.0)*0.8; gl_FragColor=vec4(mix(vec3(1.0,0.62,0.24),vec3(1.0,0.95,0.84),exp(-uAge*3.0))*a,1.0); }`;

/** The letter's wake: a ribbon laid along its whole path, lit only just behind it. */
export const TRAIL_VERT = /* glsl */ `
  attribute vec3 aNext; attribute vec2 aInfo; uniform float uHead; uniform float uLen; uniform vec2 uRes; varying float vBack; varying float vSide;
  void main(){ vec4 a=projectionMatrix*modelViewMatrix*vec4(position,1.0), b=projectionMatrix*modelViewMatrix*vec4(aNext,1.0);
    vec2 d=normalize((b.xy/b.w-a.xy/a.w)*uRes+vec2(1e-5)); vBack=(uHead-aInfo.x)/uLen; vSide=aInfo.y;
    float w=0.20*(1.0-0.75*clamp(vBack,0.0,1.0)); a.xy+=vec2(-d.y,d.x)*aInfo.y*w*projectionMatrix[1][1]*vec2(uRes.y/uRes.x,1.0); gl_Position=a; }`;
export const TRAIL_FRAG = /* glsl */ `
  uniform float uFade; uniform float uTime; varying float vBack; varying float vSide;
  void main(){ if(vBack<0.0||vBack>1.0) discard; float t=1.0-vBack, s=abs(vSide); float core=exp(-s*s*26.0), glow=pow(1.0-s,2.2)*0.45;
    float shimmer=0.86+0.14*sin(vBack*42.0+uTime*16.0);
    vec3 c=mix(vec3(1.0,0.48,0.12),vec3(1.0,0.96,0.88),core*t); gl_FragColor=vec4(c*(core*1.3+glow*1.3)*pow(t,1.5)*shimmer*smoothstep(0.0,0.02,vBack)*uFade,1.0); }`;

/** The soft shadow a letter throws on the floor beneath it. */
export const SHADE_FRAG = /* glsl */ `uniform float uPower; varying vec2 vUv; void main(){ vec2 q=abs(vUv-0.5)*2.0; float d=length(max(q-vec2(0.35,0.28),0.0)); gl_FragColor=vec4(0.0,0.0,0.0,smoothstep(0.62,0.0,d)*uPower); }`;

/**
 * What flies up when a member of the council is clicked. uKind: 0 motes (the blank figure), 1 pale wisps that coil upwards (the scythe),
 * 2 ones and zeros in columns (typing), 3 little suns thrown like confetti (hops), 4 hot metal that bounces (hammer), 5 a ring of four-pointed stars (staff),
 * 6 weightless bubbles (float), 7 slivers of sapphire that circle and fall (Gemma), 8 leaves of paper (the ledger).
 */
export const BURST_VERT = /* glsl */ `
  attribute vec4 aSeed; uniform float uAge; uniform float uPx; uniform vec3 uFrom; uniform float uWide; uniform int uKind; varying float vA; varying float vTurn; varying float vPick;
  void main(){ float life=0.7+1.1*aSeed.w, t=uAge, size=0.016+0.022*aSeed.z, a=aSeed.x*6.28318; vec3 o; float slow=1.0-exp(-t*2.4); vTurn=0.0; vPick=aSeed.y;
    if(uKind==1){ life=1.5+0.9*aSeed.w; float r=(0.10+0.42*aSeed.z)*uWide*slow, s=a+t*(2.6-1.6*aSeed.z); o=vec3(cos(s)*r,(0.45+1.0*aSeed.y)*t+0.3*aSeed.w,sin(s)*r); size=0.07+0.09*aSeed.z; }
    else if(uKind==2){ life=1.0+1.1*aSeed.w; float col=floor(aSeed.x*13.0)-6.0; o=vec3(col*0.075,0.95*(1.0-exp(-t*(1.0+2.4*aSeed.y)))-0.10*t,(floor(aSeed.z*3.0)-1.0)*0.12); size=0.044; vPick=floor(aSeed.w*50.0+floor(t*7.0+aSeed.y*9.0)); }
    else if(uKind==3){ life=1.3+0.9*aSeed.w; float r=(0.35+0.9*aSeed.z)*slow; o=vec3(cos(a)*r+0.05*sin(t*7.0+a*3.0),(1.5+0.9*aSeed.y)*slow*0.85-0.55*t*t,sin(a)*r); size=0.045+0.03*aSeed.z; vTurn=t*(aSeed.w*9.0-4.5)+a; }
    else if(uKind==4){ life=0.5+0.9*aSeed.w*aSeed.w; float r=(0.4+2.0*aSeed.z)*(1.0-exp(-t*1.6)); float y=(0.6+2.6*aSeed.y)*t-4.6*t*t, floor_=-uFrom.y+0.02; float over=max(0.0,floor_-y); y=max(y,floor_+0.22*abs(sin(over*3.4))*exp(-over*1.4)); o=vec3(cos(a)*r,y,sin(a)*r); size=0.018+0.026*aSeed.z; }
    else if(uKind==5){ life=1.6+0.7*aSeed.w; float ringed=step(0.35,aSeed.z), r=mix(aSeed.y*0.5,0.95,ringed)*uWide*(1.0-exp(-t*2.8)); float s=a+t*0.5*ringed; o=vec3(cos(s)*r,sin(s)*r*0.42+0.12*sin(a*2.0),sin(s)*r*0.8); size=0.05+0.06*aSeed.w*aSeed.w; }
    else if(uKind==6){ life=1.5; float n=float(gl_VertexID); vPick=mod(n,2.0); t-=0.42*floor(mod(n,10.0)*0.5); o=vec3(0.0); size=n<10.0?0.62+1.15*max(t,0.0):0.0; }
    else if(uKind==7){ life=1.5+0.9*aSeed.w; float s=a+t*(6.0*exp(-t*1.2)+1.0), r=(0.45+0.45*aSeed.z)*(1.0-exp(-t*4.0)); o=vec3(cos(s)*r,(aSeed.y-0.35)*0.9+0.5*t-0.75*t*t*step(0.5,t),sin(s)*r); size=0.07+0.08*aSeed.z; vTurn=t*(5.0*aSeed.w-2.5)+a; }
    else if(uKind==8){ life=1.7+0.8*aSeed.w; float r=(0.15+0.5*aSeed.z)*slow; o=vec3(cos(a)*r+0.10*sin(t*3.0+a),(0.9+0.7*aSeed.y)*slow-0.32*t*t,sin(a)*r); size=0.05+0.02*aSeed.z; vTurn=sin(t*3.0+a)*1.1; }
    else { float r=(0.25+0.9*aSeed.z)*uWide; o=vec3(cos(a)*r*slow,(0.5+1.7*aSeed.y)*t-1.55*t*t,sin(a)*r*slow); }
    float k=t/life; vec3 p=uFrom+o; p.y=max(p.y,0.02); vA=(k<1.0?1.0-k*k:0.0)*step(0.0,t)*(uKind==1||uKind==6?min(1.0,t*4.0):0.6+0.4*sin(t*30.0*aSeed.w+a));
    if(uKind==2) vA*=step(aSeed.z,0.62); if(uKind==3||uKind==7||uKind==8) vA*=step(aSeed.x,0.55); if(uKind==1) vA*=0.6;
    vec4 mv=modelViewMatrix*vec4(p,1.0); gl_Position=projectionMatrix*mv; gl_PointSize=vA>0.0?uPx*size/-mv.z:0.0; }`;
export const BURST_FRAG = /* glsl */ `uniform vec3 uHue; uniform int uKind; varying float vA; varying float vTurn; varying float vPick;
  void main(){ vec2 q=(gl_PointCoord-0.5)*2.0; float r=length(q), c=cos(vTurn), s=sin(vTurn); vec2 z=vec2(q.x*c-q.y*s,q.x*s+q.y*c); float a; vec3 hue=uHue, core=vec3(1.0,0.96,0.88);
    if(uKind==1){ a=exp(-r*r*3.2)*smoothstep(1.0,0.5,r); hue=mix(uHue,vec3(0.62,0.95,0.80),0.45); core=hue; }
    else if(uKind==2){ vec2 g=floor(vec2(q.x*0.5+0.5,q.y*0.5+0.5)*vec2(5.0,7.0)); float one=mod(vPick,2.0), on=one>0.5?(g.x==2.0||(g.y==6.0&&g.x>0.0&&g.x<4.0)||(g.y==1.0&&g.x==1.0)?1.0:0.0):((g.x==0.0||g.x==4.0)&&g.y>0.0&&g.y<6.0)||((g.y==0.0||g.y==6.0)&&g.x>0.0&&g.x<4.0)?1.0:0.0; a=on; core=vec3(0.92,0.90,1.0); r=0.6; }
    else if(uKind==3){ float w=atan(z.y,z.x); a=smoothstep(0.06,0.0,r-(0.34+0.40*pow(abs(cos(w*4.0)),3.0))); r=0.25+r; }
    else if(uKind==4){ a=exp(-r*r*5.0); hue=mix(vec3(1.0,0.32,0.05),vec3(1.0,0.75,0.35),vA); core=vec3(1.0,0.95,0.8); a*=1.6; }
    else if(uKind==5){ a=exp(-r*r*16.0)+0.75*exp(-abs(q.x*q.y)*90.0)*smoothstep(1.0,0.05,r); core=vec3(0.95,0.97,1.0); }
    else if(uKind==6){ float side=vPick>0.5?1.0:-1.0, turn=atan(q.y,q.x*side); a=smoothstep(0.05,0.0,abs(r-0.93))*smoothstep(0.62,0.40,abs(turn))*0.75; core=vec3(0.75,0.92,1.0); hue=vec3(0.30,0.66,1.0); }
    else if(uKind==7){ float d=abs(z.x)*2.1+abs(z.y); a=smoothstep(1.0,0.92,d)*(0.35+0.65*step(z.x,0.0)*(0.6+0.4*step(z.y,0.0))); hue=mix(uHue,vec3(0.25,0.55,1.0),0.6); core=vec3(0.80,0.92,1.0); r=0.15+d*0.5; }
    else if(uKind==8){ vec2 b=abs(z)-vec2(0.52,0.72); float d=max(b.x,b.y); a=smoothstep(0.04,0.0,d)*(0.55-0.35*step(abs(fract(z.y*3.2)-0.5),0.16)*step(abs(z.x),0.38)); hue=vec3(0.95,0.80,0.55); core=hue; }
    else a=exp(-r*r*5.0)*smoothstep(1.0,0.7,r);
    gl_FragColor=vec4(mix(hue,core,smoothstep(0.35,0.0,r))*a*vA*1.4,1.0); }`;

/** Chalk on slate: a little uneven, as it is on stone. uAway wipes it off while a page is held up in its place. */
export const CHALK_FRAG = /* glsl */ `
  uniform sampler2D uTex; uniform float uShow; uniform float uAway; uniform float uGone; uniform float uHot; varying vec2 vUv;
  float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float n(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y); }
  void main(){ float at=vUv.x+n(vUv*vec2(9.0,6.0))*0.16, show=smoothstep(0.0,0.1,uShow*1.36-0.06-at)*(1.0-uAway)*(1.0-uGone); if(show<=0.0) discard;
    vec4 t=texture2D(uTex,vUv); float grain=0.80+0.28*n(vUv*vec2(620.0,436.0)); gl_FragColor=vec4(t.rgb*(1.35+0.3*uHot),t.a*show*grain); }`;

/** A scroll on fire: uBurn runs from whole to gone. */
/** The burning scroll. All of it burns by one rule, so paper, rods and wax go together: SCORCH says how far the fire still is from a point (below zero: gone). */
const SCORCH = /* glsl */ `
  float h3(vec3 p){ return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5453); }
  float n3(vec3 p){ vec3 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
  float slope(vec2 p){ return (p.y+0.275)*1.62+0.30*p.x+0.20*abs(p.x); }
  float broad(vec2 p){ return n3(vec3(p*11.0,3.0))*0.24; }
  float scorch(vec2 p){ return slope(p)+broad(p)+n3(vec3(p*38.0,7.0))*0.075+n3(vec3(p*120.0,1.0))*0.022-uBurn*1.30+0.02; }`;
export const PARCHMENT_VERT = /* glsl */ `uniform float uBurn, uTime, uLong, uKind, uAt; attribute float aGilt; varying vec2 vUv, vP; varying vec3 vN, vV; varying float vGilt, vEnd; ${SCORCH}
  float lift(vec2 p){ float d=slope(p)+broad(p)-uBurn*1.30+0.02, c=smoothstep(0.30,0.0,d)*smoothstep(0.0,0.05,uBurn); // it bows a little, stirs in the heat, and curls away from the fire
    return 0.010*cos(p.x*9.0)*(1.0-pow(abs(p.y)*2.0/uLong,4.0))+0.0025*sin(p.y*21.0+uTime*2.2)*sin(p.x*13.0+uTime*1.4)+c*c*(0.055+0.03*n3(vec3(p*17.0,uTime*0.6))); }
  void main(){ vec3 q=position, n=normal; vGilt=aGilt; vEnd=abs(normal.x); vUv=uv;
    if(uKind<0.5){ vec2 p=vec2(q.x,q.y*uLong); vUv=vec2(uv.x,0.5+p.y/${(0.47).toFixed(2)}); float e=0.004, z=lift(p); n=normalize(vec3(-(lift(p+vec2(e,0.0))-z)/e,-(lift(p+vec2(0.0,e))-z)/e,1.0)); vP=p; q.z+=z; n.y*=uLong; }
    else vP=vec2(q.x,uAt+(uKind>2.5?q.y:0.0));
    vec4 v=modelViewMatrix*vec4(q,1.0); vV=v.xyz; vN=normalize(normalMatrix*n); gl_Position=projectionMatrix*v; }`;
export const PARCHMENT_FRAG = /* glsl */ `uniform sampler2D uMap; uniform float uBurn, uTime, uKind, uFire; varying vec2 vUv, vP; varying vec3 vN, vV; varying float vGilt, vEnd; ${SCORCH}
  void main(){ float d=scorch(vP)+(uKind>0.5&&uKind<2.5?0.05*n3(vec3(vUv*vec2(60.0,9.0),2.0)):0.0), on=smoothstep(0.0,0.03,uBurn); if(d<0.0&&on>0.5) discard;
    vec3 N=normalize(vN); if(!gl_FrontFacing) N=-N; vec3 E=normalize(-vV), K=normalize(vec3(-0.45,0.75,0.65)); float key=max(dot(N,K),0.0), shine=pow(max(dot(N,normalize(K+E)),0.0),42.0); vec3 c; float gloss=0.04;
    if(uKind<0.5){ c=texture2D(uMap,vUv).rgb; if(!gl_FrontFacing) c=vec3(0.52,0.36,0.17); }
    else if(uKind<1.5){ c=vec3(0.60,0.43,0.22)*(0.82+0.30*n3(vec3(vP.x*70.0,vUv.x*60.0,1.0))); c*=1.0-0.35*smoothstep(0.155,0.17,abs(vP.x)); if(vEnd>0.8) c*=0.55+0.45*sin(length(vUv-0.5)*110.0); }
    else if(uKind<2.5){ float grain=n3(vec3(vP.x*26.0,vUv.x*42.0,4.0)); c=mix(vec3(0.115,0.045,0.018)*(0.6+0.9*grain),vec3(0.75,0.47,0.13),vGilt); gloss=mix(0.30,1.3,vGilt); }
    else if(uKind<3.5){ c=vec3(0.36,0.012,0.012); gloss=0.8; } else { c=vec3(0.30,0.015,0.018)*(0.75+0.25*sin(vP.x*1400.0)); gloss=0.12; }
    vec3 lit=c*(vec3(0.42,0.38,0.37)+vec3(1.0,0.88,0.70)*key*1.30)+vec3(1.0,0.85,0.6)*shine*gloss;
    float beat=0.82+0.18*sin(uTime*17.0+vP.x*9.0)*sin(uTime*7.3), near=max(d,0.0); // the paper lets the fire shine through before it reaches it
    lit+=c*vec3(1.0,0.42,0.10)*(1.5*exp(-near*7.0)+0.25)*uFire*beat;
    float brown=smoothstep(0.30,0.07,d)*on, black=smoothstep(0.085+0.03*n3(vec3(vP*60.0,5.0)),0.028,d)*on; lit=mix(lit,lit*vec3(0.42,0.22,0.10),brown*0.85); lit=mix(lit,vec3(0.010,0.007,0.006)+0.02*shine,black);
    float veins=smoothstep(0.10,0.0,abs(n3(vec3(vP*85.0,uTime*0.25))-0.5))*black*smoothstep(0.075,0.0,d), edge=smoothstep(0.016,0.0,d)*on; // embers creep through what has charred
    lit+=(vec3(1.0,0.24,0.03)*veins*1.1+mix(vec3(1.0,0.30,0.04),vec3(1.0,0.74,0.30),smoothstep(0.009,0.0,d))*edge*2.2)*(0.7+0.3*beat)*max(uFire,0.35); gl_FragColor=vec4(lit,1.0); }`;
export const EDGE_FIRE_VERT = /* glsl */ `varying vec2 vUv, vP; void main(){ vUv=uv; vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
/** Flames that stand on the burning edge, whatever its shape, and a little smoke over them. The colour is added, the smoke covers. */
export const EDGE_FIRE_FRAG = /* glsl */ `uniform float uBurn, uTime, uFire; varying vec2 vP; ${SCORCH}
  void main(){ vec2 p=vP+vec2(0.0,0.17); float t=uTime, a=0.0, smoke=0.0; vec3 c=vec3(0.0); if(uFire<0.004) discard;
    float w1=n3(vec3(p.x*8.0,p.y*7.0-t*1.9,t*0.5)), w2=n3(vec3(p.x*21.0+4.0,p.y*15.0-t*4.3,t*0.9)), w3=n3(vec3(p.x*52.0,p.y*34.0-t*8.0,2.0));
    float x=p.x+((w1-0.5)*0.055+(w2-0.5)*0.020)*smoothstep(0.0,0.16,p.y+0.30), yF=(uBurn*1.30-0.21-0.30*x-0.20*abs(x))/1.62-0.275; yF+=0.148*(0.5-n3(vec3(x*11.0,yF*11.0,3.0)));
    float up=p.y-yF, lies=smoothstep(0.235,0.185,yF)*smoothstep(-0.262,-0.225,yF), tall=lies*(0.05+0.30*w1*w1+0.06*w2)*(0.55+0.75*n3(vec3(x*15.0,t*1.6,9.0))), side=smoothstep(0.185,0.150,abs(x)), k=clamp(up/max(tall,0.001),-1.0,2.0);
    float body=smoothstep(-0.16,0.06,k)*smoothstep(1.0,0.18,k+0.55*(w3-0.5)+0.35*(w2-0.5))*side*lies; float hot=smoothstep(0.62,0.0,k)*body;
    c=mix(vec3(0.85,0.10,0.01),vec3(1.0,0.42,0.06),smoothstep(0.05,0.55,body)); c=mix(c,vec3(1.0,0.80,0.36),smoothstep(0.35,0.95,hot)); a=body*(0.55+0.55*hot);
    float haze=exp(-pow(up/0.13,2.0))*exp(-pow(p.x/0.16,2.0))*0.16*lies; smoke=smoothstep(0.35,0.8,n3(vec3(p.x*9.0+w1,p.y*6.0-t*1.1,t*0.3)))*smoothstep(0.02,0.20,up)*smoothstep(0.56,0.22,up)*smoothstep(0.24,0.05,abs(p.x))*0.34;
    float rim=smoothstep(0.31,0.25,abs(vP.x))*smoothstep(0.49,0.40,abs(vP.y)); gl_FragColor=vec4((c*a*1.05+vec3(1.0,0.36,0.08)*haze+vec3(0.10,0.085,0.075)*smoke)*uFire*rim,smoke*uFire*rim*(1.0-a)); }`;
/** aMore: when it is born along the burn, its luck, and whether it is ash (1) or an ember (0). */
export const ASH_VERT = /* glsl */ `uniform float uAge, uSize; attribute vec3 aMore; varying float vLife, vAsh, vSpin; void main(){ float dur=1.9, born=aMore.x*dur, age=uAge-born, s=aMore.y; vAsh=aMore.z; float life=mix(0.55+0.7*s,1.1+0.6*s,vAsh); vLife=age<0.0?-1.0:age/life; vSpin=s*40.0+age*(3.0+5.0*s);
    vec3 p=position; p.y=(aMore.x*0.98-0.02-0.30*p.x-0.20*abs(p.x))/1.62-0.275; float e=max(age,0.0);
    p.x+=sin(e*(3.0+3.0*s)+s*30.0)*0.035*e+(s-0.5)*0.10*e; p.y+=mix(e*(0.14+0.24*s),0.05*e-0.16*e*e*(0.5+s),vAsh); p.z+=0.05+0.06*e*sin(s*50.0);
    vec4 v=modelViewMatrix*vec4(p,1.0); gl_PointSize=(vLife<0.0||vLife>1.0)?0.0:uSize*mix(0.0042,0.0088,vAsh)*(0.6+0.9*s)/-v.z; gl_Position=projectionMatrix*v; }`;
export const ASH_FRAG = /* glsl */ `uniform float uFire; varying float vLife, vAsh, vSpin; void main(){ if(vLife<0.0||vLife>1.0) discard; vec2 q=gl_PointCoord-0.5; float c=cos(vSpin),s=sin(vSpin); q=mat2(c,-s,s,c)*q;
    if(vAsh>0.5){ float w=abs(q.x)*1.25+abs(q.y)*(2.4+1.6*sin(vSpin*0.7))+0.10*sin(q.x*31.0); float a=smoothstep(0.50,0.40,w)*(1.0-smoothstep(0.6,1.0,vLife)), glow=smoothstep(0.30,0.48,w)*(1.0-smoothstep(0.0,0.45,vLife)); gl_FragColor=vec4(vec3(0.030,0.026,0.024)*a+vec3(1.0,0.30,0.05)*glow*a*1.4,a*0.9); }
    else { float r=length(q)*2.0, a=smoothstep(1.0,0.1,r)*(1.0-vLife); gl_FragColor=vec4(mix(vec3(1.0,0.78,0.38),vec3(1.0,0.22,0.03),smoothstep(0.0,0.7,vLife))*a*1.7,0.0); } }`;
/** The hall steps back while a scroll burns in front of it. */
export const DIM_FRAG = /* glsl */ `uniform float uDim; varying vec2 vUv; void main(){ float r=length(vUv-0.5)*2.0; gl_FragColor=vec4(0.012,0.007,0.010,uDim*(1.0-0.30*smoothstep(0.15,0.75,r))); }`;

/** The ring of light the drone hovers over. */
export const PAD_FRAG = /* glsl */ `uniform float uTime; uniform float uPower; varying vec2 vUv;
  void main(){ vec2 q=(vUv-0.5)*2.0; float r=length(q), a=atan(q.y,q.x); float w=fwidth(r)*1.2;
    float ring=smoothstep(w+0.006,0.0,abs(r-0.70))+0.6*smoothstep(w+0.004,0.0,abs(r-0.78)); float ticks=smoothstep(0.86,0.97,cos(a*36.0+uTime*1.2))*smoothstep(0.02,0.0,abs(r-0.74));
    float sweep=pow(fract(a/6.28318-uTime*0.12),5.0)*smoothstep(0.70,0.2,r)*0.35; float pool=exp(-r*r*3.2)*0.30, wave=smoothstep(0.03,0.0,abs(r-fract(uTime*0.28)*0.7))*0.22*(1.0-fract(uTime*0.28));
    gl_FragColor=vec4(vec3(1.0,0.60,0.22)*(ring*0.55+ticks*0.5+sweep+pool+wave)*uPower*smoothstep(1.0,0.9,r),1.0); }`;

/** Firelight on the floor around the stone ring. */
export const GLOW_VERT = /* glsl */ `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const GLOW_FRAG = /* glsl */ `uniform float uHeat; varying vec2 vP;
  void main(){ float r=length(vP), a=smoothstep(2.3,0.45,r); gl_FragColor=vec4(vec3(1.0,0.36,0.09)*a*a*uHeat*0.17*smoothstep(0.42,0.52,r),1.0); }`;

/** Smoke that rises in a thread, starts to waver and comes apart. aMore: width, height, density, seed. */
export const SMOKE_VERT = /* glsl */ `attribute vec3 aAt; attribute vec4 aMore; varying vec2 vQ; varying vec2 vMore;
  void main(){ vQ=position.xy; vMore=aMore.zw; vec3 side=normalize(vec3(viewMatrix[0][0],0.0,viewMatrix[2][0])); gl_Position=projectionMatrix*viewMatrix*vec4(aAt+side*position.x*aMore.x+vec3(0.0,position.y*aMore.y,0.0),1.0); }`;
export const SMOKE_FRAG = /* glsl */ `uniform float uTime, uHall; varying vec2 vQ; varying vec2 vMore;
  float h(float n){ return fract(sin(n*127.1)*43758.5453); } float n1(float t){ float i=floor(t),f=fract(t); f=f*f*(3.0-2.0*f); return mix(h(i),h(i+1.0),f); }
  void main(){ float y=vQ.y, t=uTime*0.32+vMore.y*50.0, s=vMore.y*17.0;
    float bend=((n1(y*2.6-t*1.5+s)-0.5)*0.62+(n1(y*6.0-t*2.6+s)-0.5)*0.22)*smoothstep(0.05,0.8,y), w=0.035+0.15*y;
    float d=abs(vQ.x-bend), a=exp(-d*d/(w*w)), twin=exp(-pow(abs(vQ.x-bend*0.4)/(w*0.7),2.0))*0.5*smoothstep(0.3,0.9,y);
    a=(a+twin)*smoothstep(0.0,0.08,y)*pow(1.0-y,1.4)*(0.45+0.75*n1(y*3.0-t*2.0+s+9.0))*smoothstep(0.5,0.38,abs(vQ.x));
    gl_FragColor=vec4(vec3(0.62,0.55,0.50)*0.55,a*vMore.x*uHall); }`;

/** What boils in the alchemist's flasks: it glows, and bubbles climb through it. */
export const BREW_VERT = /* glsl */ `varying vec3 vP, vN, vE, vHue; void main(){ vP=position; vHue=color.rgb; vec4 w=modelMatrix*vec4(position,1.0); vN=normalize(mat3(modelMatrix)*normal); vE=cameraPosition-w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`;
export const BREW_FRAG = /* glsl */ `uniform float uTime, uHall; varying vec3 vP, vN, vE, vHue;
  float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float rise(vec2 p, float k, float v){ vec2 q=vec2(p.x*k,p.y*k-uTime*v), i=floor(q), f=fract(q)-0.5; float r=h(i); vec2 c=vec2(0.28*sin(uTime*2.0+r*30.0),0.0); float d=length(f-c), s=0.10+0.22*r; return step(0.52,r)*(smoothstep(s,s*0.72,d)*0.35+smoothstep(0.06,0.0,abs(d-s*0.8))*0.8); }
  void main(){ vec3 N=normalize(vN); float face=max(dot(N,normalize(vE)),0.0); vec3 hue=vHue/max(max(vHue.r,max(vHue.g,vHue.b)),0.05);
    float b=rise(vec2(vP.x+vP.z*0.6,vP.y),46.0,2.3)+0.6*rise(vec2(vP.x-vP.z*0.8+3.0,vP.y),78.0,3.1), foam=smoothstep(0.7,0.95,N.y)*(0.5+0.5*h(floor(vP.xz*160.0)+floor(uTime*7.0)));
    gl_FragColor=vec4((hue*(0.16+0.42*pow(face,1.6))+mix(hue,vec3(1.0),0.45)*(b*0.42+foam*0.35))*uHall,1.0);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
  }`;
/** Glass: only its edges and a glint are seen. */
export const GLASS_WARE_FRAG = /* glsl */ `uniform float uHall; varying vec3 vP, vN, vE, vHue; void main(){ vec3 N=normalize(vN), E=normalize(vE); float f=1.0-abs(dot(N,E)); float glint=pow(max(dot(N,normalize(E+vec3(-0.45,0.75,0.35))),0.0),60.0); gl_FragColor=vec4((vec3(0.42,0.50,0.46)*pow(f,2.4)*0.42+vec3(1.0,0.72,0.42)*glint*0.8)*uHall,1.0); }`;
