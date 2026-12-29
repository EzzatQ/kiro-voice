// Is the microphone open, and can the owner hear the voice? Nothing leaves this page and no call minutes are used.
import React, { useEffect, useRef, useState } from 'react'
import { micError, openMic } from './call-audio.mjs?v=0.1.0+dev.20261229.16'
import { chime } from './chimes.mjs?v=0.1.0+dev.20261229.16'
import { Icon, LS_MIC, read } from './parts.mjs?v=0.1.0+dev.20261229.16'

const h = React.createElement
const HEARD = 0.12 // of full level: above the noise of a quiet room
const WHY = { mic_blocked: 'The microphone is blocked. Allow it for this page in your browser, then check again.', no_mic: 'No microphone found. Connect one, then check again.',
  mic_busy: 'The microphone did not start. Another program may be using it.', no_https: 'Browsers allow the microphone on HTTPS or localhost only. Open Kiro Crew at its HTTPS address.' }

export function SoundCheck({ speaker = '', onHeard, main = false }) {
  const [on, setOn] = useState('')     // '', 'open', 'heard'
  const [err, setErr] = useState('')
  const bar = useRef(null)
  const open = useRef(null)
  const close = () => { const o = open.current; open.current = null; if (o) { cancelAnimationFrame(o.frame); o.stream.getTracks().forEach((t) => t.stop()); o.ctx.close() } }
  useEffect(() => close, [])
  const check = async () => {
    setErr('')
    try {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw micError(null)
      const id = read(LS_MIC, '')
      const stream = await openMic({ echoCancellation: true, noiseSuppression: true, ...(id ? { deviceId: { exact: id } } : {}) }).catch((e) => { throw micError(e) })
      const ctx = new AudioContext()
      const ears = ctx.createAnalyser()
      ears.fftSize = 512
      ctx.createMediaStreamSource(stream).connect(ears)
      const o = { stream, ctx, frame: 0 }
      open.current = o
      setOn('open')
      const wave = new Uint8Array(ears.fftSize)
      let heard = 0
      const look = () => {
        if (open.current !== o) return
        o.frame = requestAnimationFrame(look)
        ears.getByteTimeDomainData(wave)
        const level = Math.min(1, Math.sqrt(wave.reduce((s, x) => s + (x - 128) ** 2, 0) / wave.length) / 24)
        if (bar.current) bar.current.style.transform = `scaleX(${level.toFixed(2)})`
        heard = level > HEARD ? heard + 1 : heard
        if (heard === 6) { setOn('heard'); if (onHeard) onHeard() }
      }
      look()
    } catch (e) { setErr(WHY[e.code] || e.message) }
  }
  const stop = () => { close(); setOn('') }
  return h('div', { className: 'kv-sound' },
    !on ? h('button', { type: 'button', className: 'kv-b' + (main ? ' main' : ''), onClick: check }, h(Icon, { name: 'mic' }), 'Check microphone')
      : h('div', { className: 'kv-level' }, h('p', { role: 'status' }, on === 'heard' ? 'We can hear you.' : 'Say something.'), h('div', { className: 'kv-bar', 'aria-hidden': 'true' }, h('i', { ref: bar })),
        h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', onClick: () => chime('start', speaker) }, 'Play a sound'), h('button', { type: 'button', className: 'kv-b text', onClick: stop }, 'Stop checking'))),
    err && h('p', { role: 'alert', className: 'kv-err' }, err))
}

export const CSS = `
.kv-sound{display:grid;gap:8px;justify-items:start;min-width:0}
.kv-level{display:grid;gap:8px;justify-items:start}
.kv-bar{width:220px;max-width:100%;height:8px;overflow:hidden;border-radius:4px;background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-bar i{display:block;height:100%;border-radius:4px;background:var(--accent,#8238f7);transform:scaleX(0);transform-origin:left}
`
