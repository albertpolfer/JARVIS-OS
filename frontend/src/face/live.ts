/** Punto de encuentro del rostro: quien sabe que ha pasado algo lo dice con `beat`, y todas las caras abiertas reaccionan. */
import type { Beat } from './rig'
export * from './rig'
const subs = new Set<(b: Beat) => void>()
export const beat = (b: Beat) => subs.forEach(f => f(b))
export const onBeat = (f: (b: Beat) => void) => { subs.add(f); return () => { subs.delete(f) } }
