/** Conversación de voz: micrófono siempre abierto mientras dura, respuesta frase a frase y posibilidad de interrumpir. Todo el audio se procesa en el PC. */
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { beat, beatOf, speech, visemes } from './face/live'
import { api, type Call, feed, FLOAT, get, openConversation, set as setStore, toast, type Visual } from './store'

export type Phase = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking' | 'approval'
export interface Live { phase: Phase; you: string; partial: boolean; jarvis: string; doing: string; visual: Visual | null; mode: 'talk' | 'attention'; mic: boolean }
const none: Live = { mode: 'talk', mic: false, phase: 'idle', you: '', partial: false, jarvis: '', doing: '', visual: null }
let live = none
const subs = new Set<() => void>()
const put = (p: Partial<Live>) => { live = { ...live, ...p }; subs.forEach(f => f()) }
export const useVoice = () => useSyncExternalStore(f => { subs.add(f); return () => subs.delete(f) }, () => live)
/** Nivel 0-1 del micrófono o del altavoz; lo lee el rostro en cada fotograma. */
export const level = { value: 0, spectrum: new Float32Array(48), source: 'none' as 'none' | 'mic' | 'out' }

let ctx: AudioContext | null = null, out: GainNode | null = null, raf = 0
let ws: WebSocket | null = null, stream: MediaStream | null = null, nodes: AudioNode[] = [], far: AudioNode | null = null, lock: { release(): Promise<void> } | null = null
let playing = new Set<AudioBufferSourceNode>(), at = 0, gen = 0, chain = Promise.resolve()

/** iOS solo deja sonar audio si el contexto se abre dentro de un toque. */
export function unlock() {
  if (!ctx) { ctx = new AudioContext(); out = ctx.createGain(); out.connect(ctx.destination) }
  if (ctx.state !== 'running') void ctx.resume()
}
function meter(mic?: AudioNode) {
  const mk = (n: AudioNode) => { const a = ctx!.createAnalyser(); a.fftSize = 512; n.connect(a); return a }
  const a = mk(out!), b = mic && mk(mic), buf = new Uint8Array(512)
  const read = (n: AnalyserNode) => { n.getByteTimeDomainData(buf); let s = 0; for (const v of buf) s += (v - 128) ** 2; return Math.sqrt(s / buf.length) / 34 }
  const freq = new Uint8Array(a.frequencyBinCount)
  // Espectro real: 48 bandas repartidas en escala logarítmica entre ~90 Hz y ~7 kHz, del altavoz si habla JARVIS y del micrófono si habla Albert.
  const bands = Array.from({ length: 48 }, (_, i) => [Math.floor(1 + 80 ** (i / 48)), Math.floor(1 + 80 ** ((i + 1) / 48))])
  const tick = () => {
    const speaking = live.phase === 'speaking', src = speaking || !b ? a : b
    level.value = level.value * 0.6 + Math.min(1, Math.max(read(a), b && !speaking ? read(b) * 1.6 : 0)) * 0.4
    src.getByteFrequencyData(freq); level.source = src === a ? 'out' : 'mic'
    for (let i = 0; i < 48; i++) { const [lo, hi] = bands[i]; let m = 0; for (let j = lo; j <= Math.max(lo, hi - 1) && j < freq.length; j++) m = Math.max(m, freq[j]); level.spectrum[i] += (m / 255 * (src === b ? 1.6 : 1) - level.spectrum[i]) * 0.5 }
    raf = requestAnimationFrame(tick)
  }
  cancelAnimationFrame(raf); tick()
}
/** Baja un poco la voz mientras se sabe si Albert interrumpe. Pase lo que pase, a los dos segundos vuelve a su sitio. */
let ducking = 0
function duck(on: boolean) {
  clearTimeout(ducking)
  out!.gain.cancelScheduledValues(ctx!.currentTime); out!.gain.setTargetAtTime(on ? 0.35 : 1, ctx!.currentTime, on ? 0.05 : 0.09)
  if (on) ducking = window.setTimeout(() => { if (out && ctx) duck(false) }, 2000)
}
function silence() { clearTimeout(ducking); for (const p of pours) p.dead = true; pours.clear(); open = 0; out?.gain.setTargetAtTime(1, ctx!.currentTime + 0.05, 0.02); for (const s of playing) { s.onended = null; try { s.stop() } catch { /* ya había terminado */ } } playing = new Set(); at = 0 }
/** Los labios siguen a lo que suena: cada frase deja aquí sus sonidos y la hora a la que empieza. */
const mouth = (text: string, buf: { duration: number }, t: number) => { speech.line = visemes(text, buf.duration); speech.t0 = t; speech.clock = () => ctx!.currentTime }
/** Una frase que va llegando mientras se genera: cada trozo suena pegado al anterior. Arranca con algo de reserva para que no se corte. */
let open = 0
interface Pour { text: string; started(): void; drained(): void; first: number; total: number; wait: Float32Array[]; held: number; closed: boolean; dead: boolean }
const pour = (text: string, started: () => void, drained: () => void): Pour => { open++; return { text, started, drained, first: 0, total: 0, wait: [], held: 0, closed: false, dead: false } }
function drop(p: Pour, chunk: ArrayBuffer) {
  const x = new Int16Array(chunk), f = new Float32Array(x.length); for (let i = 0; i < x.length; i++) f[i] = x[i] / 32768
  p.wait.push(f); p.held += f.length
  if (p.held >= ctx!.sampleRate * (p.first ? 0.06 : 0.2)) flush(p)
}
function flush(p: Pour) {
  if (!p.held || p.dead) return
  const buf = ctx!.createBuffer(1, p.held, ctx!.sampleRate), d = buf.getChannelData(0); let o = 0; for (const f of p.wait) { d.set(f, o); o += f.length }
  p.wait = []; p.held = 0; p.total += buf.duration
  const s = ctx!.createBufferSource(), t = Math.max(ctx!.currentTime + 0.02, at); s.buffer = buf; s.connect(out!); at = t + buf.duration; playing.add(s)
  // Hasta que llega entera, la duración se calcula por lo que se tarda en decir esas letras.
  if (!p.first) { p.first = t; setTimeout(() => { if (!p.dead) { mouth(p.text, { duration: p.closed ? p.total : Math.max(p.total, p.text.length / 15) }, t); p.started() } }, (t - ctx!.currentTime) * 1000) }
  s.onended = () => { playing.delete(s); if (!playing.size && !open) p.drained() }
  s.start(t)
}
function shut(p: Pour) {
  if (p.closed) return
  flush(p); p.closed = true; if (p.dead) return
  open--
  if (p.first && ctx!.currentTime >= p.first && speech.t0 === p.first) mouth(p.text, { duration: p.total }, p.first)
  if (!playing.size && !open) p.drained()
}
let pours = new Set<Pour>()

/** Encola un audio justo detrás del anterior, sin huecos. */
function play(buf: AudioBuffer, text: string, started: () => void, drained: () => void) {
  const s = ctx!.createBufferSource(); s.buffer = buf; s.connect(out!)
  const t = Math.max(ctx!.currentTime + 0.02, at); at = t + buf.duration
  playing.add(s)
  setTimeout(() => { if (playing.has(s)) { mouth(text, buf, t); started() } }, (t - ctx!.currentTime) * 1000)
  s.onended = () => { playing.delete(s); if (!playing.size && !open) drained() }
  s.start(t)
}

// --- Conversación ---------------------------------------------------------------------

const tell = (o: object) => { if (ws?.readyState === 1) ws.send(JSON.stringify(o)) }

export async function start(call: Call = { mode: 'talk', text: '' }) {
  if (live.phase !== 'idle') return
  unlock(); hush(); put({ ...none, phase: 'connecting', mode: call.mode, you: call.text })
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('Este navegador no deja usar el micrófono. Abre JARVIS con su dirección https.')
    const ask = setTimeout(() => put({ doing: 'Permite el micrófono' }), 1500)
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } })
      .catch(() => { throw new Error('El micrófono no tiene permiso. Actívalo para JARVIS y vuelve a probar.') }).finally(() => clearTimeout(ask))
    put({ doing: '', mic: true })
    await ctx!.audioWorklet.addModule('/mic-worklet.js')
    const src = ctx!.createMediaStreamSource(stream), mic = new AudioWorkletNode(ctx!, 'mic', { numberOfInputs: 2, numberOfOutputs: 0, channelCount: 1, channelCountMode: 'explicit', processorOptions: { eco: true } })
    src.connect(mic); out!.connect(mic, 0, 1); nodes = [src, mic]; far = mic; meter(src)        // lo que suena por el altavoz va con el micrófono: el servicio lo resta
    const w = ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/voice`)
    w.binaryType = 'arraybuffer'; gen = 0
    // Lo que se diga mientras se conecta no se pierde: se guardan hasta 8 segundos.
    let early: ArrayBuffer[] = []
    mic.port.onmessage = e => { if (w.readyState === 1 && !early.length) w.send(e.data as ArrayBuffer); else if (early.length < 100) early.push(e.data as ArrayBuffer) }
    let head: { text: string; gen: number; n: number; gesture?: string | null; rate?: number } | null = null, run: Pour | null = null
    w.onopen = () => { w.send(JSON.stringify({ conversation_id: get().current, mode: call.mode, text: call.text, rate: ctx!.sampleRate })); early.forEach(x => w.send(x)); early = []; mic.port.onmessage = e => { if (w.readyState === 1) w.send(e.data as ArrayBuffer) } }
    w.onmessage = e => {
      if (typeof e.data !== 'string') {
        const h = head!
        const go = () => { tell({ type: 'started', gen: h.gen }); const b = h.gesture && beatOf(h.gesture); if (b) beat(b); put({ jarvis: `${live.jarvis} ${h.text}`.trim(), doing: '' }) }, end = () => tell({ type: 'drained', n: h.n })
        if (h.rate) {
          chain = chain.then(() => {
            if (h.gen !== gen || w !== ws) return
            if (!run) { run = pour(h.text, go, end); pours.add(run) }
            drop(run, e.data as ArrayBuffer)
          }).catch(() => {})
          return
        }
        // En cadena, para que las frases suenen en orden aunque una se descodifique antes.
        chain = chain.then(async () => {
          const buf = await ctx!.decodeAudioData(e.data as ArrayBuffer)
          if (h.gen !== gen || w !== ws) return
          play(buf, h.text, go, end)
        }).catch(() => {})
        return
      }
      const m = JSON.parse(e.data)
      if (m.type === 'say') head = m
      else if (m.type === 'said') chain = chain.then(() => { if (run) { const p = run; run = null; shut(p); pours.delete(p) } else if (m.gen === gen && !playing.size && !open) tell({ type: 'drained', n: m.n }) }).catch(() => {})
      else if (m.type === 'state') put({ phase: m.value })
      else if (m.type === 'partial') put({ you: m.text, partial: true })
      else if (m.type === 'user') put({ you: m.text, partial: false, jarvis: '', doing: '', visual: null })
      else if (m.type === 'doing') { put({ doing: m.text }); feed('voz', m.text) }
      else if (m.type === 'visual') put({ visual: m.data })
      else if (m.type === 'duck') duck(m.on)
      else if (m.type === 'mode') put({ mode: m.value })
      else if (m.type === 'mic' && !m.on) mute()
      else if (m.type === 'stop') { gen = m.gen; if (playing.size) beat('interrumpido'); silence() }
      else if (m.type === 'error') toast(m.text)
      else if (m.type === 'end' && m.text) toast(m.text)
    }
    w.onclose = () => { if (ws === w) stop() }
    lock = await (navigator as Navigator & { wakeLock?: { request(k: 'screen'): Promise<{ release(): Promise<void> }> } }).wakeLock?.request('screen').catch(() => null) ?? null
  } catch (e) { stop(); throw e }
}
/** Graba una frase y la devuelve a 16 kHz. Acaba sola cuando se deja de hablar, o a los 9 segundos. */
export async function record(onLevel: (v: number) => void): Promise<string> {
  if (live.phase !== 'idle') throw new Error('Termina antes la conversación.')
  unlock(); hush()
  const st = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } }).catch(() => { throw new Error('El micrófono no tiene permiso.') })
  try {
    await ctx!.audioWorklet.addModule('/mic-worklet.js')
    const src = ctx!.createMediaStreamSource(st), mic = new AudioWorkletNode(ctx!, 'mic', { numberOfOutputs: 0, channelCount: 1, channelCountMode: 'explicit' }), got: Int16Array[] = []
    src.connect(mic)
    await new Promise<void>(done => {
      let top = 0, calm = 0
      mic.port.onmessage = e => {
        const x = new Int16Array(e.data as ArrayBuffer); let s = 0; for (const v of x) s += v * v
        const r = Math.sqrt(s / x.length); got.push(x); top = Math.max(top * .995, r); onLevel(Math.min(1, r / 3000)); calm = r < top * .16 ? calm + 1 : 0
        if (got.length > 112 || got.length > 36 && calm > 11) done()
      }
    })
    src.disconnect(); mic.disconnect()
    const all = new Uint8Array(got.length * 2560); got.forEach((x, i) => all.set(new Uint8Array(x.buffer), i * 2560))
    let bin = ''; for (let i = 0; i < all.length; i += 8192) bin += String.fromCharCode(...all.subarray(i, i + 8192))
    return btoa(bin)
  } finally { st.getTracks().forEach(t => t.stop()) }
}
/** Cierra el micrófono de verdad: sin pistas abiertas, Windows apaga su indicador. Lo que JARVIS esté diciendo puede acabar. */
function mute() {
  stream?.getTracks().forEach(t => t.stop()); stream = null
  nodes.forEach(n => n.disconnect()); nodes = []
  if (far) { try { out?.disconnect(far) } catch { /* ya suelto */ } far = null }
  if (live.phase !== 'idle') put({ mic: false })
}
export function stop() {
  const w = ws; ws = null; w?.close(); mute()
  silence(); cancelAnimationFrame(raf); level.value = 0; level.spectrum.fill(0); level.source = 'none'; void lock?.release(); lock = null
  put(none)
}
/** Calla la respuesta en curso sin colgar. */
export const quiet = () => { silence(); tell({ type: 'hush' }) }

// --- Leer un mensaje suelto -------------------------------------------------------------

let reading = 0, fetching: AbortController | null = null
/** Un recordatorio dicho en voz alta. Solo con el micrófono encendido y sin pisar una conversación; en ella lo cuenta el propio JARVIS. */
export function announce(text: string) {
  const s = get()
  if (live.phase === 'idle' && s.voice?.tts && s.voice.state !== 'off') void speak(text).catch(() => {})
}
export async function speak(text: string) {
  if (live.phase !== 'idle' && live.phase !== 'speaking') return
  unlock(); hush()
  const mine = ++reading, stopped = () => mine !== reading || !!ws, ac = fetching = new AbortController()
  const r = await fetch('/api/voice/speak', { method: 'POST', signal: ac.signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text: text.slice(0, 6000), rate: ctx!.sampleRate }) }).catch(e => { if (stopped()) return null; throw e })
  if (!r || stopped()) return
  if (!r.ok) throw new Error((await r.json().catch(() => null))?.detail ?? 'No he podido leerlo.')
  const show = () => { meter(); put({ phase: 'speaking' }) }
  if (r.headers.get('content-type')?.startsWith('audio/')) {
    const buf = await ctx!.decodeAudioData(await r.arrayBuffer()); if (stopped()) return
    show(); return play(buf, text, () => {}, hush)
  }
  const p = pour(text, () => {}, hush), rd = r.body!.getReader(); pours.add(p); show()
  let odd = new Uint8Array(0)       // un trozo de red puede partir una muestra por la mitad
  try {
    for (;;) {
      const { value, done } = await rd.read(); if (done || stopped()) break
      const all = new Uint8Array(odd.length + value.length); all.set(odd); all.set(value, odd.length)
      const even = all.length & ~1; odd = all.slice(even); drop(p, all.slice(0, even).buffer)
    }
    if (!stopped()) shut(p)
  } catch (e) { if (!stopped()) { shut(p); throw e } } finally { pours.delete(p) }
}
export function hush() {
  reading++; fetching?.abort(); fetching = null
  if (!ws && live.phase === 'speaking') { silence(); cancelAnimationFrame(raf); level.value = 0; level.spectrum.fill(0); level.source = 'none'; put({ phase: 'idle' }) }
}

/** «Jarvis»: contesta la ventana flotante del propio PC. */
export function called(c: Call) {
  if (!FLOAT) return
  if (live.phase === 'speaking' && !ws) hush()
  if (live.phase !== 'idle') return tell({ type: 'mode', value: c.mode })
  void start(c).catch(e => toast((e as Error).message))
}
/** Órdenes que llegan estando en espera: callar lo que se esté leyendo, o apagar el oído. */
export function ear(e: 'hush' | 'off') { hush(); if (e === 'off') { stop(); if (FLOAT) toast('Micrófono apagado. Púlsalo cuando quieras volver.') } }
/** Enciende o apaga la espera a «Jarvis» en el PC. Apagar cierra también la conversación. */
export async function listen(on: boolean) { if (!on) stop(); await api(`/voice/wake/${on ? 'on' : 'off'}`, 'POST') }
export const follow = (id: string) => { if (ws && get().current !== id) { setStore({ current: id }); void openConversation(id) } }

/** El último dibujo de la conversación. Se queda a la vista aunque se siga hablando o se apague el micrófono: hasta que llega otro, se cierra o pasan tres minutos. */
export function useDrawing(): [Visual | null, () => void] {
  const { visual } = useVoice(), [kept, keep] = useState<Visual | null>(null)
  useEffect(() => { if (visual) keep(visual) }, [visual])
  useEffect(() => { if (!kept) return; const t = setTimeout(() => keep(null), 180000); return () => clearTimeout(t) }, [kept])
  return [kept, useCallback(() => keep(null), [])]
}
