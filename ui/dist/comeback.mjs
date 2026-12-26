// When nobody can be sure that somebody still sits before the page: it was hidden, the computer slept, or the
// connection broke. Brings a broken call back, but only while the page can be seen, and not after too long.
const WAITS = [0, 1500, 4000, 8000]
const SOON_MS = 30000  // a call that breaks again this soon skips the first, immediate try
const HIDDEN_MS = 3000 // a shorter look at something else changes nothing
const TICK_MS = 5000
const ASLEEP_MS = 90000 // browsers slow a hidden page to one tick a minute

const visible = () => document.visibilityState !== 'hidden'

// `call` gives: attempt() -> a promise, takeBack(), wake(), back(), giveUp(error), tooLong(), away(hidden, seconds),
// failed(error, n), idleMs() and running(): the call listens and is not coming back.
export class Comeback {
  busy = false
  #call
  #n = 0
  #turn = 0
  #trying = false
  #backAt = -Infinity
  #awayAt = 0
  #hiddenAt = 0
  #timer = 0
  #limit = 0
  #lastTick = Date.now()
  #tick
  #look = () => (visible() ? this.#shown() : this.#hid())

  constructor(call) {
    this.#call = call
    if (!visible()) this.#hiddenAt = this.#awayAt = Date.now()
    this.#tick = setInterval(() => this.#ticked(), TICK_MS)
    document.addEventListener('visibilitychange', this.#look)
  }

  stop() {
    this.busy = false
    this.#turn += 1
    clearInterval(this.#tick)
    clearTimeout(this.#timer)
    clearTimeout(this.#limit)
    document.removeEventListener('visibilitychange', this.#look)
  }

  get awaySeconds() { return this.#awayAt ? Math.round((Date.now() - this.#awayAt) / 1000) : 0 }

  awake() { if (visible()) this.#awayAt = 0 }
  heard() { this.#awayAt = visible() ? 0 : Date.now() }

  // The connection is gone.
  lost() {
    const now = Date.now()
    if (this.#trying) { this.#turn += 1; this.#trying = false; this.#backAt = now } // it broke the moment it was back
    clearTimeout(this.#limit)
    this.busy = true
    this.#awayAt ||= now
    const left = this.#call.idleMs() - (now - this.#awayAt)
    if (left <= 0) { this.#call.tooLong(); return }
    this.#limit = setTimeout(() => this.#call.tooLong(), left)
    this.#n = now - this.#backAt < SOON_MS ? 1 : 0
    this.#plan(WAITS[this.#n])
  }

  #plan(ms) {
    clearTimeout(this.#timer)
    if (!visible()) return
    if (ms) this.#timer = setTimeout(() => this.#go(), ms); else this.#go()
  }

  async #go() {
    if (!this.busy || this.#trying || !visible()) return
    clearTimeout(this.#timer)
    const mine = ++this.#turn
    this.#trying = true
    let error = null
    try { await this.#call.attempt() } catch (e) { error = e || new Error('no reason given') }
    if (mine !== this.#turn) return
    this.#trying = false
    if (!error) {
      this.busy = false
      this.#backAt = Date.now()
      clearTimeout(this.#limit)
      this.#call.back()
      return
    }
    this.#n += 1
    this.#call.failed(error, this.#n)
    const wantsTap = ['mic_blocked', 'no_mic', 'no_https'].includes(error.code)
    if (wantsTap || error.final || this.#n >= WAITS.length) this.#call.giveUp(error); else this.#plan(WAITS[this.#n])
  }

  #hid() {
    if (this.#hiddenAt) return
    this.#hiddenAt = Date.now()
    this.#awayAt ||= this.#hiddenAt
    clearTimeout(this.#timer)
    if (this.#trying) { this.#turn += 1; this.#trying = false; this.#call.takeBack() }
    this.#call.away(true, 0)
  }

  #shown() {
    const gone = this.#hiddenAt ? Date.now() - this.#hiddenAt : 0
    this.#hiddenAt = 0
    this.#call.away(false, Math.round(gone / 1000))
    if (this.busy) {
      if (Date.now() - this.#awayAt >= this.#call.idleMs()) this.#call.tooLong(); else this.#go()
    } else if (gone >= HIDDEN_MS) this.#wake(); else this.#awayAt = 0
  }

  #ticked() {
    const now = Date.now()
    const slept = now - this.#lastTick > ASLEEP_MS
    if (slept) this.#awayAt ||= this.#lastTick
    this.#lastTick = now
    if (slept && !this.busy) this.#wake()
  }

  #wake() {
    this.#lastTick = Date.now() // the clock would find the same gap a moment later
    if (this.#call.running()) this.#call.wake()
  }
}
