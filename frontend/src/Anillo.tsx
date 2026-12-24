/** El instrumento que rodea el rostro. No es adorno: el aro de fuera es el día (lo hecho, lo que viene y la hora), el de dentro mide el equipo y el más cercano es la voz. */
import { useEffect, useRef, useState } from 'react'
import type { Metrics } from './store'
import { level } from './voice'

const A = (h: number) => h / 24 * Math.PI * 2, P = (r: number, a: number) => [500 + r * Math.sin(a), 500 - r * Math.cos(a)] as const, xy = (r: number, a: number) => P(r, a).map(v => v.toFixed(1)).join(' ')
const arc = (r: number, a: number, b: number) => `M${xy(r, a)}A${r} ${r} 0 ${b - a > Math.PI ? 1 : 0} 1 ${xy(r, b)}`
const RAD = Math.PI / 180
export interface Mark { at: Date; text: string; kind: 'hecho' | 'mal' | 'viene' }

export function Anillo({ m, now, marks }: { m: Metrics | null; now: Date; marks: Mark[] }) {
  const [tip, setTip] = useState<Mark | null>(null), h = now.getHours() + now.getMinutes() / 60, day = marks.filter(x => x.at.toDateString() === now.toDateString())
  const meters = m ? [['CPU', m.cpu, 212, 258], ['RAM', m.ram, 282, 328], [m.gpu ? 'GPU' : 'Disco', m.gpu ? m.gpu.pct : m.disk, 102, 148], ['Disco', m.gpu ? m.disk : -1, 32, 78]].filter(x => (x[1] as number) >= 0) as [string, number, number, number][] : []
  return <svg className="anillo" viewBox="0 0 1000 1000" role="img" aria-label={`El día y el equipo.${meters.map(x => ` ${x[0]} ${Math.round(x[1])} %.`).join('')}`}>
    <defs><radialGradient id="an-luz"><stop offset=".55" stopColor="var(--tono)" stopOpacity="0" /><stop offset=".86" stopColor="var(--tono)" stopOpacity=".10" /><stop offset="1" stopColor="var(--tono)" stopOpacity="0" /></radialGradient></defs>
    <circle cx="500" cy="500" r="430" fill="url(#an-luz)" />
    <g className="an-dia"><path d={arc(478, 0.0001, A(h))} className="ido" /><path d={arc(478, A(h), Math.PI * 2 - .0001)} className="resta" />
      {Array.from({ length: 96 }, (_, i) => <path key={i} d={`M${xy(i % 4 ? 468 : 462, A(i / 4))}L${xy(472, A(i / 4))}`} className={i / 4 <= h ? 'ido' : 'resta'} />)}
      {[0, 6, 12, 18].map(k => { const [x, y] = P(446, A(k)); return <text key={k} x={x} y={y + 5} textAnchor="middle">{k || 24}</text> })}
      <g className="an-hora" style={{ transform: `rotate(${h * 15}deg)` }}><path d="M500 8L500 40" /><circle cx="500" cy="22" r="5" /></g>
      {day.map((x, i) => { const [a, b] = P(478, A(x.at.getHours() + x.at.getMinutes() / 60)); return <g key={i} className={`an-marca ${x.kind}`} tabIndex={0} aria-label={x.text} onPointerEnter={() => setTip(x)} onPointerLeave={() => setTip(null)} onFocus={() => setTip(x)} onBlur={() => setTip(null)}><circle cx={a} cy={b} r="16" className="toque" /><circle cx={a} cy={b} r="6" /></g> })}</g>
    <g className="an-giro"><circle cx="500" cy="500" r="424" pathLength="360" strokeDasharray="1 2" className="punteado" /><path d={arc(424, 0, .5)} /><path d={arc(424, 2.4, 2.6)} /><path d={arc(424, 4.2, 4.75)} /></g>
    {meters.map(([n, v, a, b]) => { const mid = (a + b) / 2, [x, y] = P(376 - 46 * Math.abs(Math.sin(mid * RAD)), mid * RAD), low = mid > 90 && mid < 270; return <g key={n} className={`an-med ${v > 88 ? 'alto' : ''}`}><path d={arc(400, a * RAD, b * RAD)} className="via" /><path d={arc(400, a * RAD, (a + Math.max(.6, (b - a) * Math.min(100, v) / 100)) * RAD)} className="val" /><text x={x} y={y + (low ? 10 : 2)} textAnchor="middle"><tspan>{Math.round(v)}</tspan><tspan dx="6" className="n">{n}</tspan></text></g> })}
    {tip && <text x="500" y="985" textAnchor="middle" className="an-tip">{tip.at.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}  {tip.text.slice(0, 60)}</text>}
  </svg>
}

/** La voz, dibujada con el espectro real de lo que suena: entra por el micrófono o sale por el altavoz. */
export function Onda({ on }: { on: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (!on) return
    const cv = ref.current!, c = cv.getContext('2d')!, v = new Float32Array(48); let raf = 0, T = 0
    const draw = () => {
      raf = requestAnimationFrame(draw); T += .016; const r = cv.getBoundingClientRect(), d = Math.min(2, devicePixelRatio || 1), W = Math.round(r.width * d), H = Math.round(r.height * d); if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H }
      c.clearRect(0, 0, W, H); c.strokeStyle = getComputedStyle(cv).color; c.lineCap = 'round'
      for (let i = 0; i < 48; i++) v[i] += (level.spectrum[i] - v[i]) * .35
      for (let k = 0; k < 3; k++) { c.globalAlpha = [.95, .4, .2][k]; c.lineWidth = [1.8, 1.2, 1][k] * d; c.beginPath()
        for (let i = 0; i <= 120; i++) { const u = i / 120, e = Math.sin(u * Math.PI) ** 2, b = Math.abs(u - .5) * 2 * 40, a = v[Math.floor(b)] ?? 0, y = H / 2 + Math.sin(u * (16 + k * 5) + T * (5 + k * 1.7)) * e * (H * .03 + a * H * .46) * (1 - k * .22); if (i) c.lineTo(u * W, y); else c.moveTo(u * W, y) } c.stroke() }
    }
    raf = requestAnimationFrame(draw); return () => cancelAnimationFrame(raf)
  }, [on])
  return <canvas ref={ref} className={`onda ${on ? 'on' : ''}`} aria-hidden />
}
