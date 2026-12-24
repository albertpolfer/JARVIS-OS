import { useEffect, useState, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { act, api, set, toast, useStore, type Settings as S, type VoiceInfo } from './store'
import { ago, Btn, Danger, Field, Panel, Switch } from './ui'
import { listen, record, speak } from './voice'

const save = (p: Partial<Omit<S, 'tools'>>) => act(api<S>('/settings', 'PUT', p).then(settings => { set({ settings }); return settings }))
/** De viva voz se ajusta más fino que con la lista: se enseña el paso más cercano. */
const near = (l: number[], v: number) => l.reduce((a, b) => Math.abs(b - v) < Math.abs(a - v) ? b : a)
type Dev = { id: number; name: string }

async function enablePush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) throw new Error('En el iPhone, añade antes JARVIS a la pantalla de inicio y ábrelo desde ahí.')
  if (await Notification.requestPermission() !== 'granted') throw new Error('No has permitido los avisos en este dispositivo.')
  const reg = await navigator.serviceWorker.ready, { key } = await api<{ key: string }>('/push/key')
  const raw = Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw })
  await api('/push', 'POST', sub.toJSON())
}

/** Lo que Albert ya ha autorizado y sigue valiendo. Se retira con un clic. */
function Granted() {
  const [l, setL] = useState<{ key: string; forever: boolean; until: number | null }[]>([]), pull = () => void api<typeof l>('/permissions').then(setL).catch(() => {})
  useEffect(pull, [])
  return <>{l.map(p => <div className="row" key={p.key}><span style={{ overflowWrap: 'anywhere' }}>{p.key.replace(':', ': ')}<small>{p.forever ? 'Siempre' : `Hasta el ${new Date(p.until! * 1000).toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })}`}</small></span><Btn kind="bare" onClick={async () => { await act(api('/permissions/revoke', 'POST', { key: p.key }), 'Volveré a preguntar'); pull() }}>Retirar</Btn></div>)}
    {!l.length && <p className="empty">Aún no has dado permisos que se recuerden.</p>}</>
}

function List({ items, add, remove, placeholder, children }: { items: string[]; add: (v: string) => Promise<unknown>; remove: (v: string) => void; placeholder: string; children?: ReactNode }) {
  const [v, setV] = useState('')
  return <>{items.map(x => <div className="row" key={x}><span style={{ overflowWrap: 'anywhere' }}>{x}</span><Btn kind="bare" aria-label={`Quitar ${x}`} onClick={() => remove(x)}><X size={18} /></Btn></div>)}{children}
    <form className="acts" style={{ paddingTop: 10, flexWrap: 'nowrap' }} onSubmit={async e => { e.preventDefault(); if (v.trim() && await add(v.trim())) setV('') }}><input value={v} onChange={e => setV(e.target.value)} placeholder={placeholder} aria-label={placeholder} /><Btn type="submit">Añadir</Btn></form></>
}

const TABS = [['trato', 'Trato'], ['voz', 'Voz'], ['autonomia', 'Autonomía'], ['cerebro', 'Cerebro'], ['equipo', 'Equipo']] as const
const PHRASES = ['Hola, Jarvis. Soy Albert y esta es mi voz de todos los días.', 'Mañana por la mañana quiero repasar los correos y la agenda con calma.', 'Si oyes la tele o a otra persona, no le hagas caso: el que manda soy yo.']
/** Enseñarle su voz: tres frases, y la huella se queda en el PC. */
function MiVoz({ who, on, save }: { who: { ready: boolean; known: boolean }; on: boolean; save: (v: boolean) => void }) {
  const [step, setStep] = useState(-1), [vol, setVol] = useState(0)
  const go = async () => {
    try { const takes: string[] = []; for (let i = 0; i < PHRASES.length; i++) { setStep(i); takes.push(await record(setVol)) } setStep(3); await api('/voice/who', 'POST', { takes }); toast('Ya te conozco la voz.') }
    catch (e) { toast(e instanceof Error ? e.message : 'No ha salido bien.') }
    setStep(-1); setVol(0)
  }
  if (step >= 0) return <div className="lee" role="status"><small>{step < 3 ? `Lee en voz alta, ${step + 1} de 3` : 'Aprendiendo tu voz…'}</small><p>{PHRASES[step] ?? ''}</p><i style={{ transform: `scaleX(${step < 3 ? vol : 1})` }} /></div>
  return <><Switch on={on} disabled={!who.known} onChange={save} label="Hacer caso solo a mi voz" hint={who.known ? 'Ayuda a no contestar a la tele o a otra gente, pero no es una cerradura: una voz parecida puede pasar. Apagarle el micrófono puede cualquiera.' : who.ready ? 'Antes tiene que aprender tu voz: tres frases, medio minuto.' : 'Falta el modelo que distingue voces. Ejecuta scripts\\install-voice.ps1.'} />
    <div className="acts"><Btn disabled={!who.ready} onClick={() => void go()}>{who.known ? 'Volver a enseñársela' : 'Enseñarle mi voz'}</Btn>{who.known && <Danger onYes={() => void act(api('/voice/who', 'DELETE'), 'Huella borrada')}>Borrar mi huella</Danger>}</div></>
}
export function SettingsView() {
  const [tab, setTab] = useState('trato'), s = useStore(x => x), c = s.settings, [code, setCode] = useState<string | null>(null), [v, setV] = useState<(VoiceInfo & { devices: { input: Dev[] } }) | null>(null), [tenant, setTenant] = useState(c?.azure.tenant ?? ''), [vault, setVault] = useState(c?.vault ?? '')
  useEffect(() => { if (s.link === 'online') void api<typeof v>('/voice').then(setV).catch(() => {}) }, [s.link])
  if (!c || s.link !== 'online') return <div className="page"><header><h1>Ajustes</h1></header><p className="empty">Los ajustes se guardan en tu PC. Vuelve cuando esté disponible.</p></div>
  const voice = (p: Partial<S['voice']>) => save({ voice: { ...c.voice, ...p } as S['voice'] }), listening = !!s.voice && s.voice.state !== 'off', host = c.hosts[0]
  const dev = (id: string) => id === '' ? null : Number(id)
  return <div className="page"><header><h1>Ajustes</h1></header>
    <div className="seg" role="group" aria-label="Apartados">{TABS.map(([k, l]) => <button type="button" key={k} aria-pressed={tab === k} onClick={() => setTab(k)}>{l}</button>)}</div>
    <div className={`cols aj-${tab}`}>
    {tab === 'trato' && <>
      <Panel title="Carácter"><div className="form" style={{ paddingTop: 12 }}><Field label="Humor" hint="El carácter es el mismo con cualquier modelo."><select value={c.persona.humor} onChange={e => save({ persona: { ...c.persona, humor: Number(e.target.value) as 0 | 1 | 2 } })}><option value={2}>Que me vacile</option><option value={1}>Ironía fina</option><option value={0}>Sobrio</option></select></Field>
      <Field label="Cómo te llama, además de Albert"><input defaultValue={c.persona.title} maxLength={20} onBlur={e => { if (e.target.value !== c.persona.title) void save({ persona: { ...c.persona, title: e.target.value.trim() } }) }} /></Field></div>
      <Switch on={c.learn} onChange={learn => save({ learn })} label="Aprender de las conversaciones" hint="Al acabar cada una guarda un resumen y lo que conviene recordar. Gasta un poco de tu plan." /></Panel>
      <Panel title="Iniciativa"><div className="form" style={{ paddingTop: 12 }}><Field label="Cuánto habla sin que le pregunten" hint={{ silencio: 'Solo tus recordatorios y los permisos que necesite. Lo demás queda en el panel.', discreto: 'Además, avisa si algo va mal.', normal: 'Además, te da el parte de la mañana y te dice cuándo acaba un encargo o si algo falla una y otra vez.', iniciativa: 'Además, mira tu agenda cada mañana (solo lectura, gasta un poco de tu plan), cierra el día contigo, te recuerda lo que dejaste a medias, propone hacer solo lo que pides a menudo y te manda a descansar.' }[c.proactive.level]}><select value={c.proactive.level} onChange={e => save({ proactive: { ...c.proactive, level: e.target.value as S['proactive']['level'] } })}><option value="silencio">Silencio</option><option value="discreto">Discreto</option><option value="normal">Normal</option><option value="iniciativa">Con iniciativa</option></select></Field>
        <div className="two">{([['from', 'No molestar desde las'], ['to', 'hasta las']] as const).map(([k, l]) => <Field key={k} label={l}><select value={c.proactive[k]} onChange={e => save({ proactive: { ...c.proactive, [k]: Number(e.target.value) } })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{h}:00</option>)}</select></Field>)}</div></div>
        <Switch on={c.proactive.aloud} onChange={aloud => save({ proactive: { ...c.proactive, aloud } })} label="Decir los recordatorios en voz alta" hint="Solo con el micrófono encendido y fuera de las horas de no molestar." /></Panel>
      <Panel title="Dispositivos">{s.devices.map(d => <div className="row" key={d.id}><span><b>{d.name}</b><small>{d.id === s.me ? 'Este dispositivo' : d.online ? 'Conectado' : `Visto ${ago(d.last_seen).toLowerCase()}`}</small></span><Danger ask="Desvincular" onYes={() => act(api(`/devices/${d.id}`, 'DELETE'), 'Desvinculado')}>Quitar</Danger></div>)}
      <div className="form" style={{ paddingTop: 12 }}>{code ? <><p>{host ? <>Abre <b>https://{host}</b> en el iPhone, con Tailscale activado, y escribe:</> : 'Escribe este código en el otro dispositivo:'}</p><p className="code">{code}</p><small>Vale 10 minutos y un solo uso.{!host && ' Para usar el iPhone, configura antes el acceso remoto con scripts\\remote-access.ps1.'}</small></> : <Btn onClick={async () => { const r = await act(api<{ code: string }>('/devices/code', 'POST')); if (r) setCode(r.code) }}>Vincular otro dispositivo</Btn>}
        <Btn onClick={() => act(enablePush(), 'Avisos activados')}>Recibir avisos en este dispositivo</Btn></div></Panel>
    </>}
    {tab === 'voz' && <>
      <Panel title="Voz">{v && !(v.stt && v.tts) && <p className="empty">Falta instalar la voz. Ejecuta scripts\install-voice.ps1 en el PC.</p>}
      <Switch on={listening} disabled={!s.voice?.wake || !s.voice?.stt} onChange={on => act(listen(on))} label="Esperar a que digas «Jarvis»" hint={s.voice?.error || 'El micrófono del PC queda abierto y las frases se entienden aquí: si no van con él, se olvidan. Apagado, se cierra de verdad y sigue así al reiniciar.'} />
      {s.voice && <MiVoz who={s.voice.who} on={c.voice.only_me} save={only_me => void voice({ only_me })} />}
      <Switch on={c.voice.reply} disabled={!s.voice?.tts} onChange={reply => voice({ reply })} label="Leer en alto lo que pido escribiendo" />
      <div className="form" style={{ paddingTop: 12 }}><div className="two"><Field label="Voz de JARVIS"><select value={c.voice.voice} onChange={e => voice({ voice: e.target.value })}>{v?.voices.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><Field label="Velocidad"><select value={near([0.8, 0.9, 1, 1.1, 1.25, 1.5], c.voice.speed)} onChange={e => voice({ speed: Number(e.target.value) })}>{[0.8, 0.9, 1, 1.1, 1.25, 1.5].map(x => <option key={x} value={x}>{x.toLocaleString('es-ES')}</option>)}</select></Field></div>
        <Field label="Volumen de su voz" hint="Independiente del volumen de Windows."><select value={near([.5, .75, 1, 1.25, 1.6], c.voice.volume)} onChange={e => voice({ volume: Number(e.target.value) })}>{[[.5, 'Bajo'], [.75, 'Suave'], [1, 'Normal'], [1.25, 'Alto'], [1.6, 'Muy alto']].map(([n, t]) => <option key={n} value={n}>{t}</option>)}</select></Field>
        <div className="two"><Field label="Modelo al hablar" hint="Sonnet es el más ágil."><select value={c.voice.model} onChange={e => voice({ model: e.target.value })}><option value="haiku">Haiku</option><option value="sonnet">Sonnet</option><option value="opus">Opus</option></select></Field>
          <Field label="Sensibilidad a «Jarvis»" hint="Alta salta con más facilidad."><select value={c.voice.wake_threshold} onChange={e => voice({ wake_threshold: Number(e.target.value) })}><option value={0.7}>Baja</option><option value={0.5}>Normal</option><option value={0.3}>Alta</option></select></Field></div>
        <div className="two"><Field label="Tras «Jarvis», te atiende"><select value={c.voice.follow} onChange={e => voice({ follow: Number(e.target.value) })}>{[8, 12, 20, 30].map(n => <option key={n} value={n}>{n} segundos</option>)}</select></Field><Field label="Una conversación aguanta"><select value={c.voice.talk} onChange={e => voice({ talk: Number(e.target.value) })}>{[[60, '1 minuto'], [180, '3 minutos'], [600, '10 minutos']].map(([n, t]) => <option key={n} value={n}>{t} en silencio</option>)}</select></Field></div>
        <Field label="Micrófono de la espera"><select value={c.voice.input ?? ''} onChange={e => voice({ input: dev(e.target.value) })}><option value="">El de Windows</option>{v?.devices.input.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
        <Btn disabled={!s.voice?.tts} onClick={() => speak('Hola, Albert. Todos los sistemas están a tu disposición.').catch(e => toast(e.message))}>Probar la voz</Btn></div></Panel>
    </>}
    {tab === 'autonomia' && <>
      <Panel title="Autonomía"><div className="form" style={{ paddingTop: 12 }}><Field label="Cuánto hace sin preguntar" hint="En cualquier caso pregunta antes de borrar en masa, tocar la seguridad, enviar algo fuera o hacer algo irreversible."><select value={c.autonomy} onChange={e => save({ autonomy: e.target.value as S['autonomy'] })}><option value="alta">Alta: lo habitual lo hace y lo apunta</option><option value="prudente">Prudente: pregunta antes de casi todo</option></select></Field>
      <div className="two"><Field label="Instalaciones"><select value={c.installs} onChange={e => save({ installs: e.target.value as S['installs'] })}><option value="preguntar">Preguntar siempre</option><option value="proyectos">Librerías de proyectos, sin preguntar</option><option value="todo">También programas</option></select></Field>
        <Field label="Trabajos a la vez"><select value={c.parallel} onChange={e => save({ parallel: Number(e.target.value) })}>{[1, 2, 3, 4, 5, 6].map(n => <option key={n}>{n}</option>)}</select></Field></div></div>
      <h3 style={{ marginTop: 14 }}>Permisos que recuerda</h3><Granted /></Panel>
      <Panel title="Permisos"><p className="empty">Activa una acción para que no pregunte. Las más delicadas preguntan siempre.</p>{c.tools.map(t => <Switch key={t.name} label={t.description} hint={t.level === 'always' ? 'Siempre pregunta' : undefined} disabled={t.level === 'always'} on={c.auto_supervised.includes(t.name)} onChange={on => save({ auto_supervised: on ? [...c.auto_supervised, t.name] : c.auto_supervised.filter(x => x !== t.name) })} />)}</Panel>
      <Panel title="Carpetas autorizadas"><p className="empty">JARVIS solo lee y escribe aquí. Los archivos que parecen guardar claves siguen bloqueados.</p><List items={c.roots} placeholder="C:\Proyectos" add={x => save({ roots: [...c.roots, x] })} remove={x => save({ roots: c.roots.filter(r => r !== x) })} /></Panel>
      <Panel title="Aplicaciones que puede abrir"><List items={Object.entries(c.apps).map(([k, x]) => `${k} = ${x}`)} placeholder="nombre = programa.exe" add={async x => { const [k, ...r] = x.split('='); if (!r.length) { toast('Escribe nombre = programa.exe'); return null } return save({ apps: { ...c.apps, [k.trim()]: r.join('=').trim() } }) }} remove={x => save({ apps: Object.fromEntries(Object.entries(c.apps).filter(([k, y]) => `${k} = ${y}` !== x)) })} /></Panel>
    </>}
    {tab === 'cerebro' && <>
      <Panel title="Cerebro"><div className="form" style={{ paddingTop: 12 }}><Field label="Con qué piensa" hint="«Automático» usa Claude y, si llega al límite o no hay conexión, sigue con el modelo de LM Studio u Ollama de este PC."><select value={c.brain} onChange={e => save({ brain: e.target.value as S['brain'] })}><option value="auto">Automático</option><option value="claude">Solo Claude</option><option value="local">Solo el modelo de este PC</option></select></Field>
      <Field label="Modelo local" hint="Vacío: el que esté cargado."><input defaultValue={c.local.model} onBlur={e => { if (e.target.value !== c.local.model) void save({ local: { ...c.local, model: e.target.value.trim() } }) }} /></Field></div></Panel>
      <Panel title="Claude"><div className="row"><span>{s.claude?.text}</span><Btn onClick={() => act(api<typeof s.claude>('/claude/check', 'POST').then(claude => set({ claude })))}>Comprobar</Btn></div>
      <Switch on={c.claude_enabled} onChange={claude_enabled => save({ claude_enabled })} label="Usar Claude para razonar" hint="Usa tu plan. JARVIS nunca usa una clave de API de pago." />
      <Field label="Modelo" hint="Haiku gasta menos de tu plan; Opus, más."><select value={c.claude_model} onChange={e => save({ claude_model: e.target.value })}><option value="haiku">Haiku</option><option value="sonnet">Sonnet</option><option value="opus">Opus</option></select></Field>
      <Switch on={c.cloud_private} onChange={cloud_private => save({ cloud_private })} label="Compartir archivos y memoria sin preguntar" hint="Apagado, te pido permiso cada vez que un dato privado vaya a salir hacia Claude." /></Panel>
      <Panel title="MegaMind"><p className={s.vault && !s.vault.ok ? 'late empty' : 'empty'}>{s.vault?.at ? `Última sincronización: ${s.vault.text}, ${ago(new Date(s.vault.at * 1000).toISOString()).toLowerCase()}.` : 'Aún no se ha sincronizado.'}</p>
        <form className="acts" style={{ flexWrap: 'nowrap' }} onSubmit={e => { e.preventDefault(); void save({ vault: vault.trim() }).then(r => r && toast('Guardado')) }}><input value={vault} onChange={e => setVault(e.target.value)} aria-label="Carpeta de MegaMind" placeholder="C:\Users\...\MegaMind" /><Btn type="submit">Guardar</Btn></form>
        <Switch on={c.vault_memory} onChange={vault_memory => save({ vault_memory })} label="Copiar ahí la memoria de JARVIS" hint="Solo los recuerdos confirmados que se pueden compartir. El original sigue en este PC." /></Panel>
    </>}
    {tab === 'equipo' && <>
      <Panel title="Vigilancia"><Switch on={c.guardian.enabled} onChange={enabled => save({ guardian: { ...c.guardian, enabled } })} label="Avisar si el PC tiene problemas" hint={`Con menos del ${c.guardian.disk_free_pct} % de disco libre o la RAM por encima del ${c.guardian.ram_pct} %.`} /></Panel>
      <Panel title="Privacidad"><Field label="Borrar conversaciones antiguas"><select value={c.retention_days} onChange={e => save({ retention_days: Number(e.target.value) })}><option value={7}>Tras 7 días sin usarse</option><option value={30}>Tras 30 días</option><option value={90}>Tras 90 días</option><option value={365}>Tras un año</option><option value={0}>Nunca</option></select></Field></Panel>
      <Panel title="Azure y Microsoft 365"><form className="form" style={{ paddingTop: 8 }} onSubmit={e => { e.preventDefault(); void save({ azure: { tenant } }).then(r => r && toast('Guardado')) }}><Field label="Identificador del tenant" hint="Solo lectura y con un inicio de sesión propio, separado del tuyo. Los pasos están en docs\GUIA.md."><input value={tenant} onChange={e => setTenant(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" /></Field><Btn type="submit">Guardar tenant</Btn></form></Panel>
    </>}
  </div></div>
}
