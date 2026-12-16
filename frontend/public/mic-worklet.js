// Convierte el micrófono a 16 kHz y lo entrega en trozos de 80 ms.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.step = sampleRate / 16000; this.pos = 0; this.sum = 0; this.n = 0; this.out = new Int16Array(1280); this.i = 0 }
  process([input]) {
    const x = input[0]
    if (!x) return true
    for (const v of x) {
      this.sum += v; this.n++; this.pos++
      if (this.pos >= this.step) {        // promedio de las muestras que caen en cada hueco: filtra lo que sobra
        this.pos -= this.step
        this.out[this.i++] = Math.max(-1, Math.min(1, this.sum / this.n)) * 32767
        this.sum = this.n = 0
        if (this.i === 1280) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = new Int16Array(1280); this.i = 0 }
      }
    }
    return true
  }
}
registerProcessor('mic', Mic)
