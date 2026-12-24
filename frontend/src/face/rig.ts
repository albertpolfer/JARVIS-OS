/** El gesto de JARVIS: de lo que le pasa de verdad (estado, sucesos, voz) a los músculos del rostro. Sin dibujo: se puede probar solo. */

export const MORPHS = ['jaw', 'wide', 'round', 'smileL', 'smileR', 'frown', 'browL', 'browR', 'browDown', 'worry', 'blinkL', 'blinkR', 'openEyes', 'squint', 'press', 'teeth'] as const
export type Morph = typeof MORPHS[number]
export type Mood = 'idle' | 'standby' | 'listening' | 'thinking' | 'working' | 'speaking' | 'attention' | 'muted' | 'offline'
/** Sucesos: duran un momento y se mezclan con el estado. */
export type Beat = 'exito' | 'error' | 'sorpresa' | 'curiosidad' | 'ironia' | 'alegria' | 'preocupacion' | 'orgullo' | 'duda' | 'saludo' | 'interrumpido'

type Pose = Partial<Record<Morph, number>> & { yaw?: number; pitch?: number; roll?: number; gx?: number; gy?: number }
export interface Look { hue: [number, number, number]; energy: number; crown: number; inward: number; flow: number }

const POSE: Record<Mood, Pose> = {
  idle: { smileL: .26, smileR: .2 },
  standby: { smileL: .10, smileR: .08, blinkL: .16, blinkR: .16 },
  listening: { browL: .34, browR: .34, openEyes: .32, smileL: .14, smileR: .14, roll: .055, pitch: .035 },
  thinking: { browDown: .42, squint: .3, press: .4, browL: .12, gx: .42, gy: .5, yaw: .13, pitch: -.05, roll: -.03 },
  working: { browDown: .3, squint: .24, press: .15, pitch: .06, gy: -.2 },
  speaking: { smileL: .12, smileR: .12, browL: .08, browR: .08 },
  attention: { worry: .55, browL: .3, browR: .3, openEyes: .4, pitch: .04, roll: .04 },
  muted: { blinkL: .3, blinkR: .3, pitch: .03, smileL: .1, smileR: .08 },
  offline: { blinkL: 1, blinkR: 1, pitch: .16, frown: .1 },
}
export const LOOK: Record<Mood, Look> = {
  idle: { hue: [.43, .74, 1], energy: .9, crown: .22, inward: 0, flow: 0.9 },
  standby: { hue: [.38, .62, .95], energy: .78, crown: .14, inward: 0, flow: 0.5 },
  listening: { hue: [.36, .95, .92], energy: 1, crown: .2, inward: 1, flow: 1.6 },
  thinking: { hue: [.60, .56, 1], energy: .95, crown: .9, inward: 0, flow: 5 },
  working: { hue: [.45, .66, 1], energy: .98, crown: .65, inward: 0, flow: 4 },
  speaking: { hue: [.62, .87, 1], energy: .98, crown: .3, inward: 0, flow: 2.4 },
  attention: { hue: [1, .72, .36], energy: 1, crown: .3, inward: 0, flow: 2 },
  muted: { hue: [.50, .56, .68], energy: .62, crown: .06, inward: 0, flow: 0.25 },
  offline: { hue: [.42, .47, .56], energy: .4, crown: 0, inward: 0, flow: 0 },
}
const BEAT: Record<Beat, { t: number; pose: Pose; hue?: [number, number, number]; wave?: number; burst?: number }> = {
  exito: { t: 2.4, pose: { smileL: 1.25, smileR: 1.25, squint: .55, browL: .3, browR: .3, pitch: .05 }, hue: [.50, 1, .78], wave: 1 },
  alegria: { t: 2.2, pose: { smileL: 1.35, smileR: 1.35, squint: .45, browL: .3, browR: .3 }, wave: .5 },
  orgullo: { t: 2.4, pose: { smileL: .5, smileR: .5, squint: .25, pitch: -.09, browL: .2, browR: .2 }, wave: .6 },
  error: { t: 2.8, pose: { worry: 1.2, frown: 1.1, browDown: .15, pitch: .07 }, hue: [1, .50, .42] },
  preocupacion: { t: 2.6, pose: { worry: 1.25, frown: .7, press: .25, roll: .03 }, hue: [1, .74, .45] },
  sorpresa: { t: 1.1, pose: { browL: 1, browR: 1, openEyes: 1, jaw: .2, round: .25, pitch: -.05 }, burst: .5 },
  interrumpido: { t: .8, pose: { browL: .85, browR: .85, openEyes: .8, press: .3, pitch: -.045 }, burst: 1 },
  curiosidad: { t: 2.4, pose: { browL: .9, browDown: .1, roll: .10, squint: .1, smileL: .15 } },
  ironia: { t: 2.8, pose: { browR: 1.3, browDown: .2, smileL: 1.3, squint: .4, roll: -.075, yaw: -.09, gx: .15 } },
  duda: { t: 2.2, pose: { browL: .6, worry: .3, press: .5, roll: .07, gx: -.4 } },
  saludo: { t: 1.8, pose: { smileL: .6, smileR: .6, browL: .45, browR: .45, pitch: .09 }, wave: .7 },
}
export const BEATS = Object.keys(BEAT) as Beat[]
/** Marca de gesto que escribe el cerebro («ironía») → suceso del rostro. */
export const beatOf = (s: string): Beat | null => { const k = s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); return (BEATS as string[]).includes(k) ? k as Beat : null }

/** Forma de la boca de cada sonido del castellano: [mandíbula, estirada, redonda, dientes, apretada]. */
const SHAPE: Record<string, [number, number, number, number, number]> = {
  a: [.78, .15, 0, .1, 0], e: [.45, .5, 0, .2, 0], i: [.2, .8, 0, .25, 0], o: [.5, 0, .75, 0, 0], u: [.2, 0, 1, 0, 0],
  m: [0, 0, 0, 0, .8], f: [.08, .1, 0, .45, .2], s: [.1, .45, 0, .5, 0], l: [.3, .2, 0, .2, 0], r: [.22, .2, .1, .2, 0], k: [.28, .15, 0, .1, 0], j: [.34, .05, .15, .1, 0], c: [.16, 0, .55, .45, 0], '-': [.02, 0, 0, 0, .05],
}
const CLASS: Record<string, string> = { b: 'm', p: 'm', v: 'm', m: 'm', f: 'f', s: 's', z: 's', x: 's', t: 'l', d: 'l', n: 'l', l: 'l', ñ: 'i', r: 'r', k: 'k', q: 'k', c: 'k', g: 'k', j: 'j', y: 'i', w: 'u' }
export interface Viseme { t: number; s: keyof typeof SHAPE }

/** Reparte los sonidos del texto en la duración del audio. El castellano se escribe como suena: basta para que los labios digan lo que se oye. */
export function visemes(text: string, seconds: number, lead = .06): Viseme[] {
  const seq: [string, number][] = [], t = text.toLowerCase().normalize('NFD').replace(/n\u0303/g, 'ñ').replace(/[\u0300-\u036f]/g, '').replace(/qu(?=[ei])/g, 'k').replace(/gu(?=[ei])/g, 'g').replace(/ch/g, 'C').replace(/ll/g, 'y').replace(/c(?=[ei])/g, 'z').replace(/h/g, '')
  for (const c of t) {
    if ('aeiou'.includes(c)) seq.push([c, 1])
    else if (c === 'C') seq.push(['c', .8])
    else if (CLASS[c]) seq.push([CLASS[c], CLASS[c] === 'm' ? .7 : .55])
    else if (/[.!?…:]/.test(c)) seq.push(['-', 3.2])
    else if (/[,;]/.test(c)) seq.push(['-', 2])
    else if (/\d/.test(c)) seq.push(['e', 1.1], ['o', 1.1], ['s', .6])
  }
  while (seq.at(-1)?.[0] === '-') seq.pop()
  const total = seq.reduce((a, [, w]) => a + w, 0) || 1, span = Math.max(.05, seconds - lead * 2), out: Viseme[] = []
  let at = lead
  for (const [s, w] of seq) { out.push({ t: at, s }); at += w / total * span }
  out.push({ t: at, s: '-' })
  return out
}

/** Lo que se está diciendo ahora mismo; lo rellena voice.ts al empezar a sonar cada frase. */
export const speech = { line: [] as Viseme[], t0: 0, clock: (): number => 0 }

const ease = (v: number, to: number, dt: number, speed: number) => v + (to - v) * (1 - Math.exp(-dt * speed))
const hump = (x: number) => x < .18 ? x / .18 : x > .72 ? Math.max(0, (1 - x) / .28) : 1

export class Rig {
  w = new Float32Array(MORPHS.length)
  yaw = 0; pitch = 0; roll = 0; gx = 0; gy = 0
  /** Respiración, apertura de la pupila, brillo del iris y fuerza de la voz (suavizada): lo que hace que parezca vivo aunque no haga nada. */
  breath = 0; pupil = .4; glow = .5; voice = 0
  private v = { yaw: 0, pitch: 0, roll: 0 }; private mv = new Float32Array(MORPHS.length); private quiet = 0; private heard = 0; private nod = -1; private tilt = 0; private nextTilt = 3
  look: Look = { ...LOOK.idle, hue: [...LOOK.idle.hue] }
  wave = -1; burst = 0; open = 0
  private beats: { b: Beat; at: number }[] = []
  private blink = 1; private nextBlink = 2; private sac = [0, 0]; private nextSac = 1; private whim: Pose = {}; private nextWhim = 9; private whimEnd = 0; private accent = 0; private slow = 0; private T = 0; private rnd: () => number
  constructor(rnd: () => number = Math.random) { this.rnd = rnd }

  beat(b: Beat) { this.beats = this.beats.filter(x => x.b !== b).slice(-2); this.beats.push({ b, at: this.T }); if (BEAT[b].wave) this.wave = 0; if (BEAT[b].burst) this.burst = BEAT[b].burst }

  /** Un paso de animación. `level`: volumen real de quien habla; `px`,`py`: dónde está el ratón, de -1 a 1. */
  step(dt: number, mood: Mood, level = 0, px = 0, py = 0) {
    const T = this.T += dt, p: Required<Record<Morph, number>> = Object.fromEntries(MORPHS.map(m => [m, 0])) as never, h = { yaw: 0, pitch: 0, roll: 0, gx: 0, gy: 0 }
    const add = (q: Pose, k: number) => { for (const [n, v] of Object.entries(q)) if (n in h) h[n as keyof typeof h] += v * k; else p[n as Morph] += v * k }
    const awake = mood !== 'offline'
    // Los sucesos mandan sobre el gesto de fondo mientras duran.
    this.beats = this.beats.filter(x => T - x.at < BEAT[x.b].t)
    const hot = this.beats.map(x => [BEAT[x.b], hump((T - x.at) / BEAT[x.b].t)] as const), top = hot.reduce((a, [, k]) => Math.max(a, k), 0)
    add(POSE[mood], 1 - top * .75); for (const [b, k] of hot) add(b.pose, k)

    // Vida en reposo: respira, mira alrededor y de vez en cuando se le escapa un gesto.
    if (awake) {
      if (T > this.nextSac) { const wide = mood === 'idle' || mood === 'standby' ? .34 : mood === 'working' ? .5 : .12; this.sac = [(this.rnd() - .5) * 2 * wide, (this.rnd() - .5) * wide]; this.nextSac = T + .5 + this.rnd() * (mood === 'working' ? .5 : 2.6) }
      if ((mood === 'idle' || mood === 'standby') && T > this.nextWhim) { const all: Pose[] = [{ browR: .55, smileL: .35, roll: -.05 }, { yaw: .2, gx: .5 }, { yaw: -.2, gx: -.5, browL: .3 }, { smileL: .4, smileR: .4, squint: .2 }, { pitch: -.07, gy: .5, browL: .2, browR: .2 }]; this.whim = all[Math.floor(this.rnd() * all.length) % all.length]; this.whimEnd = T + 1.8; this.nextWhim = T + 8 + this.rnd() * 12 }
      if (T < this.whimEnd && !this.beats.length) add(this.whim, 1)
      h.gx += this.sac[0]; h.gy += this.sac[1]
      h.yaw += Math.sin(T * .31) * .05 + Math.sin(T * .83) * .018 + px * .22; h.pitch += Math.sin(T * .47 + 1) * .022 + py * .10; h.roll += Math.sin(T * .23 + 2) * .015
      h.gx += px * .45; h.gy -= py * .35
      if (T > this.nextBlink) { this.blink = 0; this.nextBlink = T + (this.rnd() < .16 ? .28 : 2.2 + this.rnd() * 3.8) }
    } else h.pitch += Math.sin(T * .6) * .012
    this.blink += dt / .24
    const b = this.blink < 1 ? Math.sin(Math.min(1, this.blink) * Math.PI) : 0
    // Boca: el sonido que toca, abierta según lo que de verdad suena.
    let mouth: readonly number[] = SHAPE['-'], talk = 0
    if (mood === 'speaking') {
      const now = speech.clock() - speech.t0, i = speech.line.findIndex(v => v.t > now), cur = i > 0 ? speech.line[i - 1] : null, next = i > 0 ? speech.line[i] : null
      const loud = Math.min(1, level * 2.6)
      if (cur && next) { const k = Math.min(1, Math.max(0, (now - cur.t) / Math.max(.03, next.t - cur.t))), a = SHAPE[cur.s], c = SHAPE[next.s], m = k > .55 ? (k - .55) / .9 : 0; mouth = a.map((x, j) => x + (c[j] - x) * m); talk = .35 + loud * .8 }
      else if (loud > .06) { mouth = [.5, .3, .1, .2, 0]; talk = loud }
      this.slow = ease(this.slow, level, dt, 2.2)
      if (level > this.slow * 1.55 + .06) this.accent = Math.min(1, this.accent + dt * 9)      // las palabras con fuerza levantan cejas y cabeza
      h.pitch += -this.accent * .045 + Math.sin(T * 2.1) * .012; h.yaw += Math.sin(T * .9) * .045; h.roll += Math.sin(T * 1.3) * .014
      p.browL += this.accent * .3; p.browR += this.accent * .3
    } else if (mood === 'listening') {
      // Escuchar también se ve: cuando haces una pausa asiente, y de vez en cuando ladea la cabeza.
      if (level > .07) { this.heard += dt; this.quiet = 0 } else this.quiet += dt
      if (this.heard > 1.4 && this.quiet > .22 && this.quiet < .6 && this.nod < 0) { this.nod = 0; this.heard = 0 }
      if (T > this.nextTilt) { this.tilt = (this.rnd() - .5) * .16; this.nextTilt = T + 3 + this.rnd() * 4 }
      h.roll += this.tilt; h.pitch += Math.min(1, level * 1.6) * .03; p.openEyes += level * .25; p.browL += level * .3; p.browR += level * .3 }
    if (this.nod >= 0) { this.nod += dt / .62; h.pitch += Math.sin(Math.min(1, this.nod) * Math.PI * 2) * -.02 + Math.sin(Math.min(1, this.nod) * Math.PI) * .095; if (this.nod >= 1) this.nod = -1 }
    if (mood === 'thinking') { const s = Math.sin(T * .55); h.gx += s * .35 - .2; h.yaw += s * .05; p.squint += .12 * Math.sin(T * 1.3) }      // busca la respuesta con los ojos
    // Al mirar abajo, el párpado acompaña.
    const look = Math.max(0, -this.gy) * .30; p.blinkL += look; p.blinkR += look
    this.accent = ease(this.accent, 0, dt, 5)
    const jaw = mouth[0] * talk
    p.jaw += jaw * .5; p.wide += mouth[1] * talk * .7; p.round += mouth[2] * talk * .62; p.teeth += mouth[3] * talk * .6; p.press += mouth[4] * Math.min(1, talk * 1.4)
    if (talk) { p.smileL *= .65; p.smileR *= .65 }

    MORPHS.forEach((m, j) => {
      const fast = m === 'jaw' || m === 'wide' || m === 'round' || m === 'teeth' || m === 'press'
      const to = Math.min(m === 'blinkL' || m === 'blinkR' ? 1 : 1.4, Math.max(0, p[m]))
      if (fast && mood === 'speaking') { this.w[j] = ease(this.w[j], to, dt, m === 'press' ? 38 : 24); this.mv[j] = 0; return }
      // Los músculos no se paran en seco: un muelle con un poco de rebote.
      const K = 90, C = 14.5, hh = dt / 2; for (let i = 0; i < 2; i++) { this.mv[j] += ((to - this.w[j]) * K - this.mv[j] * C) * hh; this.w[j] += this.mv[j] * hh }
    })
    this.eyes = Math.min(1, Math.max(this.w[10], b)); this.w[10] = Math.max(this.w[10], b); this.w[11] = Math.max(this.w[11], b)
    this.open = ease(this.open, this.w[0], dt, 30)
    for (const n of ['yaw', 'pitch', 'roll'] as const) { const hh = dt / 2; for (let i = 0; i < 2; i++) { this.v[n] += ((h[n] - this[n]) * 34 - this.v[n] * 9.2) * hh; this[n] += this.v[n] * hh } }
    this.gx = ease(this.gx, Math.max(-1, Math.min(1, h.gx)), dt, 22); this.gy = ease(this.gy, Math.max(-1, Math.min(1, h.gy)), dt, 22)
    this.breath = Math.sin(T * (mood === 'speaking' ? 1.9 : mood === 'offline' ? .7 : 1.15)) * .075
    this.voice = ease(this.voice, mood === 'speaking' ? Math.min(1, level * 2.2) : 0, dt, 14)
    const wide = mood === 'listening' ? .75 : mood === 'attention' ? .8 : mood === 'thinking' || mood === 'working' ? .25 : .45
    this.pupil = ease(this.pupil, wide + Math.sin(T * .9) * .05 + top * .2, dt, 3); this.glow = ease(this.glow, mood === 'offline' ? 0 : mood === 'muted' ? .18 : .5 + this.voice * .5 + (mood === 'thinking' ? .2 + .15 * Math.sin(T * 4) : 0), dt, 6)
    const l = LOOK[mood], tint = hot.find(([x]) => x.hue)
    for (let j = 0; j < 3; j++) this.look.hue[j] = ease(this.look.hue[j], tint ? l.hue[j] + (tint[0].hue![j] - l.hue[j]) * tint[1] : l.hue[j], dt, 5)
    this.look.energy = ease(this.look.energy, l.energy + top * .15, dt, 5); this.look.crown = ease(this.look.crown, l.crown, dt, 2.5); this.look.inward = ease(this.look.inward, l.inward, dt, 3); this.look.flow = ease(this.look.flow, l.flow, dt, 3)
    if (this.wave >= 0) { this.wave += dt / 1.3; if (this.wave > 1.25) this.wave = -1 }
    this.burst = ease(this.burst, 0, dt, 3.2)
  }
  eyes = 0
}
