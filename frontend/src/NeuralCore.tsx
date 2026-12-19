/** JARVIS — rostro humanoide hecho de ceros y unos. Cada celda de la cara es un 0 o un 1 que se enciende según la imagen de referencia.
 *  Al hablar y al escuchar reacciona al espectro REAL del audio (micrófono o altavoz); el resto de estados salen del backend.
 *  Sin visemas no hay sincronía labial real: la boca se abre según la energía de la voz, de forma abstracta. */
import { useEffect, useRef } from 'react'
import { FACE } from './faceData'
import { level } from './voice'

export type Core = 'idle' | 'listening' | 'thinking' | 'speaking' | 'executing' | 'attention' | 'offline'
const HUE: Record<Core, [number, number, number]> = {
  idle: [70, 185, 255], listening: [110, 225, 255], thinking: [100, 150, 255], speaking: [90, 215, 255], executing: [90, 230, 230], attention: [255, 176, 70], offline: [95, 115, 140],
}
const TAU = Math.PI * 2, N = 48, L = 8
/** Ratón compartido para el paralaje: muy sutil. */
export const pointer = { x: 0, y: 0 }
if (typeof window !== 'undefined') addEventListener('pointermove', e => { pointer.x = e.clientX / innerWidth - 0.5; pointer.y = e.clientY / innerHeight - 0.5 }, { passive: true })

const BASE = (() => { const s = atob(FACE.data), a = new Float32Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i) / 255; return a })()
const BITS = (() => { const a = new Uint8Array(4096); let x = 12345; for (let i = 0; i < 4096; i++) { x = (x * 1103515245 + 12345) & 0x7fffffff; a[i] = (x >> 16) & 1 } return a })()
const hash = (c: number, r: number) => { let h = (c * 374761393 + r * 668265263) | 0; h = (h ^ (h >>> 13)) * 1274126177 | 0; return ((h ^ (h >>> 16)) >>> 0) / 4294967295 }
const sm = (a: number, b: number, x: number) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t) }

interface Grid { s: number; cols: number; rows: number; v: Float32Array; ph: Float32Array; sp: Float32Array }
function grid(s: number): Grid {
  const cols = Math.floor(FACE.cols / s), rows = Math.floor(FACE.rows / s), v = new Float32Array(cols * rows), ph = new Float32Array(cols * rows), sp = new Float32Array(cols)
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    let t = 0; for (let j = 0; j < s; j++) for (let i = 0; i < s; i++) t += BASE[(r * s + j) * FACE.cols + c * s + i]
    v[r * cols + c] = t / (s * s); ph[r * cols + c] = hash(c, r) * TAU
  }
  for (let c = 0; c < cols; c++) sp[c] = 0.6 + hash(c, 999) * 1.8
  return { s, cols, rows, v, ph, sp }
}

export function NeuralCore({ mood, jobs = 0, small = false }: { mood: Core; jobs?: number; small?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef({ mood, jobs })
  now.current = { mood, jobs }
  useEffect(() => {
    const cv = ref.current!, g = cv.getContext('2d')!, still = matchMedia('(prefers-reduced-motion: reduce)')
    const mk = () => document.createElement('canvas'), layer = mk(), accent = mk(), bloom = mk(), atlas = mk()
    const lg = layer.getContext('2d')!, ag = accent.getContext('2d')!, bg = bloom.getContext('2d')!, tg = atlas.getContext('2d')!
    const k = { energy: 0.2, open: 0, think: 0, exec: 0, att: 0, jaw: 0, blink: 0 }
    const col = [...HUE.idle]
    const parts = Array.from({ length: small ? 8 : 46 }, () => ({ x: 0, y: 0, vx: 0, vy: 0, life: 0, bit: 0 }))
    const rowOff = new Float32Array(FACE.rows), bars = new Float32Array(96)
    let size = 0, dpr = 1, cell = 8, G = grid(1), raf = 0, prev = 0, last = 0, spin = 0, px = 0, py = 0, nextBlink = 3, nextGlitch = 1, glitchRows: [number, number, number] | null = null, scan = 0
    const fit = () => {
      const r = cv.getBoundingClientRect(); dpr = Math.min(devicePixelRatio || 1, 2); size = Math.min(r.width, r.height)
      cv.width = cv.height = Math.max(1, Math.round(size * dpr)); layer.width = layer.height = accent.width = accent.height = cv.width
      bloom.width = bloom.height = Math.max(1, cv.width >> 2)
      const faceH = size * (small ? 0.86 : 0.8), want = small ? 2.4 : 7.2, base = faceH / FACE.rows
      const s = Math.max(1, Math.min(small ? 4 : 3, Math.round(want / base))); G = grid(s); cell = faceH / G.rows
      const a = Math.max(3, Math.ceil(cell * dpr * 1.1)); atlas.width = a * 2 * L; atlas.height = a
      tg.clearRect(0, 0, atlas.width, atlas.height); tg.fillStyle = '#fff'; tg.textAlign = 'center'; tg.textBaseline = 'middle'; tg.font = `600 ${a * 1.08}px "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace`
      const dot = cell * dpr < 3.6
      for (let b = 0; b < 2; b++) for (let l = 0; l < L; l++) {
        tg.globalAlpha = 0.14 + 0.86 * ((l + 1) / L) ** 1.3
        if (dot) { tg.beginPath(); tg.arc((b * L + l) * a + a / 2, a / 2, a * (b ? 0.3 : 0.38), 0, TAU); tg.fill() } else tg.fillText(String(b), (b * L + l) * a + a / 2, a / 2 + a * 0.04)
      }
      tg.globalAlpha = 1; last = 0
    }
    const ro = new ResizeObserver(fit); ro.observe(cv); fit()
    const rgb = (a: number, c = col) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`
    const frame = (t: number) => {
      raf = requestAnimationFrame(frame)
      const { mood: m, jobs: n } = now.current, live = m === 'listening' || m === 'speaking', calm = (m === 'idle' || m === 'offline') && k.open < 0.02 && !n
      if (!size || document.hidden || t - last < (still.matches ? 1000 : calm ? (small ? 110 : 45) : 22)) return
      const dt = Math.min(0.1, (t - prev) / 1000); prev = t; last = t
      const e = (v: number, want: number, sp: number) => v + (want - v) * Math.min(1, dt * sp)
      const sp = level.spectrum, v = level.value, T = t / 1000, motion = !still.matches
      k.open = e(k.open, live ? 1 : 0, 7); k.think = e(k.think, m === 'thinking' ? 1 : 0, 4); k.exec = e(k.exec, m === 'executing' || n > 0 ? 1 : 0, 4); k.att = e(k.att, m === 'attention' ? 1 : 0, 6)
      k.energy = e(k.energy, { idle: 0.18, offline: 0.05, listening: 0.4 + v * 0.8, speaking: 0.5 + v * 0.9, thinking: 0.75, executing: 0.6, attention: 0.7 }[m], 8)
      const talk = m === 'speaking' ? 1 : 0, bass = (sp[1] + sp[2] + sp[3] + sp[4]) / 4
      k.jaw = e(k.jaw, talk * Math.min(1, v * 2.4 + bass * 0.8), 18)
      const want = HUE[m]; for (let i = 0; i < 3; i++) col[i] = e(col[i], want[i], 6)
      spin += dt * (0.1 + k.think * 1.2 + k.exec * 0.7 + k.energy * 0.25)
      px = e(px, pointer.x, 3); py = e(py, pointer.y, 3)
      if (T > nextBlink) { k.blink = 1; nextBlink = T + 2.5 + Math.random() * 4 } k.blink = Math.max(0, k.blink - dt * 7)
      if (k.think > 0.3 && T > nextGlitch && !glitchRows) { glitchRows = [Math.random() * G.rows | 0, 2 + (Math.random() * 6 | 0), (Math.random() < 0.5 ? -1 : 1) * (1 + (Math.random() * 2 | 0))]; nextGlitch = T + 0.35 + Math.random() * 0.9; setTimeout(() => { glitchRows = null }, 90) }
      scan = (scan + dt * (0.18 + k.think * 0.5 + k.exec * 0.7)) % 1
      const R = size / 2, u = R * 0.94, H = size * (small ? 0.86 : 0.8), W = H * FACE.cols / FACE.rows * 1.0, cw = W / G.cols, chh = H / G.rows
      const fx = -W / 2 + px * size * 0.012, fy = -H / 2 - (small ? 0 : size * 0.02) + py * size * 0.01, sway = motion ? Math.sin(T * 0.45) * size * 0.003 : 0
      const fall = T * (3 + k.think * 16 + k.exec * 9 + k.open * 4) * (calm ? 0.7 : 1), eyeY = FACE.eyes[0][1] / G.s, mouthY = FACE.mouth[1] / G.s, mouthX = FACE.mouth[0] / G.s, chin = FACE.chin / G.s
      const lerp = (a: number, b: number, x: number) => a + (b - a) * x

      // ---- capa del rostro: caracteres blancos con alfa, teñidos después
      lg.clearRect(0, 0, layer.width, layer.height); ag.clearRect(0, 0, layer.width, layer.height)
      const A = atlas.height, S = dpr
      for (let r = 0; r < G.rows; r++) {
        const rowShift = (glitchRows && r >= glitchRows[0] && r < glitchRows[0] + glitchRows[1] ? glitchRows[2] * cw : 0) + rowOff[r]
        const scanBand = Math.exp(-(((r / G.rows) - (k.think + k.exec > 0.3 ? scan : 1.5)) ** 2) / 0.004)
        const jawW = r > mouthY ? sm(mouthY, mouthY + 3, r) * (1 - sm(mouthY + 3, chin + 1, r) * 0.55) : 0
        for (let c = 0; c < G.cols; c++) {
          const i = r * G.cols + c, b0 = G.v[i]; if (b0 < 0.05) continue
          const dx = (c - G.cols / 2) / (G.cols / 2)
          const band = Math.min(N - 1, Math.floor(Math.abs(dx) * 30 + (r % 5)))
          const mw = sm(11 / G.s, 3 / G.s, Math.abs(c - mouthX)) * sm(5 / G.s, 1 / G.s, Math.abs(r - mouthY))   // zona de la boca
          let b = b0 * (0.82 + 0.18 * Math.sin(T * 1.1 + G.ph[i] * 0.3)) * (1 + scanBand * 1.2)
          b *= 1 + k.open * (sp[band] * 0.85 + v * 0.3) * (live ? 1 : 0) + k.att * 0.25 * (0.5 + 0.5 * Math.sin(T * 5))
          const ex = Math.min(Math.hypot((c - FACE.eyes[0][0] / G.s) * 1.0, (r - eyeY) * 1.6), Math.hypot((c - FACE.eyes[1][0] / G.s), (r - eyeY) * 1.6))
          b += Math.exp(-(ex * ex) / (9 / G.s)) * (0.5 + k.open * 0.3 + k.att * 0.6) * (1 - k.blink * 0.7)
          b += mw * k.jaw * 0.35
          if (b < 0.07) continue
          const lv = Math.min(L - 1, Math.max(0, Math.floor(Math.pow(Math.min(b, 1.3), 0.85) * L * 0.92)))
          // los dígitos caen por la superficie, cada columna a su ritmo; en reposo casi no cambian
          const bit = BITS[(c * 131 + (((r - Math.floor(fall * G.sp[c] + G.ph[i])) & 255) * 17)) & 4095]
          const vib = motion && k.open > 0.05 ? Math.sin(T * 38 + r * 0.9 + c * 0.3) * sp[band] * cw * 0.2 * k.open : 0
          const jy = jawW * k.jaw * chh * (0.8 + 1.8 * mw)
          const X = (fx + sway + c * cw + rowShift + vib) * S + R * S, Y = (fy + r * chh + jy) * S + R * S
          const ac = hash(c, r + 7) < 0.035 && b0 > 0.3
          ;(ac ? ag : lg).drawImage(atlas, (bit * L + lv) * A, 0, A, A, X, Y, cw * S * 0.98, chh * S * 0.98)
        }
      }
      rowOff.fill(0)
      lg.globalCompositeOperation = ag.globalCompositeOperation = 'source-in'
      lg.fillStyle = rgb(1); lg.fillRect(0, 0, layer.width, layer.height)
      ag.fillStyle = rgb(1, [lerp(150, col[0], k.att), lerp(110, col[1], k.att), lerp(255, col[2], k.att)]); ag.fillRect(0, 0, layer.width, layer.height)
      lg.globalCompositeOperation = ag.globalCompositeOperation = 'source-over'

      // ---- composición
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, size, size); g.save(); g.translate(R, R)
      if (small) {   // medallón: se ve sobre cualquier fondo, claro u oscuro
        const plate = g.createRadialGradient(0, 0, 0, 0, 0, u); plate.addColorStop(0, 'rgba(4,10,22,.94)'); plate.addColorStop(0.8, 'rgba(4,10,22,.88)'); plate.addColorStop(1, 'rgba(8,22,46,.9)')
        g.fillStyle = plate; g.beginPath(); g.arc(0, 0, u, 0, TAU); g.fill()
        g.lineWidth = 3.2; g.strokeStyle = 'rgba(2,6,14,.85)'; g.beginPath(); g.arc(0, 0, u + 1.2, 0, TAU); g.stroke()
        g.lineWidth = 2; g.strokeStyle = rgb(0.95); g.shadowColor = rgb(1); g.shadowBlur = 9; g.beginPath(); g.arc(0, 0, u - 0.5, 0, TAU); g.stroke(); g.shadowBlur = 0
      } else {
        const amb = g.createRadialGradient(0, 0, 0, 0, 0, u); amb.addColorStop(0, rgb(0.14 + k.energy * 0.12)); amb.addColorStop(0.6, rgb(0.04 + k.energy * 0.03)); amb.addColorStop(1, rgb(0))
        g.fillStyle = amb; g.beginPath(); g.arc(0, 0, u, 0, TAU); g.fill()
        // halo holográfico: anillos que respiran, giran al pensar y se completan al ejecutar
        for (let i = 0; i < 3; i++) {
          const rr = u * (0.74 + i * 0.1 + Math.sin(T * (0.7 + i * 0.2) + i) * 0.008 + Math.sin(T * 2.2 - i * 1.3) * 0.03 * k.think), dir = i % 2 ? -1 : 1
          g.lineWidth = 1.1; g.strokeStyle = rgb((0.2 + 0.15 * k.energy) * (1 - i * 0.2)); g.setLineDash(i === 1 ? [3, 8] : i === 2 ? [40, 12, 4, 12] : [])
          g.beginPath(); g.arc(0, 0, rr, spin * dir * (1 + i * 0.4), spin * dir * (1 + i * 0.4) + TAU); g.stroke()
        }
        g.setLineDash([])
        if (k.exec > 0.02) for (let i = 0; i < 3; i++) { const a = spin * (2 + i) * (i % 2 ? -1 : 1); g.lineWidth = 2; g.lineCap = 'round'; g.strokeStyle = rgb(0.7 * k.exec); g.beginPath(); g.arc(0, 0, u * (0.8 + i * 0.07), a, a + 0.8 + Math.sin(T * 1.7 + i) * 0.3); g.stroke() }
        if (k.att > 0.02) for (let i = 0; i < 2; i++) { const ph = (T * 0.9 + i * 0.5) % 1; g.lineWidth = 2.2; g.strokeStyle = rgb((1 - ph) * 0.85 * k.att); g.beginPath(); g.arc(0, 0, u * (0.62 + ph * 0.36), 0, TAU); g.stroke() }
        // plataforma holográfica bajo el cuello
        g.save(); g.translate(0, u * 0.84); g.scale(1, 0.18)
        for (let i = 0; i < 3; i++) { g.lineWidth = 2.4 - i * 0.5; g.strokeStyle = rgb(0.32 - i * 0.07 + k.energy * 0.2); g.beginPath(); g.arc(0, 0, u * (0.5 + i * 0.16), 0, TAU); g.stroke() }
        g.restore()
        // ondas de frecuencia alrededor del rostro: espectro real, simétrico
        const bn = 96, rx = u * 0.66, ry = u * 0.88; g.lineCap = 'round'
        for (let i = 0; i < bn; i++) {
          const a = (i / bn) * TAU - Math.PI / 2, mirror = Math.abs(((i / bn) * 2 % 2) - 1), pos = mirror * (N - 1), lo = Math.floor(pos), s = sp[lo] + (sp[Math.min(N - 1, lo + 1)] - sp[lo]) * (pos - lo)
          bars[i] += ((live ? s : 0) - bars[i]) * 0.5
          const len = u * (0.01 + k.open * (0.02 + bars[i] * 0.2) + (1 - k.open) * 0.004 * (1 + Math.sin(T * 1.4 + i * 0.35)))
          g.lineWidth = Math.max(1, size / 330); g.strokeStyle = rgb(0.25 + k.open * 0.6)
          g.beginPath(); g.moveTo(Math.cos(a) * rx, Math.sin(a) * ry); g.lineTo(Math.cos(a) * (rx + len), Math.sin(a) * (ry + len * 1.1)); g.stroke()
        }
        if (k.open > 0.05) for (let i = 0; i < 3; i++) { const ph = (T * (0.5 + v) + i / 3) % 1; g.lineWidth = 1.1; g.strokeStyle = rgb((1 - ph) * 0.3 * k.open * (0.4 + v)); g.beginPath(); g.ellipse(0, 0, rx + ph * u * 0.3, ry + ph * u * 0.2, 0, 0, TAU); g.stroke() }
      }

      // rostro + resplandor (bloom barato: la capa reducida y vuelta a estirar)
      const breathe = 0.86 + Math.sin(T * 1.3) * 0.07 + k.energy * 0.15
      bg.clearRect(0, 0, bloom.width, bloom.height); bg.drawImage(layer, 0, 0, bloom.width, bloom.height); bg.drawImage(accent, 0, 0, bloom.width, bloom.height)
      g.restore(); g.save()
      if (small) { g.beginPath(); g.arc(R, R, u - 2, 0, TAU); g.clip() }
      g.globalAlpha = Math.min(1, breathe); g.drawImage(layer, 0, 0, size, size); g.drawImage(accent, 0, 0, size, size)
      g.globalCompositeOperation = 'lighter'; g.globalAlpha = small ? 0.5 : (0.38 + k.open * 0.35) * Math.min(1, breathe + k.open * v)
      g.drawImage(bloom, 0, 0, size, size)
      g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1

      // ojos: brillo con pulsos al hablar
      for (const [ex0, ey0] of FACE.eyes) {
        const X = R + fx + sway + (ex0 / FACE.cols) * W, Y = R + fy + (ey0 / FACE.rows) * H, rad = H * (0.035 + k.open * 0.006 * v + k.att * 0.01), op = (0.5 + k.open * 0.25 + k.att * 0.35 + Math.sin(T * 7) * 0.04 * k.open * v) * (1 - k.blink * 0.85)
        const eg = g.createRadialGradient(X, Y, 0, X, Y, rad * 2.4); eg.addColorStop(0, `rgba(235,250,255,${op})`); eg.addColorStop(0.3, rgb(op * 0.7)); eg.addColorStop(1, rgb(0))
        g.globalCompositeOperation = 'lighter'; g.fillStyle = eg; g.beginPath(); g.arc(X, Y, rad * 2.4, 0, TAU); g.fill(); g.globalCompositeOperation = 'source-over'
      }

      // partículas de bits: se desprenden, convergen al escuchar y se expanden con los picos de voz
      g.font = `${Math.max(7, size * 0.022)}px monospace`; g.textAlign = 'center'; g.textBaseline = 'middle'
      for (const p of parts) {
        if (p.life <= 0) {
          if (Math.random() < dt * (small ? 2 : 4) * (0.5 + k.energy + k.think)) {
            const a = Math.random() * TAU, rr = (0.15 + Math.random() * 0.3) * H
            p.life = 1; p.bit = Math.random() < 0.5 ? 0 : 1
            if (m === 'listening') { p.x = Math.cos(a) * u * 0.9; p.y = Math.sin(a) * u * 0.9; p.vx = -p.x * 0.5; p.vy = -p.y * 0.5 }
            else if (m === 'thinking' || m === 'executing') { p.x = (Math.random() - 0.5) * W; p.y = H * 0.5; p.vx = 0; p.vy = -H * (0.35 + Math.random() * 0.4) }
            else { p.x = Math.cos(a) * rr * 0.7; p.y = (Math.random() - 0.5) * H * 0.7; const sp2 = 14 + v * 260 * k.open; p.vx = Math.cos(a) * sp2; p.vy = Math.sin(a) * sp2 * 0.6 - 10 }
          }
          continue
        }
        p.life -= dt * (small ? 0.9 : 0.55); p.x += p.vx * dt; p.y += p.vy * dt
        g.fillStyle = rgb(Math.max(0, p.life) * 0.7); g.fillText(String(p.bit), R + p.x, R + p.y)
      }
      g.restore()
    }
    raf = requestAnimationFrame(frame)
    return () => { cancelAnimationFrame(raf); ro.disconnect() }
  }, [small])
  return <canvas ref={ref} className={small ? 'nc nc-small' : 'nc'} aria-hidden />
}
