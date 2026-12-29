// Lets the owner talk over the voice when it comes from loudspeakers, without the voice hearing itself.
//
// The browser takes out most of the echo, not all. While the voice plays, a frame of the microphone goes on only if
// somebody speaks louder than the echo that is left, and does not rise and fall with what is played. All other frames
// go on as silence, so that the voice service keeps its sense of time.
const BLOCKS = 5          // of 20 ms in a frame of the microphone
const SPEECH = 600        // RMS of a block somebody speaks in
const SOUNDS = 60         // RMS of a block in which the voice can be heard
const TAIL = 35           // blocks after the last sound in which its echo can still come
const WINDOW = 45         // blocks that are compared
const LATE = 30           // blocks that the echo can come late: a wireless loudspeaker
const SAME = 0.8          // so alike, it is the echo
const OVER = 2.5          // times louder than the echo that is expected
const LOUD = 7, AMONG = 15   // so many loud blocks among the last ones: a word, not a click
const QUIET_FRAMES = 8    // then the owner is done
const DONE = 5            // the same, once nothing plays
const HELD = 6            // frames kept back, for the first word
const CLEAN = 0.1, RAW = 0.6, LEAST = 0.02, MOST = 2    // echo for each unit of sound: at first, and its limits

const rms = (samples, from, to) => { let sum = 0; for (let i = from; i < to; i++) sum += samples[i] * samples[i]; return Math.sqrt(sum / (to - from || 1)) }

// How much `a` rises and falls with `b`, from -1 to 1.
function alike(a, b, at) {
  const n = a.length
  let ma = 0, mb = 0
  for (let i = 0; i < n; i++) { ma += a[i]; mb += b[at + i] }
  ma /= n; mb /= n
  let ab = 0, aa = 0, bb = 0
  for (let i = 0; i < n; i++) { const x = a[i] - ma, y = b[at + i] - mb; ab += x * y; aa += x * x; bb += y * y }
  return aa && bb ? ab / Math.sqrt(aa * bb) : 0
}

// What "I listen with" means for the microphone: '' for a headset.
export const heardAloud = (setting) => (setting === 'speakers' || setting === 'speakers-only' ? setting : '')

export class Gate {
  #out = []       // what was played, 20 ms each, the newest last
  #in = []        // what the microphone heard
  #loud = []
  #quiet = QUIET_FRAMES
  #held = []
  #echo
  #why = {}
  #doubt = false  // it opened, and the voice still plays
  open = true
  opened = 0      // times that the owner came through

  #shut

  // `shut`: nobody comes through while the voice plays.
  constructor({ cancels = true, shut = false } = {}) { this.#echo = cancels ? CLEAN : RAW; this.#shut = shut }

  // How it was decided, for the debug log.
  get why() { return { ...this.#why, echo: Math.round(this.#echo * 100) / 100 } }

  // The loudness of what the loudspeaker just played. It comes all the time, also while nothing sounds.
  played(wave) { this.#out.push(...wave); if (this.#out.length > WINDOW + LATE) this.#out.splice(0, this.#out.length - WINDOW - LATE) }

  // Somebody pressed a button: what came before counts no more, except how strong the echo is.
  reset() { this.#out = []; this.#in = []; this.#loud = []; this.#held = []; this.#quiet = QUIET_FRAMES; this.#doubt = false; this.open = true }

  // Frame by frame: the buffers to send in its place.
  hear(buffer) {
    const samples = new Int16Array(buffer)
    const step = samples.length / BLOCKS
    const heard = Array.from({ length: BLOCKS }, (_, i) => rms(samples, Math.floor(i * step), Math.floor((i + 1) * step)))
    this.#in.push(...heard)
    if (this.#in.length > WINDOW) this.#in.splice(0, this.#in.length - WINDOW)
    const level = rms(samples, 0, samples.length)
    const sound = Math.max(0, ...this.#out.slice(-TAIL))
    if (sound < SOUNDS) {
      this.#quiet = level > SPEECH ? 0 : this.#quiet + 1
      if (!this.#loud.at(-1)) this.#held = []     // only echo
      // The voice was stopped and nobody speaks: perhaps it stopped at its own echo. The doubt fades while it plays.
      if (this.#doubt && this.#quiet >= DONE) this.#echo = Math.min(MOST, this.#echo * 2)
      this.#doubt = false
      this.#loud = []
      return this.#pass(buffer, false)
    }
    const limit = Math.max(SPEECH, OVER * this.#echo * sound)
    const loud = level > limit
    this.#loud = [...this.#loud, ...heard.map((x) => x > limit)].slice(-AMONG)
    this.#quiet = loud ? 0 : this.#quiet + 1
    const sure = this.#loud.filter(Boolean).length >= LOUD
    if (sure && this.#isEcho()) {
      this.#learn(level / sound)
      this.#loud = []
      return this.#keep(buffer)
    }
    if (!this.open && !this.#loud.includes(true)) this.#learn(level / sound)     // else the owner would count as echo
    if (this.#shut) return this.#keep(buffer)
    if (this.open ? this.#quiet < QUIET_FRAMES : sure) {
      if (!this.open) this.#why = { level: Math.round(level), sound: Math.round(sound) }
      return this.#pass(buffer)
    }
    return this.#keep(buffer)
  }

  #isEcho() {
    if (this.#in.length < WINDOW) return false
    // Silence before the voice began makes any two sounds alike.
    for (let at = this.#out.length - WINDOW; at >= 0; at--) if (this.#out.slice(at, at + BLOCKS * 2).some((x) => x > SOUNDS) && alike(this.#in, this.#out, at) >= SAME) return true
    return false
  }

  #learn(ratio) {
    const step = ratio > this.#echo ? 0.3 : 0.03
    this.#echo = Math.min(MOST, Math.max(LEAST, this.#echo + step * (ratio - this.#echo)))
  }

  #pass(buffer, over = true) {
    if (over && !this.open) { this.opened += 1; this.#doubt = true }
    this.open = true
    const all = [...this.#held, buffer]
    this.#held = []
    return all
  }

  #keep(buffer) {
    this.open = false
    this.#held = [...this.#held, buffer].slice(-HELD)
    return [new ArrayBuffer(buffer.byteLength)]
  }
}
