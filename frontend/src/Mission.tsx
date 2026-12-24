/** Mission Control: módulos holográficos independientes. Aparecen cuando son relevantes, se pueden mover, plegar y fijar.
 *  Todo lo que enseñan sale del estado real del backend; si no hay datos, lo dicen. */
import { useMemo, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ArrowLeft, ArrowRight, ChevronDown, Pin } from 'lucide-react'
import { Activity } from './Activity'
import { Jobs, jobsOf } from './Jobs'
import { Permit } from './Home'
import { LABEL, moodOf } from './mood'
import { Face } from './face/Face'
import { act, api, BUSY, useStore } from './store'
import { ago, Btn, Meter, STATUS } from './ui'
import { useVoice } from './voice'

const KEY = 'jarvis.mision'
type Id = 'command' | 'activity' | 'automation' | 'comms' | 'browser' | 'system' | 'memory'
const ALL: Id[] = ['command', 'activity', 'automation', 'comms', 'browser', 'system', 'memory']
const TITLE: Record<Id, string> = { command: 'Command Center', activity: 'Actividad en directo', automation: 'Automation Center', comms: 'Communications', browser: 'Browser Control', system: 'System Control', memory: 'Memory' }
const COMMS = /gmail|outlook|teams|agenda|correo|calendar|drive|sharepoint/i
const prefs = (): { order: Id[]; pinned: Id[]; folded: Id[] } => { try { const p = JSON.parse(localStorage.getItem(KEY) || ''); return { order: [...p.order.filter((x: Id) => ALL.includes(x)), ...ALL.filter(x => !p.order.includes(x))], pinned: p.pinned ?? [], folded: p.folded ?? [] } } catch { return { order: ALL, pinned: [], folded: [] } } }

function Module({ id, side, children, wide, first, last, folded, pinned, onMove, onFold, onPin }: {
  id: Id; side?: ReactNode; children: ReactNode; wide?: boolean; first: boolean; last: boolean; folded: boolean; pinned: boolean; onMove: (d: -1 | 1) => void; onFold: () => void; onPin: () => void
}) {
  return <motion.section layout="position" className={`holo ${wide ? 'wide' : ''}`} initial={{ opacity: 0, y: 14, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.96 }} transition={{ type: 'spring', stiffness: 260, damping: 28 }} aria-label={TITLE[id]}>
    <header><h2>{TITLE[id]}</h2>{side}
      <Btn kind="bare" aria-label={`Mover ${TITLE[id]} antes`} disabled={first} onClick={() => onMove(-1)}><ArrowLeft size={15} /></Btn>
      <Btn kind="bare" aria-label={`Mover ${TITLE[id]} después`} disabled={last} onClick={() => onMove(1)}><ArrowRight size={15} /></Btn>
      <Btn kind="bare" aria-pressed={pinned} aria-label={`${pinned ? 'Soltar' : 'Fijar'} ${TITLE[id]}`} className={pinned ? 'pinned' : ''} onClick={onPin}><Pin size={15} /></Btn>
      <Btn kind="bare" aria-expanded={!folded} aria-label={`${folded ? 'Desplegar' : 'Plegar'} ${TITLE[id]}`} onClick={onFold}><ChevronDown size={16} style={{ transform: folded ? 'rotate(-90deg)' : 'none' }} /></Btn></header>
    {!folded && <div className="holo-b">{children}</div>}
  </motion.section>
}

export function Mission() {
  const s = useStore(x => x), v = useVoice(), [p, setP] = useState(prefs), [more, setMore] = useState(false)
  const save = (n: typeof p) => { setP(n); try { localStorage.setItem(KEY, JSON.stringify(n)) } catch { /* sin espacio */ } }
  const mood = moodOf(s, v), busy = s.tasks.filter(t => BUSY.includes(t.status)), m = s.metrics
  const comms = useMemo(() => s.feed.filter(f => COMMS.test(f.text) || COMMS.test(f.kind === 'herramienta' ? f.text : '')).slice(-6).reverse(), [s.feed])
  const web = useMemo(() => s.feed.filter(f => /^browser\.|navegador|^WebSearch|buscando en internet|leyendo una página/i.test(f.text)).slice(-8).reverse(), [s.feed])
  const unread = s.notifications.filter(n => !n.read)
  const relevant: Record<Id, boolean> = {
    command: true, activity: s.feed.length > 0 || busy.length > 0, automation: busy.length > 0 || s.approvals.length > 0 || s.schedules.length > 0, comms: comms.length > 0 || unread.length > 0,
    browser: web.length > 0, system: true, memory: true,
  }
  const shown = p.order.filter(id => relevant[id] || p.pinned.includes(id)), hidden = p.order.filter(id => !shown.includes(id))
  const move = (id: Id, d: -1 | 1) => { const nb = shown[shown.indexOf(id) + d]; if (!nb) return; const o = [...p.order], i = o.indexOf(id), j = o.indexOf(nb); [o[i], o[j]] = [o[j], o[i]]; save({ ...p, order: o }) }
  const toggle = (k: 'pinned' | 'folded', id: Id) => save({ ...p, [k]: p[k].includes(id) ? p[k].filter(x => x !== id) : [...p[k], id] })
  const body = (id: Id): { node: ReactNode; side?: ReactNode; wide?: boolean } => {
    switch (id) {
      case 'command': return { wide: true, node: <div className="cmd">
        <div className="cmd-core"><Face mood={mood} /><b aria-live="polite">{LABEL[mood]}</b></div>
        <dl>
          <div><dt>Encargos en marcha</dt><dd>{busy.length}</dd></div><div><dt>Permisos pendientes</dt><dd className={s.approvals.length ? 'hot' : ''}>{s.approvals.length}</dd></div>
          <div><dt>Avisos sin leer</dt><dd>{unread.length}</dd></div><div><dt>Dispositivos conectados</dt><dd>{s.devices.filter(d => d.online).length}</dd></div></dl>
        <ul className="apps" aria-label="Conectado">{[
          [s.claude?.text ?? 'Comprobando Claude', !!s.claude?.ready], [s.node ? `${s.node.name} · ${s.node.os}` : 'Tu PC', s.link === 'online'],
          ['Oído', !!s.voice?.stt], ['Voz', !!s.voice?.tts], ['Escucha de «Jarvis»', !!s.voice && s.voice.state !== 'off'], ['MegaMind', !!s.vault?.at && s.vault.ok]].map(([t, ok]) => <li key={String(t)} className={ok ? 'ok' : ''}>{t}</li>)}</ul>
      </div> }
      case 'activity': return { node: <><Activity open bare max={20} />{!s.feed.length && <p className="empty">Cuando pida algo, aquí verás cada paso que dé de verdad.</p>}</> }
      case 'automation': return { side: <a className="tag go" href="#centro">Abrir</a>, node: <>
        {s.approvals.map(a => <Permit key={a.id} a={a} />)}
        <Jobs onOpen={() => { location.hash = 'centro' }} />
        {busy.filter(t => t.status !== 'awaiting_approval' && !jobsOf(s).some(([j]) => j.task_id === t.id)).map(t => <div className="job" key={t.id}><span><b>{t.title}</b><small>{s.drafts[t.id]?.doing ?? s.logs[t.id]?.at(-1)?.text ?? STATUS[t.status]}</small></span><i className="bar" aria-hidden /><Btn kind="bare" onClick={() => act(api(`/tasks/${t.id}/cancel`, 'POST'))}>Parar</Btn></div>)}
        {!busy.length && !s.approvals.length && <p className="empty">Nada en marcha ahora mismo.</p>}
        {s.schedules.filter(x => x.enabled).slice(0, 3).map(x => <div className="job dim" key={x.id}><span><b>{x.title}</b><small>{x.cron ?? x.run_at ?? ''}</small></span></div>)}
        {s.tasks.filter(t => !BUSY.includes(t.status)).slice(0, 4).map(t => <div className="job dim" key={t.id}><span><b>{t.title}</b><small>{STATUS[t.status]} · {ago(t.finished)}</small></span></div>)}</> }
      case 'comms': return { side: <a className="tag go" href="#centro">Avisos</a>, node: <>
        {unread.slice(0, 4).map(n => <div className="job" key={n.id}><span><b>{n.title}</b><small>{n.body}</small></span><small>{ago(n.created)}</small></div>)}
        {comms.map(f => <div className="job dim" key={f.id}><span><b>{f.text}</b></span></div>)}
        {!unread.length && !comms.length && <p className="empty">Sin avisos ni consultas de correo o Teams recientes.</p>}</> }
      case 'browser': return { node: <>{web.map(f => <div className="job dim" key={f.id}><span><b>{f.text}</b><small>{new Date(f.at).toLocaleTimeString('es-ES')}{f.ms != null ? ` · ${f.ms} ms` : ''}</small></span></div>)}
        {!web.length && <p className="empty">JARVIS no ha usado el navegador en esta sesión.</p>}</> }
      case 'system': return { side: <a className="tag go" href="#sistemas">Abrir</a>, node: m ? <>
        <Meter label="CPU" value={m.cpu} /><Meter label="RAM" value={m.ram} text={`${Math.round(m.ram_used / 1e9 * 10) / 10} de ${Math.round(m.ram_total / 1e9)} GB`} />{m.gpu && <Meter label="GPU" value={m.gpu.pct} text={`${Math.round(m.gpu.pct)} %${m.gpu.temp ? `, ${m.gpu.temp} °C` : ''}`} />}<Meter label="Disco" value={m.disk} />
        {m.battery != null && <Meter label={m.plugged ? 'Batería (cargando)' : 'Batería'} value={m.battery} />}</> : <p className="empty">Aún no hay datos del PC.</p> }
      case 'memory': return { side: <a className="tag go" href="#memoria">Abrir</a>, node: <>
        <small>Conversación activa</small><p>{s.conversations.find(c => c.id === s.current)?.title ?? 'Conversación nueva'}</p>
        <small>Pendiente</small>{s.todos.filter(t => !t.done).slice(0, 4).map(t => <div className="job dim" key={t.id}><span><b>{t.title}</b><small>{t.due ?? ''}</small></span></div>)}
        {!s.todos.some(t => !t.done) && <p className="empty">Nada pendiente.</p>}
        <small>Últimas conversaciones</small>{s.conversations.slice(0, 3).map(c => <div className="job dim" key={c.id}><span><b>{c.title}</b><small>{ago(c.updated)}</small></span></div>)}</> }
    }
  }
  return <div className="mission">
    <header className="mission-h"><h1>Mission Control</h1><Btn kind="bare" aria-expanded={more} onClick={() => setMore(!more)}>{hidden.length ? `${hidden.length} ${hidden.length === 1 ? 'módulo' : 'módulos'} en reposo` : 'Todos los módulos activos'}</Btn></header>
    <AnimatePresence initial={false}>{more && hidden.length > 0 && <motion.div className="chips" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
      {hidden.map(id => <Btn key={id} onClick={() => toggle('pinned', id)}>{TITLE[id]}</Btn>)}</motion.div>}</AnimatePresence>
    <div className="holo-grid"><AnimatePresence>{shown.map((id, i) => { const b = body(id); return <Module key={id} id={id} side={b.side} wide={b.wide} first={i === 0} last={i === shown.length - 1} folded={p.folded.includes(id)} pinned={p.pinned.includes(id)}
      onMove={d => move(id, d)} onFold={() => toggle('folded', id)} onPin={() => toggle('pinned', id)}>{b.node}</Module> })}</AnimatePresence></div>
  </div>
}
