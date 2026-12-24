/** Punto de encuentro del rostro: quien sabe que ha pasado algo lo dice con `beat`, y todas las caras abiertas reaccionan. */
import type { Beat } from './rig'
export * from './rig'
const subs = new Set<(b: Beat) => void>()
export const beat = (b: Beat) => subs.forEach(f => f(b))
export const onBeat = (f: (b: Beat) => void) => { subs.add(f); return () => { subs.delete(f) } }

let touched = performance.now()
for (const e of ['pointermove', 'pointerdown', 'keydown'] as const) addEventListener(e, () => { touched = performance.now() }, { passive: true, capture: true })
/** Nadie toca la ventana desde hace medio minuto: lo que solo respira puede ir más despacio y gastar menos. */
export const rested = () => performance.now() - touched > 30000
