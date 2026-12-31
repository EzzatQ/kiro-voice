// "Answer only my voice" in a call: it loads what it needs, lets nothing through until then, and outlives a broken line.
import { apiBase } from './link.mjs?v=0.2.0+dev.20261231.1'
import { onPhone } from './awake.mjs?v=0.2.0+dev.20261231.1'
import { MODEL, openModel } from './voice-model.mjs?v=0.2.0+dev.20261231.1'
import { O, OnlyMe } from './only-me.mjs?v=0.2.0+dev.20261231.1'

export const kind = () => (onPhone() ? 'phone' : 'computer')     // their microphones differ, so each can have its own voice print
export const LIMITS = { match: O.match, short: O.short }
// Those that the owner chose, or the usual ones. Settings keep them as whole numbers of 100.
export const limitsOf = (config = {}) => ({ match: config.voiceMatch > 0 ? config.voiceMatch / 100 : LIMITS.match, short: config.voiceShort > 0 ? config.voiceShort / 100 : LIMITS.short })
export const taught = (settings) => { const v = (settings && settings.voice) || {}; return !!(v.computer || v.phone) }

async function voiceOf(api) {
  const { voices = {} } = await api.get(`${apiBase}/voice`)
  const fits = (x) => x && x.model === MODEL && x.print
  const print = [voices[kind()], voices.computer, voices.phone].find(fits)
  if (!print) throw new Error('It does not know your voice yet. Teach it in Settings.')
  return Float32Array.from(print.print)
}

export class VoiceFilter {
  state = 'loading'      // loading, on, failed, or off for the rest of the call because the owner said so
  #only = null
  #send = () => {}
  #tell
  #open
  #limits

  // `tell(event)` goes to the page; `t: 'near'` and `t: 'judged'` also to the backend.
  constructor({ api, tell, open = openModel, limits = LIMITS }) { this.#tell = tell; this.#open = open; this.#limits = limits; this.#load(api) }

  async #load(api) {
    this.#say('loading')
    try {
      const [voice, print] = await Promise.all([voiceOf(api), this.#open((done) => { if (this.state === 'loading') this.#say('loading', { done }) })])
      if (this.state !== 'loading') return
      this.#only = new OnlyMe({ print, voice, limits: this.#limits, send: (list) => this.#send(list), tell: (e) => { if (e.t === 'failed') this.#fail(e.error); else this.#tell(e) } })
      this.#say('on')
    } catch (e) { this.#fail(String((e && e.message) || e)) }
  }
  #say(state, more = {}) { this.state = state; this.#tell({ t: 'filter', state, ...more }) }
  // Nobody comes through then. Letting everybody in without a word would be worse than no filter.
  #fail(why) { if (this.state === 'off') return; this.#only = null; this.#say('failed', { why }) }

  onto(send) { this.#send = send; if (this.#only) this.#only.onto(send) }
  limits(limits) { this.#limits = limits; if (this.#only) this.#only.limits(limits) }
  reset() { if (this.#only) this.#only.reset() }
  skip() { this.#only = null; this.#say('off') }
  wasMe(id) { return !!this.#only && this.#only.wasMe(id) }
  hear(buffer, playing) {
    if (this.state === 'off') return buffer
    return this.#only ? this.#only.hear(buffer, playing) : new ArrayBuffer(buffer.byteLength)
  }
}
