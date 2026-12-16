/** Pulsar para hablar y escuchar la respuesta. El audio va al PC y se procesa allí. */
import { useSyncExternalStore } from 'react'
import { api } from './store'

type Mode = 'idle' | 'recording' | 'transcribing' | 'speaking'
let mode: Mode = 'idle'
const subs = new Set<() => void>()
const set = (m: Mode) => { mode = m; subs.forEach(f => f()) }
export const useVoice = () => useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f) }, () => mode)
/** Nivel 0-1 del micrófono o del altavoz; lo lee el núcleo en cada fotograma. */
export const level = { value: 0 }

let ctx: AudioContext | null = null, rec: MediaRecorder | null = null, source: AudioBufferSourceNode | null = null, raf = 0, turn = 0

function meter(node: AudioNode) {
  const an = ctx!.createAnalyser(); an.fftSize = 512; node.connect(an)
  const buf = new Uint8Array(an.fftSize)
  const tick = () => {
    an.getByteTimeDomainData(buf)
    let s = 0; for (const v of buf) s += (v - 128) ** 2
    level.value = level.value * 0.6 + Math.min(1, Math.sqrt(s / buf.length) / 34) * 0.4
    raf = requestAnimationFrame(tick)
  }
  cancelAnimationFrame(raf); tick()
}
const quiet = () => { cancelAnimationFrame(raf); level.value = 0 }
/** iOS solo deja sonar audio si el contexto se abre dentro de un toque. */
export function unlock() { ctx ??= new AudioContext(); if (ctx.state !== 'running') void ctx.resume() }

export async function record(): Promise<void> {
  if (!navigator.mediaDevices?.getUserMedia) throw new Error('Este navegador no deja usar el micrófono. Abre JARVIS con su dirección https.')
  unlock(); hush()
  let stream: MediaStream
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }) }
  catch { throw new Error('El micrófono no tiene permiso. Actívalo en los ajustes del navegador.') }
  const chunks: Blob[] = []
  rec = new MediaRecorder(stream); rec.ondataavailable = e => chunks.push(e.data)
  const node = ctx!.createMediaStreamSource(stream); meter(node)
  rec.onstop = () => { stream.getTracks().forEach(t => t.stop()); node.disconnect(); quiet() }
  ;(rec as MediaRecorder & { chunks?: Blob[] }).chunks = chunks
  rec.start(); set('recording')
}
export async function finish(): Promise<string> {
  const r = rec as (MediaRecorder & { chunks?: Blob[] }) | null
  if (!r || r.state === 'inactive') return ''
  set('transcribing')
  try {
    await new Promise<void>(done => { r.addEventListener('stop', () => done(), { once: true }); r.stop() })
    const f = new FormData(); f.append('audio', new Blob(r.chunks, { type: r.mimeType }), 'voz')
    return (await api<{ text: string }>('/voice/transcribe', 'POST', f)).text
  } finally { rec = null; set('idle') }
}
export function cancel() { if (rec && rec.state !== 'inactive') rec.stop(); rec = null; set('idle') }

export async function speak(text: string) {
  unlock(); hush()
  const mine = ++turn
  const wav = await api<Blob>('/voice/speak', 'POST', { text: text.slice(0, 6000) })
  const buf = await ctx!.decodeAudioData(await wav.arrayBuffer())
  if (mine !== turn || mode === 'recording') return
  source = ctx!.createBufferSource(); source.buffer = buf; source.connect(ctx!.destination); meter(source)
  source.onended = () => { if (mine === turn) { quiet(); source = null; set('idle') } }
  set('speaking'); source.start()
}
export function hush() {
  turn++
  if (source) { try { source.stop() } catch { /* ya había terminado */ } source = null; quiet() }
  if (mode === 'speaking') set('idle')
}
