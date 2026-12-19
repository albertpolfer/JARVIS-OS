/** Estado del núcleo a partir de lo que de verdad pasa: la voz, los permisos pendientes y los encargos en marcha. */
import type { Core } from './NeuralCore'
import { BUSY, type State } from './store'
import type { Live } from './voice'

export function coreMood(s: State, v: Live): Core {
  if (s.link !== 'online') return 'offline'
  if (v.phase === 'speaking') return 'speaking'
  if (s.approvals.length) return 'attention'
  if (v.phase === 'listening') return 'listening'
  const busy = s.tasks.filter(t => BUSY.includes(t.status) && t.status !== 'awaiting_approval')
  if (v.phase === 'thinking' || v.phase === 'connecting') return v.doing || busy.some(t => s.drafts[t.id]?.doing) ? 'executing' : 'thinking'
  if (busy.some(t => s.drafts[t.id]?.doing)) return 'executing'
  return busy.length ? 'thinking' : 'idle'
}
export const LABEL: Record<Core, string> = { idle: 'A tu disposición', listening: 'Te escucho', thinking: 'Pensando', speaking: 'Hablando', executing: 'Trabajando en ello', attention: 'Necesito tu permiso', offline: 'Sin conexión con el PC' }
