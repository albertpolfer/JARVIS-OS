/** Lee face.bin (scripts/make_face.py): la malla de la cabeza, sus gestos y los puntos de luz. */
import { MORPHS } from './rig'

/** Un gesto: los vértices que mueve y cuánto. La mayoría no tocan más que una zona. */
interface Hit { at: ArrayLike<number>; d: Int8Array | Int16Array; max: number }
export interface Data {
  n: number; eyes: number[][]; eyeR: number; pos: Float32Array; nrm: Int8Array; kind: Uint8Array; morph: Hit[]
  verts: number; parts: number[]; mpos: Float32Array; ao: Uint8Array; mask: Uint8Array; tri: Uint16Array; mmorph: Hit[]; mnrm: Float32Array
}
interface Head { n: number; eyes: number[][]; eyeR: number; morphs: string[]; scale: number; max: number[]; verts: number; parts: number[]; mmax: number[]; hits: number[] }

let data: Promise<Data> | null = null
/** Se lee una vez y la comparten todas las ventanas de la página. */
export const load = () => data ??= fetch('/face.bin').then(r => { if (!r.ok) throw new Error('face'); return r.arrayBuffer() }).then(b => {
  const hl = new DataView(b).getUint32(0, true), h = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, hl))) as Head
  if (h.morphs.join() !== MORPHS.join() || !h.verts) throw new Error('face.bin no corresponde a esta versión')
  let o = 4 + hl
  const take = <T,>(C: new (b: ArrayBuffer, o: number, n: number) => T, n: number, size: number) => { const a = new C(b, o, n); o += n * size; o += -o & 3; return a }
  const real = (a: Int16Array) => Float32Array.from(a, v => v * h.scale)
  const n = h.n, pos = real(take(Int16Array, n * 3, 2)), nrm = take(Int8Array, n * 3, 1), kind = take(Uint8Array, n, 1)
  const morph = h.morphs.map((_, k): Hit => { const m = take(Int8Array, n * 3, 1), at: number[] = []; for (let i = 0; i < n; i++) if (m[i * 3] || m[i * 3 + 1] || m[i * 3 + 2]) at.push(i); const d = new Int8Array(at.length * 3); at.forEach((i, j) => { d[j * 3] = m[i * 3]; d[j * 3 + 1] = m[i * 3 + 1]; d[j * 3 + 2] = m[i * 3 + 2] }); return { at: Uint32Array.from(at), d, max: h.max[k] / 127 } })
  const mpos = real(take(Int16Array, h.verts * 3, 2)), ao = take(Uint8Array, h.verts, 1), mask = take(Uint8Array, h.verts, 1), tri = take(Uint16Array, h.parts.reduce((a, x) => a + x, 0) * 3, 2)
  const mmorph = h.hits.map((c, k): Hit => { const at = take(Uint16Array, c, 2); return { at, d: take(Int16Array, c * 3, 2), max: h.mmax[k] / 32767 } })
  const d: Data = { n, eyes: h.eyes, eyeR: h.eyeR, pos, nrm, kind, morph, verts: h.verts, parts: h.parts, mpos, ao, mask, tri, mmorph, mnrm: new Float32Array(h.verts * 3) }
  normals(mpos, tri, tri.length / 3, d.mnrm)
  return d
}).catch(e => { data = null; throw e })

/** Suma los gestos con su peso a una copia de la postura neutra. */
export function pose(base: Float32Array, out: Float32Array, morph: Hit[], w: ArrayLike<number>, n: number) {
  out.set(base)
  for (let k = 0; k < morph.length; k++) {
    const { at, d, max } = morph[k], f = w[k] * max
    if (Math.abs(w[k]) < 1e-4) continue
    for (let i = 0; i < at.length; i++) { if (at[i] >= n) break; const j = at[i] * 3, q = i * 3; out[j] += d[q] * f; out[j + 1] += d[q + 1] * f; out[j + 2] += d[q + 2] * f }
  }
}
/** Normales de la piel ya deformada: así la luz corre por los pliegues cuando sonríe o habla. */
export function normals(p: Float32Array, tri: Uint16Array, count: number, out: Float32Array) {
  out.fill(0)
  for (let t = 0; t < count * 3; t += 3) {
    const a = tri[t] * 3, b = tri[t + 1] * 3, c = tri[t + 2] * 3, x = p[a], y = p[a + 1], z = p[a + 2]
    const ux = p[b] - x, uy = p[b + 1] - y, uz = p[b + 2] - z, vx = p[c] - x, vy = p[c + 1] - y, vz = p[c + 2] - z
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
    out[a] += nx; out[a + 1] += ny; out[a + 2] += nz; out[b] += nx; out[b + 1] += ny; out[b + 2] += nz; out[c] += nx; out[c + 1] += ny; out[c + 2] += nz
  }
}
/** La mitad delantera del ojo, en direcciones desde su centro. */
export function eyeball(rings = 18, segs = 40) {
  const v: number[] = [], t: number[] = []
  for (let r = 0; r <= rings; r++) for (let s = 0; s < segs; s++) { const a = r / rings * 1.55, b = s / segs * Math.PI * 2; v.push(Math.sin(a) * Math.cos(b), Math.sin(a) * Math.sin(b), Math.cos(a)) }
  for (let r = 0; r < rings; r++) for (let s = 0; s < segs; s++) { const a = r * segs + s, b = r * segs + (s + 1) % segs; t.push(a, a + segs, b, b, a + segs, b + segs) }
  return { v: Float32Array.from(v), t: Uint16Array.from(t) }
}
