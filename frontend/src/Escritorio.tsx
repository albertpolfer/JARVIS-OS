/** Escritorio: JARVIS expandido en widgets flotantes. Cada widget enseña datos reales del backend o dice que no los tiene.
 *  Se pueden arrastrar (la posición se guarda en este dispositivo). Outlook solo se consulta al pulsar Actualizar. */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { motion } from 'framer-motion'
import { AudioLines, CalendarClock, CornerDownLeft, PhoneOff, Folder, Mail, MessageSquare, Music2, RefreshCw, RotateCcw, Globe, AppWindow } from 'lucide-react'
import { Activity } from './Activity'
import { Jobs, jobsOf } from './Jobs'
import { Permit } from './Home'
import { LABEL, moodOf } from './mood'
import { Face } from './face/Face'
import { act, api, ask, BUSY, get, toast, useStore } from './store'
import { ago, Btn, STATUS } from './ui'
import { hush, speak, start, stop, unlock, useVoice } from './voice'

const POS = 'jarvis.escritorio', MAIL = 'jarvis.agenda', TITLE = 'Resumen de Outlook'
type Pos = Record<string, { x: number; y: number }>
interface Agenda { at: number; sin_leer: number | null; correos: { de: string; asunto: string }[]; reuniones_hoy: { hora: string; titulo: string }[]; teams_sin_leer: number | null }
const load = <T,>(k: string, d: T): T => { try { return JSON.parse(localStorage.getItem(k) || '') as T } catch { return d } }
const save = (k: string, v: unknown) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* sin espacio */ } }
const APPS = [['chrome', 'Chrome', Globe], ['outlook', 'Outlook', Mail], ['teams', 'Teams', MessageSquare], ['spotify', 'Spotify', Music2], ['explorador', 'Archivos', Folder], ['edge', 'Edge', AppWindow]] as const

function Widget({ id, title, side, pos, onPos, className = '', children }: { id: string; title: string; side?: ReactNode; pos: Pos; onPos: (id: string, x: number, y: number) => void; className?: string; children: ReactNode }) {
  const p = pos[id] ?? { x: 0, y: 0 }
  return <motion.section className={`wid ${className}`} aria-label={title} drag dragMomentum={false} dragElastic={0.04} animate={{ x: p.x, y: p.y }} whileDrag={{ scale: 1.02, zIndex: 5 }} transition={{ type: 'spring', stiffness: 300, damping: 30 }}
    onDragEnd={(_, i) => onPos(id, p.x + i.offset.x, p.y + i.offset.y)} initial={{ opacity: 0, y: 12 }}>
    <div className="bob" style={{ animationDelay: `${-(id.length * 1.7)}s` }}><header><h2>{title}</h2>{side}</header><div className="holo-b">{children}</div></div></motion.section>
}

function Ring({ label, value }: { label: string; value: number }) {
  const r = 26, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, value))
  return <div className="dial" role="img" aria-label={`${label} ${Math.round(v)} %`}><svg viewBox="0 0 64 64" aria-hidden><circle cx="32" cy="32" r={r} /><circle cx="32" cy="32" r={r} className="v" strokeDasharray={`${c * v / 100} ${c}`} transform="rotate(-90 32 32)" /></svg><b>{Math.round(v)}%</b><small>{label}</small></div>
}

export function Escritorio() {
  const s = useStore(x => x), v = useVoice(), [pos, setPos] = useState<Pos>(() => load(POS, {})), [ag, setAg] = useState<Agenda | null>(() => load(MAIL, null)), [now, setNow] = useState(new Date()), [text, setText] = useState('')
  const seen = useRef<string | null>(null), wait = useRef<string | null>(null)
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 15000); return () => clearInterval(t) }, [])
  const task = s.tasks.find(t => t.title === TITLE), loading = !!task && BUSY.includes(task.status)
  useEffect(() => {   // Cuando termina la consulta a Outlook, se guarda lo que respondió. Si no es un JSON válido, no se inventa nada.
    if (!task || task.status !== 'completed' || seen.current === task.id || !task.result) return
    seen.current = task.id
    try {
      const j = JSON.parse(/\{[\s\S]*\}/.exec(task.result)![0])
      const n: Agenda = { at: Date.now(), sin_leer: j.sin_leer ?? null, correos: Array.isArray(j.correos) ? j.correos.slice(0, 5) : [], reuniones_hoy: Array.isArray(j.reuniones_hoy) ? j.reuniones_hoy : [], teams_sin_leer: j.teams_sin_leer ?? null }
      setAg(n); save(MAIL, n)
    } catch { toast('No he podido leer Outlook ahora mismo.') }
  }, [task])
  const place = (id: string, x: number, y: number) => { const n = { ...pos, [id]: { x, y } }; setPos(n); save(POS, n) }
  const busy = s.tasks.filter(t => BUSY.includes(t.status) && t.title !== TITLE), m = s.metrics, mood = moodOf(s, v)
  const reply = v.phase === 'speaking' && v.jarvis ? v.jarvis : s.current ? [...(s.messages[s.current] ?? [])].reverse().find(x => x.role === 'assistant')?.text : undefined
  const list = s.current ? s.messages[s.current] : undefined, on = v.phase !== 'idle' && !!s.voice
  useEffect(() => {   // lee en alto solo la respuesta a lo que se acaba de pedir desde aquí
    const m = wait.current && list?.find(x => x.task_id === wait.current && x.role === 'assistant')
    if (m) { wait.current = null; void speak(m.text).catch(e => toast(e.message)) }
  }, [list])
  const mic = () => v.phase === 'idle' ? void start().catch(e => toast(e instanceof Error ? e.message : 'No he podido abrir el micrófono.')) : stop()
  useEffect(() => {   // Ctrl+Espacio: empezar o terminar la conversación
    const k = (e: KeyboardEvent) => { if (e.ctrlKey && e.code === 'Space' && !e.repeat) { e.preventDefault(); mic() } }
    addEventListener('keydown', k); return () => removeEventListener('keydown', k)
  })
  const send = async () => {
    const t = text.trim(); if (!t) return
    const read = !!get().settings?.voice.reply && !!s.voice?.tts; if (read) unlock()
    hush(); setText('')
    try { const id = await ask(t); wait.current = read ? id : null } catch (e) { setText(t); toast(e instanceof Error ? e.message : 'No se ha enviado.') }
  }
  const open = (app: string) => void act(api('/apps/open', 'POST', { app }))
  const w = { pos, onPos: place }
  return <div className="escritorio">
    <header className="mission-h"><h1>Escritorio</h1><Btn kind="bare" onClick={() => { setPos({}); save(POS, {}) }}><RotateCcw size={15} aria-hidden /> Recolocar</Btn></header>
    <div className="esc-grid">
      <div className="esc-col">
        <Widget id="control" title="Centro de control" side={<a className="tag go" href="#centro">Abrir</a>} {...w}>
          {s.approvals.map(a => <Permit key={a.id} a={a} />)}
          <Jobs onOpen={() => { location.hash = 'centro' }} />
          {busy.filter(t => !jobsOf(s).some(([j]) => j.task_id === t.id)).map(t => <div className="job" key={t.id}><span><b>{t.title}</b><small>{s.drafts[t.id]?.doing ?? s.logs[t.id]?.at(-1)?.text ?? STATUS[t.status]}</small></span><i className="bar" aria-hidden /></div>)}
          {!busy.length && <p className="empty">Nada en marcha ahora mismo.</p>}
          {s.tasks.filter(t => !BUSY.includes(t.status) && t.title !== TITLE).slice(0, 3).map(t => <div className="job dim" key={t.id}><span><b>{t.title}</b><small>{STATUS[t.status]} · {ago(t.finished)}</small></span></div>)}
        </Widget>
        <Widget id="m365" title="Microsoft 365" side={<Btn kind="bare" aria-label="Actualizar Outlook" disabled={loading || s.link !== 'online'} onClick={() => void act(api('/agenda/refresh', 'POST'), 'Consultando Outlook…')}><RefreshCw size={15} className={loading ? 'spin' : ''} /></Btn>} {...w}>
          {ag ? <>
            <div className="m365"><span><Mail size={16} aria-hidden /><b>{ag.sin_leer ?? '—'}</b><small>correos sin leer</small></span><span><CalendarClock size={16} aria-hidden /><b>{ag.reuniones_hoy.length}</b><small>reuniones hoy</small></span><span><MessageSquare size={16} aria-hidden /><b>{ag.teams_sin_leer ?? '—'}</b><small>Teams</small></span></div>
            {ag.reuniones_hoy.map((r, i) => <div className="job" key={i}><span><b>{r.titulo}</b><small>{r.hora}</small></span></div>)}
            {ag.correos.map((c, i) => <div className="job dim" key={i}><span><b>{c.asunto}</b><small>{c.de}</small></span></div>)}
            <small>Consultado {ago(new Date(ag.at).toISOString())}</small></>
            : <p className="empty">{loading ? 'Consultando Outlook…' : 'Pulsa actualizar y JARVIS mirará tu correo y tu calendario, solo en lectura.'}</p>}
        </Widget>
      </div>
      <div className="esc-mid">
        <div className="esc-core" role="img" aria-label={LABEL[mood]}><Face mood={mood} /></div>
        <p className="esc-state" aria-live="polite">{LABEL[mood]}</p>
        {reply && <blockquote className="bubble">{reply.length > 280 ? reply.slice(0, 280) + '…' : reply}</blockquote>}
      </div>
      <div className="esc-col">
        <Widget id="reloj" title="Ahora" {...w}><div className="clock"><b>{now.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}</b><small>{now.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' })}</small></div></Widget>
        <Widget id="sistema" title="Sistema" side={<a className="tag go" href="#sistemas">Abrir</a>} {...w}>
          {m ? <div className="rings"><Ring label="CPU" value={m.cpu} /><Ring label="RAM" value={m.ram} />{m.gpu ? <Ring label="GPU" value={m.gpu.pct} /> : <Ring label="Disco" value={m.disk} />}</div> : <p className="empty">Aún no hay datos del PC.</p>}</Widget>
        <Widget id="apps" title="Aplicaciones rápidas" {...w}><div className="quick">{APPS.map(([id, n, I]) => <Btn key={id} disabled={s.link !== 'online'} onClick={() => open(id)}><I size={20} aria-hidden />{n}</Btn>)}</div></Widget>
        <Widget id="reciente" title="Actividad reciente" {...w}><Activity bare max={6} />{!s.feed.length && <p className="empty">Aquí verás lo que haga JARVIS, paso a paso.</p>}</Widget>
      </div>
    </div>
    <form className="esc-ask" onSubmit={e => { e.preventDefault(); void send() }}>
      <input value={text} onChange={e => setText(e.target.value)} aria-label="Mensaje para JARVIS" placeholder="Escribe tu petición…" />
      {s.voice?.stt && s.voice.tts && <Btn className={on ? 'on' : ''} disabled={s.link !== 'online'} aria-label={on ? 'Terminar la conversación' : 'Conversar'} title={`${on ? 'Terminar' : 'Conversar'} (Ctrl+Espacio)`} onClick={mic}>{on ? <PhoneOff size={20} /> : <AudioLines size={20} />}</Btn>}
      <Btn kind="main" type="submit" aria-label="Enviar" disabled={!text.trim()}><CornerDownLeft size={20} /></Btn>
    </form>
  </div>
}
