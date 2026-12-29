// What the voice model is given, and how two voice prints are compared: 80 log-mel bands every 10 ms of speech at 16 kHz.
export const BANDS = 80
const RATE = 16000, WIN = 400, HOP = 160, FFT = 512
const window_ = Float64Array.from({ length: WIN }, (_, i) => (0.5 - 0.5 * Math.cos(2 * Math.PI * i / (WIN - 1))) ** 0.85)
const mel = (f) => 1127 * Math.log(1 + f / 700)
const banks = (() => {
  const low = mel(20), step = (mel(RATE / 2) - low) / (BANDS + 1)
  return Array.from({ length: BANDS }, (_, b) => {
    const [l, c, r] = [low + b * step, low + (b + 1) * step, low + (b + 2) * step]
    const out = []
    for (let k = 0; k < FFT / 2; k++) { const m = mel(k * RATE / FFT); if (m > l && m < r) out.push([k, m <= c ? (m - l) / (c - l) : (r - m) / (r - c)]) }
    return out
  })
})()
const cos = Float64Array.from({ length: FFT / 2 }, (_, i) => Math.cos(2 * Math.PI * i / FFT))
const sin = Float64Array.from({ length: FFT / 2 }, (_, i) => -Math.sin(2 * Math.PI * i / FFT))

function fft(re, im) {
  for (let i = 1, j = 0; i < FFT; i++) {
    let bit = FFT >> 1
    for (; j & bit; bit >>= 1) j ^= bit
    j ^= bit
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]] }
  }
  for (let size = 2; size <= FFT; size <<= 1) {
    const half = size >> 1, step = FFT / size
    for (let i = 0; i < FFT; i += size) for (let j = 0; j < half; j++) {
      const a = i + j, b = a + half, c = cos[j * step], s = sin[j * step]
      const x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c
      re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y
    }
  }
}

// `samples`: Float32Array from -1 to 1.
export function features(samples) {
  const count = Math.max(0, 1 + Math.floor((samples.length - WIN) / HOP))
  const out = new Float32Array(count * BANDS)
  const re = new Float64Array(FFT), im = new Float64Array(FFT)
  for (let t = 0; t < count; t++) {
    re.fill(0); im.fill(0)
    let mean = 0
    for (let i = 0; i < WIN; i++) { re[i] = samples[t * HOP + i]; mean += re[i] }
    mean /= WIN
    for (let i = 0; i < WIN; i++) re[i] -= mean
    for (let i = WIN - 1; i > 0; i--) re[i] -= 0.97 * re[i - 1]
    re[0] -= 0.97 * re[0]
    for (let i = 0; i < WIN; i++) re[i] *= window_[i]
    fft(re, im)
    banks.forEach((bank, b) => { let sum = 0; for (const [k, w] of bank) sum += w * (re[k] * re[k] + im[k] * im[k]); out[t * BANDS + b] = Math.log(Math.max(sum, 1.1920929e-7)) })
  }
  for (let b = 0; b < BANDS; b++) {      // the colour of the microphone and the room goes out
    let mean = 0
    for (let t = 0; t < count; t++) mean += out[t * BANDS + b]
    mean /= count || 1
    for (let t = 0; t < count; t++) out[t * BANDS + b] -= mean
  }
  return { data: out, frames: count }
}

export const unit = (v) => { let n = 0; for (const x of v) n += x * x; n = Math.sqrt(n) || 1; return Float32Array.from(v, (x) => x / n) }
export const alike = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s }

export function join(pieces) {
  const out = new Float32Array(pieces.reduce((n, p) => n + p.length, 0))
  let at = 0
  for (const p of pieces) { out.set(p, at); at += p.length }
  return out
}

// The middle of several prints. The first ones can count more.
export const middle = (prints) => unit(prints[0].map((_, k) => prints.reduce((sum, p) => sum + p[k], 0)))
export const fromInt16 = (buffer) => Float32Array.from(new Int16Array(buffer), (x) => x / 32768)
