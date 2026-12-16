/** La esfera de la ventana flotante. Dice de un vistazo si escucha, piensa, habla o necesita permiso. */
import { useEffect, useRef } from 'react'
import type { Mood } from './Core'
import { level } from './voice'

const HUE: Record<Mood, string> = { idle: '84,214,255', listening: '190,243,255', thinking: '96,168,255', speaking: '126,232,255', approval: '255,190,92', offline: '120,138,160' }
const BARS = 40

export function Orb({ mood, jobs }: { mood: Mood; jobs: number }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef({ mood, jobs })
  now.current = { mood, jobs }
  useEffect(() => {
    const cv = ref.current!, g = cv.getContext('2d')!, still = matchMedia('(prefers-reduced-motion: reduce)'), S = 72, d = Math.max(2, devicePixelRatio)
    cv.width = cv.height = S * d; g.setTransform(d, 0, 0, d, 0, 0)
    const bars = new Float32Array(BARS)
    let raf = 0, timer = 0, open = 0
    const draw = (t: number) => {
      const { mood: m, jobs: n } = now.current, c = HUE[m], live = m === 'listening' || m === 'speaking', k = t / 1000, v = level.value
      open += ((live ? 1 : 0) - open) * 0.16
      g.clearRect(0, 0, S, S); g.save(); g.translate(S / 2, S / 2)
      const disc = g.createRadialGradient(-8, -12, 4, 0, 0, 34)
      disc.addColorStop(0, '#0f2c4b'); disc.addColorStop(0.7, '#061425'); disc.addColorStop(1, '#040c18')
      g.beginPath(); g.arc(0, 0, 34, 0, 7); g.fillStyle = disc; g.fill()
      g.lineWidth = 1.25; g.strokeStyle = `rgba(${c},${m === 'offline' ? 0.3 : 0.55})`; g.stroke()
      // Corona: en reposo es un anillo fino; al hablar o escuchar, cada barra sigue el sonido.
      g.lineCap = 'round'; g.lineWidth = 1.7
      for (let i = 0; i < BARS; i++) {
        const a = i / BARS * Math.PI * 2 - Math.PI / 2, wob = 0.5 + 0.5 * Math.sin(i * 2.4 + k * (m === 'speaking' ? 11 : 6)) * Math.sin(i * 0.9 - k * 4)
        bars[i] += (v * wob - bars[i]) * 0.45
        const r = 18 + open * 1.5, l = 0.6 + open * (1.2 + bars[i] * 12)
        g.strokeStyle = `rgba(${c},${0.35 + open * 0.55})`
        g.beginPath(); g.moveTo(Math.cos(a) * r, Math.sin(a) * r); g.lineTo(Math.cos(a) * (r + l), Math.sin(a) * (r + l)); g.stroke()
      }
      const breathe = still.matches ? 0 : Math.sin(k * 1.6) * 0.5
      const heart = 7 + breathe + (live ? v * 5 : 0), glow = g.createRadialGradient(0, 0, 0, 0, 0, heart * 2.1)
      glow.addColorStop(0, `rgba(${c},${m === 'offline' ? 0.45 : 1})`); glow.addColorStop(0.42, `rgba(${c},.75)`); glow.addColorStop(1, `rgba(${c},0)`)
      g.fillStyle = glow; g.beginPath(); g.arc(0, 0, heart * 2.1, 0, 7); g.fill()
      if (m === 'thinking') { g.lineWidth = 2.4; g.strokeStyle = `rgb(${c})`; const a = k * 4; g.beginPath(); g.arc(0, 0, 26, a, a + 1.5 + Math.sin(k * 2.2) * 0.7); g.stroke() }
      if (m === 'approval') { g.lineWidth = 2.4; g.strokeStyle = `rgba(${c},${0.6 + 0.4 * Math.sin(k * 4)})`; g.beginPath(); g.arc(0, 0, 28, 0, 7); g.stroke() }
      // Un punto por cada trabajo en segundo plano.
      for (let i = 0; i < Math.min(n, 5); i++) { const a = k * 0.5 + i * 0.42; g.fillStyle = '#74e6b8'; g.beginPath(); g.arc(Math.cos(a) * 29.5, Math.sin(a) * 29.5, 2.2, 0, 7); g.fill() }
      g.restore()
    }
    // En reposo, 8 imágenes por segundo: siempre está a la vista y no debe gastar.
    const tick = (t: number) => {
      draw(t)
      const { mood: m, jobs: n } = now.current
      if (m === 'idle' || m === 'offline') timer = window.setTimeout(() => { raf = requestAnimationFrame(tick) }, open > 0.02 ? 16 : n ? 60 : 125)
      else raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => { cancelAnimationFrame(raf); clearTimeout(timer) }
  }, [])
  return <canvas ref={ref} aria-hidden />
}
