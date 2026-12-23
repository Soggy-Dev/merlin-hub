/** Light of the vault's door: what breaks out as it opens, and the dust in it. The room's own shaders are in room/glow.ts and load with the room. */
export const WINDOW_PLAIN_VERT = /* glsl */ `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
/** Cool from the room, gold where it brushes the metal. The gap opens from the side away from the hinge. */
export const SPILL_LIGHT_FRAG = /* glsl */ `uniform float uGlow, uTime, uOpen; varying vec2 vP;
  void main(){ float r=length(vP), a=atan(vP.y,vP.x), side=0.5+0.5*vP.x/max(r,0.001);
    float gap=mix(pow(side,2.2),1.0,smoothstep(0.15,0.9,uOpen));
    float rays=0.55+0.25*sin(a*13.0+uTime*0.7)+0.2*sin(a*29.0-uTime*1.1);
    float rim=exp(-pow((r-1.18)/0.10,2.0)), out_=exp(-max(r-1.18,0.0)*2.4)*step(1.18,r)*rays, in_=smoothstep(1.2,0.2,r)*smoothstep(0.1,1.0,uOpen);
    vec3 c=vec3(1.0,0.66,0.26)*rim*0.75+mix(vec3(1.0,0.70,0.34),vec3(0.34,0.60,1.0),0.55)*out_*0.75+vec3(0.30,0.55,1.0)*in_*0.12;
    gl_FragColor=vec4(c*uGlow*gap*smoothstep(2.7,1.6,r),1.0); }`;
export const SPARK_VERT = /* glsl */ `uniform float uGlow, uOpen, uPx; attribute vec4 aMore; varying float vA; varying float vBlue;
  void main(){ float age=clamp(uOpen/1.52,0.0,1.0), born=aMore.x*0.35, a=clamp((age-born)/0.65,0.0,1.0); vec3 p=position;
    p.xy*=1.0+a*(0.1+0.45*aMore.y); p.z+=a*(0.25+1.5*aMore.z); p.y-=a*a*(0.35+0.5*aMore.w); p.x+=sin(a*6.0+aMore.w*20.0)*0.06;
    vA=smoothstep(0.0,0.08,a)*(1.0-a)*uGlow; vBlue=step(0.72,aMore.w); vec4 mv=modelViewMatrix*vec4(p,1.0); gl_PointSize=clamp(uPx*(0.006+0.014*aMore.y)/max(-mv.z,0.2),1.5,18.0); gl_Position=projectionMatrix*mv; }`;
export const SPARK_FRAG = /* glsl */ `varying float vA; varying float vBlue; void main(){ float r=length(gl_PointCoord-0.5)*2.0; gl_FragColor=vec4(mix(vec3(1.0,0.70,0.34),vec3(0.55,0.75,1.0),vBlue)*exp(-r*r*4.0)*vA*0.9,1.0); }`;

/* ---------- on the wall of the room ---------- */
const NOISE = /* glsl */ `float h2(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); } float n2(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y); }`;
/** Dark slate that everything is cut into: a sunken face, lit from above, with a brighter rim while the pointer is on it. */
export const SLAB_VERT = /* glsl */ `attribute vec2 aIn; attribute vec2 aSize; attribute float aId; varying vec2 vIn; varying vec2 vSize; varying float vId; void main(){ vIn=aIn; vSize=aSize; vId=aId; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const SLAB_FRAG = /* glsl */ `varying vec2 vIn; varying vec2 vSize; varying float vId; uniform float uHot; uniform float uHotK; uniform float uLit; ${NOISE}
  void main(){ vec2 e=min(vIn,vSize-vIn); float edge=min(e.x,e.y), top=vSize.y-vIn.y; vec2 p=vIn+vId*7.3;
    float n=n2(p*vec2(7.0,9.0))*0.5+n2(p*vec2(31.0,40.0))*0.3+n2(p*110.0)*0.2;
    vec3 c=mix(vec3(0.044,0.058,0.079),vec3(0.085,0.105,0.135),n*0.55+0.25*smoothstep(1.4,0.0,top)); c*=0.72+0.28*smoothstep(0.0,0.10,edge); c*=1.0-0.5*smoothstep(0.05,0.0,top);
    float hot=(1.0-step(0.5,abs(vId-uHot)))*uHotK; c+=vec3(1.0,0.68,0.27)*hot*(0.035+0.42*exp(-edge*26.0));
    gl_FragColor=vec4(pow(c,vec3(0.90))*uLit,1.0); }`;
/** Molten metal in a groove. aLine: how far along, across (-1 to 1), which metal (0 gold, 1 silver, 2 thin gold), when it starts. */
export const MOLTEN_VERT = /* glsl */ `attribute vec4 aLine; varying vec4 vLine; void main(){ vLine=aLine; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const MOLTEN_FRAG = /* glsl */ `varying vec4 vLine; uniform float uDraw; uniform float uTime; ${NOISE}
  void main(){ float d=clamp(uDraw*(1.0+vLine.w)-vLine.w,0.0,1.0)*1.02, a=abs(vLine.y), kind=vLine.z; if(vLine.x>d) discard;
    float tip=(1.0-step(1.0,uDraw))*exp(-(d-vLine.x)*(kind>1.5?14.0:34.0));
    if(kind>0.5&&kind<1.5){ float s=smoothstep(0.34,0.20,a); gl_FragColor=vec4(vec3(0.70,0.76,0.84)*s*0.78,s*0.78); return; }
    float core=smoothstep(kind>1.5?0.42:0.30,kind>1.5?0.26:0.20,a), groove=smoothstep(0.52,0.36,a)*0.72;
    float flow=n2(vec2(vLine.x*70.0-uTime*0.55,vLine.y*1.6)), hump=1.0-a*a*9.0;
    vec3 gold=mix(vec3(0.86,0.45,0.07),vec3(1.0,0.83,0.42),clamp(0.25+0.55*flow+0.35*hump,0.0,1.0)); gold=mix(gold,vec3(1.0,0.97,0.86),clamp(tip*1.3+0.35*smoothstep(0.72,0.95,flow),0.0,1.0));
    float halo=exp(-a*a*5.0)*smoothstep(1.0,0.75,a)*(0.46+0.06*sin(uTime*0.9)+1.2*tip);
    gl_FragColor=vec4(gold*core+vec3(1.0,0.50,0.12)*halo*(1.0-core)*(kind>1.5?0.45:1.0),max(core,groove*(1.0-core))); }`;
/** Crystal: aCol is height (0 at the foot, 1 at the value), which of the two, when it grows; the face's own direction does the rest. */
export const CRYSTAL_VERT = /* glsl */ `attribute vec4 aCol; attribute vec3 aFace; attribute vec3 aFoot; varying vec4 vCol; varying vec3 vN; varying vec3 vP; uniform float uGrow;
  void main(){ vCol=aCol; vN=aFace; float g=clamp(uGrow*1.7-aCol.z*0.7,0.0,1.0); g=1.0-pow(1.0-g,3.0); vec3 p=mix(aFoot,position,g); vP=p; gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.0); }`;
export const CRYSTAL_FRAG = /* glsl */ `varying vec4 vCol; varying vec3 vN; varying vec3 vP; uniform float uTime; uniform float uAt; ${NOISE}
  void main(){ vec3 base=vCol.y<0.5?vec3(0.247,0.561,0.878):vec3(0.816,0.541,0.118), v=normalize(cameraPosition-vP), n=normalize(vN);
    float face=abs(dot(n,v)), inside=n2(vec2(vP.z*26.0+vP.x*9.0,vP.y*17.0+vCol.y*9.0)), hot=1.0-step(0.5,abs(vCol.w-uAt));
    vec3 c=base*(0.50+0.42*face+0.26*vCol.x)+base*base*0.35*inside; c+=vec3(1.0)*pow(max(dot(reflect(-v,n),normalize(vec3(-0.5,0.85,-0.2))),0.0),18.0)*0.45; c+=mix(base,vec3(1.0),0.5)*0.30*smoothstep(0.90,1.0,vCol.x); c*=0.95+0.05*sin(uTime*0.8+vCol.z*5.0)+0.28*hot;
    gl_FragColor=vec4(c,1.0); }`;
/** A pane of coloured glass with light behind it. */
export const GLASS_VERT = /* glsl */ `attribute vec4 aPane; attribute vec4 aTint; varying vec4 vPane; varying vec4 vTint; void main(){ vPane=aPane; vTint=aTint; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const PANE_FRAG = /* glsl */ `varying vec4 vPane; varying vec4 vTint; uniform float uTime; uniform float uLight; uniform float uAt; ${NOISE}
  void main(){ vec2 e=min(vPane.xy,vPane.zw-vPane.xy); float edge=min(e.x,e.y), id=floor(vTint.w+0.5), on=clamp(uLight*2.2-id*0.12,0.0,1.0);
    vec2 p=vPane.xy*5.0+id*13.1; float wave=n2(p+0.8*n2(p*1.7)), seed=n2(p*9.0), bubble=smoothstep(0.86,0.95,seed)*0.10;
    float beam=0.86+0.24*wave+0.10*sin((vPane.x+vPane.y*0.6)*5.0+id)+bubble, breath=1.0+0.025*sin(uTime*0.7+id);
    vec3 c=vTint.rgb*beam*breath*(0.72+0.20*smoothstep(0.0,0.14,edge)); c+=vTint.rgb*0.20*exp(-edge*30.0); c*=mix(0.10,1.0,on); c*=1.0+0.22*(1.0-step(0.5,abs(id-uAt)));
    float lead=smoothstep(0.013,0.009,edge), shine=smoothstep(0.009,0.004,edge); c=mix(c,vec3(0.060,0.065,0.075)+0.07*shine,lead);
    gl_FragColor=vec4(c,1.0); }`;
/** The ticker's brass, and its letters running over it. */
export const TICKER_VERT = /* glsl */ `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
export const TICKER_FRAG = /* glsl */ `varying vec2 vUv; uniform sampler2D uText; uniform float uOff; uniform float uWide; uniform float uHotK; ${NOISE}
  void main(){ float y=vUv.y, rim=min(y,1.0-y); vec3 c=mix(vec3(0.055,0.042,0.026),vec3(0.11,0.082,0.045),n2(vec2(vUv.x*300.0,y*5.0))); c+=vec3(0.95,0.62,0.22)*(smoothstep(0.10,0.03,rim)*0.55+0.05*uHotK); c*=0.8+0.35*smoothstep(0.0,1.0,y);
    vec4 t=texture2D(uText,vec2(vUv.x*uWide+uOff,y)); /* the picture repeats by itself: no seam, because its ends are empty */ float side=smoothstep(0.0,0.02,vUv.x)*smoothstep(1.0,0.98,vUv.x); c=mix(c,t.rgb,t.a*side); gl_FragColor=vec4(c,1.0); }`;
/** Slow dust in the light that falls from the dome. */
export const MOTE_VERT = /* glsl */ `attribute vec4 aMore; uniform float uTime; uniform float uPx; varying float vA; void main(){ vec3 p=position; p.y=mod(p.y-uTime*(0.03+0.05*aMore.x),8.0); p.x+=0.18*sin(uTime*0.21+aMore.y*6.28); p.z+=0.18*cos(uTime*0.17+aMore.z*6.28); vec4 m=modelViewMatrix*vec4(p,1.0); vA=(0.25+0.75*aMore.w)*smoothstep(0.5,2.0,-m.z); gl_PointSize=uPx*(0.004+0.006*aMore.x)/-m.z; gl_Position=projectionMatrix*m; }`;
export const MOTE_FRAG = /* glsl */ `varying float vA; void main(){ float d=length(gl_PointCoord-0.5); gl_FragColor=vec4(vec3(0.55,0.72,1.0)*smoothstep(0.5,0.0,d)*vA*0.32,0.0); }`;
