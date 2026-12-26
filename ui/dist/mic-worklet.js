// Collects the microphone into frames of 100 ms (16 kHz, Int16) and posts each one.
const FRAME = 1600

class Mic extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Int16Array(FRAME)
    this.at = 0
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0]
    if (!channel) return true
    for (let i = 0; i < channel.length; i++) {
      const s = Math.max(-1, Math.min(1, channel[i]))
      this.frame[this.at++] = Math.round(s < 0 ? s * 32768 : s * 32767)
      if (this.at < FRAME) continue
      const full = this.frame.buffer
      this.frame = new Int16Array(FRAME)
      this.at = 0
      this.port.postMessage(full, [full])
    }
    return true
  }
}
registerProcessor('kv-mic', Mic)
