/** JARVIS a la vista: el rostro en el centro y, alrededor, solo lo que viene a cuento. Es la ventana flotante del PC.
 *  El fondo es transparente; los paneles aparecen cuando hay algo que decir y se van solos. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { AnimatePresence, motion, MotionConfig } from 'framer-motion'
import { ArrowUp, AudioLines, Circle, Gauge, LayoutDashboard, Mic, MicOff, Pin, PinOff, Plus, X } from 'lucide-react'
import { Activity } from './Activity'
import { Face } from './face/Face'
import { Permit } from './Home'
import { Jobs, jobsOf } from './Jobs'
import { active, LABEL, moodOf } from './mood'
import { act, api, ask, BUSY, get, set, toast, unqueue, useStore, type Metrics } from './store'
import { ago, Btn, Rich } from './ui'
import { Show } from './Grafica'
import { follow, hush, listen, quiet, speak, start, stop, unlock, useDrawing, useVoice } from './voice'

type Native = (cmd: string, args?: object) => Promise<unknown>
const ARC = (r: number, a: number, b: number) => { const p = (t: number) => { const x = (t - 90) * Math.PI / 180; return `${(100 + r * Math.cos(x)).toFixed(2)} ${(100 + r * Math.sin(x)).toFixed(2)}` }; return `M${p(a)}A${r} ${r} 0 ${b - a > 180 ? 1 : 0} 1 ${p(b)}` }

/** Los aros que rodean el rostro son medidores de verdad: procesador, memoria y gráfica. */
function Halo({ m, on }: { m: Metrics | null; on: boolean }) {
  const arcs = m ? [['CPU', m.cpu, 202, 268], ['RAM', m.ram, 92, 158], ...(m.gpu ? [['GPU', m.gpu.pct, 162, 198] as const] : [])] as [string, number, number, number][] : []
  return <svg className={`px-halo ${on ? 'on' : ''}`} viewBox="0 0 200 200" aria-hidden>
    <circle cx="100" cy="100" r="96" className="fino" /><path d={ARC(96, -38, 38)} className="borde" /><path d={ARC(91, -8, 8)} className="borde" />
    {arcs.map(([n, v, a, b]) => <g key={n} className={v > 88 ? 'alto' : ''}><path d={ARC(91, a, b)} className="via" /><path d={ARC(91, a, a + Math.max(.5, (b - a) * Math.min(100, v) / 100))} className="valor" /></g>)}
  </svg>
}

const Panel = ({ id, title, side, children }: { id: string; title?: string; side?: ReactNode; children: ReactNode }) =>
  <motion.section layout="position" key={id} data-z className={`px-p px-${id}`} aria-label={title} initial={{ opacity: 0, y: 14, filter: 'blur(6px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} exit={{ opacity: 0, y: 8, filter: 'blur(6px)' }} transition={{ duration: .28, ease: [.2, .8, .2, 1] }}>
    {title && <header><h2>{title}</h2>{side}</header>}{children}</motion.section>

const clip = (t: string, n = 150) => { const x = t.replace(/\s+/g, ' ').trim(); return x.length <= n ? x : '…' + x.slice(-n).replace(/^\S*\s/, '') }

export function Presence({ native, onCompact }: { native: Native; onCompact: () => void }) {
  const s = useStore(x => x), v = useVoice(), [drawing, rub] = useDrawing(), root = useRef<HTMLDivElement>(null), box = useRef<HTMLTextAreaElement>(null)
  const [text, setText] = useState(''), [asked, setAsked] = useState<string | null>(null), [near, setNear] = useState(false), [typing, setTyping] = useState(false)
  const [info, setInfo] = useState(() => localStorage.getItem('jarvis.info') === '1'), [top, setTop] = useState(() => localStorage.getItem('jarvis.encima') !== '0'), [hot, setHot] = useState(false), read = useRef<string | null>(null)
  const mood = moodOf(s, v), jobs = jobsOf(s), talking = v.phase !== 'idle' && !(v.phase === 'speaking' && !v.mic && !v.you), m = s.metrics
  const voiced = s.tasks.find(t => t.origin === 'Voz' && BUSY.includes(t.status)), mine = s.tasks.find(t => t.id === asked), working = !!mine && BUSY.includes(mine.status)
  const answer = asked ? s.messages[mine?.conversation_id ?? s.current ?? '']?.find(x => x.task_id === asked && x.role === 'assistant') : undefined, draft = asked ? s.drafts[asked] : undefined
  const ear = s.voice?.state ?? 'off', off = !!s.voice?.wake && ear === 'off' && !talking

  // El equipo sale solo cuando importa: va cargado, o JARVIS lo está mirando.
  const looking = active(s).some(t => t.agent === 'system' || jobs.some(([j]) => j.task_id === t.id && j.role === 'system'))
  useEffect(() => { if (!m) return; if (m.cpu > 90 || m.ram > 92 || (m.gpu?.temp ?? 0) > 85) { setHot(true); return } const t = setTimeout(() => setHot(false), 12000); return () => clearTimeout(t) }, [m])
  const pc = m && (info || looking || hot)

  const status = s.link === 'unpaired' ? 'Vinculando esta ventana' : s.link === 'loading' ? 'Conectando' : s.link === 'offline' ? 'El servicio no responde. Reintento solo.' : s.claude && !s.claude.ready ? s.claude.text : ''
  const heard = talking ? v.you : '', said = v.phase === 'speaking' ? v.jarvis : ''
  const line = v.phase === 'connecting' ? v.doing || 'Un segundo' : v.doing || (working ? draft?.doing : '') || (mood === 'working' && jobs.length ? `${jobs.length} ${jobs.length === 1 ? 'trabajo' : 'trabajos'} en marcha` : LABEL[mood])

  const talk = useCallback(() => { if (v.phase === 'idle') void start().catch(e => toast(e instanceof Error ? e.message : 'No he podido abrir el micrófono.')); else if (v.phase === 'speaking' && !v.mic) hush(); else stop() }, [v.phase, v.mic])
  const write = useCallback((on: boolean) => { setTyping(on); void native('foco', { on }); if (on) { void api('/wake' + (get().current ? `?conversation_id=${get().current}` : ''), 'POST').catch(() => {}); setTimeout(() => box.current?.focus(), 60) } else box.current?.blur() }, [native])
  const close = useCallback(() => { hush(); rub(); setAsked(null); write(false) }, [write, rub])
  useEffect(() => {
    Object.assign(window, { jarvis: (x: string) => { if (x === 'habla') talk(); else if (x === 'escribe') write(!typing) } })
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') { if (v.phase === 'speaking') { quiet(); hush() } else if (talking) stop(); else close() } }
    const no = (e: Event) => { if (!(e.target as Element).closest?.('.px-p,textarea')) e.preventDefault() }
    addEventListener('keydown', k); addEventListener('contextmenu', no); return () => { removeEventListener('keydown', k); removeEventListener('contextmenu', no) }
  }, [talk, write, close, typing, talking, v.phase])
  useEffect(() => { if (voiced?.conversation_id) follow(voiced.conversation_id) }, [voiced?.conversation_id])
  useEffect(() => { void native('encima', { on: top }); localStorage.setItem('jarvis.encima', top ? '1' : '0') }, [top, native])
  useEffect(() => { if (answer && read.current === answer.task_id) { read.current = null; void speak(answer.text).catch(e => toast(e.message)) } }, [answer])

  // Lo transparente deja pasar los clics al programa de debajo: la ventana dice qué zonas son suyas.
  useEffect(() => {
    let was = ''
    const tell = () => { const z = [...root.current?.querySelectorAll('[data-z]') ?? []].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round) }).filter(r => r[2] && r[3]), k = JSON.stringify(z); if (k !== was) { was = k; void native('zonas', { zonas: z }) } }
    tell(); const t = setInterval(tell, 250); return () => { clearInterval(t); void native('zonas', { zonas: [] }) }
  }, [native])

  const send = async () => {
    const t = text.trim(); if (!t) return
    const loud = !!get().settings?.voice.reply && !!s.voice?.tts; if (loud) unlock()
    hush(); rub(); setText(''); if (box.current) box.current.style.height = 'auto'
    try { const id = await ask(t); setAsked(id); read.current = loud ? id : null } catch (e) { setText(t); toast(e instanceof Error ? e.message : 'No se ha enviado.') }
  }
  // Pulsar y arrastrar son cosas distintas: solo es un clic si el ratón no se ha movido.
  const from = useRef<[number, number] | null>(null)
  const grab = { onPointerDown: (e: React.PointerEvent) => { if (e.button === 0) from.current = [e.screenX, e.screenY]; if (e.button === 2) write(!typing) },
    onPointerMove: (e: React.PointerEvent) => { const f = from.current; if (f && Math.hypot(e.screenX - f[0], e.screenY - f[1]) > 5) { from.current = null; void native('arrastra') } },
    onPointerUp: () => { if (from.current) { from.current = null; talk() } } }
  const micro = off ? { t: 'Encender el micrófono', I: MicOff, f: () => void act(listen(true), 'A la espera. Di «Jarvis» cuando quieras.') } : talking ? { t: 'Terminar la conversación', I: AudioLines, f: stop } : { t: 'Hablar con JARVIS', I: Mic, f: talk }
  const sync = useMemo(() => s.vault?.at ? `MegaMind: ${s.vault.text}, ${ago(new Date(s.vault.at * 1000).toISOString()).toLowerCase()}` : 'MegaMind: aún sin sincronizar', [s.vault, m])
  const reply = asked && (answer || draft?.text)

  return <MotionConfig reducedMotion="user"><div ref={root} className={`px ${mood} ${near || typing ? 'near' : ''}`} onPointerEnter={() => setNear(true)} onPointerLeave={() => { setNear(false); from.current = null }}>
    <div className="px-stage">
      <div className="px-aura" /><Halo m={m} on={near || !!pc} />
      <Face mood={mood} />
      <button type="button" data-z className="px-hit" aria-label={`${micro.t}. Botón derecho para escribir.`} title={near ? 'Pulsa para hablar, arrastra para mover, botón derecho para escribir' : undefined} {...grab} onPointerMove={grab.onPointerMove} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); talk() } }} />
      <nav className="px-bar" data-z aria-label="Ventana">
        <Btn kind="bare" aria-pressed={info} aria-label="Datos del equipo" title="Datos del equipo" onClick={() => { localStorage.setItem('jarvis.info', info ? '0' : '1'); setInfo(!info) }}><Gauge size={15} /></Btn>
        <Btn kind="bare" aria-pressed={top} aria-label="Siempre encima" title={top ? 'Siempre encima' : 'Se queda detrás'} onClick={() => setTop(!top)}>{top ? <Pin size={15} /> : <PinOff size={15} />}</Btn>
        <Btn kind="bare" aria-label="Centro de control" title="Centro de control" onClick={() => void native('abre', { ir: null })}><LayoutDashboard size={15} /></Btn>
        <Btn kind="bare" aria-label="Recoger en una esfera" title="Recoger en una esfera" onClick={onCompact}><Circle size={14} /></Btn>
      </nav>
    </div>
    <div className="px-say" aria-live="polite">
      <p className="px-state"><i />{line}{talking && v.mode === 'talk' && v.phase === 'listening' ? ' · conversación' : ''}</p>
      {said ? <p className="px-line">{clip(said)}</p> : heard ? <p className={`px-line you ${v.partial ? 'soft' : ''}`}>{clip(heard)}</p> : status ? <p className="px-line soft">{status}</p> : null}
    </div>
    <div className="px-panels"><AnimatePresence initial={false}>
      {s.approvals.map(a => <Panel key={a.id} id="permiso"><Permit a={a} /></Panel>)}
      {drawing && <Panel key="visual" id="visual" title="Para verlo mejor" side={<Btn kind="bare" aria-label="Quitar el dibujo" title="Quitar el dibujo" onClick={rub}><X size={14} /></Btn>}><Show v={drawing} /></Panel>}
      {(reply || working) && <Panel key="respuesta" id="respuesta" title={mine?.title} side={<Btn kind="bare" aria-label="Cerrar respuesta" onClick={close}><X size={14} /></Btn>}>
        {answer ? <><Rich text={answer.text} /><Show v={answer.data} /></> : draft?.text ? <Rich text={draft.text} /> : <Activity task={asked} max={3} bare />}</Panel>}
      {jobs.length > 0 && <Panel key="trabajos" id="trabajos" title={jobs.length === 1 ? 'En marcha' : `${jobs.length} trabajos`}><Jobs onOpen={() => void native('abre', { ir: 'centro' })} /></Panel>}
      {pc && <Panel key="equipo" id="equipo" title={s.node?.name ?? 'Equipo'}><div className="px-pc">
        <span className={m.cpu > 88 ? 'alto' : ''}><b>{Math.round(m.cpu)}</b>CPU</span><span className={m.ram > 88 ? 'alto' : ''}><b>{Math.round(m.ram)}</b>RAM</span>{m.gpu && <span className={m.gpu.pct > 95 ? 'alto' : ''}><b>{Math.round(m.gpu.pct)}</b>GPU{m.gpu.temp ? ` ${m.gpu.temp}°` : ''}</span>}<span><b>{Math.round(m.disk)}</b>Disco</span></div>
        {m.front && <small>En pantalla: {m.front.app}{m.front.title ? `, ${m.front.title}` : ''}</small>}<small className={s.vault && !s.vault.ok ? 'late' : ''}>{sync}</small><small>{s.claude?.ready ? s.claude.brain === 'local' ? 'Pensando con el modelo de este PC' : 'Pensando con Claude' : s.claude?.text}</small></Panel>}
      {s.toast && <Panel key="aviso" id="aviso"><p role="status">{s.toast}</p></Panel>}
      {s.outbox.length > 0 && <Panel key="cola" id="aviso"><p>{s.outbox.length} {s.outbox.length === 1 ? 'mensaje espera' : 'mensajes esperan'} conexión. <button type="button" className="px-link" onClick={() => s.outbox.forEach(q => unqueue(q.client_id))}>Quitar</button></p></Panel>}
    </AnimatePresence></div>
    <form className="px-ask" data-z onSubmit={e => { e.preventDefault(); void send() }}>
      <Btn kind="bare" className={`px-mic ${talking ? 'on' : off ? 'off' : ''}`} aria-label={micro.t} title={micro.t} disabled={s.link !== 'online' || !s.voice?.stt} onClick={micro.f}><micro.I size={18} /></Btn>
      <textarea ref={box} rows={1} value={text} aria-label="Mensaje para JARVIS" placeholder={off ? 'Micrófono apagado. Escríbeme' : ear === 'standby' ? 'Di «Jarvis» o escribe' : 'Escribe a JARVIS'} onPointerDown={() => { if (!typing) write(true) }} onBlur={() => { if (!text) { setTyping(false); void native('foco', { on: false }) } }}
        onChange={e => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = Math.min(120, e.target.scrollHeight) + 'px' }} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send() } }} />
      {text.trim() ? <Btn kind="bare" type="submit" className="px-go" aria-label="Enviar"><ArrowUp size={18} /></Btn>
        : !off && s.voice?.wake && s.link === 'online' ? <Btn kind="bare" className="px-dim" aria-label="Apagar el micrófono" title="Dejar de escuchar: apaga el micrófono" onClick={() => void act(listen(false))}><MicOff size={16} /></Btn>
          : <Btn kind="bare" className="px-dim" aria-label="Conversación nueva" title="Conversación nueva" onClick={() => { set({ current: null }); setAsked(null) }}><Plus size={16} /></Btn>}
    </form>
    {(['nw', 'ne', 'sw', 'se'] as const).map(d => <i key={d} data-z className={`px-grip ${d}`} aria-hidden onPointerDown={() => void native('estira', { dir: d })} />)}
  </div></MotionConfig>
}
