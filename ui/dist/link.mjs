// The connection of a call. On the computer that runs Kiro Crew it is a socket; everywhere else sound comes down as a
// stream of events and goes up in small posts, because a proxy in between may not let a socket through.
export const apiBase = '/apps/kiro-voice/api'

const SOCKET_MS = 3000
const OPEN_MS = 15000
const TRY_MS = 8000
const TRIES = 4
const PAUSE_MS = 200 // before the second try, then twice as long each time
const EVERY_MS = 100
const POST_MAX = 200 * 1024
const GOODBYE_MS = 1500
const LOST = 1006
const [SOUND, TEXT, HANG_UP] = [0, 1, 2]

const reason = (e) => { try { const b = JSON.parse(e.body); if (b && b.error) return String(b.error) } catch (_) { /* not JSON */ } return String((e && e.message) || e || 'no reason given') }
const codeOf = (e) => { try { return String(JSON.parse(e.body).code || '') } catch (_) { return '' } }

// What both ways share. Messages that came before anybody listened are kept for them.
class Link {
  open = true
  over = false
  #early = []
  #heard = null
  #gone = null
  #code = 0
  #why = '' // what broke, for the log

  set onMessage(fn) { this.#heard = fn; if (fn) for (const m of this.#early.splice(0)) fn(m) }
  set onClose(fn) { this.#gone = fn; if (fn && this.over) this.#tellGone() }

  hear(message) { if (this.over) return; if (this.#heard) this.#heard(message); else this.#early.push(message) }
  end(code, why = '') {
    if (this.over) return
    this.over = true
    this.open = false
    this.#code = code
    this.#why = why.slice(0, 160)
    this.release()
    this.#tellGone()
  }
  drop(why) { this.end(LOST, why) }
  #tellGone() { const fn = this.#gone; if (fn) { this.#gone = null; fn(this.#code, this.#why) } }
}

class Socket extends Link {
  limit = 1024 * 1024
  constructor(ws) {
    super()
    this.ws = ws
    ws.onmessage = (e) => this.hear(e.data)
    ws.onclose = (e) => this.end(this.open ? e.code || LOST : 1000)
    ws.onerror = null // a close always follows
  }
  get waiting() { return this.ws.bufferedAmount }
  send(data) { if (this.open) this.ws.send(data) }
  close() { if (this.open) { this.open = false; this.ws.close(1000) } }
  release() { this.ws.onmessage = this.ws.onclose = null; try { this.ws.close() } catch (_) { /* closed already */ } }
}

function openSocket(api) {
  return new Promise((done, fail) => {
    let ws = null
    let late = false
    const no = (e) => { late = true; clearTimeout(timer); if (ws) { ws.onopen = ws.onerror = ws.onclose = null; ws.close() } fail(e) }
    const timer = setTimeout(() => no(new Error('the socket did not open in time')), SOCKET_MS)
    const ask = async () => {
      const { port, ticket } = await api.post(`${apiBase}/ws-ticket`, {})
      if (late) return
      ws = new WebSocket(`ws://127.0.0.1:${Number(port)}/ws`, ['kv.v1', `kv-ticket.${ticket}`])
      ws.binaryType = 'arraybuffer'
      ws.onopen = () => { clearTimeout(timer); done(new Socket(ws)) }
      ws.onerror = ws.onclose = () => no(new Error('the socket was refused'))
    }
    ask().catch(no)
  })
}

class Stream extends Link {
  limit = 128 * 1024
  open = false
  waiting = 0
  #api
  #down = new AbortController()
  #up = null
  #id = null
  #count = 0
  #queue = []
  #posting = false
  #last = -Infinity
  #timer = 0
  #goodbye = 0
  #cause = null
  #opened = null
  #answer = 0 // the status of the last post
  #from = 0 // when the stream was opened, and when something last came down it
  #came = 0

  constructor(api) { super(); this.#api = api }

  start() {
    return new Promise((done, fail) => {
      const timer = setTimeout(() => { this.#cause = new Error('no answer within 15 seconds'); this.end(LOST) }, OPEN_MS)
      this.#opened = (yes) => {
        clearTimeout(timer)
        this.#opened = null
        if (yes) { done(this); return }
        const why = this.#cause || new Error('it closed at once')
        fail(Object.assign(new Error(`Kiro Voice could not be reached: ${reason(why)}`), { code: codeOf(why) || 'connect' }))
      }
      this.#read()
    })
  }

  async #read() {
    try {
      const res = await this.#api.raw(`${apiBase}/call/stream`, { method: 'GET', cache: 'no-store', headers: { accept: 'text/event-stream' }, signal: this.#down.signal })
      if (this.over) { if (res.body) res.body.cancel().catch(() => {}); return }
      this.#from = this.#came = Date.now()
      if (!res.ok) throw Object.assign(new Error(`the server answered ${res.status}`), { status: res.status, body: await res.text() })
      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let rest = ''
      while (!this.over) {
        const { done, value } = await reader.read()
        if (done) break
        this.#came = Date.now()
        const lines = (rest + decoder.decode(value, { stream: true })).split('\n')
        rest = lines.pop()
        for (const line of lines) if (line.startsWith('data:')) this.#take(line.slice(5).trim())
      }
    } catch (e) { this.#cause ||= e }
    this.end(this.#goodbye ? 1000 : LOST, `incoming: ${this.#cause ? reason(this.#cause).slice(0, 60) : 'ended'}${this.#stood()}`)
  }

  // How the stream stood when it broke. The app sends something every few seconds, so a long quiet time means that nothing came through.
  #stood() {
    if (!this.#from) return ''
    const ago = (t) => Math.round((Date.now() - t) / 1000)
    const { onLine } = globalThis.navigator || {}
    return `; open ${ago(this.#from)}s, quiet ${ago(this.#came)}s, last post ${this.#answer || 'none'}${onLine === false ? ', offline' : ''}${globalThis.document && document.visibilityState === 'hidden' ? ', hidden' : ''}`
  }

  #take(data) {
    if (this.over) return
    if (data[0] === 'a') { this.hear(Uint8Array.from(atob(data.slice(1)), (c) => c.charCodeAt(0)).buffer); return }
    if (data[0] !== 'j') return
    const text = data.slice(1)
    let message = null
    try { message = JSON.parse(text) } catch (_) { return }
    if (message.t === '_open') {
      if (this.#id || String(message.id).length !== 32) return
      this.#id = new TextEncoder().encode(message.id)
      this.open = true
      this.#opened(true)
    } else if (message.t === '_close') this.end(this.#goodbye ? 1000 : Number(message.code) || LOST, 'closed by the app')
    else this.hear(text)
  }

  send(data) { if (this.open) this.#push(typeof data === 'string' ? TEXT : SOUND, typeof data === 'string' ? new TextEncoder().encode(data) : new Uint8Array(data)) }

  close() {
    if (!this.open) { if (!this.#goodbye) this.end(LOST); return }
    this.#push(HANG_UP, new Uint8Array(0))
    this.open = false
    this.#goodbye = setTimeout(() => this.end(1000), GOODBYE_MS)
  }

  #push(type, bytes) {
    this.#queue.push({ type, bytes })
    this.waiting += bytes.length
    this.#kick()
  }

  #kick() {
    if (this.#posting || this.over || !this.#queue.length) return
    clearTimeout(this.#timer)
    const wait = this.#last + EVERY_MS - Date.now()
    if (wait > 0) this.#timer = setTimeout(() => this.#kick(), wait); else this.#post()
  }

  async #post() {
    this.#posting = true
    const frames = []
    let size = 36
    while (this.#queue.length && (!frames.length || size + 5 + this.#queue[0].bytes.length <= POST_MAX)) {
      const frame = this.#queue.shift()
      frames.push(frame)
      size += 5 + frame.bytes.length
    }
    const body = new Uint8Array(size)
    const view = new DataView(body.buffer)
    body.set(this.#id)
    view.setUint32(32, ++this.#count, true)
    let at = 36
    let sent = 0
    for (const { type, bytes } of frames) {
      body[at] = type
      view.setUint32(at + 1, bytes.length, true)
      body.set(bytes, at + 5)
      at += 5 + bytes.length
      sent += bytes.length
    }
    const arrived = await this.#deliver(body)
    this.#posting = false
    if (this.over) return
    if (!arrived) { this.end(LOST, `outgoing: ${this.#answer || 'no answer'}`); return }
    this.waiting -= sent
    this.#kick()
  }

  // The same body each time: the server knows by the counter what it already has.
  async #deliver(body) {
    for (let n = 0; n < TRIES; n++) {
      if (n) await new Promise((go) => { this.#timer = setTimeout(go, PAUSE_MS * 2 ** (n - 1)) })
      if (this.over) return false
      this.#last = Date.now()
      const status = this.#answer = await this.#attempt(body)
      if (status >= 200 && status < 300) return true
      if (status && status < 500 && status !== 429) return false
    }
    return false
  }

  // The status of the answer, 0 without one
  #attempt(body) {
    const up = this.#up = new AbortController()
    return new Promise((done) => {
      const timer = setTimeout(() => { up.abort(); done(0) }, TRY_MS)
      up.signal.addEventListener('abort', () => { clearTimeout(timer); done(0) }, { once: true })
      Promise.resolve().then(() => this.#api.raw(`${apiBase}/call/up`, { method: 'POST', headers: { 'content-type': 'application/octet-stream' }, body, signal: up.signal }))
        .then((res) => (res.ok ? 200 : res.status), (e) => Number(e && e.status) || 0).then((status) => { clearTimeout(timer); done(status) })
    })
  }

  release() {
    clearTimeout(this.#timer)
    clearTimeout(this.#goodbye)
    this.#queue = []
    this.#down.abort()
    if (this.#up) this.#up.abort()
    if (this.#opened) this.#opened(false)
  }
}

export async function openLink(api) {
  const { protocol, hostname } = globalThis.location || {}
  if (protocol === 'http:' && hostname === 'localhost') {
    try { return await openSocket(api) } catch (_) { /* a tunnel looks like this computer, but its socket leads nowhere */ }
  }
  return new Stream(api).start()
}
