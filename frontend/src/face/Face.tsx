/** El rostro de JARVIS: una cabeza en tres dimensiones hecha de líneas de escaneo, ceros y unos. WebGL2, sin librerías.
 *  La forma y los gestos vienen de face.bin (scripts/make_face.py); qué cara pone lo decide rig.ts con lo que ocurre de verdad. */
import { useEffect, useRef } from 'react'
import { level } from '../voice'
import { onBeat, type Mood, Rig, MORPHS } from './live'

interface Data { n: number; nEye: number; eyes: number[][]; scale: number; max: number[]; pos: Int16Array; nrm: Int8Array; kind: Uint8Array; morph: Int8Array[]; hit: Uint32Array[] }
let data: Promise<Data> | null = null
/** Se lee una vez y la comparten todas las ventanas de la página. */
const load = () => data ??= fetch('/face.bin').then(r => { if (!r.ok) throw new Error('face'); return r.arrayBuffer() }).then(b => {
  const hl = new DataView(b).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, hl))) as Omit<Data, 'pos' | 'nrm' | 'kind' | 'morph' | 'hit'> & { morphs: string[] }
  if (h.morphs.join() !== MORPHS.join()) throw new Error('face.bin no corresponde a esta versión')
  let o = 4 + hl; const n = h.n, pos = new Int16Array(b, o, n * 3); o += n * 6 + (-(n * 6) & 3)
  const nrm = new Int8Array(b, o, n * 3); o += n * 3; const kind = new Uint8Array(b, o, n); o += n
  const morph = h.morphs.map((_, k) => new Int8Array(b, o + k * n * 3, n * 3))
  // Solo se recorren los puntos que cada gesto mueve: la mayoría no tocan más que una zona.
  const hit = morph.map(m => { const l: number[] = []; for (let i = 0; i < n; i++) if (m[i * 3] || m[i * 3 + 1] || m[i * 3 + 2]) l.push(i); return Uint32Array.from(l) })
  return { ...h, pos, nrm, kind, morph, hit }
}).catch(e => { data = null; throw e })

const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 aP; layout(location=1) in vec3 aN; layout(location=2) in float aK; layout(location=3) in float aS;
uniform vec3 uRot; uniform vec2 uGaze; uniform vec3 uEye[2]; uniform vec2 uLid; uniform float uT,uPx,uAspect,uEnergy,uCrown,uIn,uWave,uBurst,uLevel,uZoom,uGlyph,uOpen; uniform float uSpec[24];
out float vA; out float vG; out float vW; out float vR;
float h(float n){return fract(sin(n*91.345)*47453.53);}
mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1,0,0,0,c,s,0,-s,c);} mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0,-s,0,1,0,s,0,c);} mat3 rz(float a){float c=cos(a),s=sin(a);return mat3(c,s,0,-s,c,0,0,0,1);}
void main(){
  float r1=h(aS*1.7+.1), r2=h(aS*3.1+.7), r3=h(aS*5.3+.3);
  vec3 p=aP, n=aN; float a=1., size=1., white=0., glyph=0.; int k=int(aK+.5);
  if(k==2||k==3){
    vec3 e=uEye[k-2]; vec2 lp=aP.xy; float rad=length(lp);
    float turn=uT*(rad>.45&&rad<.56?.35:rad>.33&&rad<.45?-.22:.0); lp=mat2(cos(turn),sin(turn),-sin(turn),cos(turn))*lp;
    vec3 q=ry(uGaze.x*.30)*rx(-uGaze.y*.24)*vec3(lp,aP.z); p=e+q; n=normalize(q);
    float lid=k==2?uLid.x:uLid.y, w=clamp(1.-pow(abs(q.x)/1.42,2.),0.,1.), up=mix(.50,-.40,lid)*w, lo=-.44*w;      // los párpados tapan el iris
    a=smoothstep(up+.05,up-.05,q.y)*smoothstep(lo-.05,lo+.05,q.y); a*=rad<.2?1.5:rad>.55?1.15:.85; a*=.9+.3*sin(uT*1.7+rad*9.); size=rad<.2?1.25:.92; white=rad<.22?.95:.5;
  } else {
    float crown=smoothstep(8.2,13.5,p.y), neck=smoothstep(-9.2,-15.5,p.y);
    // La cabeza no se cierra: por arriba el pensamiento se deshace en datos que suben; por abajo el cuello se apaga.
    float go=step(r1,crown*(.24+.6*uCrown)); float life=fract(uT*(.10+.16*uCrown)*(.6+r2)+r3);
    if(go>.5){ p+=vec3((r2-.5)*2.5*life, life*(3.+7.*uCrown*r3+1.5), (r3-.5)*2.*life)+n*life*1.2; a*=(1.-life)*(.55+.6*uCrown); glyph=1.; size=1.05; }
    a*=1.-.72*crown*(1.-.35*uCrown); a*=1.-neck; if(r3<neck*.7) a=0.;
    if(k==1){ float lip=smoothstep(3.6,2.2,length((aP.xy-vec2(0.,-3.5))/vec2(1.25,1.))); float nose=smoothstep(1.1,.5,abs(aP.x))*smoothstep(-1.6,-.6,aP.y); a*=mix(.95,.62,lip)*(1.-.6*nose); white=.16; size*=mix(.9,.78,lip); } else if(k==4){ a*=.55; size*=1.15; glyph=step(.72,r1); p+=n*(.05+.10*sin(uT*.9+r2*6.3)); } else { a*=.62; if(r1>.975){glyph=1.; size*=1.3; a*=1.3;} }
    // Barrido de luz: una orden que termina bien le recorre la cara de abajo arriba.
    float wy=mix(-15.,17.,uWave), wv=uWave<0.?0.:exp(-pow((p.y-wy)/1.3,2.)); a+=wv*.8; white+=wv*.6; p+=n*wv*.22;
    // Escuchar: ondas del sonido real entrando por los lados.
    float side=abs(p.x)/9.; int b=int(clamp(side*23.,0.,23.)); float s=uSpec[b]; a+=uIn*s*.55*smoothstep(.25,.9,side); p+=n*uIn*s*.35*smoothstep(.3,1.,side);
    a*=1.+.10*sin(p.y*1.7-uT*2.2);
    a+=.16*uOpen*exp(-pow(length((aP.xy-vec2(0.,-3.6))/vec2(2.4,1.2)),2.));
  }
  p+=normalize(vec3(r1-.5,r2-.5,r3-.1))*uBurst*uBurst*(1.2+3.5*r2);
  mat3 R=rz(uRot.z)*ry(uRot.x)*rx(uRot.y); vec3 pv=vec3(0.,-6.,-1.); p=R*(p-pv)+pv; n=R*n;
  vec3 v=normalize(vec3(0.,1.,52.)-p); float nv=dot(n,v); float face=smoothstep(-.02,.30,nv), rim=pow(1.-clamp(nv,0.,1.),2.4);
  float key=clamp(dot(n,normalize(vec3(-.45,.55,.75))),0.,1.), fill=clamp(dot(n,normalize(vec3(.8,-.05,.45))),0.,1.);
  if(k<2||k==4){ float shade=.07+1.25*pow(key,2.2)+.34*pow(fill,2.5)+rim*.7; a*=shade*face; vR=rim; white+=pow(key,6.)*.6; } else vR=0.;
  float z=52.-p.z; vec2 xy=vec2(p.x,p.y+.2)*uZoom/z; gl_Position=vec4(xy.x/uAspect,xy.y,0.,1.);
  gl_PointSize=max(1.,uPx*size*(52./z)*(glyph>.5?uGlyph:1.)); vG=glyph>.5?(step(.5,fract(r2*7.+floor(uT*(1.+3.*r3)+r1*9.)*.37))+1.):0.; vA=a*uEnergy; vW=clamp(white,0.,1.);
}`
const FS = `#version 300 es
precision mediump float; in float vA; in float vG; in float vW; in float vR; uniform vec3 uHue; uniform vec3 uRim; uniform sampler2D uTex; uniform float uSmall; out vec4 o;
void main(){ float m; vec2 c=gl_PointCoord; if(vG<.5){ float d=length(c-.5); m=smoothstep(.5,.12,d); } else { m=texture(uTex,vec2((c.x+vG-1.)*.5,c.y)).a; }
  float a=clamp(vA,0.,1.6)*m; if(a<.004) discard; vec3 col=mix(mix(uHue,uRim,vR*.75),vec3(1.),vW)*a; o=vec4(col,min(1.,max(col.r,max(col.g,col.b)))); }`
const QV = `#version 300 es
out vec2 u; void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); u=p; gl_Position=vec4(p*2.-1.,0.,1.); }`
const BLUR = `#version 300 es
precision mediump float; in vec2 u; uniform sampler2D uTex; uniform vec2 uD; out vec4 o;
void main(){ vec4 c=texture(uTex,u)*.227; c+=(texture(uTex,u+uD*1.385)+texture(uTex,u-uD*1.385))*.316; c+=(texture(uTex,u+uD*3.231)+texture(uTex,u-uD*3.231))*.070; o=c; }`
const MIX = `#version 300 es
precision mediump float; in vec2 u; uniform sampler2D uTex,uGlow,uWide; uniform float uG; out vec4 o;
void main(){ vec4 c=texture(uTex,u)+texture(uGlow,u)*uG+texture(uWide,u)*uG*.8; c.rgb=1.-exp(-c.rgb*1.35); o=vec4(c.rgb,clamp(max(c.a,max(c.r,max(c.g,c.b))),0.,1.)); }`

function program(g: WebGL2RenderingContext, v: string, f: string) {
  const p = g.createProgram()!
  for (const [t, s] of [[g.VERTEX_SHADER, v], [g.FRAGMENT_SHADER, f]] as const) { const h = g.createShader(t)!; g.shaderSource(h, s); g.compileShader(h); if (!g.getShaderParameter(h, g.COMPILE_STATUS) && !g.isContextLost()) throw new Error(g.getShaderInfoLog(h) ?? 'sombreador'); g.attachShader(p, h) }
  g.linkProgram(p)
  const cache = new Map<string, WebGLUniformLocation | null>()
  return { use: () => g.useProgram(p), u: (n: string) => { if (!cache.has(n)) cache.set(n, g.getUniformLocation(p, n)); return cache.get(n)! } }
}

const pointer = { x: 0, y: 0 }
if (typeof window !== 'undefined') addEventListener('pointermove', e => { pointer.x = e.clientX / innerWidth * 2 - 1; pointer.y = e.clientY / innerHeight * 2 - 1 }, { passive: true })

export function Face({ mood, small = false }: { mood: Mood; small?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef(mood)
  now.current = mood
  useEffect(() => {
    const cv = ref.current!, rig = new Rig(), off = onBeat(b => rig.beat(b)), still = matchMedia('(prefers-reduced-motion: reduce)')
    let raf = 0, dead = false, clean = () => {}
    const begin = (d: Data) => {
      const g = cv.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: small ? 'low-power' : 'default' })
      if (!g) { cv.classList.add('sin-gl'); return }
      const pts = program(g, VS, FS), blur = program(g, QV, BLUR), mix = program(g, QV, MIX), n = small ? Math.min(d.n, 7000) : d.n
      const cur = new Float32Array(n * 3), base = new Float32Array(n * 3); for (let i = 0; i < n * 3; i++) base[i] = d.pos[i] * d.scale
      const vao = g.createVertexArray()!, empty = g.createVertexArray()!; g.bindVertexArray(vao)
      const buf = (loc: number, a: ArrayBufferView, size: number, type: number, norm: boolean, use: number) => { const b = g.createBuffer()!; g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, a, use); g.enableVertexAttribArray(loc); g.vertexAttribPointer(loc, size, type, norm, 0, 0); return b }
      const pb = buf(0, cur, 3, g.FLOAT, false, g.DYNAMIC_DRAW); buf(1, d.nrm.subarray(0, n * 3), 3, g.BYTE, true, g.STATIC_DRAW); buf(2, d.kind.subarray(0, n), 1, g.UNSIGNED_BYTE, false, g.STATIC_DRAW); buf(3, Float32Array.from({ length: n }, (_, i) => i % 8191), 1, g.FLOAT, false, g.STATIC_DRAW)
      const at = document.createElement('canvas'); at.width = 64; at.height = 32; const c = at.getContext('2d')!; c.font = '600 30px "Cascadia Mono",Consolas,"DejaVu Sans Mono",monospace'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = '#fff'; c.fillText('0', 16, 17); c.fillText('1', 48, 17)
      const tex = g.createTexture()!; g.bindTexture(g.TEXTURE_2D, tex); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, at); g.generateMipmap(g.TEXTURE_2D)
      const target = () => ({ t: g.createTexture()!, f: g.createFramebuffer()!, w: 0, h: 0 }), full = target(), g1 = target(), g2 = target(), w1 = target(), w2 = target()
      const size = (o: ReturnType<typeof target>, w: number, h: number) => { o.w = Math.max(1, w | 0); o.h = Math.max(1, h | 0); g.bindTexture(g.TEXTURE_2D, o.t); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, o.w, o.h, 0, g.RGBA, g.UNSIGNED_BYTE, null); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); g.bindFramebuffer(g.FRAMEBUFFER, o.f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, o.t, 0) }
      let W = 0, H = 0, dpr = 1, prev = 0, last = 0, T = 0, slow = 0, q = 1
      const fit = () => { dpr = Math.min(devicePixelRatio || 1, small ? 2 : 1.75) * q; const r = cv.getBoundingClientRect(); W = Math.max(1, Math.round(r.width * dpr)); H = Math.max(1, Math.round(r.height * dpr)); cv.width = W; cv.height = H; size(full, W, H); for (const o of [g1, g2]) size(o, W / 2, H / 2); for (const o of [w1, w2]) size(o, W / 8, H / 8); last = 0 }
      const ro = new ResizeObserver(fit); ro.observe(cv); fit()
      const spec = new Float32Array(24)
      const pass = (from: ReturnType<typeof target>, to: ReturnType<typeof target>, dx: number, dy: number) => { g.bindFramebuffer(g.FRAMEBUFFER, to.f); g.viewport(0, 0, to.w, to.h); g.bindTexture(g.TEXTURE_2D, from.t); g.uniform2f(blur.u('uD'), dx / to.w, dy / to.h); g.drawArrays(g.TRIANGLES, 0, 3) }
      const draw = (t: number) => {
        raf = requestAnimationFrame(draw)
        const m = now.current, calm = m === 'idle' || m === 'standby' || m === 'muted' || m === 'offline'
        if (document.hidden || !W || g.isContextLost() || t - last < (still.matches ? 400 : m === 'muted' || m === 'offline' ? 90 : small && calm ? 62 : calm ? 30 : 14)) return
        const dt = Math.min(.08, (t - (prev || t)) / 1000); prev = last = t; T += dt
        // Si el equipo va justo, baja la resolución antes que los fotogramas.
        slow = slow * .96 + dt * .04; if (!calm && T > 4 && slow > .034 && q > .6) { q *= .8; slow = .016; fit() }
        rig.step(dt, m, level.value, pointer.x, pointer.y)
        cur.set(base)
        for (let k = 0; k < MORPHS.length; k++) { const w = rig.w[k] * d.max[k] / 127; if (Math.abs(w) < 1e-5) continue; const a = d.morph[k]; for (const i of d.hit[k]) { if (i >= n) break; const j = i * 3; cur[j] += a[j] * w; cur[j + 1] += a[j + 1] * w; cur[j + 2] += a[j + 2] * w } }
        for (let i = 0; i < 24; i++) spec[i] = Math.min(1, level.spectrum[i * 2])
        g.bindVertexArray(vao); g.bindBuffer(g.ARRAY_BUFFER, pb); g.bufferSubData(g.ARRAY_BUFFER, 0, cur)
        g.bindFramebuffer(g.FRAMEBUFFER, full.f); g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT); g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE)
        pts.use(); g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, tex)
        const k = rig.look, px = Math.min(H, W * 1.18) / 560
        g.uniform3f(pts.u('uRot'), rig.yaw, rig.pitch, rig.roll); g.uniform2f(pts.u('uGaze'), rig.gx, rig.gy); g.uniform3fv(pts.u('uEye'), d.eyes.flat()); g.uniform2f(pts.u('uLid'), rig.w[10] - rig.w[12] * .12 + rig.w[13] * .16, rig.w[11] - rig.w[12] * .12 + rig.w[13] * .16)
        g.uniform1fv(pts.u('uSpec'), spec)
        for (const [name, v] of [['uT', T], ['uPx', small ? Math.max(1.1, px * 5.4) : Math.max(1.2, px * 2.15)], ['uAspect', W / H], ['uEnergy', k.energy * (small ? 1.5 : 1.12)], ['uCrown', k.crown], ['uIn', k.inward], ['uWave', rig.wave], ['uBurst', rig.burst], ['uLevel', level.value], ['uZoom', Math.min(1, W / H * 1.18) * (small ? 3.5 : 2.78)], ['uGlyph', small ? 1 : 3.4], ['uOpen', rig.open]] as const) g.uniform1f(pts.u(name), v)
        g.uniform3fv(pts.u('uHue'), k.hue); g.uniform3f(pts.u('uRim'), k.hue[0] * .55 + .28, k.hue[1] * .45 + .12, Math.min(1, k.hue[2] * .5 + .5))
        g.drawArrays(g.POINTS, 0, n)
        g.disable(g.BLEND); g.bindVertexArray(empty); blur.use()
        pass(full, g1, 1, 0); pass(g1, g2, 0, 1); pass(g2, w1, 1.4, 0); pass(w1, w2, 0, 1.4); pass(w2, w1, 2.6, 0); pass(w1, w2, 0, 2.6)
        g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, W, H); mix.use(); g.uniform1f(mix.u('uG'), small ? .5 : .62)
        ;[[full, 'uTex'], [g2, 'uGlow'], [w2, 'uWide']].forEach(([o, u], i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, (o as typeof full).t); g.uniform1i(mix.u(u as string), i) })
        g.drawArrays(g.TRIANGLES, 0, 3); g.activeTexture(g.TEXTURE0)
      }
      raf = requestAnimationFrame(draw)
      const lost = (e: Event) => e.preventDefault(), back = () => { cancelAnimationFrame(raf); ro.disconnect(); if (!dead) begin(d) }      // tras suspender el PC, el controlador gráfico puede reiniciarse
      cv.addEventListener('webglcontextlost', lost); cv.addEventListener('webglcontextrestored', back)
      clean = () => { ro.disconnect(); cv.removeEventListener('webglcontextlost', lost); cv.removeEventListener('webglcontextrestored', back) }
    }
    let tries = 0
    const go = () => load().then(d => { if (!dead) begin(d) }).catch(e => { console.error(e); if (!dead && tries++ < 5) setTimeout(go, 1500 * tries) })
    void go()
    return () => { dead = true; cancelAnimationFrame(raf); clean(); off() }
  }, [small])
  return <canvas ref={ref} className={small ? 'rostro rostro-s' : 'rostro'} aria-hidden />
}
