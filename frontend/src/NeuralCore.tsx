/** JARVIS — Neural Interface. El núcleo: una representación abstracta de la voz y la actividad, sin logotipo.
 *  Escucha y habla con el espectro REAL del audio (micrófono o altavoz); el resto de estados salen del backend. */
import { useEffect, useRef } from 'react'
import { level } from './voice'

export type Core = 'idle' | 'listening' | 'thinking' | 'speaking' | 'executing' | 'attention' | 'offline'
const HUE: Record<Core, [number, number, number]> = {
  idle: [84, 200, 255], listening: [150, 235, 255], thinking: [110, 150, 255], speaking: [120, 225, 255], executing: [110, 235, 215], attention: [255, 186, 90], offline: [100, 120, 145],
}
const TAU = Math.PI * 2, N = 48
/** Ratón compartido para el paralaje del núcleo: muy sutil. */
export const pointer = { x: 0, y: 0 }
if (typeof window !== 'undefined') addEventListener('pointermove', e => { pointer.x = e.clientX / innerWidth - 0.5; pointer.y = e.clientY / innerHeight - 0.5 }, { passive: true })

export function NeuralCore({ mood, jobs = 0, small = false }: { mood: Core; jobs?: number; small?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef({ mood, jobs })
  now.current = { mood, jobs }
  useEffect(() => {
    const cv = ref.current!, g = cv.getContext('2d')!, still = matchMedia('(prefers-reduced-motion: reduce)')
    const bars = new Float32Array(96), parts = Array.from({ length: small ? 14 : 70 }, (_, i) => ({ a: Math.random() * TAU, r: 0.42 + Math.random() * 0.5, s: 0.15 + Math.random() * 0.5, z: Math.random(), i }))
    const k = { energy: 0.2, open: 0, think: 0, exec: 0, att: 0 }
    const col = [...HUE.idle]
    let size = 0, raf = 0, prev = 0, last = 0, spin = 0, px = 0, py = 0
    const fit = () => { const r = cv.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2); size = Math.min(r.width, r.height); cv.width = cv.height = Math.max(1, Math.round(size * d)); g.setTransform(d, 0, 0, d, 0, 0); last = 0 }
    const ro = new ResizeObserver(fit); ro.observe(cv); fit()
    const rgb = (a: number, c = col) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`
    const frame = (t: number) => {
      raf = requestAnimationFrame(frame)
      const { mood: m, jobs: n } = now.current, live = m === 'listening' || m === 'speaking', quiet = (m === 'idle' || m === 'offline') && k.open < 0.02 && !n
      if (!size || document.hidden || t - last < (still.matches ? 1000 : quiet ? (small ? 100 : 50) : 16)) return
      const dt = Math.min(0.1, (t - prev) / 1000); prev = t; last = t
      const e = (v: number, want: number, sp: number) => v + (want - v) * Math.min(1, dt * sp)
      const sp = level.spectrum, v = level.value, T = t / 1000
      k.open = e(k.open, live ? 1 : 0, 7); k.think = e(k.think, m === 'thinking' ? 1 : 0, 4); k.exec = e(k.exec, m === 'executing' || n > 0 ? 1 : 0, 4); k.att = e(k.att, m === 'attention' ? 1 : 0, 6)
      k.energy = e(k.energy, { idle: 0.18, offline: 0.05, listening: 0.4 + v * 0.8, speaking: 0.5 + v * 0.9, thinking: 0.75, executing: 0.55, attention: 0.7 }[m], 8)
      const want = HUE[m]; for (let i = 0; i < 3; i++) col[i] = e(col[i], want[i], 6)
      spin += dt * (0.1 + k.think * 1.1 + k.exec * 0.6 + k.energy * 0.25)
      px = e(px, pointer.x, 3); py = e(py, pointer.y, 3)
      const R = size / 2, u = R * 0.92
      g.clearRect(0, 0, size, size); g.save(); g.translate(R, R)

      // Resplandor ambiente
      const amb = g.createRadialGradient(0, 0, 0, 0, 0, u)
      amb.addColorStop(0, rgb(0.16 + k.energy * 0.22)); amb.addColorStop(0.55, rgb(0.05 + k.energy * 0.05)); amb.addColorStop(1, rgb(0))
      g.fillStyle = amb; g.beginPath(); g.arc(0, 0, u, 0, TAU); g.fill()

      // Anillos: en reposo respiran; pensando convergen y divergen; ejecutando giran con segmentos.
      const rings = small ? 2 : 4
      for (let i = 0; i < rings; i++) {
        const br = Math.sin(T * (0.8 + i * 0.15) + i) * 0.012, wave = Math.sin(T * 2.2 - i * 1.3) * 0.05 * k.think, r = u * (0.34 + i * 0.12 + br + wave)
        g.save(); g.translate(px * (i + 1) * 5, py * (i + 1) * 5); g.lineWidth = small ? 1 : 1.1
        g.strokeStyle = rgb((0.18 + 0.12 * k.energy) * (1 - i * 0.15)); g.setLineDash(i % 2 ? [2, 7] : [])
        g.beginPath(); g.arc(0, 0, r, spin * (i % 2 ? -1 : 1) * (1 + i * 0.3), spin * (i % 2 ? -1 : 1) * (1 + i * 0.3) + TAU); g.stroke(); g.restore()
      }
      g.setLineDash([])
      if (k.exec > 0.02) {   // ejecutando: arcos que giran
        for (let i = 0; i < 3; i++) { const a = spin * (2 + i) * (i % 2 ? -1 : 1); g.lineWidth = small ? 1.6 : 2; g.lineCap = 'round'; g.strokeStyle = rgb(0.75 * k.exec); g.beginPath(); g.arc(0, 0, u * (0.5 + i * 0.1), a, a + 0.9 + Math.sin(T * 1.7 + i) * 0.35); g.stroke() }
      }
      if (k.att > 0.02) {    // atención: pulso reconocible que se expande
        for (let i = 0; i < 2; i++) { const ph = (T * 0.9 + i * 0.5) % 1; g.lineWidth = 2; g.strokeStyle = rgb((1 - ph) * 0.8 * k.att); g.beginPath(); g.arc(0, 0, u * (0.4 + ph * 0.55), 0, TAU); g.stroke() }
      }

      // Corona de frecuencias: espectro real al hablar o escuchar; en reposo, un hilo que respira.
      const base = u * 0.52, bn = small ? 32 : 96
      g.lineCap = 'round'
      for (let i = 0; i < bn; i++) {
        const a = (i / bn) * TAU - Math.PI / 2 + spin * 0.05, mirror = Math.abs(((i / bn) * 2 % 2) - 1), pos = mirror * (N - 1), lo = Math.floor(pos)   // simétrica izquierda-derecha
        const s = sp[lo] + (sp[Math.min(N - 1, lo + 1)] - sp[lo]) * (pos - lo)
        bars[i] += ((live ? s : 0) - bars[i]) * 0.5
        const len = u * (0.012 + k.open * (0.02 + bars[i] * 0.34) + (1 - k.open) * 0.006 * (1 + Math.sin(T * 1.4 + i * 0.35)))
        g.lineWidth = Math.max(1, (small ? 1.5 : 1.7) * (size / 400 + 0.5)); g.strokeStyle = rgb(0.3 + k.open * 0.65)
        g.beginPath(); g.moveTo(Math.cos(a) * base, Math.sin(a) * base); g.lineTo(Math.cos(a) * (base + len), Math.sin(a) * (base + len)); g.stroke()
      }
      // Ondas de energía que salen del núcleo con la voz
      if (k.open > 0.05) for (let i = 0; i < 3; i++) { const ph = (T * (0.6 + v) + i / 3) % 1; g.lineWidth = 1.2; g.strokeStyle = rgb((1 - ph) * 0.35 * k.open * (0.4 + v)); g.beginPath(); g.arc(0, 0, base + ph * u * 0.45, 0, TAU); g.stroke() }

      // Partículas
      for (const p of parts) {
        p.a += dt * p.s * (0.2 + k.think * 2.2 + k.exec * 1.2 + k.energy)
        const conv = 1 - k.think * (0.35 + 0.35 * Math.sin(T * 2 + p.i)), r = u * p.r * conv * (1 + k.open * v * 0.25)
        const x = Math.cos(p.a) * r + px * 14 * p.z, y = Math.sin(p.a) * r + py * 14 * p.z
        g.fillStyle = rgb((0.15 + p.z * 0.5) * (0.35 + k.energy)); g.beginPath(); g.arc(x, y, (small ? 0.7 : 0.9) + p.z * 1.1, 0, TAU); g.fill()
      }

      // Corazón
      const heart = u * (0.1 + k.energy * 0.05 + k.open * v * 0.09 + Math.sin(T * 1.6) * 0.004)
      const core = g.createRadialGradient(0, 0, 0, 0, 0, heart * 2.6)
      core.addColorStop(0, rgb(0.95)); core.addColorStop(0.3, rgb(0.55)); core.addColorStop(1, rgb(0))
      g.fillStyle = core; g.beginPath(); g.arc(0, 0, heart * 2.6, 0, TAU); g.fill()
      g.restore()
    }
    raf = requestAnimationFrame(frame)
    return () => { cancelAnimationFrame(raf); ro.disconnect() }
  }, [small])
  return <canvas ref={ref} className={small ? 'nc nc-small' : 'nc'} aria-hidden />
}
