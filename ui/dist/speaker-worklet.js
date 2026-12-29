// Plays Int16 sound (24 kHz, mono) in the order it came. The queue has no limit on purpose: a vendor may send a
// minute of speech within seconds, and dropping any of it makes the voice jump.
const LEVEL_EVERY = 2400 // samples: 100 ms
const BLOCK = 480, BLOCKS = 5 // samples: 20 ms, and how many go into a message

class Speaker extends AudioWorkletProcessor {
  constructor() {
    super()
    this.queue = []
    this.at = 0 // in the first piece
    this.sounding = false
    this.peak = 0
    this.counted = 0
    this.hushed = false // it keeps what it has, and is silent
    this.wave = []
    this.power = this.powered = 0
    this.port.onmessage = ({ data }) => {
      if (data && data.hush !== undefined) { this.hushed = data.hush; if (this.sounding) this.port.postMessage({ level: 0 }); return }
      if (data && data.flush) { this.hushed = false; this.queue = []; this.at = 0; this.dry(); return }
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

  // How loud each 20 ms were (RMS, as Int16), also when nothing sounds: the echo in the microphone is told by it.
  weigh(samples) {
    for (const s of samples) {
      this.power += s * s
      if (++this.powered < BLOCK) continue
      this.wave.push(32768 * Math.sqrt(this.power / BLOCK))
      this.power = this.powered = 0
      if (this.wave.length === BLOCKS) { this.port.postMessage({ wave: this.wave }); this.wave = [] }
    }
  }

  process(_inputs, outputs) {
    const [first, ...others] = outputs[0]
    let n = 0
    for (; n < first.length && this.queue.length && !this.hushed; n++) {
      const s = this.queue[0][this.at++] / 32768
      first[n] = s
      this.peak = Math.max(this.peak, Math.abs(s))
      if (this.at === this.queue[0].length) { this.queue.shift(); this.at = 0 }
    }
    first.fill(0, n)
    for (const channel of others) channel.set(first)
    this.weigh(first)
    this.counted += n
    if (this.counted >= LEVEL_EVERY) { this.port.postMessage({ level: this.peak }); this.peak = this.counted = 0 }
    if (!this.queue.length) this.dry()
    return true
  }
}
registerProcessor('kv-speaker', Speaker)
