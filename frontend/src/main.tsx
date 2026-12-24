import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { AnimatePresence, motion, MotionConfig } from 'framer-motion'
import { Activity, AudioLines, Brain, FolderGit2, LayoutGrid, ListChecks, Maximize2, Menu, MessageSquare, Mic, MicOff, Minus, Settings, Users, X } from 'lucide-react'
import './index.css'
import './neural.css'
import './presence.css'
import './centro.css'
import './grafica.css'
import { Face } from './face/Face'
import { Escritorio } from './Escritorio'
import { Float } from './Float'
import { Fondo } from './Fondo'
import type { Mood } from './face/live'
import { Home } from './Home'
import { LABEL, moodOf } from './mood'
import { Mission } from './Mission'
import { SettingsView } from './SettingsView'
import { act, connect, FLOAT, pair, setCallHandler, setNoticeHandler, toast, useStore, wake } from './store'
import { Btn, Sheet } from './ui'
import { announce, called, ear, listen, useVoice } from './voice'
import { Agents, Command, Memory, Projects, Systems } from './Views'

const NAV = [
  ['escritorio', 'Inicio', AudioLines, Escritorio], ['conversacion', 'Chat', MessageSquare, Home], ['mision', 'Misión', LayoutGrid, Mission], ['centro', 'Centro', ListChecks, Command], ['proyectos', 'Proyectos', FolderGit2, Projects], ['memoria', 'Memoria', Brain, Memory],
  ['agentes', 'Agentes', Users, Agents], ['sistemas', 'Sistemas', Activity, Systems], ['ajustes', 'Ajustes', Settings, SettingsView],
] as const
const here = () => NAV.find(n => n[0] === location.hash.slice(1))?.[0] ?? 'escritorio'

const native = (window as unknown as { __TAURI_INTERNALS__?: { invoke(c: string, a?: object): Promise<unknown> } }).__TAURI_INTERNALS__
const win = (que: string) => void native?.invoke('ventana', { que }).catch(() => {})
/** La franja de arriba: qué es esto, cómo está JARVIS y el interruptor del micrófono, siempre a mano. En el PC hace además de marco: mueve la ventana y la minimiza, amplía o cierra. */
function Barra({ title, mood }: { title: string; mood: Mood }) {
  const voice = useStore(s => s.voice), link = useStore(s => s.link), node = useStore(s => s.node), v = useVoice(), off = voice?.state === 'off' && v.phase === 'idle'
  return <header className="barra"><span className="barra-t" onPointerDown={e => { if (e.button === 0 && e.detail < 2) win('arrastra') }} onDoubleClick={() => win('maximiza')}><b>JARVIS</b><em>{title}</em></span>
    <p className="barra-e"><i />{link === 'online' ? off ? '' : LABEL[mood] : 'Sin conexión'}{node && link === 'online' && <small>{node.name}</small>}</p>
    {voice?.wake && link === 'online' && <button type="button" className={`barra-m ${off ? 'off' : ''}`} aria-pressed={!off} title={off ? 'Encender el micrófono' : 'Apagar el micrófono de verdad'} onClick={() => void act(listen(off), off ? 'Micrófono encendido. Di «Jarvis».' : 'Micrófono apagado.')}>{off ? <MicOff size={15} /> : <Mic size={15} />}{off ? 'Micrófono apagado' : 'Te oigo'}</button>}
    {native && <><Btn kind="bare" aria-label="Minimizar" onClick={() => win('minimiza')}><Minus size={15} /></Btn><Btn kind="bare" aria-label="Ampliar" onClick={() => win('maximiza')}><Maximize2 size={13} /></Btn><Btn kind="bare" aria-label="Cerrar" className="cierra" onClick={() => win('cierra')}><X size={16} /></Btn></>}</header>
}

function Gate() {
  const [code, setCode] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const go = async (c: string) => { setBusy(true); setErr(''); try { await pair(c) } catch (e) { setErr((e as Error).message) } setBusy(false) }
  useEffect(() => { const m = /^#vincular=([\w-]+)$/.exec(location.hash); if (m) { history.replaceState(null, '', location.pathname); void go(m[1]) } }, [])
  return <div className="gate"><div className="core"><Face mood={busy ? 'thinking' : 'standby'} /></div><h1>Vincula este dispositivo</h1><p style={{ maxWidth: '36ch', color: 'var(--dim)' }}>Pide un código en Ajustes, en un dispositivo ya vinculado, o con scripts\pair.ps1 en el PC.</p>
    <form onSubmit={e => { e.preventDefault(); void go(code) }}><input value={code} onChange={e => setCode(e.target.value)} aria-label="Código" placeholder="XXXXX-XXXXX" autoComplete="one-time-code" autoCapitalize="characters" maxLength={11} required /><Btn kind="main" type="submit" disabled={busy}>Vincular</Btn>{err && <p role="alert" className="late">{err}</p>}</form></div>
}

function App() {
  const link = useStore(s => s.link), pend = useStore(s => s.approvals.length), note = useStore(s => s.toast), node = useStore(s => s.node), at = useStore(s => s.outbox.length), mood = moodOf(useStore(s => s), useVoice()), [view, setView] = useState(here), [shown, setShown] = useState(view), [more, setMore] = useState(false)
  useEffect(() => { const f = () => { setView(here()); setMore(false) }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  if (link === 'unpaired') return <><Fondo mood="standby" />{native && <Barra title="" mood="offline" />}<Gate />{note && <div className="toast" role="status">{note}</div>}</>
  const [, title, , V] = NAV.find(n => n[0] === view)!
  return <MotionConfig reducedMotion="user"><Fondo mood={mood} /><div className={`app ${mood}`}><Barra title={title} mood={mood} />
    <nav className="rail" aria-label="Secciones">{NAV.map(([id, label, Icon], i) => <a key={id} href={'#' + id} className={i > 4 ? 'sec' : ''} aria-current={view === id ? 'page' : undefined}><Icon size={20} strokeWidth={1.5} aria-hidden /><span>{label}</span>{id === 'centro' && pend > 0 && <sup aria-label={`${pend} permisos pendientes`}>{pend}</sup>}</a>)}
      <a href="#mas" className="more" aria-current={NAV.findIndex(n => n[0] === view) > 4 ? 'page' : undefined} onClick={e => { e.preventDefault(); setMore(true) }}><Menu size={22} strokeWidth={1.6} aria-hidden />Más</a></nav>
    <main id="main" className={shown === 'conversacion' ? 'fixed-view' : shown === 'escritorio' ? 'escena-view' : ''}>{link === 'offline' && <div className="corte" role="status"><span style={{ flex: 1, minWidth: 220 }}>{navigator.onLine ? `No llego a ${node?.name ?? 'tu PC'}. Puede estar apagado o sin conexión.` : 'Este dispositivo no tiene conexión.'} {at ? `${at} ${at === 1 ? 'mensaje' : 'mensajes'} en espera.` : 'Puedes leer y dejarme mensajes.'}</span><Btn onClick={wake}>Reintentar</Btn></div>}
      <AnimatePresence mode="wait" initial={false} onExitComplete={() => setShown(view)}><motion.div key={view} className="view" initial={{ opacity: 0, scale: .985, filter: 'blur(5px)' }} animate={{ opacity: 1, scale: 1, filter: 'blur(0px)' }} exit={{ opacity: 0, scale: 1.01, filter: 'blur(4px)' }} transition={{ duration: 0.2, ease: [.2, .8, .2, 1] }}><V /></motion.div></AnimatePresence></main>
    <Sheet open={more} title="Más" onClose={() => setMore(false)}>{NAV.slice(5).map(([id, label, Icon]) => <a key={id} href={'#' + id} className="row" style={{ color: 'inherit', textDecoration: 'none' }}><Icon size={20} aria-hidden /><span className="grow">{label}</span></a>)}</Sheet>
    {note && <div className="toast" role="status">{note}</div>}
  </div></MotionConfig>
}

setNoticeHandler(n => {
  if (n.quiet) return      // queda en el panel, sin interrumpir
  if (FLOAT && n.say) announce(n.say)
  if (n.level === 'approval' && document.visibilityState === 'visible') return
  if (FLOAT) { if (n.level !== 'approval') toast(n.body ? `${n.title}. ${n.body}`.slice(0, 220) : n.title); return }
  if (document.visibilityState === 'visible') toast(n.title)
})
setCallHandler(called, ear)
addEventListener('online', wake)
document.addEventListener('visibilitychange', () => { if (!document.hidden) wake() })
if (FLOAT) document.documentElement.classList.add('flotante')
else if ('serviceWorker' in navigator && import.meta.env.PROD) void navigator.serviceWorker.register('/sw.js')
void navigator.storage?.persist?.()
void connect()
createRoot(document.getElementById('root')!).render(<StrictMode>{FLOAT ? <Float /> : <App />}</StrictMode>)
