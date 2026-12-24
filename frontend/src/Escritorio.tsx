/** Inicio: JARVIS en el centro y, alrededor, solo lo que viene a cuento ahora. Todo son datos reales del backend.
 *  Los grupos se pueden arrastrar por su título (la posición se guarda en este dispositivo). Outlook solo se consulta al pulsar Actualizar. */
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { AnimatePresence, motion, useDragControls } from 'framer-motion'
import { AppWindow, ArrowUp, AudioLines, Folder, Globe, Mail, MessageSquare, Music2, PhoneOff, RefreshCw, RotateCcw } from 'lucide-react'
import { Anillo, Onda, type Mark } from './Anillo'
import { Activity } from './Activity'
import { Jobs, jobsOf } from './Jobs'
import { Permit } from './Home'
import { LABEL, moodOf } from './mood'
import { Face } from './face/Face'
import { Show } from './Grafica'
import { act, api, ask, BUSY, get, type State, toast, useStore } from './store'
import { ago, Btn, due, STATUS } from './ui'
import { hush, speak, start, stop, unlock, useVoice } from './voice'

const POS = 'jarvis.escritorio', MAIL = 'jarvis.agenda', TITLE = 'Resumen de Outlook'
type Pos = Record<string, { x: number; y: number }>
interface Agenda { at: number; sin_leer: number | null; correos: { de: string; asunto: string }[]; reuniones_hoy: { hora: string; titulo: string }[]; teams_sin_leer: number | null }
const load = <T,>(k: string, d: T): T => { try { return JSON.parse(localStorage.getItem(k) || '') as T } catch { return d } }
const save = (k: string, v: unknown) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* sin espacio */ } }
const APPS = [['chrome', 'Chrome', Globe], ['outlook', 'Outlook', Mail], ['teams', 'Teams', MessageSquare], ['spotify', 'Spotify', Music2], ['explorador', 'Archivos', Folder], ['edge', 'Edge', AppWindow]] as const

/** Un grupo de información que flota en la escena. No tiene caja: se agarra por el título y se coloca donde se quiera. */
function Bloque({ id, title, side, pos, onPos, children, n = 0 }: { id: string; title: string; side?: ReactNode; pos: Pos; onPos: (id: string, x: number, y: number) => void; children: ReactNode; n?: number }) {
  const p = pos[id] ?? { x: 0, y: 0 }, grab = useDragControls()
  return <motion.section layout="position" id={id} className="blo" aria-label={title} drag dragListener={false} dragControls={grab} dragMomentum={false} dragElastic={0.04} initial={{ opacity: 0, x: p.x, y: p.y + 14 }} animate={{ opacity: 1, x: p.x, y: p.y }} exit={{ opacity: 0 }} transition={{ type: 'spring', stiffness: 220, damping: 28, delay: n * .06 }}
    onDragEnd={(_, i) => onPos(id, p.x + i.offset.x, p.y + i.offset.y)}><header onPointerDown={e => { if (!(e.target as Element).closest('a,button')) grab.start(e) }}><h2>{title}</h2>{side}</header>{children}</motion.section>
}

/** Lo que tiene hora hoy: lo programado, las reuniones ya consultadas y lo que JARVIS ha terminado. */
function marksOf(s: State, ag: Agenda | null): Mark[] {
  const out: Mark[] = [], today = new Date(), on = (h: number, m: number) => new Date(today.getFullYear(), today.getMonth(), today.getDate(), h, m)
  for (const x of s.schedules) if (x.enabled) { if (x.run_at) out.push({ at: new Date(x.run_at), text: x.title, kind: 'viene' }); else { const [m, h, , , d] = (x.cron ?? '').split(' '), dow = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'][today.getDay()]; if (/^\d+$/.test(m) && /^\d+$/.test(h) && (d === '*' || d === dow || d === 'mon-fri' && today.getDay() % 6)) out.push({ at: on(+h, +m), text: x.title, kind: 'viene' }) } }
  if (ag && new Date(ag.at).toDateString() === today.toDateString()) for (const r of ag.reuniones_hoy) { const m = /(\d{1,2}):(\d{2})/.exec(r.hora); if (m) out.push({ at: on(+m[1], +m[2]), text: r.titulo, kind: 'viene' }) }
  for (const t of s.tasks) if (t.finished && t.title !== TITLE && s.jobs.some(j => j.task_id === t.id)) out.push({ at: new Date(t.finished), text: t.title, kind: t.status === 'completed' ? 'hecho' : 'mal' })
  return out.slice(0, 40)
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
  const last = s.current ? [...(s.messages[s.current] ?? [])].reverse().find(x => x.role === 'assistant') : undefined, fresh = !!last && Date.now() - new Date(last.created).getTime() < 15 * 60e3
  const reply = v.phase === 'speaking' && v.jarvis ? v.jarvis : fresh ? last!.text : undefined, visual = v.visual ?? (fresh ? last!.data : null)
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
  const w = { pos, onPos: place }, marks = useMemo(() => marksOf(s, ag), [s.schedules, s.tasks, s.jobs, ag]), loose = busy.filter(t => !jobsOf(s).some(([j]) => j.task_id === t.id)), working = jobsOf(s).length + loose.length > 0
  const next = [...s.todos.filter(t => !t.done).sort((a, b) => (a.due ?? '9').localeCompare(b.due ?? '9')).slice(0, 4).map(t => ({ id: t.id, text: t.title, when: due(t.due) })), ...marks.filter(x => x.kind === 'viene' && x.at > now).sort((a, b) => +a.at - +b.at).slice(0, 3).map((x, i) => ({ id: 'm' + i, text: x.text, when: { late: false, soon: true, text: x.at.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' }) } }))]
  const say = reply?.replace(/[*`#_]/g, '').replace(/\s+/g, ' ').trim()
  return <div className="ini">
    <div className="ini-lado">
      <Bloque id="reloj" title={now.toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long' })} {...w}><p className="ini-hora">{now.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })}</p></Bloque>
      <AnimatePresence initial={false}>
        {s.approvals.length > 0 && <Bloque key="permiso" id="permiso" title="Necesito tu permiso" {...w}>{s.approvals.map(a => <Permit key={a.id} a={a} />)}</Bloque>}
        {working && <Bloque key="control" id="control" title="En marcha" side={<a href="#centro">Ver todo</a>} n={1} {...w}><Jobs onOpen={() => { location.hash = 'centro' }} />
          {loose.map(t => <div className="job" key={t.id}><span><b>{t.title}</b><small>{s.drafts[t.id]?.doing ?? s.logs[t.id]?.at(-1)?.text ?? STATUS[t.status]}</small></span><i className="bar" aria-hidden /></div>)}</Bloque>}
        {next.length > 0 && <Bloque key="siguiente" id="siguiente" title="Lo siguiente" side={<a href="#centro">Ver todo</a>} n={2} {...w}><ul className="ini-lista">{next.map(x => <li key={x.id}><span>{x.text}</span>{x.when && <small className={x.when.late ? 'late' : ''}>{x.when.text}</small>}</li>)}</ul></Bloque>}
      </AnimatePresence>
      <Bloque id="m365" title="Correo y reuniones" side={<Btn kind="bare" aria-label="Consultar Outlook" title="Consultar Outlook, solo lectura" disabled={loading || s.link !== 'online'} onClick={() => void act(api('/agenda/refresh', 'POST'), 'Consultando Outlook…')}><RefreshCw size={14} className={loading ? 'spin' : ''} /></Btn>} n={3} {...w}>
        {ag ? <><p className="ini-cifras"><span><b>{ag.sin_leer ?? '?'}</b>sin leer</span><span><b>{ag.reuniones_hoy.length}</b>{ag.reuniones_hoy.length === 1 ? 'reunión' : 'reuniones'}</span><span><b>{ag.teams_sin_leer ?? '?'}</b>en Teams</span></p>
          <ul className="ini-lista">{ag.correos.slice(0, 3).map((c, i) => <li key={i}><span>{c.asunto}<small>{c.de}</small></span></li>)}</ul><small>Consultado {ago(new Date(ag.at).toISOString()).toLowerCase()}</small></>
          : <p className="empty">{loading ? 'Consultando Outlook…' : 'Pulsa la flecha y lo miro.'}</p>}</Bloque>
    </div>
    <div className="ini-centro">
      <div className="ini-escena"><Anillo m={m} now={now} marks={marks} /><Face mood={mood} /></div>
      <div className="ini-voz"><Onda on={v.phase === 'listening' || v.phase === 'speaking'} /><p className="ini-estado" aria-live="polite">{v.doing || (mood === 'muted' ? 'Escríbeme, o pulsa para hablar' : LABEL[mood])}</p>{s.link === 'online' && s.claude && !s.claude.ready && <a className="ini-falta" href="#ajustes">{s.claude.text}</a>}</div>
      {say ? <p className="ini-dice">{say.length > 260 ? say.slice(0, 260).replace(/\s\S*$/, '') + '…' : say}</p> : v.you ? <p className="ini-dice tu">{v.you}</p> : null}
      <form className="ini-orden" onSubmit={e => { e.preventDefault(); void send() }}>
        <input value={text} onChange={e => setText(e.target.value)} aria-label="Mensaje para JARVIS" placeholder="Pídeme lo que quieras" />
        {text.trim() ? <Btn kind="main" type="submit" aria-label="Enviar"><ArrowUp size={19} /></Btn>
          : s.voice?.stt && s.voice.tts && <Btn className={on ? 'on' : ''} disabled={s.link !== 'online'} aria-label={on ? 'Terminar la conversación' : 'Conversar'} title={`${on ? 'Terminar' : 'Conversar'} (Ctrl+Espacio)`} onClick={mic}>{on ? <PhoneOff size={19} /> : <AudioLines size={19} />}</Btn>}
      </form>
    </div>
    <div className="ini-lado der">
      <AnimatePresence initial={false}>
        {visual && <Bloque key="visual" id="visual" title="Para verlo mejor" side={<a href="#conversacion">Conversación</a>} {...w}><Show v={visual} /></Bloque>}
        <Bloque key="reciente" id="reciente" title="Lo que he hecho" n={1} {...w}>{s.feed.length ? <Activity bare max={visual ? 4 : 7} /> : <ul className="ini-lista">{s.tasks.filter(t => !BUSY.includes(t.status) && t.status !== 'paused' && t.title !== TITLE).slice(0, 5).map(t => <li key={t.id}><span>{t.title}<small>{STATUS[t.status]}, {ago(t.finished).toLowerCase()}</small></span></li>)}{!s.tasks.length && <li className="empty">Aún nada. Pídeme algo.</li>}</ul>}</Bloque>
      </AnimatePresence>
      <Bloque id="apps" title="Abrir" side={Object.values(pos).some(p => p.x || p.y) && <Btn kind="bare" title="Devolver cada grupo a su sitio" onClick={() => { setPos({}); save(POS, {}) }}><RotateCcw size={13} aria-hidden /> Recolocar</Btn>} n={2} {...w}><div className="ini-apps">{APPS.map(([id, n, I]) => <button type="button" key={id} disabled={s.link !== 'online'} onClick={() => open(id)}><I size={21} strokeWidth={1.5} aria-hidden /><span>{n}</span></button>)}</div></Bloque>
    </div>
  </div>
}
