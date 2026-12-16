import { useEffect, useState, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { act, api, set, toast, useStore, type Settings as S, type VoiceInfo } from './store'
import { ago, Btn, Danger, Field, Panel, Switch } from './ui'
import { speak } from './voice'

const save = (p: Partial<Omit<S, 'tools'>>) => act(api<S>('/settings', 'PUT', p).then(settings => { set({ settings }); return settings }))
type Dev = { id: number; name: string }

async function enablePush() {
  if (!('serviceWorker' in navigator) || !('PushManager' in window)) throw new Error('En el iPhone, añade antes JARVIS a la pantalla de inicio y ábrelo desde ahí.')
  if (await Notification.requestPermission() !== 'granted') throw new Error('No has permitido los avisos en este dispositivo.')
  const reg = await navigator.serviceWorker.ready, { key } = await api<{ key: string }>('/push/key')
  const raw = Uint8Array.from(atob(key.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0))
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: raw })
  await api('/push', 'POST', sub.toJSON())
}

function List({ items, add, remove, placeholder, children }: { items: string[]; add: (v: string) => Promise<unknown>; remove: (v: string) => void; placeholder: string; children?: ReactNode }) {
  const [v, setV] = useState('')
  return <>{items.map(x => <div className="row" key={x}><span style={{ overflowWrap: 'anywhere' }}>{x}</span><Btn kind="bare" aria-label={`Quitar ${x}`} onClick={() => remove(x)}><X size={18} /></Btn></div>)}{children}
    <form className="acts" style={{ paddingTop: 10, flexWrap: 'nowrap' }} onSubmit={async e => { e.preventDefault(); if (v.trim() && await add(v.trim())) setV('') }}><input value={v} onChange={e => setV(e.target.value)} placeholder={placeholder} aria-label={placeholder} /><Btn type="submit">Añadir</Btn></form></>
}

export function SettingsView() {
  const s = useStore(x => x), c = s.settings, [code, setCode] = useState<string | null>(null), [v, setV] = useState<(VoiceInfo & { devices: { input: Dev[]; output: Dev[] } }) | null>(null), [tenant, setTenant] = useState(c?.azure.tenant ?? '')
  useEffect(() => { if (s.link === 'online') void api<typeof v>('/voice').then(setV).catch(() => {}) }, [s.link])
  if (!c || s.link !== 'online') return <div className="page"><header><h1>Ajustes</h1></header><p className="empty">Los ajustes se guardan en tu PC. Vuelve cuando esté disponible.</p></div>
  const voice = (p: Partial<S['voice']>) => save({ voice: { ...c.voice, ...p } as S['voice'] }), listening = !!s.voice && s.voice.state !== 'off', host = c.hosts[0]
  const dev = (id: string) => id === '' ? null : Number(id)
  return <div className="page"><header><h1>Ajustes</h1></header><div className="cols">
    <Panel title="Dispositivos">{s.devices.map(d => <div className="row" key={d.id}><span><b>{d.name}</b><small>{d.id === s.me ? 'Este dispositivo' : d.online ? 'Conectado' : `Visto ${ago(d.last_seen).toLowerCase()}`}</small></span><Danger ask="Desvincular" onYes={() => act(api(`/devices/${d.id}`, 'DELETE'), 'Desvinculado')}>Quitar</Danger></div>)}
      <div className="form" style={{ paddingTop: 12 }}>{code ? <><p>{host ? <>Abre <b>https://{host}</b> en el iPhone, con Tailscale activado, y escribe:</> : 'Escribe este código en el otro dispositivo:'}</p><p className="code">{code}</p><small>Vale 10 minutos y un solo uso.{!host && ' Para usar el iPhone, configura antes el acceso remoto con scripts\\remote-access.ps1.'}</small></> : <Btn onClick={async () => { const r = await act(api<{ code: string }>('/devices/code', 'POST')); if (r) setCode(r.code) }}>Vincular otro dispositivo</Btn>}
        <Btn onClick={() => act(enablePush(), 'Avisos activados')}>Recibir avisos en este dispositivo</Btn></div></Panel>
    <Panel title="Claude"><div className="row"><span>{s.claude?.text}</span><Btn onClick={() => act(api<typeof s.claude>('/claude/check', 'POST').then(claude => set({ claude })))}>Comprobar</Btn></div>
      <Switch on={c.claude_enabled} onChange={claude_enabled => save({ claude_enabled })} label="Usar Claude para razonar" hint="Usa tu plan. JARVIS nunca usa una clave de API de pago." />
      <Field label="Modelo" hint="Haiku gasta menos de tu plan; Opus, más."><select value={c.claude_model} onChange={e => save({ claude_model: e.target.value })}><option value="haiku">Haiku</option><option value="sonnet">Sonnet</option><option value="opus">Opus</option></select></Field>
      <Switch on={c.cloud_private} onChange={cloud_private => save({ cloud_private })} label="Compartir archivos y memoria sin preguntar" hint="Apagado, te pido permiso cada vez que un dato privado vaya a salir hacia Claude." /></Panel>
    <Panel title="Voz">{v && !(v.stt && v.tts) && <p className="empty">Falta instalar la voz. Ejecuta scripts\install-voice.ps1 en el PC.</p>}
      <Switch on={listening} disabled={!s.voice?.wake || !s.voice?.stt} onChange={on => act(api(`/voice/wake/${on ? 'on' : 'off'}`, 'POST'))} label="Escuchar «Hey Jarvis» en el PC" hint={s.voice?.error || 'Deja el micrófono del PC abierto. Nada se graba en disco y se apaga al reiniciar.'} />
      <Switch on={c.voice.reply} disabled={!s.voice?.tts} onChange={reply => voice({ reply })} label="Leer siempre las respuestas" />
      <div className="form" style={{ paddingTop: 12 }}><div className="two"><Field label="Voz"><select value={c.voice.voice} onChange={e => voice({ voice: e.target.value })}>{[...new Set([c.voice.voice, ...(v?.voices ?? [])])].map(x => <option key={x}>{x}</option>)}</select></Field><Field label="Velocidad"><select value={c.voice.speed} onChange={e => voice({ speed: Number(e.target.value) })}>{[0.8, 0.9, 1, 1.1, 1.25, 1.5].map(x => <option key={x} value={x}>{x.toLocaleString('es-ES')}</option>)}</select></Field></div>
        <div className="two"><Field label="Precisión al oírte" hint="Más grande, más lento."><select value={c.voice.stt} onChange={e => voice({ stt: e.target.value })}>{[...new Set([c.voice.stt, ...(v?.models ?? [])])].map(x => <option key={x} value={x}>{({ tiny: 'Mínima', base: 'Básica', small: 'Buena', medium: 'Alta' } as Record<string, string>)[x] ?? x}</option>)}</select></Field>
          <Field label="«Hey Jarvis»" hint="Alta salta con más facilidad."><select value={c.voice.wake_threshold} onChange={e => voice({ wake_threshold: Number(e.target.value) })}><option value={0.7}>Baja</option><option value={0.5}>Normal</option><option value={0.3}>Alta</option></select></Field></div>
        <Field label="Micrófono del PC"><select value={c.voice.input ?? ''} onChange={e => voice({ input: dev(e.target.value) })}><option value="">El de Windows</option>{v?.devices.input.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
        <Field label="Altavoz del PC"><select value={c.voice.output ?? ''} onChange={e => voice({ output: dev(e.target.value) })}><option value="">El de Windows</option>{v?.devices.output.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>
        <Btn disabled={!s.voice?.tts} onClick={() => speak('Hola, Albert. Todos los sistemas están a tu disposición.').catch(e => toast(e.message))}>Probar la voz</Btn></div></Panel>
    <Panel title="Carpetas autorizadas"><p className="empty">JARVIS solo lee y escribe aquí. Los archivos que parecen guardar claves siguen bloqueados.</p><List items={c.roots} placeholder="C:\Proyectos" add={x => save({ roots: [...c.roots, x] })} remove={x => save({ roots: c.roots.filter(r => r !== x) })} /></Panel>
    <Panel title="Permisos"><p className="empty">Activa una acción para que no pregunte. Las más delicadas preguntan siempre.</p>{c.tools.map(t => <Switch key={t.name} label={t.description} hint={t.level === 'always' ? 'Siempre pregunta' : undefined} disabled={t.level === 'always'} on={c.auto_supervised.includes(t.name)} onChange={on => save({ auto_supervised: on ? [...c.auto_supervised, t.name] : c.auto_supervised.filter(x => x !== t.name) })} />)}</Panel>
    <div style={{ display: 'grid', gap: 30 }}>
      <Panel title="Aplicaciones que puede abrir"><List items={Object.entries(c.apps).map(([k, x]) => `${k} = ${x}`)} placeholder="nombre = programa.exe" add={async x => { const [k, ...r] = x.split('='); if (!r.length) { toast('Escribe nombre = programa.exe'); return null } return save({ apps: { ...c.apps, [k.trim()]: r.join('=').trim() } }) }} remove={x => save({ apps: Object.fromEntries(Object.entries(c.apps).filter(([k, y]) => `${k} = ${y}` !== x)) })} /></Panel>
      <Panel title="Vigilancia"><Switch on={c.guardian.enabled} onChange={enabled => save({ guardian: { ...c.guardian, enabled } })} label="Avisar si el PC tiene problemas" hint={`Con menos del ${c.guardian.disk_free_pct} % de disco libre o la RAM por encima del ${c.guardian.ram_pct} %.`} /></Panel>
      <Panel title="Privacidad"><Field label="Borrar conversaciones antiguas"><select value={c.retention_days} onChange={e => save({ retention_days: Number(e.target.value) })}><option value={7}>Tras 7 días sin usarse</option><option value={30}>Tras 30 días</option><option value={90}>Tras 90 días</option><option value={365}>Tras un año</option><option value={0}>Nunca</option></select></Field></Panel>
      <Panel title="Azure y Microsoft 365"><form className="form" style={{ paddingTop: 8 }} onSubmit={e => { e.preventDefault(); void save({ azure: { tenant } }).then(r => r && toast('Guardado')) }}><Field label="Identificador del tenant" hint="Solo lectura y con un inicio de sesión propio, separado del tuyo. Los pasos están en docs\GUIA.md."><input value={tenant} onChange={e => setTenant(e.target.value)} placeholder="00000000-0000-0000-0000-000000000000" /></Field><Btn type="submit">Guardar tenant</Btn></form></Panel>
    </div></div></div>
}
