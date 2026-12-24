/** Los sombreadores del rostro. Todos comparten cámara y giro de cabeza. */
const HEAD = `#version 300 es
precision highp float;
uniform vec3 uRot; uniform float uT,uAspect,uZoom,uBreath;
float h(float n){return fract(sin(n*91.345)*47453.53);}
mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1,0,0,0,c,s,0,-s,c);} mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0,-s,0,1,0,s,0,c);} mat3 rz(float a){float c=cos(a),s=sin(a);return mat3(c,s,0,-s,c,0,0,0,1);}
mat3 R(){return rz(uRot.z)*ry(uRot.x)*rx(uRot.y);}
const vec3 PV=vec3(0.,-6.,-1.), CAM=vec3(0.,1.,52.);
// El cuello acompaña solo en parte: la cabeza gira sobre él, no con un bloque rígido.
vec3 turn(vec3 p,mat3 M,out mat3 N){ float k=smoothstep(-15.,-7.5,p.y); vec3 r=uRot*mix(.25,1.,k); N=rz(r.z)*ry(r.x)*rx(r.y); return N*(p-PV)+PV+vec3(0.,uBreath,0.); }
vec4 cam(vec3 p){ float z=52.-p.z; vec2 xy=vec2(p.x,p.y+.2)*uZoom/z; return vec4(xy.x/uAspect,xy.y,-p.z/40.,1.); }
`
/** Luz común a piel, dientes y ojos: una principal fría, un relleno violeta y un contraluz. */
const LIGHT = `
const vec3 K1=normalize(vec3(-.50,.62,.66)), K2=normalize(vec3(.88,.05,.34)), K3=normalize(vec3(-.95,.10,-.10)), K4=normalize(vec3(.1,-.85,.5));
float wrap(float d,float w){return clamp((d+w)/(1.+w),0.,1.);}
`

export const SKIN_V = HEAD + `
layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in vec3 aO; layout(location=3) in float aAO; layout(location=4) in float aM;
uniform float uBurst; uniform int uPart;
out vec3 vP; out vec3 vN; out vec3 vO; out float vAO; out float vM;
void main(){ mat3 N; vec3 q=aP; float r=h(floor(aO.x*1.6)+floor(aO.y*1.6)*7.+floor(aO.z*1.6)*13.); q+=normalize(aO+vec3(0.,0.,1.))*uBurst*uBurst*r*.9; vec3 p=turn(q,R(),N); vP=p; vN=N*normalize(aN+1e-6); vO=aO; vAO=aAO; vM=aM*255./60.-1.; gl_Position=cam(p); }`

export const SKIN_F = `#version 300 es
precision highp float;
in vec3 vP; in vec3 vN; in vec3 vO; in float vAO; in float vM; out vec4 o;
uniform vec3 uHue,uRim; uniform float uT,uEnergy,uCrown,uWave,uLevel,uOpen,uFlow,uFlowRate,uIn,uSmall; uniform float uSpec[24],uCell; uniform int uPart; uniform sampler2D uTex;
float h1(vec3 p){return fract(sin(dot(p,vec3(12.9898,78.233,37.719)))*43758.5453);}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(h1(i),h1(i+vec3(1,0,0)),f.x),mix(h1(i+vec3(0,1,0)),h1(i+vec3(1,1,0)),f.x),f.y),mix(mix(h1(i+vec3(0,0,1)),h1(i+vec3(1,0,1)),f.x),mix(h1(i+vec3(0,1,1)),h1(i+vec3(1,1,1)),f.x),f.y),f.z);}
float seg(vec2 p,vec2 a,vec2 b,inout float along,float base){vec2 d=b-a;float t=clamp(dot(p-a,d)/dot(d,d),0.,1.);float l=length(p-a-d*t);if(l<along){along=l;return base+t*length(d);}return -1.;}
${LIGHT}
void main(){
  vec3 V=normalize(vec3(0.,1.,52.)-vP), n=normalize(vN); float ao=vAO;
  if(uPart==2){ float k=wrap(dot(n,K1),.5); vec3 c=uHue*vec3(.55,.62,.9)*(.035+.10*k+.05*vM)*uEnergy; o=vec4(c,1.); return; }
  if(uPart==1){ float k=wrap(dot(n,K1),.7), deep=smoothstep(6.5,10.2,vO.z); vec3 c=vec3(.62,.80,.95)*(.10+.75*k)*ao*2.2*deep*smoothstep(.02,.22,uOpen); c+=pow(max(dot(n,normalize(K1+V)),0.),40.)*.5*deep*smoothstep(.05,.3,uOpen); o=vec4(c*uEnergy,1.); return; }
  // La cabeza no se cierra: arriba el cráneo se deshace en datos y abajo el cuello se apaga.
  float cr=smoothstep(8.6,14.4,vO.y-abs(vO.x)*.12), nk=smoothstep(-10.2,-15.6,vO.y);
  float cell=vn(vO*1.35+vec3(0.,-uT*.25*(.4+uCrown),0.))*.62+h1(floor(vO*3.2))*.38;
  float cut=cr*(.66+.44*uCrown)-cell*.80+nk*1.25-nk*cell*.5; if(cut>.0) discard;
  float edge=smoothstep(-.16,.0,cut)*max(cr,nk*.35);
  if(!gl_FrontFacing){ float g=exp(-abs(vO.y-7.)*.22); o=vec4(uHue*(.03+.10*g*(.4+uCrown))*uEnergy,1.); return; }
  float nv=clamp(dot(n,V),0.,1.), fr=pow(1.-nv,3.2);
  float lip=clamp(vM,0.,1.)*step(vM,1.5), brow=clamp(-vM,0.,1.), lid=step(1.5,vM)*clamp(vM-2.,0.,1.);
  vec3 deep=mix(vec3(.030,.055,.115),uHue*.16,.45), lit=mix(vec3(.16,.34,.58),uHue,.38);
  float k1=pow(wrap(dot(n,K1),.16),2.5), k2=pow(wrap(dot(n,K2),.15),1.8), k4=pow(wrap(dot(n,K4),.1),2.);
  float occ=mix(.05,1.,smoothstep(.15,.98,ao)); vec3 c=deep*(.45+.9*ao);
  c+=lit*k1*.56*occ; c+=mix(uRim,vec3(.40,.28,1.),.6)*k2*.20*occ; c+=uHue*k4*.05*occ;
  c+=vec3(.36,.16,.62)*(smoothstep(.0,.32,k1)*smoothstep(.62,.18,k1))*.10*ao;                     // la luz se cuela bajo la piel en el borde de la sombra
  c=mix(c,c*vec3(.92,.80,1.10)+vec3(.030,.010,.050)*k1,lip); c*=1.-.45*brow; c*=1.-.40*lid;
  vec3 H=normalize(K1+V), H2=normalize(K2+V); float gl=mix(26.,70.,lip), s=pow(max(dot(n,H),0.),gl)*mix(.16,.34,lip)+pow(max(dot(n,H2),0.),34.)*.13; c+=mix(uHue,vec3(1.),.6)*s*occ*smoothstep(.25,.6,ao);
  c+=uRim*fr*(.55+.45*max(dot(n,K3),0.)+.5*max(dot(n,K2),0.))*1.05;
  // La piel son ceros y unos: la luz que recibe cada punto es la que enciende su cifra. Debajo queda un cristal oscuro que da el volumen.
  if(uSmall<.5){
    vec2 g=vec2(atan(vO.x,vO.z+3.)*11.,vO.y)/(uCell*vec2(.70,1.)), id=floor(g), f=fract(g); float r0=h1(vec3(id,1.));
    float bit=step(.5,h1(vec3(id,2.+floor(uT*(.12+.10*uFlowRate)*(.3+r0*1.6)+r0*9.))));
    vec2 dx=dFdx(g)*vec2(.5,1.),dy=dFdy(g)*vec2(.5,1.); if(abs(dx.x)+abs(dy.x)>1.){dx=dy=vec2(0.);} 
    float m=textureGrad(uTex,vec2((f.x+bit)*.5,1.-f.y),dx,dy).a, on=.55+.75*r0, run=smoothstep(.90,1.,sin(id.y*.23+h1(vec3(id.x,0.,5.))*6.28-uT*(.5+.35*uFlowRate)));
    float fino=1.-.55*max(lip,max(lid,0.)), lum=max(c.r,max(c.g,c.b));
    vec3 glifo=c*(1.55*on)+mix(uHue,vec3(1.),.35)*run*(.10+.55*lum); c=mix(c,c*(.30+.30*smoothstep(.36,.9,uCell))+glifo*m*1.75,fino);
  }
  // Costuras de luz: por ellas corre la energía. Con el trabajo y con la voz corre más.
  vec2 q=vec2(abs(vO.x),vO.y); float d=9.,al=0.,r; 
#define S(a,b,e) r=seg(q,a,b,d,e); if(r>=0.) al=r;
  S(vec2(0.,14.5),vec2(0.,9.4),0.) S(vec2(0.,9.4),vec2(1.5,7.9),5.1) S(vec2(1.5,7.9),vec2(5.2,8.3),7.2) S(vec2(5.2,8.3),vec2(7.2,6.1),10.9) S(vec2(7.2,6.1),vec2(7.75,2.2),13.9)
  S(vec2(7.75,2.2),vec2(6.7,-.9),17.8) S(vec2(6.7,-.9),vec2(5.3,-3.4),21.) S(vec2(5.3,-3.4),vec2(4.7,-6.6),24.) S(vec2(4.7,-6.6),vec2(3.1,-9.),27.) S(vec2(3.1,-9.),vec2(2.7,-16.),30.)
  float aa=max(fwidth(vO.x)+fwidth(vO.y),.03), core=1.-smoothstep(.028,.028+aa*1.1,d), halo=exp(-d*d*16.), groove=smoothstep(.0,.16,d);
  float pulse=pow(.5+.5*sin(al*.62-uFlow),10.), seamOn=(.34+1.5*pulse+.40*uLevel)*step(.0,vO.z+3.)*(1.-.5*uSmall);
  c*=mix(.62,1.,groove); c+=mix(uHue,vec3(1.),.35)*(core*.62+halo*.16)*seamOn;
  float side=clamp(abs(vO.x)/8.6,0.,1.); int b=int(side*23.); c+=uHue*uIn*uSpec[b]*(.10+.5*fr)*smoothstep(.2,1.,side);
  float wy=mix(-15.,17.,uWave), wv=uWave<0.?0.:exp(-pow((vO.y-wy)/1.15,2.)); c+=mix(uHue,vec3(1.),.45)*wv*.26;
  c+=mix(uHue,vec3(1.),.3)*edge*1.1; c*=1.-nk*.85;
  o=vec4(c*uEnergy,1.);
}`

export const EYE_V = HEAD + `
layout(location=0) in vec3 aD; uniform vec3 uC; uniform vec2 uGaze; uniform float uRad; out vec3 vD; out vec3 vN; out vec3 vP; out vec3 vL;
void main(){ mat3 N; vec3 d=ry(uGaze.x*.36)*rx(-uGaze.y*.27)*aD; vL=d; vec3 p=turn(uC+d*uRad,R(),N); vD=aD; vN=N*d; vP=p; gl_Position=cam(p); }`
export const EYE_F = `#version 300 es
precision highp float; in vec3 vD; in vec3 vN; in vec3 vP; in vec3 vL; out vec4 o; uniform vec3 uHue; uniform float uT,uEnergy,uPupil,uGlow,uLidY;
float h(float n){return fract(sin(n*91.345)*47453.53);} float n1(float x){float i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(h(i),h(i+1.),f);}
${LIGHT}
void main(){
  vec3 n=normalize(vN), V=normalize(vec3(0.,1.,52.)-vP); float r=acos(clamp(vD.z,-1.,1.)), a=atan(vD.y,vD.x), aa=max(fwidth(r),.008);
  float lidUp=smoothstep(.62,.02,vL.y-uLidY), corner=smoothstep(1.02,.45,abs(vL.x)), sh=lidUp*corner;           // sombra del párpado y de las comisuras
  float k=wrap(dot(n,K1),.55); vec3 c=mix(vec3(.30,.42,.56),uHue*.55,.30)*(.10+.50*k)*sh;
  const float IR=.415; float pu=mix(.12,.215,uPupil), u=clamp((r-pu)/(IR-pu),0.,1.);
  float turnA=a+uT*.05, f=n1(turnA*17.+40.)*.55+n1(turnA*41.+9.+u*3.)*.45, ray=.35+.95*pow(f,1.6);
  vec3 iris=mix(mix(uHue,vec3(1.),.30),uHue*vec3(.22,.48,.95),smoothstep(.0,.85,u))*ray*(.34+.60*smoothstep(.75,.05,u)); 
  iris*=.42+.72*wrap(dot(n,normalize(vec3(.30,-.55,.75))),.4); iris+=uHue*exp(-pow((u-.12)/.10,2.))*.30; iris*=smoothstep(1.02,.80,u); iris*=(.70+uGlow*.95)*(.35+.65*sh);
  c=mix(c,vec3(.010,.022,.045),smoothstep(IR+.055,IR-.005,r)); float in_=1.-smoothstep(IR-aa-.012,IR+.004,r); c=mix(c,iris,in_);
  float p=1.-smoothstep(pu-aa,pu+aa*.6,r); c=mix(c,uHue*(.02+.10*uGlow)*smoothstep(pu,.0,r),p);
  vec3 H=normalize(K1+V); float s=pow(max(dot(n,H),0.),520.)*2.6+pow(max(dot(n,normalize(normalize(vec3(.42,-.18,.9))+V)),0.),190.)*.30; c+=vec3(.92,.97,1.)*s*smoothstep(.25,.7,sh);
  float wet=pow(max(dot(n,normalize(normalize(vec3(-.1,-.6,.8))+V)),0.),26.)*.07; c+=wet*uHue*sh;
  o=vec4(c*uEnergy,1.);
}`

export const DUST_V = HEAD + `
layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in float aK; layout(location=3) in float aS;
uniform float uPx,uEnergy,uCrown,uIn,uWave,uBurst,uLevel,uGlyph; uniform float uSpec[24];
out float vA; out float vG; out float vW;
void main(){
  float r1=h(aS*1.7+.1), r2=h(aS*3.1+.7), r3=h(aS*5.3+.3); vec3 p=aP,n=aN; float a=1.,size=1.,white=0.,glyph=0.,crown=smoothstep(8.2,13.5,p.y),neck=smoothstep(-9.2,-15.5,p.y); bool dust=aK>2.;
  float go=step(r1,crown*(.30+.6*uCrown)), life=fract(uT*(.09+.16*uCrown)*(.6+r2)+r3);
  if(go>.5){ float w=life*6.283*(.4+r1); p+=vec3((r2-.5)*3.2*life+sin(w)*.5*life,life*(3.+7.5*uCrown*r3+1.8),(r3-.5)*2.4*life)+n*life*1.3; a*=(1.-life)*smoothstep(0.,.08,life)*(.7+.7*uCrown); if(r2>.62){glyph=1.;size=1.1;} else size=.9+.6*r3; white=.25; }
  else if(dust){ a*=.42; size*=1.05; float dr=.05+.55*fract(uT*(.05+.05*r2)+r3); p+=n*dr*step(.55,r2); a*=1.-.8*step(.55,r2)*dr; }
  else a*=.075+.06*sin(p.y*1.7-uT*2.2+r1);
  if(aP.y<8.5) glyph=0.;
  a*=1.-neck; if(r3<neck*.7)a=0.;
  float wy=mix(-15.,17.,uWave), wv=uWave<0.?0.:exp(-pow((p.y-wy)/1.3,2.)); a+=wv*.7; white+=wv*.5; p+=n*wv*.22;
  float side=abs(p.x)/9.; int b=int(clamp(side*23.,0.,23.)); float s=uSpec[b]; a+=uIn*s*.6*smoothstep(.25,.9,side); p+=n*uIn*s*.45*smoothstep(.3,1.,side);
  p+=normalize(vec3(r1-.5,r2-.5,r3-.1))*uBurst*uBurst*(1.2+3.5*r2);
  mat3 N; p=turn(p+n*.035,R(),N); n=N*n; float nv=dot(n,normalize(CAM-p)); a*=go>.5?1.:smoothstep(-.02,.25,nv)*(.45+.9*pow(clamp(dot(n,normalize(vec3(-.45,.55,.75))),0.,1.),1.5)+.9*pow(1.-clamp(nv,0.,1.),2.));
  gl_Position=cam(p); gl_Position.z-=.006; gl_PointSize=max(1.,uPx*size*(52./(52.-p.z))*(glyph>.5?uGlyph:1.)); vG=glyph>.5?(step(.5,fract(r2*7.+floor(uT*(1.+3.*r3)+r1*9.)*.37))+1.):0.; vA=a*uEnergy; vW=clamp(white,0.,1.);
}`
export const DUST_F = `#version 300 es
precision mediump float; in float vA; in float vG; in float vW; uniform vec3 uHue; uniform sampler2D uTex; out vec4 o;
void main(){ float m; vec2 c=gl_PointCoord; if(vG<.5) m=smoothstep(.5,.12,length(c-.5)); else m=texture(uTex,vec2((c.x+vG-1.)*.5,c.y)).a; float a=clamp(vA,0.,1.6)*m; if(a<.004) discard; vec3 col=mix(uHue,vec3(1.),vW)*a; o=vec4(col,min(1.,max(col.r,max(col.g,col.b)))); }`

export const QUAD_V = `#version 300 es
out vec2 u; void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); u=p; gl_Position=vec4(p*2.-1.,0.,1.); }`
/** Lo que brilla de más se separa antes de difuminarlo: el resplandor sale de las costuras y los ojos, no de toda la cara. */
export const PICK_F = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D uTex; out vec4 o; void main(){ vec4 c=texture(uTex,u); float l=max(c.r,max(c.g,c.b)); o=vec4(c.rgb*smoothstep(.34,1.,l),0.); }`
export const BLUR_F = `#version 300 es
precision mediump float; in vec2 u; uniform sampler2D uTex; uniform vec2 uD; out vec4 o;
void main(){ vec4 c=texture(uTex,u)*.227; c+=(texture(uTex,u+uD*1.385)+texture(uTex,u-uD*1.385))*.316; c+=(texture(uTex,u+uD*3.231)+texture(uTex,u-uD*3.231))*.070; o=c; }`
export const MIX_F = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D uTex,uGlow,uWide; uniform float uG; out vec4 o;
void main(){ vec4 c=texture(uTex,u); vec3 g=texture(uGlow,u).rgb*uG+texture(uWide,u).rgb*uG*1.1; g*=1.-smoothstep(.66,.98,length(u-.5)*2.); vec3 x=c.rgb+g; x=1.-exp(-x*1.45); float a=max(c.a,max(x.r,max(x.g,x.b))); o=vec4(x,clamp(a,0.,1.)); }`
