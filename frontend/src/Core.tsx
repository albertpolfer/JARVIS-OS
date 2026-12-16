/** El núcleo: un instrumento, no un adorno. Esfera de 24 h con lo programado, anillos de CPU/RAM/disco y estado del asistente. */
import { useEffect, useRef } from 'react'
import { BUSY, get, type Schedule } from './store'
import { level } from './voice'

export type Mood = 'idle' | 'listening' | 'thinking' | 'speaking' | 'approval' | 'offline'
const HUE: Record<Mood, string> = { idle: '84,214,255', listening: '176,240,255', thinking: '84,170,255', speaking: '126,232,255', approval: '255,190,92', offline: '96,116,140' }

/** Horas de hoy (0-24) en las que hay algo programado. */
export function marks(list: Schedule[], now = new Date()): number[] {
  const dow = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][now.getDay()], work = now.getDay() > 0 && now.getDay() < 6
  return list.filter(s => s.enabled).flatMap(s => {
    if (s.run_at) { const d = new Date(s.run_at); return d.toDateString() === now.toDateString() ? [d.getHours() + d.getMinutes() / 60] : [] }
    const [m, h, , , d] = (s.cron || '').split(' ')
    return /^\d+$/.test(m || '') && /^\d+$/.test(h || '') && (d === '*' || d === dow || (d === 'mon-fri' && work)) ? [Number(h) + Number(m) / 60] : []
  })
}

export function Core({ mood, label }: { mood: Mood; label: string }) {
  const ref = useRef<HTMLCanvasElement>(null), now = useRef(mood)
  now.current = mood
  useEffect(() => {
    const cv = ref.current!, g = cv.getContext('2d')!, still = matchMedia('(prefers-reduced-motion: reduce)')
    const ease = { cpu: 0, ram: 0, disk: 0, energy: 0.3 }
    let raf = 0, size = 0, last = 0, spin = 0, prev = 0
    const ro = new ResizeObserver(([e]) => { size = Math.min(e.contentRect.width, e.contentRect.height); const d = Math.min(devicePixelRatio, 2); cv.width = cv.height = Math.max(1, size * d); g.setTransform(d, 0, 0, d, 0, 0); last = 0 })
    ro.observe(cv.parentElement!)
    const arc = (r: number, a: number, b: number, w: number, style: string, cap: CanvasLineCap = 'butt') => { g.beginPath(); g.arc(0, 0, r, a, b); g.lineWidth = w; g.strokeStyle = style; g.lineCap = cap; g.stroke() }
    const TOP = -Math.PI / 2, TAU = Math.PI * 2

    const draw = (t: number) => {
      raf = requestAnimationFrame(draw)
      const m = now.current, calm = still.matches, s = get()
      if (!size || document.hidden || t - last < (calm ? 1000 : m === 'idle' || m === 'offline' ? 33 : 15)) return
      const dt = Math.min(0.1, (t - prev) / 1000); prev = t; last = t
      const c = HUE[m], R = size / 2, k = calm ? 1 : Math.min(1, dt * 4)
      const want = { idle: 0.25, offline: 0.05, listening: 0.5 + level.value * 0.6, speaking: 0.45 + level.value * 0.7, thinking: 0.7, approval: 0.6 }[m]
      ease.energy += (want - ease.energy) * (calm ? 1 : Math.min(1, dt * 9))
      ease.cpu += ((s.metrics?.cpu ?? 0) - ease.cpu) * k; ease.ram += ((s.metrics?.ram ?? 0) - ease.ram) * k; ease.disk += ((s.metrics?.disk ?? 0) - ease.disk) * k
      if (!calm) spin += dt * (0.08 + (m === 'thinking' ? 1.5 : 0) + ease.energy * 0.3)
      g.clearRect(0, 0, size, size); g.save(); g.translate(R, R)

      // Esfera de 24 horas: medianoche arriba, mediodía abajo.
      const d = new Date(), h = d.getHours() + d.getMinutes() / 60
      for (let i = 0; i < 96; i++) {
        const a = TOP + i / 96 * TAU, hour = i % 4 === 0, past = i / 4 <= h, r1 = R * 0.965, r0 = r1 - R * (i % 24 === 0 ? 0.06 : hour ? 0.035 : 0.016)
        g.beginPath(); g.moveTo(Math.cos(a) * r0, Math.sin(a) * r0); g.lineTo(Math.cos(a) * r1, Math.sin(a) * r1)
        g.lineWidth = hour ? 1.4 : 0.8; g.strokeStyle = `rgba(${c},${past ? 0.75 : 0.22})`; g.stroke()
      }
      g.fillStyle = `rgba(${c},.62)`; g.font = `500 ${Math.max(10, R * 0.052)}px "Saira Variable",sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'
      for (const n of [0, 6, 12, 18]) { const a = TOP + n / 24 * TAU; g.fillText(String(n), Math.cos(a) * R * 0.85, Math.sin(a) * R * 0.85) }
      const ha = TOP + h / 24 * TAU
      g.save(); g.rotate(ha); g.beginPath(); g.moveTo(R * 0.895, 0); g.lineTo(R * 0.975, -R * 0.018); g.lineTo(R * 0.975, R * 0.018); g.fillStyle = '#fff'; g.fill(); g.restore()
      for (const x of marks(s.schedules, d)) { const a = TOP + x / 24 * TAU; g.beginPath(); g.arc(Math.cos(a) * R * 0.915, Math.sin(a) * R * 0.915, R * 0.014, 0, TAU); g.fillStyle = x < h ? 'rgba(255,190,92,.4)' : '#ffbe5c'; g.fill() }

      // Anillos con medidas reales, tres cuartos de vuelta.
      const A = Math.PI * 0.75, S = Math.PI * 1.5
      ;([['CPU', ease.cpu, 0.755], ['RAM', ease.ram, 0.675], ['Disco', ease.disk, 0.595]] as const).forEach(([n, v, q]) => {
        const hot = v > 90 ? '255,132,104' : c
        arc(R * q, A, A + S, R * 0.032, 'rgba(120,180,220,.1)')
        if (s.metrics) arc(R * q, A, A + S * Math.max(0.004, v / 100), R * 0.032, `rgba(${hot},.85)`)
        if (R < 135) return     // en pequeño las etiquetas se pisarían; los datos están en Sistemas
        g.save(); g.fillStyle = `rgba(${hot},.95)`; g.font = `500 ${Math.max(10, R * 0.05)}px "Saira Variable",sans-serif`; g.textAlign = 'left'
        const y = Math.sin(A + S) * R * q, xx = Math.cos(A + S) * R * q
        g.fillText(s.metrics ? `${n} ${Math.round(v)}` : n, xx - R * 0.14, y + R * 0.055); g.restore()
      })

      // Núcleo: armazón que gira y membrana que respira con la voz o el trabajo.
      for (let i = 0; i < 3; i++) arc(R * (0.5 - i * 0.022), spin * (i % 2 ? -1 : 1) + i * 2.1, spin * (i % 2 ? -1 : 1) + i * 2.1 + 1.1 + ease.energy, 1.2, `rgba(${c},${0.55 - i * 0.12})`)
      const base = R * 0.36, glow = g.createRadialGradient(0, 0, base * 0.1, 0, 0, base * 1.35)
      glow.addColorStop(0, `rgba(${c},${0.2 + ease.energy * 0.4})`); glow.addColorStop(0.6, `rgba(${c},${0.05 + ease.energy * 0.13})`); glow.addColorStop(1, `rgba(${c},0)`)
      g.fillStyle = glow; g.beginPath(); g.arc(0, 0, base * 1.35, 0, TAU); g.fill()
      const T = calm ? 0 : t / 1000
      for (let l = 0; l < 3; l++) {
        g.beginPath()
        for (let i = 0; i <= 120; i++) {
          const a = i / 120 * TAU, w = Math.sin(a * 3 + T * (1.1 + l * 0.4)) + Math.sin(a * 5 - T * 1.7 + l) * 0.6 + Math.sin(a * 2 + T * 0.6 + l * 2) * 0.8
          const r = base * (0.86 - l * 0.13) + w * base * 0.055 * (0.35 + ease.energy * 1.5)
          g[i ? 'lineTo' : 'moveTo'](Math.cos(a) * r, Math.sin(a) * r)
        }
        g.closePath(); g.strokeStyle = `rgba(${c},${0.85 - l * 0.25})`; g.lineWidth = 1.5 - l * 0.3; g.stroke()
      }
      // Cada satélite es un encargo en curso.
      const busy = s.tasks.filter(x => BUSY.includes(x.status)).slice(0, 6)
      busy.forEach((x, i) => { const a = spin * 1.4 + i / busy.length * TAU; g.beginPath(); g.arc(Math.cos(a) * R * 0.5, Math.sin(a) * R * 0.5, R * 0.02, 0, TAU); g.fillStyle = x.status === 'awaiting_approval' ? '#ffbe5c' : '#fff'; g.fill() })
      g.restore()
    }
    raf = requestAnimationFrame(draw)
    return () => { cancelAnimationFrame(raf); ro.disconnect() }
  }, [])
  return <div className="core"><canvas ref={ref} role="img" aria-label={label} /></div>
}
