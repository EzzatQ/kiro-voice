// Two quiet notes that say a call began (up) or ended (down). Each tone has its own short-lived context, because the
// call's own is already closed when the last one sounds.
import { useOutput } from './devices.mjs?v=0.1.0+dev.20261228.41'

export const CHIME_MS = 300
const NOTES = { start: [660, 880], end: [660, 440] }
const NOTE = 0.14
const GAP = 0.02
const LOUD = 0.06
const EDGE = 0.02 // fades in and out, so that nothing clicks
const TAIL_MS = 150

export function chime(kind, speaker = '') {
  const notes = NOTES[kind]
  if (typeof globalThis.AudioContext !== 'function' || !notes) return 0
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
          gain.gain.linearRampToValueAtTime(LOUD, from + EDGE)
          gain.gain.setValueAtTime(LOUD, from + NOTE - EDGE)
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
