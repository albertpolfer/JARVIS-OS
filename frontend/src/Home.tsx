import { useEffect, useRef, useState } from 'react'
import { AudioLines, CornerDownLeft, PhoneOff, Plus, Square, Trash2, Volume2 } from 'lucide-react'
import { moodOf } from './mood'
import { Jobs, jobsOf } from './Jobs'
import { Face } from './face/Face'
import { act, api, ask, BUSY, decide, get, openConversation, set, toast, unqueue, useStore, type Approval } from './store'
import { ago, Btn, Danger, Rich, STATUS, WHERE } from './ui'
import { Show } from './Grafica'
import { follow, hush, quiet, speak, start, stop, unlock, useVoice } from './voice'

export function Permit({ a }: { a: Approval }) {
  const [busy, setBusy] = useState(false), online = useStore(s => s.link === 'online')
  const go = async (ok: boolean) => { setBusy(true); await decide(a.id, ok); setBusy(false) }
  const body = typeof a.args.content === 'string' ? a.args.content : typeof a.args.instruction === 'string' ? a.args.instruction : null
  const go2 = async () => { setBusy(true); await decide(a.id, true, true); setBusy(false) }
  return <div className="permit" role="group" aria-label="Permiso pendiente"><p>{a.reason}</p>{body && <pre>{body}</pre>}
    <div><Btn kind="main" disabled={busy || !online} onClick={() => go(true)}>Adelante</Btn><Btn disabled={busy || !online} onClick={() => go(false)}>No</Btn>{a.key && a.level !== 'always' && <Btn kind="bare" disabled={busy || !online} title="Se puede retirar en Ajustes" onClick={go2}>No preguntes más por esto</Btn>}</div></div>
}

export function Home() {
  const s = useStore(x => x), v = useVoice(), [typing, setTyping] = useState(false)
  const busy = s.tasks.filter(t => BUSY.includes(t.status)), on = v.phase !== 'idle' && !(v.phase === 'speaking' && !v.you && !v.jarvis)
  const mood = moodOf(s, v)
  const line = { offline: s.link === 'loading' ? 'Conectando con tu PC' : 'Tu PC no está disponible', listening: 'Te escucho', speaking: 'Hablando', attention: 'Necesito tu permiso', working: v.doing || (busy.length > 1 ? `${busy.length} encargos en marcha` : 'Trabajando en ello'), standby: 'A la espera. Di «Jarvis»', muted: 'Escríbeme lo que quieras', thinking: v.phase === 'connecting' ? v.doing || 'Un segundo' : v.phase === 'thinking' ? v.doing || 'Pensando' : busy.length > 1 ? `${busy.length} encargos en marcha` : 'Trabajando en ello', idle: 'A tu disposición, Albert' }[mood]
  const next = s.todos.filter(t => !t.done && t.due).sort((a, b) => a.due!.localeCompare(b.due!))[0]
  const m = s.metrics
  const mine = busy.find(t => t.origin === 'Voz')?.conversation_id
  useEffect(() => { if (mine) follow(mine) }, [mine])
  return <div className={`home ${typing && !on ? 'typing' : ''} ${on ? 'talking' : ''}`}>
    <div className="home-h"><h1 aria-live="polite">{line}</h1></div>
    <div className="core" role="img" aria-label={m ? `${line}. CPU ${Math.round(m.cpu)} %, RAM ${Math.round(m.ram)} %, disco ${Math.round(m.disk)} %.` : line}><Face mood={moodOf(s, v)} /></div>
    <div className="home-f">
      {s.approvals.map(a => <Permit key={a.id} a={a} />)}
      {on && <div className="said">{v.visual ? <Show v={v.visual} /> : v.phase === 'listening' && <p className="you">Habla cuando quieras. Puedes interrumpirme.</p>}</div>}
      {!s.approvals.length && !on && <div className="idle-only">
        {jobsOf(s).length ? <Jobs onOpen={() => { location.hash = 'centro' }} /> : busy[0] ? <a className="row" href="#centro" style={{ textDecoration: 'none', color: 'inherit' }}><span>{busy[0].title}<small>{s.logs[busy[0].id]?.at(-1)?.text ?? STATUS[busy[0].status]}</small></span><span className="tag go">{WHERE[busy[0].execution]}</span></a> : null}
        {next ? <a className="row" href="#centro" style={{ textDecoration: 'none', color: 'inherit' }}><span>{next.title}<small>Tu próxima tarea</small></span><span className="tag">{next.due!.split('-').reverse().slice(0, 2).join('/')}</span></a> : null}
        <div className="row"><span>{s.claude?.text ?? 'Comprobando Claude'}<small>{s.node ? `${s.node.name}, ${s.node.os}` : ''}</small></span></div>
      </div>}
    </div>
    <Talk onTyping={setTyping} />
  </div>
}

function Talk({ onTyping }: { onTyping: (v: boolean) => void }) {
  const s = useStore(x => x), v = useVoice(), [text, setText] = useState(''), end = useRef<HTMLDivElement>(null), box = useRef<HTMLTextAreaElement>(null), wait = useRef<string | null>(null)
  const list = s.current ? s.messages[s.current] : [], queued = s.outbox.filter(q => (q.conversation_id === s.current || !s.current) && !list?.some(m => m.task_id === q.client_id))
  const busy = s.tasks.filter(t => t.conversation_id === s.current && BUSY.includes(t.status))
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [list?.length, busy.length, s.current, queued.length])
  // Lee en alto solo la respuesta a lo que se acaba de pedir desde este dispositivo.
  useEffect(() => {
    const m = wait.current && list?.find(x => x.task_id === wait.current && x.role === 'assistant')
    if (m) { wait.current = null; void speak(m.text).catch(e => toast(e.message)) }
  }, [list])
  const send = async (t: string, spoken = false) => {
    if (!t.trim()) return
    const read = spoken || get().settings?.voice.reply
    if (read && s.voice?.tts) unlock()
    hush(); setText('')
    try { const id = await ask(t.trim()); wait.current = read && s.voice?.tts ? id : null; if (!id) toast('Guardado. Se enviará cuando tu PC esté disponible.') }
    catch (e) { setText(t); toast(e instanceof Error ? e.message : 'No se ha enviado.') }
  }
  const on = v.phase !== 'idle' && !!s.voice, mic = () => v.phase === 'idle' ? void start().catch(e => toast(e instanceof Error ? e.message : 'No he podido abrir el micrófono.')) : stop()
  useEffect(() => {   // Ctrl+Espacio: empezar o terminar la conversación
    const k = (e: KeyboardEvent) => { if (e.ctrlKey && e.code === 'Space' && !e.repeat) { e.preventDefault(); mic() } }
    addEventListener('keydown', k); return () => removeEventListener('keydown', k)
  })
  return <section className="talk" aria-label="Conversación">
    <div className="talk-h"><select aria-label="Conversación" value={s.current ?? ''} onChange={e => e.target.value ? void openConversation(e.target.value) : set({ current: null })}>
      {!s.current && <option value="">Conversación nueva</option>}{s.conversations.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select>
      <Btn kind="bare" aria-label="Conversación nueva" title="Conversación nueva" onClick={() => { set({ current: null }); box.current?.focus() }}><Plus size={20} /></Btn>
      {s.current && <Danger ask="Borrar" onYes={() => act(api(`/conversations/${s.current}`, 'DELETE'), 'Conversación borrada')}><Trash2 size={18} role="img" aria-label="Borrar conversación" /></Danger>}
    </div>
    <div className="stream">
      {!list?.length && !queued.length && <div className="empty"><p>Pídeme algo con tus palabras. Por ejemplo:</p><div className="acts" style={{ marginTop: 12 }}>{['¿Cómo va el PC?', 'Recuérdame mañana a las 9 ', '¿Qué tengo pendiente?', 'Investiga '].map(x => <Btn key={x} onClick={() => x.endsWith(' ') ? (setText(x), box.current?.focus()) : void send(x)}>{x.trim()}</Btn>)}</div></div>}
      {list?.map(m => <article key={m.id} className={`msg ${m.role}`}>{m.role === 'user' ? <p style={{ whiteSpace: 'pre-wrap' }}>{m.text}</p> : <><Rich text={m.text} /><Show v={m.data} />
        <footer><span>{ago(m.created)}</span>{s.voice?.tts && <Btn kind="bare" onClick={() => speak(m.text).catch(e => toast(e.message))}><Volume2 size={16} />Escuchar</Btn>}</footer></>}</article>)}
      {busy.filter(t => s.drafts[t.id]?.text).map(t => <article key={t.id} className="msg assistant"><Rich text={s.drafts[t.id].text} /></article>)}
      {busy.filter(t => t.status !== 'awaiting_approval').map(t => <div key={t.id} className="live" role="status"><span style={{ flex: 1 }}>{s.drafts[t.id]?.doing ?? s.logs[t.id]?.at(-1)?.text ?? STATUS[t.status]}</span><Btn kind="bare" onClick={() => act(api(`/tasks/${t.id}/cancel`, 'POST'))}>Parar</Btn></div>)}
      {queued.map(q => <article key={q.client_id} className="msg user" style={{ opacity: .75 }}><p>{q.text}</p><footer>Se enviará cuando tu PC esté disponible<Btn kind="bare" onClick={() => unqueue(q.client_id)}>Quitar</Btn></footer></article>)}
      <div ref={end} />
    </div>
    <form className="ask" onSubmit={e => { e.preventDefault(); void send(text) }}>
      <textarea ref={box} rows={1} value={text} aria-label="Mensaje para JARVIS" placeholder="Escribe a JARVIS" onFocus={() => onTyping(true)} onBlur={() => setTimeout(() => onTyping(false), 150)}
        onChange={e => { setText(e.target.value); e.target.style.height = 'auto'; e.target.style.height = e.target.scrollHeight + 2 + 'px' }} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(text) } }} />
      {v.phase === 'speaking' && <Btn aria-label="Callar" title="Callar" onClick={() => { quiet(); hush() }}><Square size={18} /></Btn>}
      {s.voice?.stt && s.voice.tts && <Btn className={on ? 'on' : ''} disabled={s.link !== 'online'} aria-label={on ? 'Terminar la conversación' : 'Conversar'} title={`${on ? 'Terminar' : 'Conversar'} (Ctrl+Espacio)`} onClick={mic}>{on ? <PhoneOff size={20} /> : <><AudioLines size={20} /><span className="word">Conversar</span></>}</Btn>}
      <Btn kind="main" type="submit" aria-label="Enviar" disabled={!text.trim()}><CornerDownLeft size={20} /></Btn>
    </form>
  </section>
}
