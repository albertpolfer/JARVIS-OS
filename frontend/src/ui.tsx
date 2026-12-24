import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { X } from 'lucide-react'
import type { TaskStatus } from './store'

export const STATUS: Record<TaskStatus, string> = { pending: 'Empezando', queued: 'En cola', paused: 'En pausa', planning: 'Pensando', awaiting_approval: 'Espera tu permiso', running: 'En marcha', completed: 'Hecho', failed: 'Ha fallado', cancelled: 'Cancelado' }
export const WHERE = { local: 'En tu PC', cloud: 'Con Claude' }

export function ago(iso: string | null | undefined) {
  if (!iso) return 'Nunca'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'Ahora'
  if (s < 3600) return `Hace ${Math.floor(s / 60)} min`
  const d = new Date(iso), t = d.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
  return d.toDateString() === new Date().toDateString() ? `Hoy, ${t}` : `${d.toLocaleDateString('es-ES', { day: 'numeric', month: 'short' })}, ${t}`
}
export function due(d: string | null) {
  if (!d) return null
  const [y, m, x] = d.split('-').map(Number), n = Math.round((new Date(y, m - 1, x).getTime() - new Date(new Date().toDateString()).getTime()) / 864e5)
  return { late: n < 0, soon: n <= 1, text: n < -1 ? `Hace ${-n} días` : n === -1 ? 'Ayer' : n === 0 ? 'Hoy' : n === 1 ? 'Mañana' : new Date(y, m - 1, x).toLocaleDateString('es-ES', n < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'short' }) }
}

export function Btn({ kind = 'line', className = '', ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: 'main' | 'line' | 'bare' | 'warn' }) {
  return <button type="button" {...p} className={`btn btn-${kind} ${className}`} />
}
export function Panel({ title, side, children, className = '' }: { title?: ReactNode; side?: ReactNode; children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}>{title && <header className="panel-h"><h2>{title}</h2>{side}</header>}{children}</section>
}
export const Empty = ({ children }: { children: ReactNode }) => <p className="empty">{children}</p>

export function Meter({ value, label, text }: { value: number; label: string; text?: string }) {
  return <div className="meter"><span>{label}</span><b>{text ?? `${Math.round(value)} %`}</b><i role="meter" aria-label={label} aria-valuenow={Math.round(value)} aria-valuemin={0} aria-valuemax={100}><em className={value > 90 ? 'hot' : ''} style={{ width: `${Math.min(100, value)}%` }} /></i></div>
}
export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
}
export function Switch({ on, onChange, label, hint, disabled }: { on: boolean; onChange: (v: boolean) => void; label: string; hint?: string; disabled?: boolean }) {
  return <button type="button" role="switch" aria-checked={on} disabled={disabled} className="switch" onClick={() => onChange(!on)}><span><b>{label}</b>{hint && <small>{hint}</small>}</span><i><em /></i></button>
}

export function Sheet({ open, title, onClose, children }: { open: boolean; title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null), back = useRef<Element | null>(null), close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    if (!open) return
    back.current = document.activeElement
    ref.current?.focus()
    const k = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close.current()
      if (e.key !== 'Tab' || !ref.current) return
      const f = [...ref.current.querySelectorAll<HTMLElement>('button:not(:disabled),input,select,textarea,a[href]')]
      if (!f.length) return
      if (e.shiftKey && (document.activeElement === f[0] || document.activeElement === ref.current)) { e.preventDefault(); f.at(-1)!.focus() }
      else if (!e.shiftKey && document.activeElement === f.at(-1)) { e.preventDefault(); f[0].focus() }
    }
    addEventListener('keydown', k)
    return () => { removeEventListener('keydown', k); (back.current as HTMLElement | null)?.focus?.() }
  }, [open])
  // Fuera de la sección que la abre: sus transiciones la encerrarían en su hueco en vez de cubrir la pantalla.
  const home = document.querySelector('.app'), body = <AnimatePresence>{open && <motion.div className="veil" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }} onMouseDown={e => e.target === e.currentTarget && onClose()}>
    <motion.div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className="sheet" initial={{ y: 24 }} animate={{ y: 0 }} exit={{ y: 24 }} transition={{ duration: 0.2 }}>
      <header className="panel-h"><h2>{title}</h2><Btn kind="bare" aria-label="Cerrar" onClick={onClose}><X size={20} /></Btn></header>{children}
    </motion.div></motion.div>}</AnimatePresence>
  return home ? createPortal(body, home) : body
}

/** Botón que pide una segunda pulsación antes de borrar. */
export function Danger({ children, onYes, ask = '¿Seguro?' }: { children: ReactNode; onYes: () => void; ask?: string }) {
  const [sure, set] = useState(false)
  useEffect(() => { if (sure) { const t = setTimeout(() => set(false), 3500); return () => clearTimeout(t) } }, [sure])
  return <Btn kind={sure ? 'warn' : 'bare'} onClick={() => sure ? (set(false), onYes()) : set(true)}>{sure ? ask : children}</Btn>
}

/** Separa las tablas de las demás líneas. */
function tables(b: string): (string | string[][])[] {
  const out: (string | string[][])[] = [], ls = b.split('\n'), row = (l: string) => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim())
  for (let i = 0; i < ls.length; i++) {
    if (!/^\s*\|/.test(ls[i]) || !/^\s*\|[\s:|-]+$/.test(ls[i + 1] ?? '')) { out.push(ls[i]); continue }
    const t = [row(ls[i++])]
    while (/^\s*\|/.test(ls[i + 1] ?? '')) t.push(row(ls[++i]))
    out.push(t)
  }
  return out
}

/** Markdown mínimo y seguro: nunca inserta HTML. */
export function Rich({ text, onNote }: { text: string; onNote?: (name: string) => void }) {
  const inline = (s: string): ReactNode[] => s.split(/(\[\[[^\]]+\]\]|\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s)]+)/g).map((p, i) => {
    if (p.startsWith('**')) return <b key={i}>{inline(p.slice(2, -2))}</b>
    if (p.startsWith('`') && p.length > 1) return <code key={i}>{p.slice(1, -1)}</code>
    const n = onNote && /^\[\[([^\]|#\\]+)[^\]|\\]*(?:\\?\|([^\]]+))?\]\]$/.exec(p)
    if (n) return <button type="button" className="nota-l" key={i} onClick={() => onNote(n[1].trim())}>{n[2] ?? n[1].split('/').at(-1)}</button>
    const m = /^\[([^\]]+)\]\((https?:[^\s)]+)\)$/.exec(p)
    if (m || /^https?:/.test(p)) return <a key={i} href={m ? m[2] : p} target="_blank" rel="noreferrer">{m ? m[1] : p.replace(/^https?:\/\/(www\.)?/, '').slice(0, 50)}</a>
    return p
  })
  return <div className="rich">{text.split(/(```[\s\S]*?```)/g).map((b, i) => b.startsWith('```')
    ? <pre key={i}>{b.slice(3, -3).replace(/^\w*\n/, '')}</pre>
    : tables(b).map((l, j) => typeof l !== 'string' ? <div className="tabla" key={i + '-' + j}><table><thead><tr>{l[0].map((c, k) => <th key={k}>{inline(c)}</th>)}</tr></thead><tbody>{l.slice(1).map((r, n) => <tr key={n}>{r.map((c, k) => <td key={k}>{inline(c)}</td>)}</tr>)}</tbody></table></div> : /^#{1,4} /.test(l) ? <h3 key={i + '-' + j}>{inline(l.replace(/^#+ /, ''))}</h3> : /^\s*[-*] /.test(l) ? <p key={i + '-' + j} className="li">{inline(l.replace(/^\s*[-*] /, ''))}</p> : l.trim() ? <p key={i + '-' + j}>{inline(l)}</p> : null))}</div>
}
