/** Ventana flotante del PC. Dos formas: el rostro a la vista (Presence) o, recogido, una esfera siempre a mano que se despliega solo cuando hay algo que ver o que escribir.
 *  Hablando no enseña texto: lo que oye y lo que dice se quedan en la conversación, no en la pantalla. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ArrowUp, Eye, EyeOff, LayoutDashboard, Mic, Plus, ScanFace, Square, X } from 'lucide-react'
import { Activity } from './Activity'
import type { Mood } from './face/live'
import { Face } from './face/Face'
import { Permit } from './Home'
import { Presence } from './Presence'
import { act, api, ask, BUSY, pair, set, toast, useStore } from './store'
import { Btn, Rich } from './ui'
import { Show } from './Grafica'
import { follow, hush, start, stop, useDrawing, useVoice } from './voice'

type Invoke = (cmd: string, args?: object) => Promise<unknown>
const tauri = (window as unknown as { __TAURI_INTERNALS__?: { invoke: Invoke } }).__TAURI_INTERNALS__
const native: Invoke = (c, a) => tauri ? tauri.invoke(c, a).catch(() => null) : Promise.resolve(null)
const ORB = 84, WIDE = 400

export function Float() {
  const [big, setBig] = useState(() => localStorage.getItem('jarvis.esfera') !== '1')
  const go = (b: boolean) => { localStorage.setItem('jarvis.esfera', b ? '0' : '1'); setBig(b) }
  useEffect(() => { const m = /^#vincular=([\w-]+)$/.exec(location.hash); if (m) { history.replaceState(null, '', location.pathname + location.search); void pair(m[1]).catch(() => {}) } }, [])
  const lost = useStore(x => x.link === 'unpaired')
  useEffect(() => {        // sin vínculo y sin código nuevo en la dirección: se lo pide a la aplicación
    if (!lost) return
    const t = setTimeout(() => void native('vincula').then(c => { if (typeof c === 'string') void pair(c).catch(() => {}) }), 2500)
    return () => clearTimeout(t)
  }, [lost])
  useEffect(() => { void native('modo', { grande: big }) }, [big])
  return big ? <Presence native={native} onCompact={() => go(false)} /> : <Orb onOpen={() => go(true)} />
}

function Orb({ onOpen }: { onOpen: () => void }) {
  const s = useStore(x => x), v = useVoice(), [drawing, rub] = useDrawing(), [open, setOpen] = useState(false), [text, setText] = useState(''), [corner, setCorner] = useState('abajo derecha'), [asked, setAsked] = useState<string | null>(null)
  const [card, setCard] = useState<HTMLElement | null>(null), [seen, setSeen] = useState(() => !!localStorage.getItem('jarvis.flota')), [focus, setFocus] = useState(() => localStorage.getItem('jarvis.foco') === '1'), box = useRef<HTMLTextAreaElement>(null), body = useRef<HTMLDivElement>(null)
  const busy = s.tasks.filter(t => BUSY.includes(t.status)), mine = busy.find(t => t.id === asked), voiced = busy.find(t => t.origin === 'Voz'), jobs = busy.filter(t => t !== mine && t !== voiced)
  const talking = v.phase !== 'idle', answer = asked ? s.messages[s.current ?? '']?.find(m => m.task_id === asked && m.role === 'assistant') : undefined, draft = asked ? s.drafts[asked] : undefined
  const working = !!(v.doing || (mine && s.drafts[mine.id]?.doing) || (voiced && s.drafts[voiced.id]?.doing))
  const mood: Mood = s.link !== 'online' ? 'offline' : v.phase === 'speaking' ? 'speaking' : s.approvals.length ? 'attention' : v.phase === 'listening' ? 'listening' : v.phase === 'thinking' || v.phase === 'connecting' || mine ? (working ? 'working' : 'thinking') : jobs.length ? 'working' : s.voice?.wake ? s.voice.state === 'off' ? 'muted' : 'standby' : 'idle'
  const status = s.link === 'unpaired' ? 'Vinculando esta ventana' : s.link === 'loading' ? 'Conectando' : s.link === 'offline' ? 'El servicio de JARVIS no responde. Reintento solo.' : s.claude && !s.claude.ready ? s.claude.text : ''
  const bubble = !open && !focus && (s.toast || (talking && v.doing) || (s.link === 'online' && !seen && !talking && 'Pulsa para hablar. Botón derecho para escribir. O Ctrl+Alt+J desde cualquier programa.')) || ''
  const shown = open || s.approvals.length > 0 || !!drawing || !!bubble

  const talk = useCallback(() => {
    setSeen(true); localStorage.setItem('jarvis.flota', '1')
    if (v.phase === 'idle') void start().catch(e => toast(e instanceof Error ? e.message : 'No he podido abrir el micrófono.'))
    else stop()
  }, [v.phase])
  const write = useCallback((on: boolean) => {
    setSeen(true); localStorage.setItem('jarvis.flota', '1'); setOpen(on); void native('foco', { on })
    if (on) { void api('/wake' + (s.current ? `?conversation_id=${s.current}` : ''), 'POST').catch(() => {}); setTimeout(() => box.current?.focus(), 60) } else { hush(); rub(); setAsked(null) }
  }, [s.current])
  useEffect(() => {
    Object.assign(window, { jarvis: (x: string) => { if (x === 'habla') talk(); else if (x === 'escribe') write(!open) } })
    const k = (e: KeyboardEvent) => { if (e.key === 'Escape') { if (v.phase !== 'idle') stop(); else write(false) } }
    const pre = (e: Event) => e.preventDefault()
    addEventListener('keydown', k); addEventListener('contextmenu', pre); return () => { removeEventListener('keydown', k); removeEventListener('contextmenu', pre) }
  }, [talk, write, open, v.phase])
  useEffect(() => { if (voiced?.conversation_id) follow(voiced.conversation_id) }, [voiced?.conversation_id])
  useEffect(() => { body.current?.scrollTo({ top: body.current.scrollHeight }) }, [draft?.text, answer?.text])

  // La ventana mide exactamente lo que enseña: lo transparente no debe tapar clics a lo que hay debajo.
  useLayoutEffect(() => {
    const fit = () => { void native('talla', card ? { w: WIDE, h: Math.ceil(card.offsetHeight) + ORB + 6 } : { w: ORB, h: ORB }).then(c => { if (typeof c === 'string') setCorner(c) }) }
    fit()
    if (!card) return
    const ro = new ResizeObserver(fit); ro.observe(card); return () => ro.disconnect()
  }, [card])

  const send = async () => {
    const t = text.trim()
    if (!t) return
    rub(); setText(''); if (box.current) box.current.style.height = 'auto'
    try { setAsked(await ask(t)) } catch (e) { setText(t); toast(e instanceof Error ? e.message : 'No se ha enviado.') }
  }
  // Pulsar y arrastrar son cosas distintas: solo cuenta como clic si el ratón no se ha movido.
  const from = useRef<[number, number] | null>(null)
  const label = talking ? 'Terminar la conversación' : 'Hablar con JARVIS'
  return <div className={`flota ${corner}`}>
    {shown && <section ref={setCard} className={open || s.approvals.length || drawing ? 'fl-card' : 'fl-bubble'} aria-label="JARVIS">
      {open && <header><span>{s.conversations.find(c => c.id === s.current)?.title ?? 'Conversación nueva'}</span>
        <Btn kind="bare" aria-label={focus ? 'Salir del modo concentración' : 'Modo concentración'} aria-pressed={focus} title={focus ? 'Modo concentración: solo avisos importantes' : 'Modo concentración'} onClick={() => { localStorage.setItem('jarvis.foco', focus ? '0' : '1'); setFocus(!focus) }}>{focus ? <EyeOff size={17} /> : <Eye size={17} />}</Btn>
        <Btn kind="bare" aria-label="Mostrar el rostro" title="Mostrar el rostro" onClick={onOpen}><ScanFace size={17} /></Btn>
        <Btn kind="bare" aria-label="Conversación nueva" title="Conversación nueva" onClick={() => { set({ current: null }); setAsked(null); box.current?.focus() }}><Plus size={18} /></Btn>
        <Btn kind="bare" aria-label="Centro de control" title="Centro de control" onClick={() => void native('abre', { ir: null })}><LayoutDashboard size={17} /></Btn>
        <Btn kind="bare" aria-label="Cerrar" title="Cerrar (Esc)" onClick={() => write(false)}><X size={18} /></Btn></header>}
      <div className="fl-body" ref={body}>
        {s.approvals.map(a => <Permit key={a.id} a={a} />)}
        {drawing && <><Btn kind="bare" style={{ position: 'sticky', top: 0, zIndex: 1, marginLeft: 'auto', alignSelf: 'end', justifySelf: 'end' }} aria-label="Quitar el dibujo" title="Quitar el dibujo" onClick={rub}><X size={16} /></Btn><Show v={drawing} /></>}
        {open && status && <p className="fl-dim">{status}</p>}
        {(open || talking) && (mine || voiced) && !focus && <Activity task={(mine ?? voiced)?.id} max={4} />}
        {open && !talking && (answer ? <><Rich text={answer.text} /><Show v={answer.data} /></> : draft?.text ? <Rich text={draft.text} /> : null)}
        {open && mine && !answer && mine.status !== 'awaiting_approval' && <div className="live" role="status"><span style={{ flex: 1 }}>{draft?.doing || 'Pensando'}</span><Btn kind="bare" aria-label="Parar" title="Parar" onClick={() => act(api(`/tasks/${mine.id}/cancel`, 'POST'))}><Square size={15} /></Btn></div>}
        {open && jobs.map(t => <button key={t.id} className="fl-job" onClick={() => void native('abre', { ir: 'centro' })}><b>{t.title}</b><small>{s.logs[t.id]?.at(-1)?.text ?? 'En marcha'}</small></button>)}
        {bubble && <p role="status">{bubble}</p>}
        {open && s.toast && <p role="status" className="fl-dim">{s.toast}</p>}
      </div>
      {open && <form onSubmit={e => { e.preventDefault(); void send() }}>
        <textarea ref={box} rows={1} value={text} aria-label="Mensaje para JARVIS" placeholder="Pídeme lo que quieras" onChange={e => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = Math.min(140, e.target.scrollHeight + 2) + 'px' }}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send() } }} />
        {text.trim() ? <Btn kind="main" type="submit" aria-label="Enviar"><ArrowUp size={18} /></Btn> : <Btn aria-label={label} title={label} onClick={talk}><Mic size={18} /></Btn>}</form>}
    </section>}
    <button className="fl-orb" aria-label={`${label}. Botón derecho para escribir.`} aria-pressed={talking} title={talking ? 'Pulsa para terminar' : 'Pulsa para hablar, botón derecho para escribir'}
      onPointerDown={e => { if (e.button === 0) from.current = [e.screenX, e.screenY]; if (e.button === 2) write(!open) }}
      onPointerMove={e => { const f = from.current; if (f && Math.hypot(e.screenX - f[0], e.screenY - f[1]) > 5) { from.current = null; if (!shown) void native('arrastra') } }}
      onPointerUp={() => { if (from.current) { from.current = null; talk() } }} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); talk() } }}><Face mood={mood} small /></button>
  </div>
}
