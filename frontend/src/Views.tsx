import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import { Download, List, Orbit, Pencil, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { act, api, ask, BUSY, trail, useStore, type Agent, type Approval, type Memory as Mem, type Project, type Schedule, type Task, type TaskLog, type Todo, type Visual } from './store'
import { ago, Btn, Danger, due, Empty, Field, Meter, Panel, Rich, Sheet, STATUS, Switch, WHERE } from './ui'
import { Constelacion } from './Constelacion'
import { Show } from './Grafica'
import { Permit } from './Home'
import { Jobs, jobsOf } from './Jobs'

export const Page = ({ title, side, children }: { title: string; side?: ReactNode; children: ReactNode }) => <div className="page"><header><h1>{title}</h1>{side}</header>{children}</div>
const tone = (s: Task['status']) => s === 'completed' ? 'good' : s === 'failed' ? 'bad' : s === 'awaiting_approval' ? 'ask2' : s === 'cancelled' ? '' : 'go'
const data = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); return Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string> }
const DOW: Record<string, string> = { '*': 'Cada día', 'mon-fri': 'De lunes a viernes', mon: 'Cada lunes', tue: 'Cada martes', wed: 'Cada miércoles', thu: 'Cada jueves', fri: 'Cada viernes', sat: 'Cada sábado', sun: 'Cada domingo' }
const whenText = (s: Schedule) => {
  if (s.run_at) return new Date(s.run_at).toLocaleString('es-ES', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
  const [m, h, a, b, d] = (s.cron || '').split(' ')
  return a === '*' && b === '*' && DOW[d] && /^\d+$/.test(h + m) ? `${DOW[d]} a las ${h}:${m.padStart(2, '0')}` : s.cron
}

// --- Centro de mando -----------------------------------------------------------------

export function Command() {
  const s = useStore(x => x), [open, setOpen] = useState<string | null>(null), [todo, setTodo] = useState<Todo | 'new' | null>(null), [sch, setSch] = useState(false), [done, setDone] = useState(false)
  const mine = jobsOf(s), busy = s.tasks.filter(t => BUSY.includes(t.status) && !mine.some(([j]) => j.task_id === t.id)), past = s.tasks.filter(t => !BUSY.includes(t.status) && t.status !== 'paused').slice(0, 25)
  const todos = s.todos.filter(t => t.done === done).sort((a, b) => (a.due ?? '9').localeCompare(b.due ?? '9'))
  const line = (t: Task) => <button key={t.id} type="button" className="row" onClick={() => setOpen(t.id)}><span><b>{t.title}</b><small>{busy.includes(t) ? s.logs[t.id]?.at(-1)?.text ?? WHERE[t.execution] : `${ago(t.finished)}. ${WHERE[t.execution]}${t.origin ? `, pedido desde ${t.origin}` : ''}`}</small></span><span className={`tag ${tone(t.status)}`}>{STATUS[t.status]}</span></button>
  return <Page title="Centro de mando" side={<Btn onClick={() => setSch(true)}><Plus size={18} />Programar</Btn>}>
    {s.approvals.map(a => <Permit key={a.id} a={a} />)}
    <div className="cols">
      <Panel title="Encargos de JARVIS" side={mine.length > 1 && <span className="tag">{mine.length} trabajos, {s.settings?.parallel ?? 3} a la vez</span>}><Jobs onOpen={setOpen} />{busy.map(line)}{past.map(line)}{!mine.length && !busy.length && !past.length && <Empty>Lo que me pidas aparecerá aquí con su resultado.</Empty>}</Panel>
      <div style={{ display: 'grid', gap: 30 }}>
        <Panel title="Tus tareas" side={<div className="acts"><Btn kind="bare" aria-pressed={done} onClick={() => setDone(!done)}>{done ? 'Ver pendientes' : 'Ver hechas'}</Btn><Btn kind="bare" aria-label="Añadir tarea" onClick={() => setTodo('new')}><Plus size={20} /></Btn></div>}>
          {todos.map(t => { const d = due(t.due); return <div key={t.id} className="row"><input type="checkbox" aria-label={`Hecha: ${t.title}`} checked={t.done} onChange={e => act(api(`/todos/${t.id}`, 'PUT', { title: t.title, due: t.due, project_id: t.project_id, done: e.target.checked }))} />
            <span className="grow">{t.title}{d && <small className={!t.done && d.late ? 'late' : ''}>{d.text}</small>}</span><Btn kind="bare" aria-label={`Editar ${t.title}`} onClick={() => setTodo(t)}><Pencil size={16} /></Btn></div> })}
          {!todos.length && <Empty>{done ? 'Aún no hay tareas hechas.' : 'Nada pendiente.'}</Empty>}
        </Panel>
        <Panel title="Programado">{s.schedules.map(x => <div key={x.id} className="row"><span>{x.title}<small>{whenText(x)}{x.kind === 'prompt' ? '. Lo hace JARVIS' : '. Aviso'}</small></span>
          {x.cron && <Btn kind="bare" onClick={() => act(api(`/schedules/${x.id}/${x.enabled ? 'off' : 'on'}`, 'POST'))}>{x.enabled ? 'Pausar' : 'Reanudar'}</Btn>}<Danger onYes={() => act(api(`/schedules/${x.id}`, 'DELETE'))}><Trash2 size={16} aria-label={`Borrar ${x.title}`} /></Danger></div>)}
          {!s.schedules.length && <Empty>No hay nada programado.</Empty>}</Panel>
        <Panel title="Avisos" side={s.notifications.some(n => !n.read) && <Btn kind="bare" onClick={() => act(api('/notifications/read', 'POST'))}>Marcar leídos</Btn>}>
          {s.notifications.slice(0, 12).map(n => <div key={n.id} className="row"><span><b style={{ color: n.read ? 'var(--dim)' : undefined }}>{n.title}</b><small>{n.body}</small></span><span className="tag">{ago(n.created)}</span></div>)}{!s.notifications.length && <Empty>Sin avisos.</Empty>}</Panel>
      </div>
    </div>
    <TaskSheet id={open} onClose={() => setOpen(null)} />
    <Sheet open={!!todo} title={todo === 'new' ? 'Nueva tarea' : 'Editar tarea'} onClose={() => setTodo(null)}>{todo && <form className="form" onSubmit={async e => {
      const f = data(e), b = { title: f.title, due: f.due || null, project_id: f.project || null, done: todo === 'new' ? false : todo.done }
      if (await act(api(todo === 'new' ? '/todos' : `/todos/${todo.id}`, todo === 'new' ? 'POST' : 'PUT', b))) setTodo(null)
    }}><Field label="Tarea"><input name="title" required maxLength={200} autoFocus defaultValue={todo === 'new' ? '' : todo.title} /></Field>
      <div className="two"><Field label="Fecha"><input type="date" name="due" defaultValue={todo === 'new' ? '' : todo.due ?? ''} /></Field><Field label="Proyecto"><select name="project" defaultValue={todo === 'new' ? '' : todo.project_id ?? ''}><option value="">Ninguno</option>{s.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
      <div className="acts"><Btn kind="main" type="submit">Guardar</Btn>{todo !== 'new' && <Danger onYes={async () => { await act(api(`/todos/${todo.id}`, 'DELETE')); setTodo(null) }}>Borrar</Danger>}</div></form>}</Sheet>
    <Sheet open={sch} title="Programar" onClose={() => setSch(false)}><ScheduleForm onDone={() => setSch(false)} /></Sheet>
  </Page>
}

function ScheduleForm({ onDone }: { onDone: () => void }) {
  const [kind, setKind] = useState('reminder'), [rep, setRep] = useState('once')
  return <form className="form" onSubmit={async e => {
    const f = data(e), [h, m] = (f.time || '09:00').split(':').map(Number)
    const b = { title: f.title, kind, prompt: f.prompt || '', run_at: rep === 'once' ? `${f.date}T${f.time}` : null, cron: rep === 'once' ? null : `${m} ${h} * * ${rep}` }
    if (await act(api('/schedules', 'POST', b), 'Programado')) onDone()
  }}><div className="seg">{[['reminder', 'Avisarme'], ['prompt', 'Que lo haga JARVIS']].map(([k, l]) => <button type="button" key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{l}</button>)}</div>
    <Field label="Título"><input name="title" required maxLength={200} /></Field>
    {kind === 'prompt' && <Field label="Qué tiene que hacer" hint="Si algo necesita permiso, esperará 30 minutos a que respondas."><textarea name="prompt" required rows={3} maxLength={2000} /></Field>}
    <Field label="Repetición"><select value={rep} onChange={e => setRep(e.target.value)}><option value="once">Una vez</option>{Object.entries(DOW).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
    <div className="two">{rep === 'once' && <Field label="Día"><input type="date" name="date" required /></Field>}<Field label="Hora"><input type="time" name="time" required defaultValue="09:00" /></Field></div>
    <Btn kind="main" type="submit">Programar</Btn></form>
}

function TaskSheet({ id, onClose }: { id: string | null; onClose: () => void }) {
  const t = useStore(s => s.tasks.find(x => x.id === id)), live = useStore(s => id ? s.logs[id] : undefined), [full, setFull] = useState<(Task & { logs: TaskLog[]; approvals: Approval[] }) | null>(null)
  useEffect(() => { setFull(null); if (id) void act(api<Task & { logs: TaskLog[]; approvals: Approval[] }>(`/tasks/${id}`)).then(x => x && setFull(x)) }, [id, t?.status])
  const logs = full ? [...full.logs, ...(live || []).filter(l => !full.logs.some(x => x.id === l.id))] : live || []
  return <Sheet open={!!id && !!t} title={t?.title ?? ''} onClose={onClose}>{t && <div className="form"><p className={`tag ${tone(t.status)}`}>{STATUS[t.status]}. {WHERE[t.execution]}</p>
    {t.result && <Rich text={t.result} />}
    <Panel title="Registro">{logs.map(l => <div className="row" key={l.id}><span>{l.text}<small>{l.agent}</small></span><span className="tag">{new Date(l.at).toLocaleTimeString('es-ES')}</span></div>)}</Panel>
    <small>Identificador {t.id}. Creado {ago(t.created).toLowerCase()}{t.origin && ` desde ${t.origin}`}.</small>
    {[...BUSY, 'paused'].includes(t.status) && <Btn kind="warn" onClick={() => act(api(`/tasks/${t.id}/cancel`, 'POST'), 'Encargo cancelado')}>Cancelar encargo</Btn>}</div>}</Sheet>
}

// --- Agentes ----------------------------------------------------------------------------

const LEVEL: Record<string, string> = { auto: 'Sin preguntar', supervised: 'Supervisada', always: 'Siempre pregunta' }
interface Aud { id: number; at: string; tool: string; outcome: string; detail: string; ms: number }
export function Agents() {
  const s = useStore(x => x), [on, setOn] = useState('core'), a = s.agents.find(x => x.id === on) as Agent | undefined, [hist, setHist] = useState<Aud[]>([])
  useEffect(() => { void api<Aud[]>(`/agents/${on}/history`).then(setHist).catch(() => setHist([])) }, [on, a?.runs])
  return <Page title="Agentes">
    <div className="agents">{s.agents.map(x => { const b = s.tasks.find(t => t.agent === x.id && BUSY.includes(t.status)); return <button type="button" key={x.id} className={`agent ${x.id === on ? 'on' : ''}`} aria-pressed={x.id === on} onClick={() => setOn(x.id)}>
      <strong>{x.name}</strong><span>{x.role}</span><small style={b ? { color: 'var(--cyan)' } : undefined}>{b ? b.title : x.runs ? `${x.runs} ${x.runs === 1 ? 'acción' : 'acciones'}. Última: ${ago(x.last).toLowerCase()}` : 'Sin actividad todavía'}</small></button> })}</div>
    {a && <div className="cols"><Panel title={`Qué puede usar ${a.name}`}><p style={{ padding: '10px 0' }}>{a.instructions}</p>{a.tools.map(t => <div className="row" key={t.name}><span>{t.description.split(/[:.] /)[0]}{t.execution === 'cloud' && <small>Con Claude</small>}</span><span className={`tag ${t.level === 'auto' ? 'good' : 'ask2'}`}>{LEVEL[t.level]}</span></div>)}</Panel>
      <Panel title="Historial">{hist.map(h => <div className="row" key={h.id}><span>{h.tool}<small>{h.detail || `${h.ms} ms`}</small></span><span className={`tag ${h.outcome === 'ok' ? 'good' : 'bad'}`}>{{ ok: 'Hecho', error: 'Error', denied: 'Bloqueado' }[h.outcome]}</span><span className="tag">{ago(h.at)}</span></div>)}{!hist.length && <Empty>Todavía no ha trabajado.{a.id !== 'core' && ` Llámalo escribiendo @${a.name.toLowerCase()} y lo que necesitas.`}</Empty>}</Panel></div>}
  </Page>
}

// --- Memoria ------------------------------------------------------------------------------

const KIND: Record<string, string> = { personal: 'Personal', preferencia: 'Preferencia', broma: 'Broma', project: 'Proyecto', knowledge: 'Conocimiento', operativa: 'Cómo se hace', working: 'Temporal' }
interface Version { id: number; memory_id: string; at: string; action: 'update' | 'delete'; data: Mem }

/** Cómo eran los recuerdos antes de cada cambio, para volver atrás o recuperar lo borrado. */
function Past({ id, onDone }: { id?: string; onDone: () => void }) {
  const [l, setL] = useState<Version[] | null>(null)
  useEffect(() => { void act(api<Version[]>('/memory/versions' + (id ? `?id=${id}` : ''))).then(x => setL(x ?? [])) }, [id])
  return <>{l?.map(v => <div className="row" key={v.id} style={{ flexWrap: 'wrap' }}><span style={{ minWidth: 200 }}><b>{v.data.title}</b><small>{v.data.body?.slice(0, 200)}</small><small>{v.action === 'delete' ? 'Borrado' : 'Cambiado'} {ago(v.at).toLowerCase()}</small></span><Btn onClick={async () => { if (await act(api(`/memory/versions/${v.id}/restore`, 'POST'), 'Recuperado')) onDone() }}>Recuperar</Btn></div>)}{l && !l.length && <Empty>No hay versiones anteriores.</Empty>}</>
}
interface Note { id: string; title: string; folder: string; updated: string }
interface Notes { notes: Note[]; links: [string, string][] }
const plain = (t: string) => t.replace(/^\s*>\s?(\[![\w-]+\][+-]?\s*)?/gm, '').replace(/^\s*(---+|\*\*\*+)\s*$/gm, '')      // las citas y avisos de Obsidian, como texto
const dmy = (d: string) => d.split('-').reverse().join('/')
/** Una nota de MegaMind, para leerla sin salir de aquí. Los enlaces llevan de una a otra. */
function Reader({ id, all, go }: { id: string; all: Note[]; go: (id: string) => void }) {
  const [n, setN] = useState<{ id: string; text: string } | null>(null), [bad, setBad] = useState('')
  useEffect(() => { let on = true; setBad(''); api<{ id: string; text: string }>(`/notes/read?${new URLSearchParams({ id })}`).then(x => on && setN(x)).catch(e => on && setBad(e instanceof Error ? e.message : 'No he podido abrir la nota.')); return () => { on = false } }, [id])
  const me = all.find(x => x.id === id), follow = (name: string) => { const k = name.split('/').at(-1)!.replace(/\.md$/, '').toLowerCase(), t = all.find(x => x.title.toLowerCase() === k); if (t) go(t.id); else setBad(`La nota «${name}» no existe todavía en MegaMind.`) }
  return <div className="nota"><small>{id.split('/').slice(0, -1).join(' / ') || 'MegaMind'}{me && `. Actualizada el ${dmy(me.updated)}`}</small>{bad && <p className="late">{bad}</p>}{n?.id === id ? <Rich text={plain(n.text)} onNote={follow} /> : !bad && <Empty>Abriendo…</Empty>}</div>
}
export function Memory() {
  const [mm, setMm] = useState<Notes>({ notes: [], links: [] }), [hits, setHits] = useState<{ id: string; text: string }[]>([]), [read, setRead] = useState<string | null>(null)
  const [sky, setSky] = useState(() => localStorage.getItem('jarvis.cielo') !== '0'), [every, setEvery] = useState<Mem[]>([])
  const rev = useStore(s => s.memoryRev), projects = useStore(s => s.projects), online = useStore(s => s.link === 'online'), [q, setQ] = useState(''), [kind, setKind] = useState(''), [list, setList] = useState<Mem[] | null>(null), [ed, setEd] = useState<Partial<Mem> | null>(null), [old, setOld] = useState<string | null>(null), vault = useStore(s => s.vault)
  useEffect(() => { const t = setTimeout(() => api<Mem[]>(`/memory?${new URLSearchParams({ q, kind })}`).then(setList).catch(() => setList(l => l ?? [])), 180); return () => clearTimeout(t) }, [q, kind, rev, online])
  useEffect(() => { void api<Mem[]>('/memory').then(l => setEvery(l.filter(m => m.status !== 'proposed'))).catch(() => {}) }, [rev, online])
  const synced = vault?.at, mine = !kind || kind === 'megamind'
  useEffect(() => { void api<Notes>('/notes').then(setMm).catch(() => {}) }, [online, synced])
  useEffect(() => { if (!q.trim()) { setHits([]); return } let on = true; const t = setTimeout(() => api<{ id: string; text: string }[]>(`/notes/search?${new URLSearchParams({ q })}`).then(h => on && setHits(h)).catch(() => {}), 220); return () => { on = false; clearTimeout(t) } }, [q, online])
  const byId = useMemo(() => new Map(mm.notes.map(n => [n.id, n])), [mm])
  const found = useMemo(() => { const low = q.trim().toLowerCase(); if (!low || !mine) return []; const own = mm.notes.filter(n => n.title.toLowerCase().includes(low)); return [...own.map(n => hits.find(h => h.id === n.id) ?? { id: n.id, text: '' }), ...hits.filter(h => byId.has(h.id) && !own.some(n => n.id === h.id))] }, [q, mine, hits, mm, byId])
  const stars = useMemo(() => { const deg = new Map<string, number>(); for (const l of mm.links) for (const x of l) deg.set(x, (deg.get(x) ?? 0) + 1); return [...every, ...mm.notes.map((n): Mem => { const d = deg.get(n.id) ?? 0; return { id: n.id, kind: n.folder, title: n.title, body: '', importance: d > 24 ? 5 : d > 12 ? 4 : d > 6 ? 3 : d > 2 ? 2 : 1, project_id: null, source: 'megamind', status: 'confirmed', share: false, updated: n.updated } })] }, [every, mm])
  const lit = useMemo(() => q || kind ? new Set([...(list ?? []).map(m => m.id), ...(q ? found : kind === 'megamind' ? mm.notes : []).map(n => n.id)]) : null, [q, kind, list, found, mm]), map = sky && stars.length > 3
  const folders = useMemo(() => { const f = new Map<string, Note[]>(); for (const n of mm.notes) f.set(n.folder, [...(f.get(n.folder) ?? []), n]); return [...f] }, [mm])
  const body = (m: Partial<Mem>) => ({ title: m.title, body: m.body, kind: m.kind, importance: m.importance, project_id: m.project_id ?? null, status: m.status, share: m.share })
  const prop = list?.filter(m => m.status === 'proposed') ?? [], rest = list?.filter(m => m.status !== 'proposed') ?? []
  return <Page title="Memoria" side={<div className="acts"><Btn onClick={() => setOld('')}>Recuperar</Btn><a className="btn btn-line" href="/api/memory/export" download><Download size={18} />Exportar</a><Btn kind="main" onClick={() => setEd({ kind: 'personal', importance: 3, status: 'confirmed', share: false })}><Plus size={18} />Añadir</Btn></div>}>
    {vault && vault.at > 0 && <small className={vault.ok ? '' : 'late'}>MegaMind: {mm.notes.length > 0 && `${mm.notes.length} notas, `}{vault.text}, {ago(new Date(vault.at * 1000).toISOString()).toLowerCase()}</small>}
    <div className="form"><input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar en la memoria y en MegaMind" aria-label="Buscar en la memoria" /><div className="seg">{[['', 'Todo'], ...(mm.notes.length ? [['megamind', 'MegaMind']] : []), ...Object.entries(KIND)].map(([k, l]) => <button type="button" key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{l}</button>)}</div></div>
    {prop.length > 0 && <Panel title="JARVIS propone recordar">{prop.map(m => <div className="row" key={m.id} style={{ flexWrap: 'wrap' }}><span style={{ minWidth: 220 }}><b>{m.title}</b><small>{m.body}</small></span><Btn onClick={() => act(api(`/memory/${m.id}`, 'PUT', { ...body(m), status: 'confirmed' }), 'Guardado')}>Recordar</Btn><Btn kind="bare" onClick={() => act(api(`/memory/${m.id}`, 'DELETE'))}>Descartar</Btn></div>)}</Panel>}
    {stars.length > 3 && <div className="cielo-m"><Btn kind="bare" aria-pressed={sky} onClick={() => { localStorage.setItem('jarvis.cielo', sky ? '0' : '1'); setSky(!sky) }}>{sky ? <List size={16} /> : <Orbit size={16} />}{sky ? 'Ver como lista' : 'Ver como mapa'}</Btn></div>}
    {map && <Constelacion all={stars} web={mm.links} lit={lit} onOpen={m => m.source === 'megamind' ? setRead(m.id) : setEd(m)} />}
    <Panel>{(map && !q ? [] : rest).map(m => <button type="button" className="row" key={m.id} onClick={() => setEd(m)}><span><b>{m.title}</b>{m.body !== m.title && <small style={{ whiteSpace: 'pre-wrap' }}>{m.body.slice(0, 220)}</small>}<small>{KIND[m.kind]}. {ago(m.updated)}. {m.share ? 'Claude puede usarlo' : 'Solo en tu PC'}</small></span></button>)}
      {list && !rest.length && !found.length && (q || !map && kind !== 'megamind') && <Empty>{q ? 'No hay nada que coincida.' : 'Di «recuerda que…» o añade el primero aquí.'}</Empty>}</Panel>
    {found.length > 0 && <Panel title="En MegaMind">{found.map(h => { const n = byId.get(h.id)!; return <button type="button" className="row" key={h.id} onClick={() => setRead(h.id)}><span><b>{n.title}</b>{h.text && <small>{plain(h.text).replace(/[#*|`]|\[\[|\]\]/g, ' ').replace(/\s+/g, ' ').slice(0, 200)}</small>}<small>{n.folder}. {dmy(n.updated)}</small></span></button> })}</Panel>}
    {!map && !q && mine && folders.length > 0 && <Panel title="MegaMind">{folders.map(([f, l]) => <details className="carpeta" key={f}><summary>{f}<small>{l.length} {l.length === 1 ? 'nota' : 'notas'}</small></summary>{l.map(n => <button type="button" className="row" key={n.id} onClick={() => setRead(n.id)}><span><b>{n.title}</b><small>{dmy(n.updated)}</small></span></button>)}</details>)}</Panel>}
    <Sheet open={read !== null} title={(read !== null && byId.get(read)?.title) || 'Nota'} onClose={() => setRead(null)}>{read !== null && <Reader id={read} all={mm.notes} go={setRead} />}</Sheet>
    <Sheet open={!!ed} title={ed?.id ? 'Editar recuerdo' : 'Nuevo recuerdo'} onClose={() => setEd(null)}>{ed && <form className="form" onSubmit={async e => {
      e.preventDefault(); if (await act(api(ed.id ? `/memory/${ed.id}` : '/memory', ed.id ? 'PUT' : 'POST', body(ed)), 'Guardado')) setEd(null)
    }}><Field label="Título"><input required maxLength={120} autoFocus value={ed.title ?? ''} onChange={e => setEd({ ...ed, title: e.target.value })} /></Field><Field label="Qué hay que recordar" hint="Sin contraseñas ni claves."><textarea required rows={5} maxLength={8000} value={ed.body ?? ''} onChange={e => setEd({ ...ed, body: e.target.value })} /></Field>
      <div className="two"><Field label="Tipo"><select value={ed.kind} onChange={e => setEd({ ...ed, kind: e.target.value })}>{Object.entries(KIND).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field><Field label="Proyecto"><select value={ed.project_id ?? ''} onChange={e => setEd({ ...ed, project_id: e.target.value || null })}><option value="">Ninguno</option>{projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field></div>
      <Field label={`Importancia: ${ed.importance} de 5`}><input type="range" min={1} max={5} value={ed.importance} onChange={e => setEd({ ...ed, importance: Number(e.target.value) })} /></Field>
      <Switch on={!!ed.share} onChange={share => setEd({ ...ed, share })} label="Claude puede usarlo" hint="Si está apagado, este recuerdo no sale de tu PC." />
      <div className="acts"><Btn kind="main" type="submit">Guardar</Btn>{ed.id && <Btn kind="bare" onClick={() => { setOld(ed.id!); setEd(null) }}>Versiones</Btn>}{ed.id && <Danger onYes={async () => { await act(api(`/memory/${ed.id}`, 'DELETE'), 'Borrado'); setEd(null) }}>Borrar</Danger>}</div></form>}</Sheet>
    <Sheet open={old !== null} title="Recuperar recuerdos" onClose={() => setOld(null)}>{old !== null && <Past id={old || undefined} onDone={() => setOld(null)} />}</Sheet>
  </Page>
}

// --- Sistemas ---------------------------------------------------------------------------------

interface Sys { top: { name: string; count: number; mb: number }[]; services: { name: string; label: string; status: string; start: string }[] }
interface Dock { ok: boolean; error?: string; items: { name: string; image: string; status: string; running: boolean }[] }
/** Una medida en grande con su estela: lo que ha hecho mientras JARVIS miraba. */
function Trail({ i, label, value, text, unit }: { i: 0 | 1; label: string; value: number; text: string; unit: string }) {
  const d = trail.length > 1 ? trail.map(t => t[i]) : [value, value], x = (k: number) => k * (300 / (d.length - 1)), y = (v: number) => 66 - v * .62, line = d.map((v, k) => `${k ? 'L' : 'M'}${x(k).toFixed(1)} ${y(v).toFixed(1)}`).join('')
  return <div className={value > 90 ? 'hot' : ''}><p><span>{label}</span><b>{text}</b><small>{unit}</small></p>
    <svg viewBox="0 0 300 70" preserveAspectRatio="none" aria-hidden><defs><linearGradient id={`estela${i}`} x1="0" x2="1" y1="0" y2="0"><stop offset="0" stopColor="var(--tono)" stopOpacity="0" /><stop offset="1" stopColor="var(--tono)" /></linearGradient></defs><path d={`${line}L300 70L${x(0).toFixed(1)} 70Z`} fill={`url(#estela${i})`} opacity=".16" /><path d={line} fill="none" stroke={`url(#estela${i})`} strokeWidth="2" vectorEffect="non-scaling-stroke" /></svg></div>
}
interface Day { day: string; charla: number; trabajo: number; turns: number; cached: number }
/** Lo que se ha leído y escrito con Claude. No enseña lo que queda del plan: Claude Code no lo dice. */
function Spend({ d }: { d: Day[] }) {
  const k = (n: number) => Math.round(n / 100) / 10, today = d[d.length - 1], sum = today.charla + today.trabajo
  return <Panel title="Uso de Claude" side={<span className="tag">Miles de tokens por día</span>}>{d.some(x => x.turns) ? <div style={{ paddingTop: 10 }}>
    <Show v={{ type: 'area', x: d.map(x => x.day.slice(8) + '/' + x.day.slice(5, 7)), series: [{ name: 'Conversación', values: d.map(x => k(x.charla)) }, { name: 'Trabajos', values: d.map(x => k(x.trabajo)) }] }} />
    <small>{sum ? `Hoy, ${k(sum).toLocaleString('es-ES')} mil en ${today.turns} ${today.turns === 1 ? 'turno' : 'turnos'}. ` : 'Hoy, nada todavía. '}Sin contar lo que se relee de memoria. Lo que te queda del plan solo lo sabe Claude.</small></div> : <Empty>Se empieza a contar desde la próxima conversación.</Empty>}</Panel>
}
export function Systems() {
  const m = useStore(s => s.metrics), node = useStore(s => s.node), online = useStore(s => s.link === 'online'), [d, setD] = useState<Sys | null>(null), [k, setK] = useState<Dock | null>(null), [f, setF] = useState(''), [load, setLoad] = useState(false), [ck, setCk] = useState<{ name: string; state: 'ok' | 'half' | 'bad'; text: string }[] | null>(null), [use, setUse] = useState<Day[] | null>(null)
  const pull = useCallback(() => { setLoad(true); void act(api<Day[]>('/usage')).then(x => x && setUse(x)); void act(api<NonNullable<typeof ck>>('/checks')).then(x => x && setCk(x)); void act(api<Sys>('/system')).then(x => { if (x) setD(x); setLoad(false) }); void act(api<Dock>('/docker')).then(x => x && setK(x)) }, [])
  useEffect(() => { if (online) pull() }, [online, pull])
  const ctl = (text: string) => act(ask(text), 'Encargado. Mira el Centro de mando.')
  const svc = d?.services.filter(s => (s.label + s.name).toLowerCase().includes(f.toLowerCase())) ?? []
  return <Page title="Sistemas" side={<Btn disabled={load || !online} onClick={pull}><RefreshCw size={18} />Actualizar</Btn>}>
    <div className="cols">
      {m && <section className="pulso" aria-label="CPU y memoria"><Trail i={0} label="CPU" value={m.cpu} text={`${Math.round(m.cpu)}`} unit="%" /><Trail i={1} label="RAM" value={m.ram} text={m.ram_used.toLocaleString('es-ES')} unit={`de ${m.ram_total.toLocaleString('es-ES')} GB`} /></section>}
      <Panel title={node?.name ?? 'Tu PC'} side={m && <span className="tag">Encendido {Math.floor(m.uptime / 86400)} d {Math.floor(m.uptime / 3600) % 24} h</span>}>{m ? <>{m.disks.map(x => <Meter key={x.device} label={`Disco ${x.device.slice(0, 2)}`} value={x.pct} text={`${x.free} GB libres`} />)}{m.battery != null && <Meter label={m.plugged ? 'Batería, cargando' : 'Batería'} value={Math.min(90, m.battery)} text={`${Math.round(m.battery)} %`} />}</> : <Empty>Sin datos: tu PC no está disponible.</Empty>}</Panel>
      <Panel title="Estado de JARVIS">{ck?.map(c => <div className={`chk ${c.state}`} key={c.name}><i /><span><b>{c.name}</b><small>{c.text}</small></span></div>)}{!ck && <Empty>{online ? 'Comprobando…' : 'Sin datos.'}</Empty>}</Panel>
      <Panel title="Memoria por programa">{d ? <div style={{ paddingTop: 10 }}><Show v={{ type: 'bars', unit: 'MB', items: d.top.map(t => ({ label: t.name, value: t.mb })) }} /></div> : <Empty>{online ? 'Leyendo procesos…' : 'Sin datos.'}</Empty>}</Panel>
      {use && <Spend d={use} />}
      <Panel title="Docker">{k?.items.map(c => <div className="row" key={c.name}><span><b>{c.name}</b><small>{c.image}. {c.status}</small></span><Btn onClick={() => ctl(`@system Haz ${c.running ? 'stop' : 'start'} del contenedor ${c.name}`)}>{c.running ? 'Parar' : 'Iniciar'}</Btn></div>)}{!k?.items.length && <Empty>{!k ? 'Consultando Docker…' : k.ok ? 'No hay contenedores.' : k.error}</Empty>}</Panel>
      <Panel title="Servicios de Windows" side={d && <span className="tag">{d.services.filter(s => s.status === 'running').length} en marcha</span>}><input type="search" value={f} onChange={e => setF(e.target.value)} placeholder="Filtrar servicios" aria-label="Filtrar servicios" style={{ margin: '8px 0' }} /><div style={{ maxHeight: 420, overflow: 'auto' }}>{svc.slice(0, 80).map(s => <div className="row" key={s.name}><span>{s.label}<small>{s.name}</small></span><span className={`tag ${s.status === 'running' ? 'good' : ''}`}>{s.status === 'running' ? 'En marcha' : s.status === 'stopped' ? 'Parado' : s.status}</span></div>)}{d && !svc.length && <Empty>Ningún servicio coincide.</Empty>}</div></Panel>
    </div></Page>
}

// --- Proyectos -----------------------------------------------------------------------------------

const PST: Record<string, string> = { active: 'En marcha', blocked: 'Bloqueado', paused: 'En pausa', closed: 'Cerrado' }
const lines = (s: string) => s.split('\n').map(x => x.trim()).filter(Boolean)
export function Projects() {
  const s = useStore(x => x), [ed, setEd] = useState<Project | 'new' | null>(null), [git, setGit] = useState<Record<string, { status: { text: string; visual: Visual | null }; log: { text: string; visual: Visual | null } } | string>>({}), [all, setAll] = useState(false)
  const list = s.projects.filter(p => all || p.status !== 'closed').sort((a, b) => (a.due ?? '9').localeCompare(b.due ?? '9'))
  const put = (p: Project, c: Partial<Project>) => act(api(`/projects/${p.id}`, 'PUT', { name: p.name, path: p.path, status: p.status, next_step: p.next_step, due: p.due, notes: p.notes, milestones: p.milestones, decisions: p.decisions, ...c }))
  const see = async (id: string) => { try { const g = await api<{ status: { text: string; visual: Visual | null }; log: { text: string; visual: Visual | null } }>(`/projects/${id}/git`); setGit(x => ({ ...x, [id]: g })) } catch (e) { setGit(x => ({ ...x, [id]: (e as Error).message })) } }
  return <Page title="Proyectos" side={<div className="acts"><Btn kind="bare" aria-pressed={all} onClick={() => setAll(!all)}>{all ? 'Ocultar cerrados' : 'Ver cerrados'}</Btn><Btn kind="main" onClick={() => setEd('new')}><Plus size={18} />Añadir</Btn></div>}>
    {!list.length && <Empty>Añade tu primer proyecto. Si le pones su carpeta, veré también el repositorio.</Empty>}
    <div className="cols">{list.map(p => { const d = due(p.due), g = git[p.id], n = p.milestones.filter(m => m.done).length; return <Panel key={p.id} title={p.name} side={<div className="acts">{d && <span className={`tag ${d.soon ? 'bad' : ''}`}>{d.text}</span>}<Btn kind="bare" aria-label={`Editar ${p.name}`} onClick={() => setEd(p)}><Pencil size={16} /></Btn></div>}>
      <p style={{ padding: '8px 0' }}>{p.next_step || 'Sin siguiente paso.'}</p><small className={p.status === 'blocked' ? 'late' : ''}>{PST[p.status]}. Actualizado {ago(p.updated).toLowerCase()}.</small>
      {p.milestones.length > 0 && <><Meter label="Hitos" value={n / p.milestones.length * 90} text={`${n} de ${p.milestones.length}`} />{p.milestones.map((m, i) => <label className="row" key={i}><input type="checkbox" checked={m.done} onChange={e => put(p, { milestones: p.milestones.map((x, j) => j === i ? { ...x, done: e.target.checked } : x) })} /><span className="grow">{m.title}</span></label>)}</>}
      {p.decisions.length > 0 && <details style={{ padding: '8px 0' }}><summary>Decisiones ({p.decisions.length})</summary>{p.decisions.map((x, i) => <p key={i} style={{ padding: '6px 0' }}>{x}</p>)}</details>}
      {p.path && (typeof g === 'string' ? <p className="late">{g}</p> : g ? <div className="form"><p>{g.status.text}</p><Show v={g.status.visual} /><Show v={g.log.visual} /></div> : <Btn style={{ justifySelf: 'start', marginTop: 8 }} onClick={() => see(p.id)}>Ver repositorio</Btn>)}
    </Panel> })}</div>
    <Sheet open={!!ed} title={ed === 'new' ? 'Nuevo proyecto' : 'Editar proyecto'} onClose={() => setEd(null)}>{ed && <form className="form" onSubmit={async e => {
      const f = data(e), old = ed === 'new' ? [] : ed.milestones
      const b = { name: f.name, path: f.path || null, status: f.status, next_step: f.next_step, due: f.due || null, notes: f.notes, milestones: lines(f.ms).map(t => ({ title: t, done: old.find(m => m.title === t)?.done ?? false })), decisions: lines(f.dec) }
      if (await act(api(ed === 'new' ? '/projects' : `/projects/${ed.id}`, ed === 'new' ? 'POST' : 'PUT', b), 'Guardado')) setEd(null)
    }}>{(() => { const p = ed === 'new' ? null : ed; return <><Field label="Nombre"><input name="name" required maxLength={120} defaultValue={p?.name} /></Field><Field label="Siguiente paso"><textarea name="next_step" rows={2} defaultValue={p?.next_step} /></Field>
      <div className="two"><Field label="Estado"><select name="status" defaultValue={p?.status ?? 'active'}>{Object.entries(PST).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field><Field label="Fecha límite"><input type="date" name="due" defaultValue={p?.due ?? ''} /></Field></div>
      <Field label="Carpeta en el PC" hint="Para leerla, autorízala también en Ajustes."><input name="path" placeholder="C:\Proyectos\mi-proyecto" defaultValue={p?.path ?? ''} /></Field><Field label="Hitos, uno por línea"><textarea name="ms" rows={3} defaultValue={p?.milestones.map(m => m.title).join('\n')} /></Field><Field label="Decisiones, una por línea"><textarea name="dec" rows={3} defaultValue={p?.decisions.join('\n')} /></Field><Field label="Notas"><textarea name="notes" rows={3} defaultValue={p?.notes} /></Field>
      <div className="acts"><Btn kind="main" type="submit">Guardar</Btn>{p && <Danger onYes={async () => { await act(api(`/projects/${p.id}`, 'DELETE'), 'Borrado'); setEd(null) }}>Borrar</Danger>}</div></> })()}</form>}</Sheet>
  </Page>
}
