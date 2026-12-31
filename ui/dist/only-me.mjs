// Decides, while somebody speaks, whether it is the owner. What is not decided yet is held back; once it is the owner,
// all of it goes out at once, so no first word is lost. In the place of what is held or refused goes silence, so that the
// voice service keeps its sense of time.
//
// `hear` never waits: comparisons are answered later, in the order in which they were asked.
import { alike, fromInt16, join, middle } from './voiceprint.mjs?v=0.2.0+dev.20261231.1'

export const FRAME = 0.1         // seconds of a frame of the microphone
export const O = {
  match: 0.46,       // how alike two voice prints must be
  needs: 2,          // so many looks in a row must find them alike before a sentence goes out: one lucky look is not enough
  first: 1.2,        // seconds of speech before the first look
  every: 0.4,        // and then between two looks
  look: 2.5,         // the newest seconds of speech that are compared
  lookOn: 1.6,       // the same once it is the owner: shorter, to notice when somebody else goes on
  keep: 0.8,         // seconds that are kept when somebody else spoke before the owner, without a pause
  pause: 0.7,        // of silence that ends a piece of speech
  sure: 0.6,         // so much alike from its start to its end, the filter learns from it
  trust: 8,          // seconds after a recognised sentence in which a short word needs less
  short: 0.35,        // then this
  maybe: 0.2,        // could be the owner: enough to make the voice quiet, nothing goes out for it
  early: 0.5,        // seconds of speech over the voice, after which it is asked whether this could be the owner
  like: 0.25,        // refused, but a little like the owner: they are told
}
const QUIET = 0.006              // loudness below which nobody speaks
const OVER_ROOM = 2.5            // speech is so much louder than the room
const ROOM = 50                  // frames in which the room is measured: even fast speech has gaps
const NEAR_EVERY = 4             // frames
const MOST = 300                 // frames of one piece that are kept
const LEARNED = 6
const LOOKS = 40                 // looks at one piece that are told

// Would this piece of speech go out under these limits? For trying them on what was said before.
export function decide({ rule, score, looks = [] }, { match, short }) {
  if (rule !== 'sentence') return score >= (rule === 'after' ? Math.min(short, match) : match)
  const high = looks.map(([, x]) => x >= match)
  return high.some((x, i) => x && (high[i + 1] || i === high.length - 1))
}

const count = (seconds) => Math.round(seconds / FRAME)

// Is this frame speech? Also for teaching.
export class Ear {
  #levels = []
  speech(frame) {
    let sum = 0
    for (const x of frame) sum += x * x
    const level = Math.sqrt(sum / (frame.length || 1))
    this.#levels = [...this.#levels, level].slice(-ROOM)
    const room = [...this.#levels].sort((a, b) => a - b)[Math.floor(this.#levels.length / 10)]
    return level > Math.max(QUIET, room * OVER_ROOM)
  }
}

export class OnlyMe {
  #o
  #print
  #send
  #tell
  #taught
  #mine
  #learned = []
  #ear = new Ear()
  #before = []       // two frames before the first loud one: a quiet start of a word
  #u = null          // the piece of speech that goes on
  #refused = null
  #trust = 0         // seconds left in which a short word needs less
  #ids = 0

  // `print(samples)` gives a voice print. `send(buffers)`: sound that was held and turned out to be the owner's.
  // `tell(event)`: { t: 'near', on, like } while somebody speaks who is not known yet; { t: 'failed', error };
  // { t: 'judged', verdict, score, seconds, rule, limit, looks, learned }: by which rule, and every comparison as [seconds of speech, score].
  // `limits`: { match, short }, when the owner chose their own.
  constructor({ print, voice, send, tell = () => {}, limits = {} }) { this.#o = { ...O, ...limits }; this.#print = print; this.#taught = this.#mine = voice; this.#send = send; this.#tell = tell }

  // Another line of the same call goes on with what was learned.
  onto(send) { this.reset(); this.#send = send; this.#refused = null }
  limits(limits) { this.#o = { ...this.#o, ...limits } }
  reset() { if (this.#u) { this.#u.gone = true; this.#far(this.#u) } this.#u = null; this.#before = [] }

  // One frame of the microphone. Gives what goes out in its place. `playing`: the voice can be heard.
  hear(buffer, playing = false) {
    const frame = fromInt16(buffer)
    const speech = this.#ear.speech(frame)
    if (!playing) this.#trust = Math.max(0, this.#trust - FRAME)
    const silence = new ArrayBuffer(buffer.byteLength)
    if (!this.#u) {
      if (!speech) { this.#before = [...this.#before, buffer].slice(-2); return silence }
      this.#u = { id: ++this.#ids, held: this.#before.map((b) => ({ buffer: b })), voiced: [], said: 0, quiet: 0, state: 'checking', trusted: this.#trust > 0,
        score: null, lowest: 1, looked: 0, looks: [], high: 0, every: O.every, low: 0, sent: 0, busy: false, over: false, near: 0, early: false }
      this.#before = []
    }
    const u = this.#u
    if (speech) { u.voiced = [...u.voiced, frame].slice(-count(3)); u.said += FRAME; u.quiet = 0 } else u.quiet += FRAME
    let out = silence
    if (u.state === 'you') { u.sent += 1; out = buffer } else u.held = [...u.held, { buffer }].slice(-MOST)
    const now = u.said + 1e-6
    if (speech && !u.busy) {
      if (now >= O.first && now - u.looked >= u.every) this.#look(u)
      else if (playing && !u.early && !u.looked && now >= O.early) this.#early(u)
    }
    if (u.state === 'checking' && u.near++ % NEAR_EVERY === 0) this.#tell({ t: 'near', on: true })
    if (u.quiet + 1e-6 >= O.pause) { u.over = true; this.#u = null; if (!u.busy) this.#finish(u) }
    return out
  }

  // The owner pressed "That was me": exactly this piece goes out. The filter learns nothing from it, because a press on
  // somebody else's words would let that person in.
  wasMe(id) {
    const r = this.#refused
    if (!r || r.id !== id) return false
    this.#refused = null
    this.#tell({ t: 'judged', verdict: 'pressed', score: r.score, seconds: r.seconds })
    this.#send(r.buffers)
    return true
  }

  async #compare(u, seconds) {
    u.busy = true
    const said = Math.round(u.said * 10) / 10
    try {
      const score = alike(await this.#print(join(u.voiced.slice(-count(seconds)))), this.#mine)
      u.looks = [...u.looks, [said, Math.round(score * 100) / 100]].slice(-LOOKS)
      return score
    } catch (e) { u.gone = true; this.#tell({ t: 'failed', error: String((e && e.message) || e) }); return -1 } finally { u.busy = false }
  }

  // Before it is known who speaks: only to make the voice quiet, no sound goes out for it.
  async #early(u) {
    u.early = true
    const score = await this.#compare(u, O.early + FRAME)
    if (u.gone) return
    if (score >= O.maybe && u.state === 'checking') this.#tell({ t: 'near', on: true, like: true })
    if (u.over) this.#finish(u)
  }

  async #look(u) {
    const asked = u.looked = u.said
    const held = u.held.length
    const score = u.score = await this.#compare(u, u.state === 'you' ? O.lookOn : O.look)
    if (u.gone) return
    u.lowest = Math.min(u.lowest, score)
    u.high = score >= this.#o.match ? u.high + 1 : 0
    // A slow phone looks less often, but the look that lets the owner in comes at once.
    u.every = u.high === 1 && u.state !== 'you' ? O.every : Math.max(O.every, 2 * (u.said - asked))
    if (u.high) { u.low = 0; if (u.state === 'you' || u.high >= this.#o.needs) this.#you(u) } else if (u.state === 'you') {
      if (++u.low >= 2) this.#other(u)     // somebody else goes on where the owner stopped
    } else {
      if (asked + 1e-6 >= 2) this.#other(u)
      // Words of somebody else must not slip out when the owner speaks right after them.
      u.held.slice(0, Math.max(0, held - count(u.state === 'other' ? O.keep : O.look))).forEach((f) => { f.lost = true })
    }
    if (u.over) this.#finish(u)
  }

  async #finish(u) {
    // Over before there were looks enough: all of it is compared once more.
    const short = !u.looked
    const limit = short && u.trusted ? Math.min(this.#o.short, this.#o.match) : this.#o.match
    if (short || (u.high && u.state !== 'you')) {
      const score = u.score = await this.#compare(u, short ? O.first : O.look)
      if (u.gone) return
      u.lowest = Math.min(u.lowest, score)
      if (score >= limit) this.#you(u); else this.#other(u)
    } else if (u.state === 'checking') this.#other(u)
    const seconds = Math.round(u.said * 10) / 10
    const { score } = u
    const how = { score, seconds, rule: !short ? 'sentence' : u.trusted ? 'after' : 'short', limit, looks: u.looks }
    if (u.state === 'you') {
      // A short word that needed less opens nothing for the next one: else somebody else could go from word to word.
      if (!short || score >= this.#o.match) this.#trust = O.trust
      const learned = !short && u.lowest >= this.#o.sure && u.said >= 2
      this.#tell({ t: 'judged', verdict: 'you', ...how, learned })
      if (learned) this.#learn(u)
      return
    }
    const like = score >= O.like && u.held.length > 0
    this.#refused = like ? { id: u.id, score, seconds, buffers: u.held.map((f) => f.buffer) } : this.#refused
    this.#tell({ t: 'judged', verdict: u.sent ? 'part' : 'other', ...how, ...(like && { id: u.id }) })
  }

  #you(u) {
    this.#far(u)
    u.state = 'you'
    const out = u.held.filter((f) => !f.lost).map((f) => f.buffer)
    u.held = []
    u.sent += out.length
    if (out.length) this.#send(out)
  }

  #other(u) { this.#far(u); u.state = 'other' }
  #far(u) { if (u.near) { u.near = 0; this.#tell({ t: 'near', on: false }) } }

  // How the owner sounds here and now, for this call. What was taught counts for half, so that it cannot wander off to somebody else.
  async #learn(u) {
    try {
      this.#learned = [...this.#learned, await this.#print(join(u.voiced))].slice(-LEARNED)
      this.#mine = middle([this.#taught, middle(this.#learned)])
    } catch (_) { /* the next comparison says it */ }
  }
}
