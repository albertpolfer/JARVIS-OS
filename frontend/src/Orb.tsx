/** La esfera de la ventana flotante: el núcleo en pequeño. Dice de un vistazo si escucha, piensa, habla, trabaja o necesita permiso. */
import type { Core as Mood } from './NeuralCore'
import { NeuralCore } from './NeuralCore'

export function Orb({ mood, jobs }: { mood: Mood; jobs: number }) {
  return <NeuralCore mood={mood === 'idle' && jobs ? 'executing' : mood} jobs={jobs} small />
}
