import test from 'node:test'
import assert from 'node:assert/strict'
import { Gate } from '../ui/dist/gate.mjs?v=dev'

const RATE = 16000
const STEP = 1600
// Sound that rises and falls like speech: syllables of noise with pauses. The same seed gives the same sound.
function speech(seconds, level, seed) {
  let n = seed
  const random = () => { n = (n * 1103515245 + 12345) % 2147483648; return n / 2147483648 }
  const out = new Float32Array(seconds * RATE)
  for (let at = 0; at < out.length;) {
    const long = Math.floor((0.08 + 0.2 * random()) * RATE)
    const loud = random() < 0.2 ? 0 : level * (0.4 + 1.2 * random())
    for (let i = 0; i < long && at + i < out.length; i++) out[at + i] = loud * Math.sin(Math.PI * i / long) * 2 * (2 * random() - 1)
    at += long
  }
  return out
}
const rms = (a, from, to) => { let sum = 0; for (let i = from; i < to; i++) sum += (a[i] || 0) ** 2; return Math.sqrt(sum / (to - from)) }

// Plays `voice`, of which `echo` comes back `late` seconds later, while the owner says `owner` from second `at` on.
function call({ voice = speech(12, 3500, 7), echo = 0, late = 0.1, owner = null, at = 0, cancels = true }) {
  const gate = new Gate({ cancels })
  const shift = Math.round(late * RATE)
  const seen = []
  for (let k = 0; (k + 1) * STEP <= voice.length; k++) {
    const from = k * STEP
    gate.played([0, 1, 2, 3, 4].map((i) => rms(voice, from + i * 320, from + (i + 1) * 320)))
    const mic = new Int16Array(STEP)
    for (let i = 0; i < STEP; i++) mic[i] = echo * (voice[from + i - shift] || 0) + ((owner && owner[from + i - at * RATE]) || 0)
    const sent = gate.hear(mic.buffer).map((b) => new Int16Array(b))
    seen.push({ t: (from + STEP) / RATE, open: gate.open, sent, mic })
  }
  return { gate, seen }
}

test('the echo of the voice never opens it', () => {
  for (const echo of [0.01, 0.03, 0.1, 0.3]) for (const late of [0.05, 0.15, 0.4]) {
    const { gate, seen } = call({ echo, late })
    assert.equal(gate.opened, 0, `echo ${echo}, ${late} s late`)
    assert.ok(seen.slice(3).every((x) => x.sent.length === 1 && x.sent[0].length === STEP && x.sent[0].every((s) => s === 0)))
  }
})
test('a browser that takes out no echo: a slip at most, then it has learned', () => {
  for (const cancels of [true, false]) {
    const { seen } = call({ echo: 0.7, cancels })
    assert.ok(seen.filter((x) => x.t > 3).every((x) => !x.open))
  }
})
test('the owner comes through within half a second, first word included', () => {
  for (const echo of [0, 0.03, 0.1]) for (const level of [1500, 3000]) for (const seed of [3, 11, 29]) {
    const { seen } = call({ echo, owner: speech(3, level, seed), at: 5 })
    const first = seen.find((x) => x.open && x.t > 5)
    assert.ok(first && first.t <= 5.61, `echo ${echo}, level ${level}, seed ${seed}: ${first && first.t}`)
    assert.ok(first.sent.length > 1, 'what was held back goes along')
    assert.deepEqual(first.sent.at(-1), first.mic)
  }
})
test('one short word is enough', () => {
  const { gate } = call({ echo: 0.03, owner: speech(0.35, 3000, 5), at: 5 })
  assert.equal(gate.opened, 1)
})
test('a click is not', () => {
  const { gate } = call({ echo: 0.03, owner: new Float32Array(800).fill(9000), at: 5 })
  assert.equal(gate.opened, 0)
})
test('who is speaking when the voice begins is not cut off', () => {
  const voice = speech(6, 3500, 7)
  voice.fill(0, 0, 2 * RATE)
  const { seen } = call({ voice, echo: 0.03, owner: speech(4, 3000, 3) })
  assert.ok(seen.filter((x) => x.t < 4).every((x) => x.open))
})
test('while nothing plays, everything goes on as it is, and no echo is sent late', () => {
  const voice = speech(4, 3500, 7)
  voice.fill(0, 2 * RATE)
  const { seen } = call({ voice, echo: 0.05 })
  const after = seen.filter((x) => x.t > 3)
  assert.ok(after.length && after.every((x) => x.open && x.sent.length === 1 && x.sent[0].every((s, i) => s === x.mic[i])))
})
test('a voice that was stopped by its own echo soon goes on undisturbed', () => {
  const gate = new Gate()
  const voice = speech(60, 3500, 2)
  const slips = []
  let quiet = 0
  let last = new Float32Array(STEP)
  for (let k = 0, at = 0; k < 600; k++) {
    let now = new Float32Array(STEP)
    if (quiet) quiet -= 1; else { now = voice.slice(at, at + STEP); at += STEP }
    gate.played([0, 1, 2, 3, 4].map((i) => rms(now, i * 320, (i + 1) * 320)))
    gate.hear(Int16Array.from(last, (x) => 0.7 * x).buffer)
    if (gate.opened > slips.length) { slips.push(k / 10); quiet = 30 }     // the service heard somebody and stops
    last = now
  }
  assert.ok(slips.length <= 2 && slips.every((t) => t < 10), String(slips))
})
