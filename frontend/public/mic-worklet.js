// Convierte el micrófono a 16 kHz y lo entrega en trozos de 80 ms.
// Con `eco`, detrás de cada trozo va lo que sonaba por el altavoz en ese instante (segunda entrada), para que el servicio pueda restarlo.
class Mic extends AudioWorkletProcessor {
  constructor(o) { super(); this.two = !!o.processorOptions?.eco; this.step = sampleRate / 16000; this.pos = this.a = this.b = this.n = this.i = 0; this.out = this.fresh() }
  fresh() { return new Int16Array(this.two ? 2560 : 1280) }
  process([mic, far]) {
    const x = mic[0], y = this.two && far?.[0]
    if (!x) return true
    const int = v => Math.max(-1, Math.min(1, v / this.n)) * 32767
    for (let k = 0; k < x.length; k++) {
      this.a += x[k]; if (y) this.b += y[k]; this.n++; this.pos++
      if (this.pos >= this.step) {        // promedio de las muestras que caen en cada hueco: filtra lo que sobra
        this.pos -= this.step
        this.out[this.i] = int(this.a); if (this.two) this.out[this.i + 1280] = int(this.b)
        this.i++; this.a = this.b = this.n = 0
        if (this.i === 1280) { this.port.postMessage(this.out.buffer, [this.out.buffer]); this.out = this.fresh(); this.i = 0 }
      }
    }
    return true
  }
}
registerProcessor('mic', Mic)
