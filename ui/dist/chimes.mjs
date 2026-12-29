// Quiet notes: a call began (up) or ended (down), an update is held back (one soft tick), an approval waits (twice the same). Each tone has its own short-lived context, because the
// call's own is already closed when the last one sounds.
import { useOutput } from './devices.mjs?v=0.1.0+dev.20261229.28'

export const CHIME_MS = 300
const NOTES = { start: [660, 880], end: [660, 440], held: [520], approval: [784, 784], missed: [440] }
const SOFT = { held: 0.5, missed: 0.4 }
const NOTE = 0.14
const GAP = 0.02
const LOUD = 0.06
const EDGE = 0.02 // fades in and out, so that nothing clicks
const TAIL_MS = 150

export function chime(kind, speaker = '') {
  const notes = NOTES[kind]
  if (typeof globalThis.AudioContext !== 'function' || !notes) return 0
  const loud = LOUD * (SOFT[kind] || 1)
  let ctx = null
  const close = () => { try { Promise.resolve(ctx.close()).catch(() => {}) } catch (_) { /* closed already */ } }
  try {
    ctx = new AudioContext()
    if (ctx.state === 'suspended') Promise.resolve(ctx.resume()).catch(() => {})
    const play = () => {
      try {
        notes.forEach((hertz, i) => {
          const from = ctx.currentTime + i * (NOTE + GAP)
          const tone = ctx.createOscillator()
          const gain = ctx.createGain()
          tone.frequency.value = hertz
          gain.gain.setValueAtTime(0, from)
          gain.gain.linearRampToValueAtTime(loud, from + EDGE)
          gain.gain.setValueAtTime(loud, from + NOTE - EDGE)
          gain.gain.linearRampToValueAtTime(0, from + NOTE)
          tone.connect(gain)
          gain.connect(ctx.destination)
          tone.start(from)
          tone.stop(from + NOTE)
        })
      } catch (_) { /* a call goes on without its tone */ }
      setTimeout(close, CHIME_MS + TAIL_MS)
    }
    if (speaker) useOutput(ctx, speaker).then(play); else play()
    return CHIME_MS
  } catch (_) { if (ctx) close(); return 0 }
}
