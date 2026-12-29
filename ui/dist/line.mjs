// One call, from the page's side: the connection, the microphone and the speaker, and what passes between them.
import { openLink } from './link.mjs?v=0.1.0+dev.20261229.27'
import { Mic, Speaker, declareAudio } from './call-audio.mjs?v=0.1.0+dev.20261229.27'
import { device } from './device.mjs?v=0.1.0+dev.20261229.27'
import { Gate } from './gate.mjs?v=0.1.0+dev.20261229.27'

const SPEECH = 600   // RMS of a frame somebody speaks in
const FULL = 6000    // RMS that fills the level
const AWAKE_MS = 5000
const SILENT_MS = 2500

const coded = (e, code) => { const known = e && typeof e.code === 'string' && e.code; return known ? e : Object.assign(new Error((e && e.message) || String(e)), { code, cause: e }) }
const ended = () => Object.assign(new Error('The call ended.'), { code: 'closed' })
const hidden = () => typeof document !== 'undefined' && document.visibilityState === 'hidden'

export class Line {
  muted = false
  over = false
  #api
  #tell
  #link = null
  #mic = null
  #speaker = null
  #audio = {}
  #output = ''
  #wantsMic = false
  #opened = null    // how the microphone really opened
  #deafUntil = 0
  #spokeAt = 0      // the last frame with speech that has no answer yet
  #sounding = false
  #soundAt = 0      // when the microphone last gave anything but zeros
  #sounds = 0
  #wakes = 0
  #speakers = ''    // the microphone hears the voice
  #gate = null
  #through = false  // push to talk, or a pause: nothing to hold back
  #filter = null    // lets only the owner's voice through
  #pressed = false  // push to talk: whoever holds the key is the owner
  #awake = 0
  #listen = 0

  constructor({ api, onEvent }) { this.#api = api; this.#tell = onEvent }

  #emit(event) { try { this.#tell(event) } catch (_) { /* what the page does with it must not disturb the sound */ } }
  #check() { if (this.over) throw ended() }

  async start({ provider, sessionKey, speakers = '', audio, mic = true, again = false, filter = null }) {
    this.#audio = audio || {}
    this.#speakers = speakers
    this.#filter = filter
    if (filter) filter.onto((frames) => { if (this.over || this.muted) return; if (!this.#sounding) this.#spokeAt = Date.now(); frames.forEach((one) => this.#up(one)) })
    try {
      this.#check()
      if (mic) declareAudio('play-and-record')
      const speaker = this.#speaker = new Speaker({
        onIdle: () => { this.#sounding = false; this.#emit({ t: 'level', out: 0 }); this.sendJson({ t: 'playback', idle: true }) },
        onLevel: (out) => this.#emit({ t: 'level', out }),
        onWave: (wave) => { if (this.#gate) this.#gate.played(wave) },
        onSink: (result) => this.#emit({ t: 'sink', result }) })
      await Promise.all([speaker.open(this.#output), openLink(this.#api).then((link) => this.#adopt(link))])
      this.#check()
      if (mic) { await this.startMic(this.#audio); speaker.run() } // some phones allow sound only once the microphone is on
      this.#check()
      this.sendJson({ t: 'start', again, provider, sessionKey, ...(filter && { filter: true }), timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone, device: device(this.#opened && { ...this.#opened, speakers: this.#speakers }) })
    } catch (e) { this.close(); throw coded(e, 'connect') }
  }

  #adopt(link) {
    if (this.over) { link.close(); throw ended() }
    this.#link = link
    link.onMessage = (m) => (typeof m === 'string' ? this.#message(m) : this.#sound(m))
    link.onClose = (code, why) => { if (!this.over) { this.#release(); this.#emit({ t: 'socket_closed', code, ...(why && { why }) }) } }
  }

  #message(text) {
    if (this.over) return
    let event = null
    try { event = JSON.parse(text) } catch (_) { return }
    if (event.t === 'interrupted') this.#speaker.flush()
    if (event.t === 'hush') { this.#speaker.hush(event.on); return }
    if (event.t === 'closed') { this.#closeMic(); this.#speaker.flush() }
    if (event.t === 'awake') clearTimeout(this.#awake)
    this.#emit(event)
  }

  #sound(buffer) {
    if (this.over) return
    if (this.#spokeAt) { this.#emit({ t: 'ttfa', ms: Date.now() - this.#spokeAt }); this.#spokeAt = 0 }
    this.#sounding = true
    this.#speaker.play(buffer)
  }

  #frame(buffer) {
    if (this.over) return
    const now = Date.now()
    const samples = new Int16Array(buffer)
    let sum = 0
    for (const s of samples) sum += s * s
    if (sum) { this.#soundAt = now; this.#sounds += 1 }
    if (now < this.#deafUntil) return
    const loud = this.muted ? 0 : Math.sqrt(sum / samples.length)
    this.#emit({ t: 'level', in: Math.min(1, loud / FULL) })
    if (!this.#link) return
    const frame = this.muted ? new ArrayBuffer(buffer.byteLength) : buffer
    if (!this.#gate || this.#through) { this.#pass(frame, loud, now); return }
    const before = this.#gate.opened
    this.#gate.hear(frame).forEach((one) => this.#pass(one, loud, now))
    if (this.#gate.opened > before) this.sendJson({ t: 'over', ...this.#gate.why })
  }

  #pass(frame, loud, now) {
    const out = this.#filter && !this.#pressed ? this.#filter.hear(frame, this.#sounding) : frame
    // While the voice speaks, sound that comes belongs to what it already says, not to an answer.
    if (loud > SPEECH && !this.#sounding && out === frame) this.#spokeAt = now
    this.#up(out)
  }
  #up(frame) { if (this.#link && this.#link.waiting <= this.#link.limit) this.#link.send(frame) }

  // `keep` decides once the browser has opened it.
  async #openMic(keep = () => true) {
    this.#closeMic()
    declareAudio('play-and-record')
    const mic = this.#mic = new Mic((frame) => { if (this.#mic === mic) this.#frame(frame) })
    try {
      const got = await mic.open(this.#audio)
      if (this.over || this.#mic !== mic) throw ended()
      this.#gate = this.#speakers ? new Gate({ cancels: got.echoCancellation !== false, shut: this.#speakers === 'speakers-only' }) : null
      this.#opened = got
      if (keep()) this.#emit({ t: 'mic', ...got }); else this.#closeMic()
    } catch (e) { mic.close(); if (this.#mic === mic) this.#mic = null; throw e }
  }

  async startMic(audio = this.#audio) {
    this.#check()
    this.#audio = audio
    await this.#openMic()
    this.#wantsMic = true
  }

  #closeMic() { if (this.#mic) this.#mic.close(); this.#mic = null }

  sendJson(message) { if (this.#link && this.#link.open) this.#link.send(JSON.stringify(message)) }
  #letThrough(on) { this.#through = !!on; if (this.#gate) this.#gate.reset() }
  muteUplink(ms) { this.#deafUntil = Date.now() + ms }
  hold(on) { this.#letThrough(on); return this.#speaker ? this.#speaker.hold(on) : Promise.resolve() }
  setOutput(id) { this.#output = id || ''; return this.#speaker && !this.over ? this.#speaker.use(this.#output) : Promise.resolve() }
  ptt(down) { this.#letThrough(down); this.#pressed = !!down; if (this.#filter) this.#filter.reset(); this.sendJson({ t: 'ptt', down: !!down }) }
  tone() { this.sendJson({ t: 'tone' }) }

  confirm(pending, event) {
    if (!pending || !event || event.isTrusted !== true) return false
    this.sendJson({ t: 'confirm', pendingId: pending.pendingId, nonce: pending.nonce })
    return true
  }
  reject(pending) { if (pending) this.sendJson({ t: 'reject', pendingId: pending.pendingId }) }

  // The page is back. A phone may have cut the line, stopped the sound or taken the microphone, and says none of it.
  async wake(held = false) {
    if (this.over) return
    const mine = ++this.#wakes
    clearTimeout(this.#awake)
    clearTimeout(this.#listen)
    this.#awake = setTimeout(() => this.drop(), AWAKE_MS)
    this.sendJson({ t: 'wake' })
    if (!held && this.#speaker) this.#speaker.run()
    if (!this.#wantsMic) return
    if (this.#mic && !this.#mic.ended) {
      const mic = this.#mic
      await mic.resume()
      const before = this.#sounds
      if (this.over || mine !== this.#wakes) return
      await new Promise((go) => { this.#listen = setTimeout(go, SILENT_MS) })
      if (this.over || mine !== this.#wakes || hidden() || this.#mic !== mic || this.#sounds !== before) return
      this.#emit({ t: 'mic_silent' })
    }
    if (this.over || hidden()) return
    try { await this.#openMic(() => !hidden()) } catch (e) {
      if (this.over || hidden() || e.code === 'closed') return
      throw e
    }
  }

  stop() {
    this.sendJson({ t: 'stop' })
    this.#closeMic()
    if (this.#speaker) this.#speaker.flush()
  }

  drop() {
    if (this.over) return
    if (this.#link) this.#link.drop('no sign of life'); else { this.#release(); this.#emit({ t: 'socket_closed', code: 1006 }) }
  }

  #release() {
    this.over = true
    clearTimeout(this.#awake)
    clearTimeout(this.#listen)
    this.#closeMic()
    if (this.#speaker) this.#speaker.close()
  }

  close() {
    if (this.over) return
    this.#release()
    if (this.#link) this.#link.close()
  }

  health() {
    const state = (x) => (x && x.ctx ? x.ctx.state : 'none')
    return `track=${this.#mic && this.#mic.track ? this.#mic.track.readyState : 'none'} mic=${state(this.#mic)} speaker=${state(this.#speaker)} link=${!this.#link ? 'none' : this.#link.open ? 'open' : 'closed'}`
      + ` sound=${this.#soundAt ? Math.round((Date.now() - this.#soundAt) / 1000) + 's' : 'never'}`
  }
}
