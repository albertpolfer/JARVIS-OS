/** La memoria vista como un cielo: cada punto es un recuerdo o una nota de MegaMind y cae cerca de los que hablan de lo mismo. Tamaño = importancia. Se gira arrastrando y se abre con un clic. */
import { useEffect, useRef } from 'react'
import { api, type Memory as Mem } from './store'

type P = { m: Mem; x: number; y: number; z: number; sx: number; sy: number; d: number; on: number; note: boolean }
/** Sin mapa de significados todavía: agrupados por tipo, en un sitio fijo para cada recuerdo. */
function guess(m: Mem, kinds: string[]) {
  let h = 7; for (const c of m.id) h = (h * 31 + c.charCodeAt(0)) >>> 0
  const r = (n: number) => ((h >>> n) % 997) / 997 - .5, a = kinds.indexOf(m.kind) / kinds.length * Math.PI * 2
  return [Math.cos(a) * .62 + r(0) * .5, r(7) * 1.1, Math.sin(a) * .62 + r(13) * .5]
}

/** Cada carpeta de MegaMind es una nube alrededor de los recuerdos, más ancha cuantas más notas tiene. */
function cloud(folders: [string, number][]) {
  const at = new Map(folders.map(([f, n], i) => { const y = folders.length > 1 ? 1 - 2 * (i + .5) / folders.length : 0, a = i * 2.39996, w = .35 + .8 * Math.sqrt(1 - y * y); return [f, { x: Math.cos(a) * w, y: y * .95, z: Math.sin(a) * w, r: Math.min(.52, .11 + Math.sqrt(n) * .055) }] as const }))
  return { at, put(m: Mem) { let h = 2166136261; for (const c of m.id) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0
    const u = (h % 1009) / 1009, v = ((h >>> 9) % 1013) / 1013, w = ((h >>> 18) % 1019) / 1019, c = at.get(m.kind)!, r = c.r * Math.cbrt(w), t = u * Math.PI * 2, k = 2 * v - 1, s = Math.sqrt(1 - k * k); return [c.x + r * s * Math.cos(t), c.y + r * k, c.z + r * s * Math.sin(t)] } }
}

export function Constelacion({ all, lit, web, onOpen }: { all: Mem[]; lit: Set<string> | null; web: [string, string][]; onOpen: (m: Mem) => void }) {
  const kickRef = useRef<() => void>(() => {}), cv = useRef<HTMLCanvasElement>(null), st = useRef({ lit, onOpen })
  st.current = { lit, onOpen }
  const key = all.map(m => m.id + m.updated).join() + web.length
  useEffect(() => {
    const c = cv.current!, g = c.getContext('2d')!, calm = matchMedia('(prefers-reduced-motion: reduce)').matches
    const isNote = (m: Mem) => m.source === 'megamind', kinds = [...new Set(all.filter(m => !isNote(m)).map(m => m.kind))], count = new Map<string, number>()
    for (const m of all) if (isNote(m)) count.set(m.kind, (count.get(m.kind) ?? 0) + 1)
    const sky = cloud([...count]), many = count.size > 0
    const ps: P[] = all.map(m => { const note = isNote(m), [x, y, z] = note ? sky.put(m) : guess(m, kinds); return { m, x, y, z, sx: 0, sy: 0, d: 0, on: 1, note } }), by = new Map(ps.map(p => [p.m.id, p]))
    const pair = (l: [string, string][]) => l.flatMap(([a, b]) => { const p = by.get(a), q = by.get(b); return p && q ? [[p, q] as [P, P]] : [] })
    let links = pair(web), alive = true, raf = 0, spin = .4, tilt = -.18, drift = calm ? 0 : .00006, last = 0, over: P | null = null, w = 0, h = 0, seen = true, drag: { x: number; y: number; moved: boolean } | null = null
    const goal = new Map<P, number[]>()
    void api<{ points: Record<string, number[]>; links: [string, string][] }>('/memory/map').then(r => {
      if (!alive) return
      for (const p of ps) if (r.points[p.m.id]) goal.set(p, r.points[p.m.id])
      links = [...pair(web), ...pair(r.links)]
      kick()
    }).catch(() => {})
    const dpr = Math.min(2, devicePixelRatio || 1)
    const fit = () => { w = c.clientWidth; h = c.clientHeight; c.width = w * dpr; c.height = h * dpr; kick() }
    const draw = (t: number) => {
      raf = 0
      if (!seen) return
      if (t - last < 30) { raf = requestAnimationFrame(draw); return }        // 30 por segundo sobran para un giro lento
      const dt = Math.min(60, t - last); last = t
      if (!drag && !over) spin += drift * dt
      const tone = getComputedStyle(c).getPropertyValue('--tono').trim() || '#6fbdff', cs = Math.cos(spin), sn = Math.sin(spin), ct = Math.cos(tilt), sT = Math.sin(tilt), R = many ? Math.min(w * .3, h * .54) : Math.min(w * .36, h * .62)
      let busy = false
      for (const p of ps) {
        const q = goal.get(p)
        if (q) { p.x += (q[0] - p.x) * .08; p.y += (q[1] - p.y) * .08; p.z += (q[2] - p.z) * .08; if (Math.abs(q[0] - p.x) > .004) busy = true }
        const on = !st.current.lit || st.current.lit.has(p.m.id) ? 1 : .12
        if (Math.abs(on - p.on) > .01) busy = true
        p.on += (on - p.on) * .16
        const x = p.x * cs - p.z * sn, z = p.x * sn + p.z * cs, y = p.y * ct - z * sT, z2 = p.y * sT + z * ct, k = 2.6 / (2.6 + z2)
        p.sx = w / 2 + x * R * k; p.sy = h / 2 + y * R * .6 * k; p.d = k
      }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h); g.strokeStyle = tone; g.lineWidth = 1
      for (const [a, b] of links) {
        const hot = over && (a === over || b === over)
        g.globalAlpha = Math.min(a.on, b.on) * (hot ? .9 : a.note ? over ? .04 : .1 : .34) * Math.min(1, a.d, b.d)
        g.beginPath(); g.moveTo(a.sx, a.sy); g.quadraticCurveTo((a.sx + b.sx) / 2 + (w / 2 - (a.sx + b.sx) / 2) * .08, (a.sy + b.sy) / 2 + (h / 2 - (a.sy + b.sy) / 2) * .08, b.sx, b.sy); g.stroke()
      }
      const near = over ? new Set(links.flatMap(([a, b]) => a === over ? [b] : b === over ? [a] : [])) : null
      const taken: [number, number, number, number][] = []
      for (const p of [...ps].sort((a, b) => a.d - b.d)) {
        const r = (p.note ? .9 + p.m.importance * .55 : 1.6 + p.m.importance * .75) * p.d * (p === over ? 1.5 : 1), glow = g.createRadialGradient(p.sx, p.sy, 0, p.sx, p.sy, r * 5)
        glow.addColorStop(0, tone); glow.addColorStop(1, 'transparent')
        g.globalAlpha = p.on * (p === over ? .7 : .28) * p.d; g.fillStyle = glow; g.fillRect(p.sx - r * 5, p.sy - r * 5, r * 10, r * 10)
        g.globalAlpha = p.on * Math.min(1, p.d); g.fillStyle = p.note ? tone : '#fff'; g.beginPath(); g.arc(p.sx, p.sy, r, 0, 7); g.fill()
      }
      if (many && !over && !st.current.lit) for (const [f, c0] of sky.at) {
        const x = c0.x * cs - c0.z * sn, z = c0.x * sn + c0.z * cs, y = (c0.y - c0.r * .9) * ct - z * sT, k = 2.6 / (2.6 + (c0.y * sT + z * ct))
        g.font = '500 15px "Saira Variable", sans-serif'; const tw = g.measureText(f).width, cx = Math.max(4, Math.min(w - tw - 4, w / 2 + x * R * k - tw / 2)), cy = Math.max(12, h / 2 + y * R * .6 * k - 10), box: [number, number, number, number] = [cx - 6, cy - 11, cx + tw + 6, cy + 11]
        if (taken.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue
        taken.push(box); g.globalAlpha = Math.max(.45, Math.min(1, k * .85)); g.fillStyle = '#eef7ff'; g.textBaseline = 'middle'; g.fillText(f, cx, cy)
      }
      // Los nombres: primero el que se señala y sus vecinos; luego los importantes, mientras no se pisen.
      g.textBaseline = 'middle'
      const rank = (p: P) => (p === over ? 100 : near?.has(p) ? 50 : 0) + p.m.importance + p.d + (p.note ? 0 : 8) + (st.current.lit?.has(p.m.id) ? 20 : 0)
      for (const p of [...ps].sort((a, b) => rank(b) - rank(a)).slice(0, 40)) {
        if (p.on < .5 || (over && p !== over && !near!.has(p)) || (!over && !st.current.lit && ps.length > 30 && (p.note ? p.m.importance < 5 : p.m.importance < 4 && ps.length - all.filter(isNote).length > 30))) continue
        g.font = `${p === over ? 500 : 400} ${p === over ? 15 : 13}px "Saira Variable", sans-serif`
        const text = p.m.title.length > 34 ? p.m.title.slice(0, 32) + '…' : p.m.title, tw = g.measureText(text).width, right = p.sx + 14 + tw < w, x = right ? p.sx + 12 : p.sx - 12 - tw
        const box: [number, number, number, number] = [x - 4, p.sy - 10, x + tw + 4, p.sy + 10]
        if (p !== over && taken.some(b => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue
        taken.push(box); g.globalAlpha = p.on * (p === over ? 1 : Math.min(.86, p.d * .8)); g.fillStyle = p === over ? '#fff' : '#c3d3e6'; g.fillText(text, x, p.sy)
      }
      g.globalAlpha = 1
      if (busy || drift || drag) raf = requestAnimationFrame(draw)
    }
    function kick() { if (!raf && alive) raf = requestAnimationFrame(draw) }
    kickRef.current = kick
    const pick = (e: PointerEvent) => { const b = c.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top; let best: P | null = null, d = 20; for (const p of ps) { const q = Math.hypot(p.sx - x, p.sy - y); if (p.on > .5 && q < d) { d = q; best = p } } return best }
    const move = (e: PointerEvent) => {
      if (drag) { const dx = e.clientX - drag.x, dy = e.clientY - drag.y; if (Math.hypot(dx, dy) > 4 || drag.moved) { drag.moved = true; spin -= dx * .006; tilt = Math.max(-.9, Math.min(.9, tilt - dy * .004)); drag.x = e.clientX; drag.y = e.clientY } }
      else { over = pick(e); c.style.cursor = over ? 'pointer' : 'grab' }
      kick()
    }
    const down = (e: PointerEvent) => { over = pick(e); drag = { x: e.clientX, y: e.clientY, moved: false }; c.setPointerCapture(e.pointerId); kick() }
    const up = () => { const d = drag; drag = null; if (d && !d.moved && over) st.current.onOpen(over.m) }
    const out = () => { over = null; kick() }
    c.addEventListener('pointermove', move); c.addEventListener('pointerdown', down); c.addEventListener('pointerup', up); c.addEventListener('pointerleave', out); c.addEventListener('pointercancel', () => { drag = null })
    const ro = new ResizeObserver(fit); ro.observe(c)
    const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) kick() }); io.observe(c)
    fit()
    return () => { alive = false; cancelAnimationFrame(raf); ro.disconnect(); io.disconnect() }
  }, [key])
  useEffect(() => { kickRef.current() }, [lit])
  return <canvas ref={cv} className="cielo" role="img" aria-label={`Mapa de ${all.length} recuerdos y notas. Los mismos están en la lista.`} />
}
