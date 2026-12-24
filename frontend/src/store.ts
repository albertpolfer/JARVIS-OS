/** Estado compartido por escritorio, web e iPhone: foto inicial + eventos en directo + cola sin conexión. */
import { useSyncExternalStore } from 'react'
import { beat, beatOf } from './face/live'

/** Lo que se enseña además de decirlo. Cada tipo usa solo sus campos; los pinta Grafica.tsx. */
export interface Visual {
  type: 'table' | 'bars' | 'steps' | 'line' | 'area' | 'donut' | 'gauge' | 'number' | 'timeline' | 'flow' | 'compare' | 'scene'
  title?: string; unit?: string; note?: string; min?: number | null; max?: number | null; value?: number
  columns?: string[]; rows?: string[][]; items?: { label: string; value?: number; detail?: string; when?: string; pros?: string[]; cons?: string[] }[]
  x?: string[]; series?: { name?: string; values: (number | null)[] }[]; nodes?: { id: string; label: string; detail?: string }[]; links?: { from: string; to: string; label?: string }[]; svg?: string
}
export type TaskStatus = 'pending' | 'queued' | 'paused' | 'planning' | 'awaiting_approval' | 'running' | 'completed' | 'failed' | 'cancelled'
export interface Message { id: string; conversation_id: string; role: 'user' | 'assistant'; text: string; data: Visual | null; task_id: string | null; created: string; queued?: boolean }
export interface Conversation { id: string; title: string; updated: string }
export interface Task { id: string; title: string; prompt: string; status: TaskStatus; agent: string; execution: 'local' | 'cloud'; origin: string; conversation_id: string | null; result: string | null; error: string | null; created: string; started: string | null; finished: string | null }
/** Un trabajo en segundo plano: quién lo lleva, por dónde va y a quién espera. */
export interface Job { task_id: string; kind: string; role: string; priority: number; plan: string | null; needs: string[] | null; progress: number; step: string; parent: string | null; project: boolean; cwd: string; undone: boolean }
export interface TaskLog { id: number; task_id: string; at: string; agent: string; text: string }
export interface Approval { id: string; task_id: string; tool: string; args: Record<string, unknown>; reason: string; level: string; status: string; created: string; key?: string | null }
export interface Todo { id: string; title: string; due: string | null; project_id: string | null; done: boolean; created: string }
export interface Milestone { title: string; done: boolean }
export interface Project { id: string; name: string; path: string | null; status: string; next_step: string; due: string | null; notes: string; milestones: Milestone[]; decisions: string[]; updated: string }
export interface Schedule { id: string; title: string; kind: 'reminder' | 'prompt'; prompt: string; cron: string | null; run_at: string | null; enabled: boolean; last_run: string | null }
export interface Notice { id: string; title: string; body: string; level: string; read: boolean; created: string; quiet?: boolean; say?: string }
export interface Memory { id: string; kind: string; title: string; body: string; importance: number; project_id: string | null; source: string; status: string; share: boolean; updated: string }
export interface Device { id: string; name: string; kind: string; last_seen: string; online: boolean }
export interface ToolInfo { name: string; description: string; level: string; private?: boolean; execution?: string }
export interface Agent { id: string; name: string; role: string; instructions: string; tools: ToolInfo[]; runs: number; last: string | null }
export interface Metrics { cpu: number; ram: number; ram_used: number; ram_total: number; disk: number; disks: { device: string; total: number; free: number; pct: number }[]; battery: number | null; plugged: boolean | null; uptime: number; gpu?: { name: string; pct: number; mem: number; temp: number | null } | null; net?: { down: number; up: number } | null; front?: { app: string; title: string } | null }
export interface VoiceInfo { stt: boolean; tts: boolean; wake: boolean; state: string; who: { ready: boolean; known: boolean }; error: string; voices: { id: string; name: string }[]; call: Call | null }
export interface Call { mode: 'attention' | 'talk'; text: string }
export interface Settings {
  roots: string[]; hosts: string[]; apps: Record<string, string>; auto_supervised: string[]; cloud_private: boolean; claude_enabled: boolean; claude_model: string
  retention_days: number; voice: { reply: boolean; voice: string; speed: number; volume: number; model: string; input: number | null; wake_threshold: number; standby: boolean; only_me: boolean; follow: number; talk: number }
  brain: 'auto' | 'claude' | 'local'; local: { url: string; model: string }; persona: { humor: 0 | 1 | 2; title: string }; autonomy: 'prudente' | 'alta'; installs: 'preguntar' | 'proyectos' | 'todo'; parallel: number; learn: boolean; vault: string; vault_memory: boolean
  proactive: { level: 'silencio' | 'discreto' | 'normal' | 'iniciativa'; from: number; to: number; aloud: boolean }
  guardian: { enabled: boolean; disk_free_pct: number; ram_pct: number }; azure: { tenant?: string }; reduced_glow: boolean; tools: ToolInfo[]
}
type Link = 'loading' | 'unpaired' | 'online' | 'offline'
interface Queued { client_id: string; text: string; conversation_id: string | null; at: string }

export interface State {
  link: Link; seq: number; me: string; node: { name: string; os: string; version: string } | null
  conversations: Conversation[]; messages: Record<string, Message[]>; current: string | null
  tasks: Task[]; jobs: Job[]; logs: Record<string, TaskLog[]>; approvals: Approval[]; todos: Todo[]; projects: Project[]; schedules: Schedule[]; notifications: Notice[]; devices: Device[]
  agents: Agent[]; metrics: Metrics | null; claude: { ready: boolean; state: string; text: string; brain?: 'claude' | 'local' } | null; vault: { text: string; at: number; ok: boolean } | null; voice: VoiceInfo | null; settings: Settings | null
  outbox: Queued[]; memoryRev: number; toast: string | null
  /** Respuestas que aún se están escribiendo, por encargo. */
  drafts: Record<string, { text: string; doing: string | null }>
  /** Lo que el backend ha ido haciendo, en orden: cada línea viene de un evento real (paso del encargo, herramienta, permiso). */
  feed: FeedItem[]
}
export interface FeedItem { id: number; at: number; kind: 'paso' | 'herramienta' | 'permiso' | 'voz' | 'fin'; text: string; task_id?: string | null; ms?: number }

/** Esta página es la ventana flotante del PC. */
export const FLOAT = location.search === '?flota'
const CACHE = 'jarvis.cache', OUTBOX = 'jarvis.outbox'
const read = <T,>(k: string, d: T): T => { try { return JSON.parse(localStorage.getItem(k) || '') as T } catch { return d } }
const write = (k: string, v: unknown) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch { /* sin espacio: solo se pierde la copia sin conexión */ } }

const blank: State = {
  link: 'loading', seq: 0, me: '', node: null, conversations: [], messages: {}, current: null, tasks: [], jobs: [], logs: {}, approvals: [], todos: [], projects: [], schedules: [],
  notifications: [], devices: [], agents: [], metrics: null, claude: null, vault: null, voice: null, settings: null, outbox: read<Queued[]>(OUTBOX, []), memoryRev: 0, toast: null, drafts: {}, feed: [],
}
let state: State = { ...blank, ...read<Partial<State>>(CACHE, {}), link: 'loading' }
const subs = new Set<() => void>()
let saveTimer = 0

export function set(p: Partial<State>) {
  state = { ...state, ...p }
  subs.forEach(f => f())
  clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => {
    if (FLOAT) return       // comparte almacén con el centro de control: solo guarda uno
    if (state.link !== 'online') return
    const { node, conversations, messages, current, tasks, todos, projects, schedules, agents } = state
    const keep = Object.fromEntries(conversations.slice(0, 10).filter(c => messages[c.id]).map(c => [c.id, messages[c.id].slice(-60)]))
    write(CACHE, { node, conversations: conversations.slice(0, 30), messages: keep, current, tasks: tasks.slice(0, 30), todos, projects, schedules, agents })
  }, 800)
}
export const get = () => state
/** «claude.mcp__claude_ai_Gmail__search_threads» → «Gmail · search threads». */
const nice = (t: string) => { const x = t.replace(/^claude\./, ''), m = /^mcp__(?:claude_ai_)?(.+?)__(.+)$/.exec(x); return m ? `${m[1].replace(/_/g, ' ')} · ${m[2].replace(/_/g, ' ')}` : x.replace(/^(\w+)\.(\w+)$/, '$1 · $2').replace(/_/g, ' ') }
let feedN = 0
/** Apunta un hecho real en la actividad. Sin duplicar lo que acaba de pasar. */
export function feed(kind: FeedItem['kind'], text: string, task_id?: string | null, ms?: number) {
  const last = state.feed.at(-1)
  if (!text || (last && last.text === text && last.kind === kind && Date.now() - last.at < 1500)) return
  set({ feed: [...state.feed, { id: ++feedN, at: Date.now(), kind, text, task_id, ms }].slice(-120) })
}
export function useStore<T>(pick: (s: State) => T): T {
  return useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f) }, () => pick(state))
}
let toastTimer = 0
export function toast(m: string) { set({ toast: m }); clearTimeout(toastTimer); toastTimer = window.setTimeout(() => set({ toast: null }), 5000) }

// --- Llamadas -----------------------------------------------------------------

export class ApiError extends Error { constructor(m: string, public status: number) { super(m) } }
export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let r: Response
  const form = body instanceof FormData
  try {
    r = await fetch('/api' + path, { method, body: body === undefined ? undefined : form ? body : JSON.stringify(body), headers: body !== undefined && !form ? { 'Content-Type': 'application/json' } : {}, credentials: 'same-origin' })
  } catch { throw new ApiError('No llego a tu PC. Comprueba que está encendido.', 0) }
  if (r.status === 401 && path !== '/pair') { forget(); throw new ApiError('Este dispositivo ya no está vinculado.', 401) }
  if (r.status >= 502 && r.status <= 504) throw new ApiError('No llego a tu PC. Comprueba que está encendido.', 0)
  if (!r.ok) {
    const d = await r.json().catch(() => null) as { detail?: unknown } | null
    throw new ApiError(typeof d?.detail === 'string' ? d.detail : 'Revisa los datos e inténtalo otra vez.', r.status)
  }
  return (r.headers.get('content-type') || '').includes('json') ? r.json() as Promise<T> : r.blob() as Promise<T>
}
/** Ejecuta una acción y enseña el error si falla. */
export async function act<T>(p: Promise<T>, ok?: string): Promise<T | undefined> {
  try { const r = await p; if (ok) toast(ok); return r } catch (e) { toast(e instanceof Error ? e.message : 'No ha funcionado.'); return undefined }
}
function forget() {
  localStorage.removeItem(CACHE); localStorage.removeItem(OUTBOX)
  state = { ...blank, outbox: [] }
  sock?.close(); set({ link: 'unpaired' })
}

// --- Conexión en directo ----------------------------------------------------------

/** Los últimos minutos de CPU y RAM, para dibujar cómo van y no solo cómo están. */
export const trail: [number, number][] = []
let sock: WebSocket | null = null, retry = 0, timer = 0, pulse = 0
let onNotice: (n: Notice) => void = () => {}
type Ear = 'hush' | 'off'
let onCall: (c: Call) => void = () => {}, onEar: (e: Ear) => void = () => {}
export const setCallHandler = (f: (c: Call) => void, g: (e: Ear) => void) => { onCall = f; onEar = g }
export const setNoticeHandler = (f: (n: Notice) => void) => { onNotice = f }

export async function connect() {
  clearTimeout(timer)
  if (sock && sock.readyState <= 1) return
  try {
    const s = await api<Partial<State>>('/state')
    const current = state.current && s.conversations?.some(c => c.id === state.current) ? state.current : s.conversations?.[0]?.id ?? null
    set({ ...s, current })
    if (current) void openConversation(current)
    if (s.voice?.call) { const c = s.voice.call; setTimeout(() => onCall(c), 300) }
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) return
    return again()
  }
  const w = sock = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
  let alive = Date.now()
  w.onopen = () => {
    w.send(JSON.stringify({ since: state.seq })); retry = 0; set({ link: 'online' }); void flush()
    clearInterval(pulse)
    pulse = window.setInterval(() => { if (Date.now() - alive > 45000) w.close(); else if (w.readyState === 1) w.send('{"type":"ping"}') }, 15000)
  }
  w.onmessage = m => { alive = Date.now(); apply(JSON.parse(m.data as string) as Ev) }
  w.onclose = () => { clearInterval(pulse); if (sock === w) sock = null; if (state.link !== 'unpaired') again() }
}
function again() { set({ link: 'offline', metrics: null }); clearTimeout(timer); timer = window.setTimeout(connect, Math.min(30000, 1000 * 2 ** retry++)) }
export function wake() { if (state.link === 'offline') { retry = 0; void connect() } }

interface Ev { type: string; seq?: number | null; data: any }  // eslint-disable-line @typescript-eslint/no-explicit-any
const up = <T extends { id: string }>(l: T[], x: T) => l.some(i => i.id === x.id) ? l.map(i => i.id === x.id ? x : i) : [x, ...l]
const out = <T extends { id: string }>(l: T[], id: string) => l.filter(i => i.id !== id)

function apply({ type, seq, data }: Ev) {
  const s = state, p: Partial<State> = seq ? { seq } : {}
  switch (type) {
    case 'hello': if (data.resync) void api<Partial<State>>('/state').then(x => set(x)).catch(() => {}); break
    case 'metrics': p.metrics = data; trail.push([data.cpu, data.ram]); if (trail.length > 120) trail.shift(); break
    case 'message': {
      const l = s.messages[data.conversation_id]
      if (l) p.messages = { ...s.messages, [data.conversation_id]: l.some(m => m.id === data.id) ? l.map(m => m.id === data.id ? data : m) : [...l, data] }
      break
    }
    case 'conversation': p.conversations = [data, ...out(s.conversations, data.id)]; if (!s.current) { p.current = data.id; void openConversation(data.id) } break
    case 'conversation.deleted': p.conversations = out(s.conversations, data.id); p.tasks = s.tasks.filter(t => t.conversation_id !== data.id); p.messages = Object.fromEntries(Object.entries(s.messages).filter(([k]) => k !== data.id)); if (s.current === data.id) p.current = null; break
    case 'draft': p.drafts = { ...s.drafts, [data.task_id]: { text: data.text, doing: data.doing } }; if (data.doing && s.drafts[data.task_id]?.doing !== data.doing) feed('paso', data.doing, data.task_id); break
    case 'task': p.tasks = up(s.tasks, data); if (data.finished && !s.tasks.find(t => t.id === data.id)?.finished) feed('fin', `${data.title}: ${data.status === 'completed' ? 'hecho' : data.status === 'failed' ? 'ha fallado' : 'cancelado'}`, data.id); if (data.finished && !s.tasks.find(t => t.id === data.id)?.finished) { if (data.status === 'failed') beat('error'); else if (data.status === 'completed' && s.jobs.some(j => j.task_id === data.id)) beat('exito') } if (data.finished && s.drafts[data.id]) { p.drafts = { ...s.drafts }; delete p.drafts[data.id] } break
    case 'task.deleted': p.tasks = out(s.tasks, data.id); if (s.messages[data.conversation_id]) p.messages = { ...s.messages, [data.conversation_id]: s.messages[data.conversation_id].filter(m => m.task_id !== data.id) }; break
    case 'task.log': p.logs = { ...s.logs, [data.task_id]: [...(s.logs[data.task_id] || []).filter(l => l.id !== data.id), data] }; feed('paso', data.text, data.task_id); break
    case 'approval': p.approvals = data.status === 'pending' ? up(s.approvals, data) : out(s.approvals, data.id); if (data.status === 'pending' && !s.approvals.some(a => a.id === data.id)) { feed('permiso', data.reason, data.task_id); beat('duda') } break
    case 'job': p.jobs = s.jobs.some(j => j.task_id === data.task_id) ? s.jobs.map(j => j.task_id === data.task_id ? data : j) : [data, ...s.jobs]; break
    case 'plan.done': beat(data.ok === data.total ? 'orgullo' : 'preocupacion'); break
    case 'gesture': { const b = beatOf(String(data.name)); if (b) beat(b); break }
    case 'vault.sync': p.vault = data; break
    case 'claude': p.claude = data as State['claude']; break
    case 'todo': p.todos = up(s.todos, data); break
    case 'todo.deleted': p.todos = out(s.todos, data.id); break
    case 'project': p.projects = up(s.projects, data); break
    case 'project.deleted': p.projects = out(s.projects, data.id); break
    case 'schedule': p.schedules = up(s.schedules, data); break
    case 'schedule.deleted': p.schedules = out(s.schedules, data.id); break
    case 'notification': if (data.level === 'warning' && !data.quiet) beat('preocupacion'); p.notifications = [data, ...s.notifications].slice(0, 50); onNotice(data); break
    case 'notifications.read': p.notifications = s.notifications.map(n => ({ ...n, read: true })); break
    case 'memory': case 'memory.deleted': p.memoryRev = s.memoryRev + 1; break
    case 'tool': feed('herramienta', String(data.text ?? nice(String(data.tool))), data.task_id, data.ms); p.agents = s.agents.map(a => a.id === data.agent ? { ...a, runs: a.runs + 1, last: new Date().toISOString() } : a); break
    case 'voice.wake': onCall(data); break
    case 'voice.hush': onEar('hush'); break
    case 'voice.off': onEar('off'); break
    case 'voice': p.voice = s.voice && { ...s.voice, ...data }; break
    case 'settings': p.settings = data; break
    case 'device': case 'device.revoked': void api<State>('/state').then(x => set({ devices: x.devices })).catch(() => {}); break
  }
  set(p)
}

// --- Acciones ------------------------------------------------------------------------

export async function openConversation(id: string) {
  set({ current: id })
  try { const m = await api<Message[]>(`/conversations/${id}/messages`); set({ messages: { ...state.messages, [id]: m } }) } catch { /* queda la copia local */ }
}
const hex = () => Array.from(crypto.getRandomValues(new Uint8Array(8)), b => b.toString(16).padStart(2, '0')).join('')

export async function ask(text: string): Promise<string | null> {
  const q: Queued = { client_id: hex(), text, conversation_id: state.current, at: new Date().toISOString() }
  const queue = () => { const outbox = [...state.outbox, q]; write(OUTBOX, outbox); set({ outbox }); return null }
  if (state.link !== 'online') return queue()
  try { return await send(q) } catch (e) { if (e instanceof ApiError && e.status === 0) return queue(); throw e }
}
async function send(q: Queued) {
  const t = await api<Task>('/ask', 'POST', { text: q.text, conversation_id: q.conversation_id, client_id: q.client_id })
  if (t.conversation_id && (state.current !== t.conversation_id || !state.messages[t.conversation_id])) await openConversation(t.conversation_id)
  return t.id
}
let flushing = false
async function flush() {
  if (flushing) return
  flushing = true
  try {
    while (state.outbox.length && state.link === 'online') {
      try { await send(state.outbox[0]) } catch (e) { if (e instanceof ApiError && e.status === 0) break; toast(e instanceof Error ? e.message : 'Un mensaje pendiente no se ha enviado.') }
      const outbox = state.outbox.slice(1); write(OUTBOX, outbox); set({ outbox })
    }
  } finally { flushing = false }
}
export const unqueue = (id: string) => { const outbox = state.outbox.filter(q => q.client_id !== id); write(OUTBOX, outbox); set({ outbox }) }
export const decide = (id: string, approve: boolean, remember = false) => act(api(`/approvals/${id}`, 'POST', { approve, remember }))
export async function pair(code: string) {
  const ua = navigator.userAgent, ios = /iPhone|iPad/.test(ua), desktop = ua.includes('JarvisDesktop')
  await api('/pair', 'POST', { code, name: ios ? 'iPhone' : desktop ? 'Aplicación de Windows' : /Edg/.test(ua) ? 'Edge' : /Firefox/.test(ua) ? 'Firefox' : 'Navegador', kind: ios ? 'iphone' : desktop ? 'desktop' : 'web' })
  set({ link: 'loading' }); await connect()
}
export const BUSY: TaskStatus[] = ['pending', 'queued', 'planning', 'running', 'awaiting_approval']
