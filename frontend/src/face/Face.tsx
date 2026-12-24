/** El rostro de JARVIS: una cabeza en tres dimensiones de cristal y luz, con los datos corriéndole por encima. WebGL2, sin librerías.
 *  La forma y los gestos vienen de face.bin (scripts/make_face.py); qué cara pone lo decide rig.ts con lo que ocurre de verdad. */
import { useEffect, useRef } from 'react'
import { level } from '../voice'
import { eyeball, load, normals, pose, type Data } from './data'
import { onBeat, type Mood, rested, Rig } from './live'
import { BLUR_F, DUST_F, DUST_V, EYE_F, EYE_V, MIX_F, PICK_F, QUAD_V, SKIN_F, SKIN_V } from './shaders'

function program(g: WebGL2RenderingContext, v: string, f: string) {
  const p = g.createProgram()!
  for (const [t, s] of [[g.VERTEX_SHADER, v], [g.FRAGMENT_SHADER, f]] as const) { const h = g.createShader(t)!; g.shaderSource(h, s); g.compileShader(h); if (!g.getShaderParameter(h, g.COMPILE_STATUS) && !g.isContextLost()) throw new Error(g.getShaderInfoLog(h) ?? 'sombreador'); g.attachShader(p, h) }
  g.linkProgram(p)
  if (!g.getProgramParameter(p, g.LINK_STATUS) && !g.isContextLost()) throw new Error(g.getProgramInfoLog(p) ?? 'sombreador')
  const cache = new Map<string, WebGLUniformLocation | null>()
  return { use: () => g.useProgram(p), u: (n: string) => { if (!cache.has(n)) cache.set(n, g.getUniformLocation(p, n)); return cache.get(n)! } }
}
type Prog = ReturnType<typeof program>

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
      const hdr = !!g.getExtension('EXT_color_buffer_float') && !!g.getExtension('OES_texture_float_linear'), FMT = hdr ? g.RGBA16F : g.RGBA8, TYPE = hdr ? g.HALF_FLOAT : g.UNSIGNED_BYTE
      const skin = program(g, SKIN_V, SKIN_F), eye = program(g, EYE_V, EYE_F), pts = program(g, DUST_V, DUST_F), pick = program(g, QUAD_V, PICK_F), blur = program(g, QUAD_V, BLUR_F), mix = program(g, QUAD_V, MIX_F)
      const n = small ? Math.min(d.n, 3500) : d.n, cur = new Float32Array(n * 3), base = d.pos.subarray(0, n * 3), mcur = new Float32Array(d.mpos), mnrm = new Float32Array(d.mnrm), was = new Float32Array(rig.w.length).fill(9)
      const buf = (loc: number, a: ArrayBufferView, size: number, type: number, norm: boolean, use: number) => { const b = g.createBuffer()!; g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, a, use); g.enableVertexAttribArray(loc); g.vertexAttribPointer(loc, size, type, norm, 0, 0); return b }
      const index = (a: Uint16Array) => { g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ELEMENT_ARRAY_BUFFER, a, g.STATIC_DRAW) }
      const mesh = g.createVertexArray()!, balls = g.createVertexArray()!, cloud = g.createVertexArray()!, empty = g.createVertexArray()!
      g.bindVertexArray(mesh); const mp = buf(0, mcur, 3, g.FLOAT, false, g.DYNAMIC_DRAW), mn = buf(1, mnrm, 3, g.FLOAT, false, g.DYNAMIC_DRAW); buf(2, d.mpos, 3, g.FLOAT, false, g.STATIC_DRAW); buf(3, d.ao, 1, g.UNSIGNED_BYTE, true, g.STATIC_DRAW); buf(4, d.mask, 1, g.UNSIGNED_BYTE, true, g.STATIC_DRAW); index(d.tri)
      const ball = eyeball(); g.bindVertexArray(balls); buf(0, ball.v, 3, g.FLOAT, false, g.STATIC_DRAW); index(ball.t)
      g.bindVertexArray(cloud); const pb = buf(0, cur, 3, g.FLOAT, false, g.DYNAMIC_DRAW); buf(1, d.nrm.subarray(0, n * 3), 3, g.BYTE, true, g.STATIC_DRAW); buf(2, d.kind.subarray(0, n), 1, g.UNSIGNED_BYTE, false, g.STATIC_DRAW); buf(3, Float32Array.from({ length: n }, (_, i) => i % 8191), 1, g.FLOAT, false, g.STATIC_DRAW)
      g.bindVertexArray(null)
      const at = document.createElement('canvas'); at.width = 128; at.height = 64; const c = at.getContext('2d')!; c.font = '700 62px "Cascadia Mono",Consolas,"DejaVu Sans Mono",monospace'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = '#fff'; c.fillText('0', 32, 35); c.fillText('1', 96, 35)
      const tex = g.createTexture()!; g.bindTexture(g.TEXTURE_2D, tex); g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, at); g.generateMipmap(g.TEXTURE_2D); g.texParameteri(g.TEXTURE_2D, g.TEXTURE_MIN_FILTER, g.LINEAR_MIPMAP_LINEAR)
      const target = () => ({ t: g.createTexture()!, f: g.createFramebuffer()!, w: 0, h: 0 }), full = target(), g1 = target(), g2 = target(), w1 = target(), w2 = target()
      const ms = { f: g.createFramebuffer()!, c: g.createRenderbuffer()!, z: g.createRenderbuffer()! }, AA = Math.min(4, g.getInternalformatParameter(g.RENDERBUFFER, FMT, g.SAMPLES)?.[0] ?? 0)
      const size = (o: ReturnType<typeof target>, w: number, h: number) => { o.w = Math.max(1, w | 0); o.h = Math.max(1, h | 0); g.bindTexture(g.TEXTURE_2D, o.t); g.texImage2D(g.TEXTURE_2D, 0, FMT, o.w, o.h, 0, g.RGBA, TYPE, null); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v); g.bindFramebuffer(g.FRAMEBUFFER, o.f); g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, o.t, 0) }
      let W = 0, H = 0, dpr = 1, prev = 0, last = 0, T = 0, flow = 0, slow = 0, q = 1
      const fit = () => {
        dpr = Math.min(devicePixelRatio || 1, small ? 2 : 1.75) * q; const r = cv.getBoundingClientRect(); W = Math.max(1, Math.round(r.width * dpr)); H = Math.max(1, Math.round(r.height * dpr)); cv.width = W; cv.height = H
        size(full, W, H); for (const o of [g1, g2]) size(o, W / 2, H / 2); for (const o of [w1, w2]) size(o, W / 8, H / 8)
        g.bindFramebuffer(g.FRAMEBUFFER, ms.f); g.bindRenderbuffer(g.RENDERBUFFER, ms.c); g.renderbufferStorageMultisample(g.RENDERBUFFER, AA, FMT, W, H); g.framebufferRenderbuffer(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.RENDERBUFFER, ms.c)
        g.bindRenderbuffer(g.RENDERBUFFER, ms.z); g.renderbufferStorageMultisample(g.RENDERBUFFER, AA, g.DEPTH_COMPONENT24, W, H); g.framebufferRenderbuffer(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.RENDERBUFFER, ms.z); last = 0
      }
      const ro = new ResizeObserver(fit); ro.observe(cv); fit()
      const spec = new Float32Array(24)
      const pass = (p: Prog, from: ReturnType<typeof target>, to: ReturnType<typeof target>, dx = 0, dy = 0) => { p.use(); g.bindFramebuffer(g.FRAMEBUFFER, to.f); g.viewport(0, 0, to.w, to.h); g.bindTexture(g.TEXTURE_2D, from.t); if (dx || dy) g.uniform2f(p.u('uD'), dx / to.w, dy / to.h); g.drawArrays(g.TRIANGLES, 0, 3) }
      const draw = (t: number) => {
        raf = requestAnimationFrame(draw)
        const m = now.current, calm = m === 'idle' || m === 'standby' || m === 'muted' || m === 'offline'
        if (document.hidden || !W || g.isContextLost() || t - last < (still.matches ? 400 : m === 'muted' || m === 'offline' ? rested() ? 100 : 60 : small && calm ? 62 : calm ? rested() ? 48 : 30 : 14)) return
        const dt = Math.min(.08, (t - (prev || t)) / 1000); prev = last = t; T += dt
        // Si el equipo va justo, baja la resolución antes que los fotogramas.
        slow = slow * .96 + dt * .04; if (!calm && T > 4 && slow > .034 && q > .6) { q *= .8; slow = .016; fit() }
        rig.step(dt, m, level.value, pointer.x, pointer.y); flow = (flow + dt * rig.look.flow) % (Math.PI * 200)
        // La malla solo se recalcula si ha cambiado el gesto.
        let moved = false; for (let k = 0; k < was.length; k++) if (Math.abs(rig.w[k] - was[k]) > 5e-4) moved = true
        if (moved) {
          was.set(rig.w); pose(d.mpos, mcur, d.mmorph, rig.w, d.verts); normals(mcur, d.tri, d.parts[0], mnrm); mnrm.set(d.mnrm.subarray(skinEnd), skinEnd); pose(base, cur, d.morph, rig.w, n)
          for (const [b, a] of [[mp, mcur], [mn, mnrm], [pb, cur]] as const) { g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferSubData(g.ARRAY_BUFFER, 0, a) }
        }
        for (let i = 0; i < 24; i++) spec[i] = Math.min(1, level.spectrum[i * 2])
        const k = rig.look, px = Math.min(H, W * 1.18) / 560, rim = [k.hue[0] * .55 + .28, k.hue[1] * .45 + .12, Math.min(1, k.hue[2] * .5 + .5)] as const
        const common = (p: Prog) => {
          p.use(); g.uniform3f(p.u('uRot'), rig.yaw, rig.pitch, rig.roll); g.uniform3fv(p.u('uHue'), k.hue); g.uniform3fv(p.u('uRim'), rim); g.uniform1fv(p.u('uSpec'), spec)
          for (const [name, v] of [['uT', T], ['uAspect', W / H], ['uZoom', Math.min(1, W / H * 1.18) * (small ? 3.5 : 2.78)], ['uBreath', rig.breath], ['uEnergy', k.energy * (small ? 1.35 : 1.18)], ['uCrown', k.crown], ['uIn', k.inward], ['uWave', rig.wave], ['uBurst', rig.burst], ['uLevel', rig.voice], ['uOpen', rig.open], ['uFlow', flow], ['uFlowRate', k.flow], ['uCell', Math.min(1.1, Math.max(.36, 7.6 * dpr / (H * Math.min(1, W / H * 1.18) * 2.78 / 104)))], ['uSmall', small ? 1 : 0]] as const) { const u = p.u(name); if (u) g.uniform1f(u, v) }
        }
        g.bindFramebuffer(g.FRAMEBUFFER, ms.f); g.viewport(0, 0, W, H); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT); g.disable(g.BLEND); g.enable(g.DEPTH_TEST); g.depthMask(true)
        g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, tex); g.bindVertexArray(mesh); common(skin); let from = 0; d.parts.forEach((c, i) => { if (i === 1 && rig.open < .02) { from += c; return } g.uniform1i(skin.u('uPart'), i); g.drawElements(g.TRIANGLES, c * 3, g.UNSIGNED_SHORT, from * 6); from += c })
        g.bindVertexArray(balls); common(eye); g.uniform1f(eye.u('uRad'), d.eyeR); g.uniform1f(eye.u('uPupil'), rig.pupil); g.uniform1f(eye.u('uGlow'), rig.glow)
        d.eyes.forEach((e, i) => { g.uniform3fv(eye.u('uC'), e); g.uniform2f(eye.u('uGaze'), rig.gx + (i ? .035 : -.035), rig.gy); g.uniform1f(eye.u('uLidY'), .10 - .42 * rig.w[10 + i]); g.drawElements(g.TRIANGLES, ball.t.length, g.UNSIGNED_SHORT, 0) })
        g.bindVertexArray(cloud); common(pts); g.uniform1f(pts.u('uPx'), small ? Math.max(1.1, px * 4.4) : Math.max(1.2, px * 1.9)); g.uniform1f(pts.u('uGlyph'), small ? 1 : 3.6)
        g.enable(g.BLEND); g.blendFunc(g.ONE, g.ONE); g.depthMask(false); g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, tex); g.drawArrays(g.POINTS, 0, n); g.depthMask(true); g.disable(g.BLEND); g.disable(g.DEPTH_TEST)
        g.bindFramebuffer(g.READ_FRAMEBUFFER, ms.f); g.bindFramebuffer(g.DRAW_FRAMEBUFFER, full.f); g.blitFramebuffer(0, 0, W, H, 0, 0, W, H, g.COLOR_BUFFER_BIT, g.NEAREST)
        g.bindVertexArray(empty)
        pass(pick, full, g1); pass(blur, g1, g2, 1, 0); pass(blur, g2, g1, 0, 1); pass(blur, g1, w1, 1.4, 0); pass(blur, w1, w2, 0, 1.4); pass(blur, w2, w1, 2.6, 0); pass(blur, w1, w2, 0, 2.6)
        mix.use(); g.bindFramebuffer(g.FRAMEBUFFER, null); g.viewport(0, 0, W, H); g.uniform1f(mix.u('uG'), small ? .5 : .8)
        ;[[full, 'uTex'], [g1, 'uGlow'], [w2, 'uWide']].forEach(([o, u], i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, (o as typeof full).t); g.uniform1i(mix.u(u as string), i) })
        g.drawArrays(g.TRIANGLES, 0, 3); g.activeTexture(g.TEXTURE0); g.bindVertexArray(null)
      }
      // Los vértices van por trozos: dientes y cejas empiezan donde acaba la piel.
      let skinEnd = 0; for (let i = 0; i < d.parts[0] * 3; i++) skinEnd = Math.max(skinEnd, d.tri[i] * 3 + 3)
      raf = requestAnimationFrame(draw)
      const lost = (e: Event) => e.preventDefault(), back = () => { cancelAnimationFrame(raf); clean(); if (!dead) begin(d) }      // tras suspender el PC, el controlador gráfico puede reiniciarse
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
