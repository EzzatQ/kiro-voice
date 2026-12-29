// Teaches the app the owner's voice. The recording stays in this page and is thrown away; only the voice print is kept.
import React, { useEffect, useRef, useState } from 'react'
import { apiBase } from './link.mjs?v=0.2.0+dev.20261229.4'
import { Mic } from './call-audio.mjs?v=0.2.0+dev.20261229.4'
import { Icon, LS_MIC, errText, read } from './parts.mjs?v=0.2.0+dev.20261229.4'
import { MODEL, openModel } from './voice-model.mjs?v=0.2.0+dev.20261229.4'
import { Ear, O } from './only-me.mjs?v=0.2.0+dev.20261229.4'
import { alike, fromInt16, join, middle } from './voiceprint.mjs?v=0.2.0+dev.20261229.4'
import { kind } from './voice-filter.mjs?v=0.2.0+dev.20261229.4'

const h = React.createElement
const NEED = 120       // frames of speech: 12 s
const PIECE = 30       // each of them makes one print, and their middle is the voice
const SAME = 0.6       // a piece less alike than this was somebody else, or noise
const TRY = 20         // frames of speech in the sentence that tries it
const PAUSE = 7        // frames of quiet that end it
const QUIET_FRAMES = 80
export const READ = 'On most mornings I make a list of what has to be done, and by noon half of it has changed. A short walk helps me think. '
  + 'When I come back, I start with the smallest thing on the list, because finishing something feels good. The rest can wait until after lunch.'

// The voice print of what was said, or null when it was not one voice.
export async function printOf(frames, print) {
  const prints = []
  for (let i = 0; i + PIECE <= frames.length; i += PIECE) prints.push(await print(join(frames.slice(i, i + PIECE))))
  const voice = middle(prints)
  return prints.every((p) => alike(p, voice) >= SAME) ? voice : null
}

// `begin`: the owner has already said yes, so it begins with where to go. `onCancel` is for them to change their mind there.
export function Teach({ api, begin = false, again = false, onDone, onCancel, busy = false }) {
  const rest = begin ? 'place' : ''
  const [at, setAt] = useState(rest)      // '', place, open, read, make, try
  const [done, setDone] = useState(0)
  const [say, setSay] = useState('')
  const [err, setErr] = useState('')
  const run = useRef(null)
  const box = useRef(null)
  const stop = () => { const r = run.current; run.current = null; if (r && r.mic) r.mic.close() }
  useEffect(() => stop, [])
  useEffect(() => { if (at && box.current && box.current.scrollIntoView) box.current.scrollIntoView({ block: 'nearest' }) }, [at])     // in a low window the button would be out of sight
  const start = async () => {
    stop()
    const r = run.current = { mic: null, ear: new Ear(), frames: [], voice: null, quiet: 0, still: 0, step: 'read' }
    const mine = () => run.current === r
    const fail = (text) => { if (!mine()) return; stop(); setAt(rest); setErr(text) }
    setErr(''); setSay(''); setDone(0); setAt('open')
    let print = null
    const model = openModel((x) => { if (mine() && !r.mic) setDone(x) })
    const made = async () => {
      r.step = 'make'
      setAt('make')
      r.voice = await printOf(r.frames, print)
      if (!mine()) return
      if (!r.voice) { fail('This did not sound like one voice. Find a quiet place, then try again.'); return }
      Object.assign(r, { frames: [], quiet: 0, step: 'try' })
      setAt('try')
    }
    const tried = async () => {
      r.step = 'make'
      const score = alike(await print(join(r.frames)), r.voice)
      if (!mine()) return
      if (score < O.match) { fail('It did not recognise you well enough. Teach it again, at the distance from which you talk in a call.'); return }
      stop()
      setAt('make')
      const view = await api.put(`${apiBase}/voice`, { kind: kind(), model: MODEL, print: Array.from(r.voice) })
      setAt('')
      setSay('It knows your voice now.')
      if (onDone) await onDone(view)
    }
    const hear = (buffer) => {
      if (!mine() || (r.step !== 'read' && r.step !== 'try')) return
      const frame = fromInt16(buffer)
      const speech = r.ear.speech(frame)
      r.still = speech ? 0 : r.still + 1
      if (speech) { r.frames.push(frame); r.quiet = 0 } else r.quiet += 1
      if (r.step === 'read') { setDone(r.frames.length / NEED); if (r.frames.length >= NEED) made().catch((e) => fail(errText(e))) } else if (r.frames.length >= TRY && r.quiet >= PAUSE) tried().catch((e) => fail(errText(e)))
      setSay(r.still > QUIET_FRAMES ? 'Nothing is heard. Is this the right microphone?' : '')
    }
    try {
      print = await model
      if (!mine()) return
      const mic = r.mic = new Mic(hear)
      await mic.open({ deviceId: read(LS_MIC, '') })       // the same as in a call: another sound would make another print
      if (!mine()) { mic.close(); return }
      setDone(0)
      setAt('read')
    } catch (e) { fail(errText(e)) }
  }
  const cancel = () => { stop(); setAt(rest); setErr(''); setSay(''); if (onCancel && at === 'place') onCancel() }
  const bar = (label) => h('div', { className: 'kv-bar', role: 'progressbar', 'aria-label': label, 'aria-valuemin': 0, 'aria-valuemax': 100, 'aria-valuenow': Math.round(Math.min(1, done) * 100) }, h('i', { style: { transform: `scaleX(${Math.min(1, done).toFixed(2)})` } }))
  const step = {
    place: () => [h('p', { key: 'p' }, 'Go to a quiet place first, with nobody else talking. Then press Start and read this aloud, at the distance from which you talk in a call. It takes about half a minute.'), h('blockquote', { key: 'q', className: 'kv-read' }, READ),
      h('div', { key: 'b', className: 'kv-teach-go' }, h('button', { type: 'button', className: 'kv-b main', disabled: busy, onClick: start }, h(Icon, { name: 'mic' }), 'Start'), h('button', { type: 'button', className: 'kv-b', onClick: cancel }, 'Not now'))],
    open: () => [h('p', { key: 'p', role: 'status' }, 'Loading the voice model, about 12 MB. This is only needed once in this browser.'), h(React.Fragment, { key: 'b' }, bar('Loaded'))],
    read: () => [h('p', { key: 'p', role: 'status' }, 'Read this aloud, or talk about anything, in any language, until the bar is full. Nobody else should talk.'), h('blockquote', { key: 'q', className: 'kv-read' }, READ), h(React.Fragment, { key: 'b' }, bar('Heard'))],
    make: () => [h('p', { key: 'p', role: 'status' }, 'One moment')],
    try: () => [h('p', { key: 'p', role: 'status' }, 'Now say one more sentence, as you would in a call. This tries it.')],
  }[at]
  return h('div', { ref: box, className: 'kv-teach' },
    step ? [...step(), at !== 'make' && at !== 'place' && h('button', { key: 'c', type: 'button', className: 'kv-b text', onClick: cancel }, 'Cancel')]
      : h('button', { type: 'button', className: 'kv-b', disabled: busy, onClick: () => { setErr(''); setSay(''); setAt('place') } }, h(Icon, { name: 'mic' }), again ? 'Teach it again' : 'Teach it my voice'),
    say && h('small', { role: 'status' }, say), err && h('p', { role: 'alert', className: 'kv-err' }, err))
}

export const CSS = `
.kv-teach{display:grid;gap:10px;justify-items:start;min-width:0;width:100%}
.kv-teach-go{display:flex;flex-wrap:wrap;gap:8px}
.kv .kv-read{margin:0;padding:10px 14px;border-left:3px solid var(--accent-ink,#8238f7);background:var(--bg-hover,rgba(128,128,128,.2));border-radius:0 8px 8px 0;font-size:16px;line-height:24px;color:var(--text-strong,inherit)}
`
