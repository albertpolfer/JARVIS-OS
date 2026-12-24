/** Qué cara pone JARVIS: sale de lo que de verdad pasa (la voz, los permisos pendientes, los trabajos y el micrófono). */
import type { Mood } from './face/live'
import { BUSY, type State, type Task } from './store'
import type { Live } from './voice'

/** Trabajos en marcha: ni esperan turno ni esperan permiso. */
export const active = (s: State) => s.tasks.filter(t => BUSY.includes(t.status) && t.status !== 'awaiting_approval' && t.status !== 'queued')
const background = (s: State, t: Task) => s.jobs.some(j => j.task_id === t.id)

export function moodOf(s: State, v: Live): Mood {
  if (s.link !== 'online') return 'offline'
  if (v.phase === 'speaking') return 'speaking'
  if (s.approvals.length) return 'attention'
  if (v.phase === 'listening') return 'listening'
  const on = active(s), mine = on.filter(t => !background(s, t))
  if (v.phase === 'thinking' || v.phase === 'connecting' || mine.length) return v.doing || mine.some(t => s.drafts[t.id]?.doing) ? 'working' : 'thinking'
  if (on.length) return 'working'
  const ear = s.voice
  return !ear?.wake ? 'idle' : ear.state === 'off' ? 'muted' : ear.state === 'standby' ? 'standby' : 'idle'
}
export const LABEL: Record<Mood, string> = { idle: 'A tu disposición', standby: 'A la espera', listening: 'Te escucho', thinking: 'Pensando', speaking: 'Hablando', working: 'Trabajando', attention: 'Necesito tu permiso', muted: 'Micrófono apagado', offline: 'Sin conexión con el PC' }
