/** El espacio donde vive el centro de control: profundidad, una retícula que se pierde en el horizonte y una luz que toma el tono de lo que hace JARVIS.
 *  Se dibuja a un tercio de resolución y a 24 fotogramas: apenas cuesta, y se para si la ventana no está a la vista. */
import { useEffect, useRef } from 'react'
import { LOOK, type Mood } from './face/rig'
import { rested } from './face/live'

const VS = `#version 300 es
out vec2 u; void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); u=p; gl_Position=vec4(p*2.-1.,0.,1.); }`
const FS = `#version 300 es
precision highp float; in vec2 u; out vec4 o; uniform float uT,uA; uniform vec3 uH; uniform vec2 uM;
float h(vec2 p){return fract(sin(dot(p,vec2(41.3,289.1)))*43758.5453);} float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float a=.5,s=0.;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.03+7.1;a*=.5;}return s;}
void main(){ vec2 p=(u-.5)*vec2(uA,1.); vec3 c=mix(vec3(.011,.019,.040),vec3(.020,.039,.080),smoothstep(-.6,.5,p.y));
  float f=fbm(p*1.5+vec2(uT*.018,-uT*.011)+uM*.04), g=fbm(p*2.6-vec2(uT*.013,uT*.009)+f*1.4); c+=uH*pow(g,2.6)*.34*smoothstep(1.05,.1,length(p*vec2(.72,1.)-vec2(0.,.08))); c+=vec3(.30,.22,.85)*pow(f,3.0)*.16;
  float y=-.20-p.y; if(y>0.){ float z=.16/(y+.012); vec2 q=vec2(p.x*z*2.6+uM.x*.12,z*2.2+uT*.055); vec2 w=fwidth(q)*1.2, l=1.-smoothstep(vec2(0.),w,.5-abs(fract(q)-.5)); float fade=smoothstep(0.,.10,y)*exp(-abs(p.x)*1.7)*smoothstep(.44,.10,y); c+=uH*max(l.x,l.y)*.17*fade; }
  vec2 s=u*vec2(uA,1.)*90.; float r=h(floor(s)); if(r>.988){ float d=length(fract(s)-.5); c+=mix(uH,vec3(1.),.6)*smoothstep(.22,.0,d)*(.18+.16*sin(uT*(.4+r*3.)+r*99.))*smoothstep(-.25,.3,p.y); }
  c+=(h(u*vec2(1920.,1080.)+fract(uT))-.5)/255.; o=vec4(c,1.); }`

export function Fondo({ mood }: { mood: Mood }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef(mood); now.current = mood
  useEffect(() => {
    const cv = ref.current!, g = cv.getContext('webgl2', { antialias: false, powerPreference: 'low-power' }); if (!g) return
    const p = g.createProgram()!; for (const [t, s] of [[g.VERTEX_SHADER, VS], [g.FRAGMENT_SHADER, FS]] as const) { const h = g.createShader(t)!; g.shaderSource(h, s); g.compileShader(h); g.attachShader(p, h) } g.linkProgram(p); g.useProgram(p); g.bindVertexArray(g.createVertexArray())
    const U = (n: string) => g.getUniformLocation(p, n), uT = U('uT'), uA = U('uA'), uH = U('uH'), uM = U('uM'), hue = [...LOOK[now.current].hue], m = [0, 0], to = [0, 0], still = matchMedia('(prefers-reduced-motion: reduce)').matches
    const fit = () => { cv.width = Math.max(2, Math.round(innerWidth / 2)); cv.height = Math.max(2, Math.round(innerHeight / 2)); g.viewport(0, 0, cv.width, cv.height) }, move = (e: PointerEvent) => { to[0] = e.clientX / innerWidth - .5; to[1] = e.clientY / innerHeight - .5 }
    let raf = 0, last = 0
    const draw = (t: number) => { raf = requestAnimationFrame(draw); if (document.hidden || t - last < (still ? 1000 : rested() ? 120 : 41)) return; last = t; const l = LOOK[now.current].hue; for (let i = 0; i < 3; i++) hue[i] += (l[i] - hue[i]) * .06; for (let i = 0; i < 2; i++) m[i] += (to[i] - m[i]) * .05
      g.uniform1f(uT, still ? 20 : t / 1000); g.uniform1f(uA, innerWidth / innerHeight); g.uniform3fv(uH, hue); g.uniform2fv(uM, m); g.drawArrays(g.TRIANGLES, 0, 3) }
    fit(); addEventListener('resize', fit); addEventListener('pointermove', move, { passive: true }); raf = requestAnimationFrame(draw)
    return () => { cancelAnimationFrame(raf); removeEventListener('resize', fit); removeEventListener('pointermove', move) }
  }, [])
  return <canvas ref={ref} className="fondo" aria-hidden />
}
