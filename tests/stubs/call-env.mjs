// A browser and a backend for the tests of a call: events, microphone, sound, stream. Install once, before the modules.
const put = (name, value) => Object.defineProperty(globalThis, name, { value, configurable: true, writable: true })

class Target {
  on = new Map()
  addEventListener(name, fn, options) { if (!this.on.has(name)) this.on.set(name, new Map()); this.on.get(name).set(fn, options) }
  removeEventListener(name, fn) { this.on.get(name)?.delete(fn) }
  fire(name, more = {}) { const e = { type: name, preventDefault() { e.prevented = true }, ...more }; for (const fn of [...(this.on.get(name)?.keys() || [])]) fn(e); return e }
  count() { return [...this.on.values()].reduce((n, m) => n + m.size, 0) }
}

export const env = { mics: [], contexts: [], nodes: [], streams: [], calls: [], locks: [], tones: [], refuseMic: [], holdMic: null, refuseUp: [], stuck: false, refuseSink: [], silent: false, phone: false }

export class FakeContext {
  constructor(options = {}) {
    Object.assign(this, { sampleRate: options.sampleRate || 48000, state: env.stuck ? 'suspended' : 'running', currentTime: 0, sinkId: '', destination: {}, modules: [], resumes: 0 })
    this.audioWorklet = { addModule: async (url) => { this.modules.push(url) } }
    env.contexts.push(this)
  }
  resume() { this.resumes += 1; if (env.stuck) return new Promise(() => {}); this.state = 'running'; return Promise.resolve() }
  async suspend() { this.state = 'suspended' }
  async close() { this.state = 'closed' }
  async setSinkId(id) { if (env.refuseSink.includes(id)) throw new DOMException('gone', 'NotFoundError'); this.sinkId = id }
  createMediaStreamSource() { return { connect() {} } }
  createGain() { const gain = { steps: [], setValueAtTime: (...a) => gain.steps.push(a), linearRampToValueAtTime: (...a) => gain.steps.push(a) }; return { gain, connect() {} } }
  createOscillator() { const o = { frequency: {}, connect() {}, start: (t) => { o.from = t }, stop: (t) => { o.to = t } }; env.tones.push(o); return o }
}
class FakeNode {
  constructor(ctx, name) { this.ctx = ctx; this.name = name; this.got = []; this.port = { onmessage: null, postMessage: (m) => this.got.push(m) }; env.nodes.push(this) }
  connect() {}
  say(data) { this.port.onmessage?.({ data }) }
}

export function install() {
  const doc = Object.assign(new Target(), { visibilityState: 'visible' })
  put('document', doc)
  put('window', new Target())
  put('location', { protocol: 'https:', hostname: 'crew.example', pathname: '/chat', search: '' })
  window.location = location
  put('AudioContext', FakeContext)
  put('AudioWorkletNode', FakeNode)
  put('matchMedia', (q) => ({ matches: q.includes('coarse') && env.phone }))
  put('localStorage', { getItem: (k) => (k === 'kiro-voice.micDeviceId' ? 'desk-mic' : null) })
  const session = { type: 'auto' }
  put('navigator', {
    audioSession: session,
    wakeLock: { request: async () => { const lock = Object.assign(new Target(), { release: async () => { lock.free = true } }); env.locks.push(lock); return lock } },
    mediaDevices: { getUserMedia: async ({ audio }) => {
      env.asked = audio
      if (env.holdMic) await env.holdMic
      const no = env.refuseMic.shift()
      if (no) throw new DOMException('no', no)
      const track = { readyState: 'live', stop() { track.readyState = 'ended' }, getSettings: () => ({ echoCancellation: true, noiseSuppression: false, autoGainControl: true, sampleRate: 48000 }) }
      env.mics.push(track)
      return { getTracks: () => [track], getAudioTracks: () => [track] }
    } } })
  return env
}

export const settle = async (n = 6) => { for (let i = 0; i < n; i++) await new Promise((go) => setImmediate(go)) }
export const micNode = () => env.nodes.filter((n) => n.name === 'kv-mic').at(-1)
export const speakerNode = () => env.nodes.filter((n) => n.name === 'kv-speaker').at(-1)
export const frame = (level, n = 1600) => new Int16Array(n).fill(level).buffer
export const show = (state) => { document.visibilityState = state; document.fire('visibilitychange') }

const ID = 'abcdefghijklmnopqrstuvwxyz012345'
// One stream of the backend: `frames` are what the page sent, as { type, bytes, json }.
export class Down {
  frames = []
  posts = []
  constructor(signal) {
    this.body = new ReadableStream({ start: (c) => { this.out = c } })
    this.gone = false
    signal.addEventListener('abort', () => { this.gone = true; try { this.out.error(new DOMException('aborted', 'AbortError')) } catch (_) { /* ended before */ } })
  }
  write(text) { this.out.enqueue(new TextEncoder().encode(text)) }
  say(message) { this.write(`data: j${JSON.stringify(message)}\n\n`) }
  sound(buffer) { this.write(`data: a${Buffer.from(buffer).toString('base64')}\n\n`) }
  cut() { this.gone = true; this.out.close() }
  get said() { return this.frames.filter((f) => f.json).map((f) => f.json) }
  told(t) { return this.said.filter((m) => m.t === t) }
}

const jsonOf = (text) => { try { return JSON.parse(text) } catch (_) { return null } }
export function parse(body) {
  const view = new DataView(body.buffer, body.byteOffset)
  const frames = []
  for (let at = 36; at < body.length;) {
    const n = view.getUint32(at + 1, true)
    const bytes = body.slice(at + 5, at + 5 + n)
    frames.push({ type: body[at], bytes, json: body[at] === 1 ? jsonOf(new TextDecoder().decode(bytes)) : null })
    at += 5 + n
  }
  return { id: new TextDecoder().decode(body.slice(0, 32)), count: view.getUint32(32, true), frames }
}

export const api = {
  open: true, // the stream says `_open` by itself
  answers: { '/settings': { ready: true, config: { provider: 'nova', soundCues: true } } },
  async raw(url, init) {
    env.calls.push([url, init])
    if (url.endsWith('/call/stream')) {
      if (env.refuseStream) throw env.refuseStream
      const down = new Down(init.signal)
      env.streams.push(down)
      if (api.open) down.say({ t: '_open', id: ID })
      return { ok: true, status: 200, body: down.body }
    }
    const status = env.refuseUp.shift()
    if (status === 'hang') return new Promise(() => {})
    if (status === 'lost') throw new TypeError('fetch failed')
    if (status) return { ok: false, status }
    const post = parse(init.body)
    const down = env.streams.at(-1)
    down.posts.push(post)
    down.frames.push(...post.frames)
    return { ok: true, status: 200 }
  },
  async get(url) { const a = api.answers[url.replace('/apps/kiro-voice/api', '')]; if (a instanceof Error) throw a; return a },
  async post(url, body) { env.calls.push([url, body]); const a = api.answers[url.replace('/apps/kiro-voice/api', '')]; if (a instanceof Error) throw a; return a || {} },
}
export const last = () => env.streams.at(-1)
