// Plays Int16 sound (24 kHz, mono) in the order it came. The queue has no limit on purpose: a vendor may send a
// minute of speech within seconds, and dropping any of it makes the voice jump.
const LEVEL_EVERY = 2400 // samples: 100 ms

class Speaker extends AudioWorkletProcessor {
  constructor() {
    super()
    this.queue = []
    this.at = 0 // in the first piece
    this.sounding = false
    this.peak = 0
    this.counted = 0
    this.port.onmessage = ({ data }) => {
      if (data && data.flush) { this.queue = []; this.at = 0; this.dry(); return }
      const piece = new Int16Array(data, 0, data.byteLength >> 1)
      if (piece.length) { this.queue.push(piece); this.sounding = true }
    }
  }

  dry() {
    if (!this.sounding) return
    this.sounding = false
    this.peak = this.counted = 0
    this.port.postMessage({ idle: true })
  }

  process(_inputs, outputs) {
    const [first, ...others] = outputs[0]
    let n = 0
    for (; n < first.length && this.queue.length; n++) {
      const s = this.queue[0][this.at++] / 32768
      first[n] = s
      this.peak = Math.max(this.peak, Math.abs(s))
      if (this.at === this.queue[0].length) { this.queue.shift(); this.at = 0 }
    }
    first.fill(0, n)
    for (const channel of others) channel.set(first)
    this.counted += n
    if (this.counted >= LEVEL_EVERY) { this.port.postMessage({ level: this.peak }); this.peak = this.counted = 0 }
    if (!this.queue.length) this.dry()
    return true
  }
}
registerProcessor('kv-speaker', Speaker)
