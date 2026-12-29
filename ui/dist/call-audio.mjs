// The microphone and the speaker of a call.
import { useOutput } from './devices.mjs?v=0.1.0+dev.20261229.24'

const RESUME_MS = 1000
const WORDS = { no_https: 'This page may not use the microphone. Open it on HTTPS or localhost.', mic_blocked: 'The microphone is blocked for this page.',
  no_mic: 'No microphone was found.', mic_busy: 'The microphone did not start.' }
const CODES = { NotAllowedError: 'mic_blocked', SecurityError: 'mic_blocked', NotFoundError: 'no_mic', OverconstrainedError: 'no_mic' }
const worklet = { mic: new URL('./mic-worklet.js?v=0.1.0+dev.20261229.24', import.meta.url).href, speaker: new URL('./speaker-worklet.js?v=0.1.0+dev.20261229.24', import.meta.url).href }

export function micError(e) {
  if (e && typeof e.code === 'string') return e
  const code = !e ? 'no_https' : CODES[e.name] || 'mic_busy'
  return Object.assign(new Error(WORDS[code]), { code, cause: e || undefined })
}

export async function openMic(audio) {
  const md = globalThis.navigator && navigator.mediaDevices
  if (!md || !md.getUserMedia) throw micError(null)
  try { return await md.getUserMedia({ audio }) } catch (e) {
    if (!audio || !audio.deviceId || !['NotFoundError', 'OverconstrainedError'].includes(e.name)) throw e
    const { deviceId: _gone, ...any } = audio
    return md.getUserMedia({ audio: any })
  }
}

// Safari silences a page behind a locked screen unless it says that it plays and records.
export function declareAudio(type) { try { if (navigator.audioSession) navigator.audioSession.type = type } catch (_) { /* not in this browser */ } }

// A browser may leave this open until the person touches the page.
async function resume(ctx) {
  if (ctx.state === 'running' || ctx.state === 'closed') return
  let timer = 0
  try { await Promise.race([ctx.resume(), new Promise((go) => { timer = setTimeout(go, RESUME_MS) })]) } catch (_) { /* it stays as it is */ }
  clearTimeout(timer)
}
const shut = (ctx) => { try { Promise.resolve(ctx.close()).catch(() => {}) } catch (_) { /* closed already */ } }

const constraints = ({ deviceId = '', echoCancellation = true, noiseSuppression = true, autoGainControl = true } = {}) =>
  ({ ...(deviceId ? { deviceId: { exact: deviceId } } : {}), echoCancellation, noiseSuppression, autoGainControl, channelCount: 1 })

export class Mic {
  constructor(onFrame) { this.onFrame = onFrame; this.closed = false; this.stream = null; this.ctx = null }
  get ended() { return !this.track || this.track.readyState === 'ended' }

  // Gives what the browser really opened.
  async open(audio) {
    const asked = constraints(audio)
    try {
      const stream = await openMic(asked)
      this.stream = stream
      if (this.closed) { this.close(); throw Object.assign(new Error('The call ended.'), { code: 'closed' }) }
      this.track = stream.getAudioTracks()[0]
      const ctx = this.ctx = new AudioContext({ sampleRate: 16000 })
      await ctx.audioWorklet.addModule(worklet.mic)
      if (this.closed) throw Object.assign(new Error('The call ended.'), { code: 'closed' })
      this.node = new AudioWorkletNode(ctx, 'kv-mic')
      this.node.port.onmessage = ({ data }) => { if (!this.closed) this.onFrame(data) }
      ctx.createMediaStreamSource(stream).connect(this.node)
      this.node.connect(ctx.destination) // silent; a node that leads nowhere may not run
      await resume(ctx)
      const got = (this.track.getSettings && this.track.getSettings()) || {}
      const { echoCancellation, noiseSuppression, autoGainControl, sampleRate } = { ...asked, sampleRate: ctx.sampleRate, ...got }
      return { echoCancellation, noiseSuppression, autoGainControl, sampleRate }
    } catch (e) { this.close(); throw micError(e) }
  }

  resume() { return this.ctx ? resume(this.ctx) : Promise.resolve() }

  close() {
    this.closed = true
    if (this.stream) this.stream.getTracks().forEach((t) => t.stop())
    if (this.node) { this.node.port.onmessage = null; this.node = null }
    if (this.ctx && this.ctx.state !== 'closed') shut(this.ctx)
  }
}

const TOUCH = ['pointerup', 'touchend', 'keydown']

export class Speaker {
  // The context is made at once: browsers let it sound only when it began with the person's click.
  constructor({ onIdle, onLevel, onSink, onWave }) {
    this.tell = { onIdle, onLevel, onSink, onWave }
    this.closed = false
    this.held = false
    this.ctx = new AudioContext({ sampleRate: 24000, latencyHint: 'interactive' })
  }

  async open(id = '') {
    await this.ctx.audioWorklet.addModule(worklet.speaker)
    if (this.closed) return
    this.node = new AudioWorkletNode(this.ctx, 'kv-speaker', { numberOfInputs: 0, outputChannelCount: [1] })
    this.node.port.onmessage = ({ data }) => { if (this.closed) return; if (data.wave) this.tell.onWave(data.wave); else if (data.idle) this.tell.onIdle(); else this.tell.onLevel(data.level) }
    this.node.connect(this.ctx.destination)
    if (id) await this.use(id)
    await this.run()
  }

  async use(id) {
    const result = await useOutput(this.ctx, id)
    if (!this.closed && (result === 'fallback' || result === 'unsupported')) this.tell.onSink(result)
  }

  play(buffer) { if (this.node && !this.closed) this.node.port.postMessage(buffer, [buffer]) }
  hush(on) { if (this.node && !this.closed) this.node.port.postMessage({ hush: !!on }) }
  flush() { if (this.node && !this.closed) this.node.port.postMessage({ flush: true }) }

  async hold(on) {
    this.held = on
    if (this.closed) return
    if (!on) { await this.run(); return }
    this.#forgetTouch()
    try { await this.ctx.suspend() } catch (_) { /* closing */ }
  }

  async run() {
    if (this.closed || this.held) return
    await resume(this.ctx)
    if (this.closed || this.held || this.ctx.state === 'running' || this.touch) return
    this.touch = () => { this.#forgetTouch(); if (!this.closed && !this.held) resume(this.ctx) }
    TOUCH.forEach((name) => document.addEventListener(name, this.touch, true))
  }

  #forgetTouch() {
    if (this.touch) TOUCH.forEach((name) => document.removeEventListener(name, this.touch, true))
    this.touch = null
  }

  close() {
    if (this.closed) return
    this.closed = true
    this.#forgetTouch()
    if (this.node) this.node.port.onmessage = null
    shut(this.ctx)
  }
}
