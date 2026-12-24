/** Lo que JARVIS dibuja para explicarse: gráficas, medidores, esquemas, líneas de tiempo y escenas animadas.
 *  Los datos llegan del modelo o de una herramienta (backend/jarvis/visual.py ya los ha revisado); aquí solo se pintan. */
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react'
import { Maximize2 } from 'lucide-react'
import type { Visual } from './store'
import { Btn, Sheet } from './ui'

const fmt = (v: number) => v.toLocaleString('es-ES', { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2 })
const withUnit = (v: number, u?: string) => `${fmt(v)}${u ? (u === '%' || /^[a-z€$]/i.test(u) ? ' ' : '') + u : ''}`
const tint = (i: number) => `var(--s${i % 6 + 1})`

/** Ancho real del hueco: las gráficas se dibujan a su medida, sin deformar letras ni trazos. */
function useWidth<T extends HTMLElement>(start = 420) {
  const ref = useRef<T>(null), [w, set] = useState(start)
  useEffect(() => { const e = ref.current; if (!e) return; const ro = new ResizeObserver(() => set(Math.max(180, e.clientWidth))); ro.observe(e); return () => ro.disconnect() }, [])
  return [ref, w] as const
}
/** Escala con números redondos. */
function ticks(lo: number, hi: number, n = 4) {
  if (lo === hi) { hi = lo + 1 } const raw = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].map(k => k * p).find(k => k >= raw)!, a = Math.floor(lo / s) * s, out: number[] = []
  for (let v = a; v < hi + s * .999; v += s) out.push(Number(v.toPrecision(12)))
  return out
}
const Legend = ({ names }: { names: string[] }) => names.length > 1 ? <ul className="g-ley">{names.map((n, i) => <li key={i}><i style={{ background: tint(i) }} />{n}</li>)}</ul> : null

function Lines({ v }: { v: Visual }) {
  const [ref, W] = useWidth<HTMLDivElement>(), id = useId(), [at, setAt] = useState<number | null>(null)
  const S = v.series ?? [], X = v.x ?? [], n = Math.max(...S.map(s => s.values.length), X.length), all = S.flatMap(s => s.values.filter(y => y != null)), fill = v.type === 'area'
  const T = ticks(fill ? Math.min(0, ...all) : Math.min(...all), Math.max(...all)), lo = T[0], hi = T.at(-1)!, H = Math.min(250, Math.max(150, W * .5)), L = 12 + Math.max(...T.map(t => fmt(t).length)) * 7.2, R = 14, top = 10, bot = 24
  const x = (i: number) => L + (n < 2 ? .5 : i / (n - 1)) * (W - L - R), y = (q: number) => top + (1 - (q - lo) / (hi - lo)) * (H - top - bot)
  const path = (a: (number | null)[]) => a.map((q, i) => q == null ? '' : `${i && a[i - 1] != null ? 'L' : 'M'}${x(i).toFixed(1)} ${y(q).toFixed(1)}`).join('')
  const step = Math.max(1, Math.ceil(n / Math.max(2, Math.floor((W - L) / (12 + 7 * Math.max(...X.map(s => s.length), 1))))))
  return <div ref={ref} className="g-caja" onPointerLeave={() => setAt(null)} onPointerMove={e => { const b = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(n - 1, Math.round((e.clientX - b.left - L) / (W - L - R) * (n - 1))))) }}>
    <svg width={W} height={H} role="img" aria-label={v.title ?? 'Gráfica'}>
      <defs>{S.map((_, i) => <linearGradient key={i} id={`${id}${i}`} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={tint(i)} stopOpacity=".38" /><stop offset="1" stopColor={tint(i)} stopOpacity="0" /></linearGradient>)}<clipPath id={`${id}c`}><rect className="g-abre" x="0" y="0" width={W} height={H} /></clipPath></defs>
      {T.map(t => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} className="g-red" /><text x={L - 7} y={y(t) + 4} textAnchor="end" className="g-eje">{fmt(t)}</text></g>)}
      {X.map((s, i) => (n - 1 - i) % step ? null : <text key={i} x={Math.min(W - s.length * 3.5 - 1, Math.max(s.length * 3.5 + 1, x(i)))} y={H - 6} textAnchor="middle" className="g-eje">{s}</text>)}
      <g clipPath={`url(#${id}c)`}>{fill && S.length < 3 && S.map((s, i) => <path key={i} d={`${path(s.values)}L${x(s.values.length - 1)} ${y(Math.max(lo, 0))}L${x(0)} ${y(Math.max(lo, 0))}Z`} fill={`url(#${id}${i})`} />)}
        {S.map((s, i) => <path key={i} d={path(s.values)} className="g-linea" stroke={tint(i)} />)}</g>
      {S.map((s, i) => { const l = s.values.length - 1; return s.values[l] == null ? null : <circle key={i} cx={x(l)} cy={y(s.values[l]!)} r="4" fill={tint(i)} className="g-punta" /> })}
      {at != null && <g><line x1={x(at)} x2={x(at)} y1={top} y2={H - bot} className="g-cruz" />{S.map((s, i) => s.values[at] == null ? null : <circle key={i} cx={x(at)} cy={y(s.values[at]!)} r="5" fill={tint(i)} className="g-aro" />)}</g>}
    </svg>
    {at != null && <div className="g-pista" style={x(at) > W / 2 ? { right: W - x(at) + 12 } : { left: x(at) + 12 }}><small>{X[at] ?? at + 1}</small>{S.map((s, i) => s.values[at] == null ? null : <span key={i}><i style={{ background: tint(i) }} />{S.length > 1 && s.name}<b>{withUnit(s.values[at]!, v.unit)}</b></span>)}</div>}
    <Legend names={S.map(s => s.name ?? '')} /></div>
}

function Bars({ v }: { v: Visual }) {
  const I = v.items ?? [], max = v.max || Math.max(...I.map(i => Math.abs(i.value ?? 0)), 1e-9)
  return <div className="g-barras">{I.map((i, n) => <div key={n} title={i.detail || undefined}><span>{i.label}</span><i><em style={{ width: `${i.value ? Math.max(.8, Math.min(100, Math.abs(i.value) / max * 100)) : 0}%`, animationDelay: `${Math.min(n, 12) * 45}ms` }} className={(i.value ?? 0) < 0 ? 'menos' : ''} /></i><b>{withUnit(i.value ?? 0, v.unit)}</b></div>)}</div>
}

const polar = (r: number, a: number) => [100 + r * Math.sin(a), 100 - r * Math.cos(a)].map(q => q.toFixed(2)).join(' ')
const arc = (r: number, a: number, b: number) => `M${polar(r, a)}A${r} ${r} 0 ${b - a > Math.PI ? 1 : 0} 1 ${polar(r, b)}`
function Donut({ v }: { v: Visual }) {
  const I = (v.items ?? []).filter(i => (i.value ?? 0) > 0), big = I.slice(0, I.length > 6 ? 5 : 6), rest = I.slice(big.length), all = rest.length ? [...big, { label: 'Otros', value: rest.reduce((a, i) => a + i.value!, 0) }] : big, sum = all.reduce((a, i) => a + i.value!, 0) || 1
  const [on, setOn] = useState<number | null>(null)
  let a = 0
  return <div className="g-donut"><svg viewBox="0 0 200 200" role="img" aria-label={v.title ?? 'Reparto'}>{all.map((i, n) => { const from = a, to = a += i.value! / sum * Math.PI * 2, gap = all.length > 1 ? .018 : 0; return <path key={n} d={arc(80, from + gap, Math.max(from + gap + .004, Math.min(to - gap, from + Math.PI * 2 - .001)))} stroke={tint(n)} pathLength={1} className="g-gajo" style={{ animationDelay: `${n * 80}ms`, opacity: on != null && on !== n ? .3 : 1 }} onPointerEnter={() => setOn(n)} onPointerLeave={() => setOn(null)} /> })}
    <text x="100" y="98" textAnchor="middle" className="g-num">{on == null ? withUnit(sum, v.unit === '%' ? '%' : '') : `${fmt(all[on].value! / sum * 100)} %`}</text><text x="100" y="120" textAnchor="middle" className="g-eje">{on == null ? (v.unit && v.unit !== '%' ? v.unit : 'Total') : all[on].label.slice(0, 22)}</text></svg>
    <ul className="g-ley alta">{all.map((i, n) => <li key={n} onPointerEnter={() => setOn(n)} onPointerLeave={() => setOn(null)}><i style={{ background: tint(n) }} /><span>{i.label}</span><b>{withUnit(i.value!, v.unit)}</b></li>)}</ul></div>
}

/** Un número que sube hasta su sitio. */
function Count({ to, unit }: { to: number; unit?: string }) {
  const [v, set] = useState(matchMedia('(prefers-reduced-motion: reduce)').matches ? to : 0)
  useEffect(() => { let raf = 0; const t0 = performance.now(), f = (t: number) => { const k = Math.min(1, (t - t0) / 900); set(to * (1 - (1 - k) ** 4)); if (k < 1) raf = requestAnimationFrame(f) }; raf = requestAnimationFrame(f); const end = setTimeout(() => set(to), 1000); return () => { cancelAnimationFrame(raf); clearTimeout(end) } }, [to])
  return <>{fmt(Number.isInteger(to) ? Math.round(v) : v)}{unit && <small>{unit}</small>}</>
}
function Gauge({ v }: { v: Visual }) {
  const lo = v.min ?? 0, hi = v.max ?? 100, k = Math.max(0, Math.min(1, ((v.value ?? 0) - lo) / (hi - lo || 1))), A = -2.2, B = 2.2
  return <div className="g-medidor"><svg viewBox="0 0 200 172" role="img" aria-label={`${v.title ?? ''} ${withUnit(v.value ?? 0, v.unit)}`}><path d={arc(82, A, B)} className="g-via" />{Array.from({ length: 41 }, (_, i) => { const a = A + (B - A) * i / 40; return <path key={i} d={`M${polar(68, a)}L${polar(i % 10 ? 65 : 61, a)}`} className="g-marca" /> })}<path d={arc(82, A, A + (B - A) * Math.max(.004, k))} pathLength={1} className="g-valor" /></svg><div><strong><Count to={v.value ?? 0} unit={v.unit} /></strong>{v.note && <span>{v.note}</span>}</div><small>{fmt(lo)}</small><small>{fmt(hi)}</small></div>
}
function Numbers({ v }: { v: Visual }) {
  const I = v.items?.length ? v.items : [{ label: v.note ?? '', value: v.value }]
  return <div className="g-cifras">{I.map((i, n) => <div key={n} style={{ animationDelay: `${n * 90}ms` }}><strong>{typeof i.value === 'number' ? <Count to={i.value} unit={v.unit} /> : i.detail}</strong><span>{i.label}</span>{typeof i.value === 'number' && i.detail && <small>{i.detail}</small>}</div>)}</div>
}

const Timeline = ({ v }: { v: Visual }) => <ol className="g-tiempo">{v.items?.map((i, n) => <li key={n} style={{ animationDelay: `${n * 110}ms` }}>{i.when && <time>{i.when}</time>}<b>{i.label}</b>{i.detail && <p>{i.detail}</p>}</li>)}</ol>
const Steps = ({ v }: { v: Visual }) => <ol className="g-pasos">{v.items?.map((i, n) => <li key={n} style={{ animationDelay: `${n * 110}ms` }}><b>{i.label}</b>{i.detail && <p>{i.detail}</p>}</li>)}</ol>
const Compare = ({ v }: { v: Visual }) => <div className="g-frente">{v.items?.map((i, n) => <section key={n} style={{ animationDelay: `${n * 120}ms`, ['--c' as string]: tint(n) }}><h4>{i.label}</h4>{i.detail && <p>{i.detail}</p>}<ul>{i.pros?.map((p, k) => <li key={'p' + k} className="si">{p}</li>)}{i.cons?.map((p, k) => <li key={'c' + k} className="no">{p}</li>)}</ul></section>)}</div>

/** Esquema de piezas conectadas: se coloca solo, por niveles, y por cada unión circula lo que va de una a otra. */
function Flow({ v }: { v: Visual }) {
  const [ref, W] = useWidth<HTMLDivElement>(), id = useId(), N = v.nodes ?? [], E = (v.links ?? []).filter(l => N.some(n => n.id === l.from) && N.some(n => n.id === l.to))
  const { at, H, bw, bh, down } = useMemo(() => {
    // Una unión que vuelve atrás (a una pieza nombrada antes) no empuja a nadie de nivel: así un ciclo también se dibuja.
    const lv = new Map(N.map(n => [n.id, 0])), ix = new Map(N.map((n, i) => [n.id, i])), ahead = E.filter(l => ix.get(l.to)! > ix.get(l.from)!)
    for (const n of N) for (const l of ahead) if (l.from === n.id) lv.set(l.to, Math.max(lv.get(l.to)!, lv.get(n.id)! + 1))
    const rows: string[][] = []; N.forEach(n => { (rows[lv.get(n.id)!] ??= []).push(n.id) }); const lines = rows.filter(Boolean), wide = Math.max(...lines.map(r => r.length)), down = W < lines.length * 150, bh = 58
    const at = new Map<string, [number, number]>()
    if (down) { const bw = Math.min(230, (W - 12 * (wide - 1)) / wide); lines.forEach((r, i) => r.forEach((q, j) => at.set(q, [(W - (r.length * bw + (r.length - 1) * 12)) / 2 + j * (bw + 12) + bw / 2, 34 + i * 100]))); return { at, H: lines.length * 100 - 32, bw, bh, down } }
    const cw = W / lines.length, bw = Math.min(190, cw - 46), H = Math.max(110, wide * 84); lines.forEach((r, i) => r.forEach((q, j) => at.set(q, [cw * (i + .5), H * (j + .5) / r.length]))); return { at, H, bw, bh, down }
  }, [N, E, W])
  return <div ref={ref} className="g-flujo" style={{ height: H }}><svg width={W} height={H} aria-hidden><defs><marker id={`${id}f`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0.8L7 4L0 7.2" fill="none" stroke="var(--tono)" strokeWidth="1.3" /></marker></defs>
    {E.map((l, i) => { const [a, b] = at.get(l.from)!, [c, d] = at.get(l.to)!, back = down ? d <= b : c <= a, side = Math.sign(c - a), p = down && Math.abs(b - d) < 1 && side ? `M${a + side * bw / 2} ${b}L${c - side * (bw / 2 + 3)} ${d}` : down ? back ? `M${a + bw / 2} ${b}C${a + bw / 2 + 50} ${b} ${c + bw / 2 + 50} ${d} ${c + bw / 2} ${d}` : `M${a} ${b + bh / 2}C${a} ${(b + d) / 2} ${c} ${(b + d) / 2} ${c} ${d - bh / 2 - 3}`
      : back ? `M${a} ${b + bh / 2}C${a} ${b + bh + 26} ${c} ${d + bh + 26} ${c} ${d + bh / 2 + 3}` : `M${a + bw / 2} ${b}C${(a + c) / 2} ${b} ${(a + c) / 2} ${d} ${c - bw / 2 - 3} ${d}`
      return <g key={i}><path d={p} className="g-cable" markerEnd={`url(#${id}f)`} /><circle r="2.6" className="g-pulso"><animateMotion dur={`${2.2 + i % 3 * .5}s`} begin={`${i * .35}s`} repeatCount="indefinite" path={p} /></circle>{l.label && <text x={(a + c) / 2} y={(b + d) / 2 - (down ? 0 : 7)} textAnchor="middle" className="g-eje g-sobre">{l.label}</text>}</g> })}</svg>
    {N.map((n, i) => { const [a, b] = at.get(n.id)!; return <div key={n.id} className="g-nodo" style={{ left: a - bw / 2, top: b - bh / 2, width: bw, height: bh, animationDelay: `${i * 90}ms` }} title={n.detail}><b>{n.label}</b>{n.detail && <small>{n.detail}</small>}</div> })}</div>
}

/** Una escena dibujada por el modelo en SVG. Vive en un marco aislado: sin scripts, sin red y sin acceso a la página. */
function Scene({ v }: { v: Visual }) {
  const doc = `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:"><style>:root{color-scheme:dark}html,body{margin:0;height:100%;background:transparent;overflow:hidden}svg{width:100%;height:100%;display:block;font-family:Saira,"Segoe UI",system-ui,sans-serif}</style>${v.svg ?? ''}`
  const box = /viewBox=["']\s*[\d.-]+[\s,]+[\d.-]+[\s,]+([\d.]+)[\s,]+([\d.]+)/.exec(v.svg ?? '')
  return <iframe className="g-escena" sandbox="" srcDoc={doc} title={v.title ?? 'Animación'} style={{ aspectRatio: box ? `${box[1]} / ${box[2]}` : '16 / 9' }} />
}
const Table = ({ v }: { v: Visual }) => <div className="scroll"><table><thead><tr>{v.columns?.map((c, i) => <th key={i}>{c}</th>)}</tr></thead><tbody>{v.rows!.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></div>

function draw(v: Visual): ReactNode {
  switch (v.type) {
    case 'table': return v.rows?.length ? <Table v={v} /> : null
    case 'bars': return v.items?.length ? <Bars v={v} /> : null
    case 'steps': return v.items?.length ? <Steps v={v} /> : null
    case 'timeline': return v.items?.length ? <Timeline v={v} /> : null
    case 'compare': return v.items?.length ? <Compare v={v} /> : null
    case 'number': return <Numbers v={v} />
    case 'gauge': return <Gauge v={v} />
    case 'donut': return v.items?.length ? <Donut v={v} /> : null
    case 'line': case 'area': return v.series?.some(s => s.values.length) ? <Lines v={v} /> : null
    case 'flow': return v.nodes?.length ? <Flow v={v} /> : null
    case 'scene': return v.svg ? <Scene v={v} /> : null
    default: return null
  }
}
export function Show({ v }: { v: Visual | null }) {
  const [big, setBig] = useState(false), body = v && draw(v)
  if (!v || !body) return null
  return <figure className={`g gt-${v.type}`}><figcaption>{v.title && <h3>{v.title}</h3>}{v.type !== 'steps' && v.type !== 'number' && <Btn kind="bare" className="g-mas" aria-label="Ampliar" title="Ampliar" onClick={() => setBig(true)}><Maximize2 size={14} /></Btn>}</figcaption>{body}{v.note && v.type !== 'gauge' && v.type !== 'number' && <p className="g-nota">{v.note}</p>}
    <Sheet open={big} title={v.title ?? 'Detalle'} onClose={() => setBig(false)}><div className="g g-grande">{draw(v)}</div></Sheet></figure>
}
/** Curva mínima para acompañar a una cifra. */
export function Spark({ values, max = 100 }: { values: number[]; max?: number }) {
  if (values.length < 2) return <svg className="spark" aria-hidden />
  const p = values.map((v, i) => `${i ? 'L' : 'M'}${(i / (values.length - 1) * 100).toFixed(1)} ${(23 - Math.min(1, v / max) * 21).toFixed(1)}`).join('')
  return <svg className="spark" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden><path d={`${p}L100 24L0 24Z`} className="bajo" /><path d={p} /></svg>
}
