/** Actividad en directo: cada línea es un hecho que ha comunicado el backend. Nada se simula. */
import { useState } from 'react'
import { Check, ChevronDown, CircleAlert, Loader } from 'lucide-react'
import { BUSY, useStore, type FeedItem } from './store'

const KIND: Record<FeedItem['kind'], string> = { paso: 'Paso', herramienta: 'Herramienta', permiso: 'Permiso', voz: 'Voz', fin: 'Fin' }
const clock = (t: number) => new Date(t).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit', second: '2-digit' })

export function Activity({ task, max = 6, open: start = false, bare = false }: { task?: string | null; max?: number; open?: boolean; bare?: boolean }) {
  const feed = useStore(s => s.feed), tasks = useStore(s => s.tasks), pend = useStore(s => s.approvals), [open, setOpen] = useState(start)
  const rows = feed.filter(f => !task || f.task_id === task || !f.task_id).slice(-(open ? 40 : max))
  const busy = tasks.some(t => BUSY.includes(t.status) && (!task || t.id === task))
  if (!rows.length) return null
  return <div className="act" role="log" aria-label="Actividad de JARVIS">
    {!bare && <button type="button" className="act-h" aria-expanded={open} onClick={() => setOpen(!open)}><span>Actividad</span><ChevronDown size={15} style={{ transform: open ? 'rotate(180deg)' : 'none' }} aria-hidden /></button>}
    <ol>{rows.map((r, i) => {
      const last = i === rows.length - 1, wait = r.kind === 'permiso' && pend.some(a => a.task_id === r.task_id), run = last && busy && r.kind !== 'fin' && !wait
      return <li key={r.id} className={wait ? 'wait' : run ? 'run' : r.kind === 'fin' && /fallado/.test(r.text) ? 'bad' : 'done'}>
        <i aria-hidden>{wait ? <CircleAlert size={14} /> : run ? <Loader size={14} /> : <Check size={14} />}</i>
        <span>{r.text}{r.kind === 'herramienta' && r.ms != null ? <small> {r.ms} ms</small> : null}{open && <small> {KIND[r.kind]} · {clock(r.at)}</small>}</span></li>
    })}</ol></div>
}
