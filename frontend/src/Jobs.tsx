/** Los trabajos en segundo plano: quién lleva cada uno, por dónde va, y parar, pausar, seguir o colar. Todo sale del backend. */
import { ChevronsUp, Pause, Play, Square } from 'lucide-react'
import { act, api, BUSY, type Job, type State, type Task, useStore } from './store'
import { ago, Btn, STATUS } from './ui'

export const ROLE: Record<string, string> = { system: 'Sistema', developer: 'Desarrollo', research: 'Investigación', automation: 'Automatización', memory: 'Memoria', security: 'Seguridad' }
const ORDER: Record<string, number> = { awaiting_approval: 0, running: 1, planning: 1, pending: 1, paused: 2, queued: 3 }
const LIVE = [...BUSY, 'paused']
export const jobsOf = (s: State) => s.jobs.flatMap(j => { const t = s.tasks.find(x => x.id === j.task_id); return t && LIVE.includes(t.status) ? [[j, t] as [Job, Task]] : [] }).sort((a, b) => ORDER[a[1].status] - ORDER[b[1].status] || b[0].priority - a[0].priority)
const go = (id: string, what: string, ok?: string) => void act(api(`/tasks/${id}/${what}`, 'POST'), ok)

export function JobRow({ j, t, onOpen }: { j: Job; t: Task; onOpen?: (id: string) => void }) {
  const waits = useStore(s => (j.needs ?? []).map(n => s.tasks.find(x => x.id === n)).filter(x => x && x.status !== 'completed').map(x => x!.title).join(', '))
  const run = ['running', 'planning', 'pending'].includes(t.status)
  const line = t.status === 'queued' ? (waits ? `Espera a: ${waits}` : 'En cola') : run ? j.step || 'Empezando' : STATUS[t.status]
  return <div className={`jb ${t.status}`}>
    <button type="button" className="jb-t" onClick={() => onOpen?.(t.id)}><b>{t.title}</b><small><em>{ROLE[j.role] ?? 'JARVIS'}</em>{line}</small></button>
    <span className="jb-c">
      {t.status === 'queued' && j.priority < 3 && <Btn kind="bare" aria-label={`Hacer antes ${t.title}`} title="Hacer antes" onClick={() => go(t.id, 'urgent')}><ChevronsUp size={15} /></Btn>}
      {j.kind === 'work' && (run || t.status === 'queued') && <Btn kind="bare" aria-label={`Pausar ${t.title}`} title="Pausar" onClick={() => go(t.id, 'pause')}><Pause size={14} /></Btn>}
      {t.status === 'paused' && <Btn kind="bare" aria-label={`Seguir con ${t.title}`} title="Seguir" onClick={() => go(t.id, 'resume')}><Play size={14} /></Btn>}
      <Btn kind="bare" aria-label={`Parar ${t.title}`} title="Parar" onClick={() => go(t.id, 'cancel')}><Square size={13} /></Btn></span>
    <i className={`jb-p ${run && !j.progress ? 'sin' : ''}`} role="progressbar" aria-label={`Avance de ${t.title}`} aria-valuenow={j.progress}><em style={{ width: `${run || t.status === 'paused' ? Math.max(3, j.progress) : 0}%` }} /></i>
  </div>
}

/** Los que están vivos y, si se pide, los últimos terminados. */
export function Jobs({ past = 0, onOpen }: { past?: number; onOpen?: (id: string) => void }) {
  const s = useStore(x => x), live = jobsOf(s)
  const old = past ? s.tasks.filter(t => !LIVE.includes(t.status) && s.jobs.some(j => j.task_id === t.id)).slice(0, past) : []
  return <>{live.map(([j, t]) => <JobRow key={t.id} j={j} t={t} onOpen={onOpen} />)}
    {old.map(t => <button type="button" className="jb jb-t old" key={t.id} onClick={() => onOpen?.(t.id)}><b>{t.title}</b><small>{STATUS[t.status]} · {ago(t.finished)}</small></button>)}</>
}
