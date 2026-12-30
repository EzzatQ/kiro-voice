// The one call of the page. It lives here and not in a view, because it goes on while the person looks elsewhere.
import { Line } from './line.mjs?v=0.2.0+dev.20261230.4'
import { heardAloud } from './gate.mjs?v=0.2.0+dev.20261230.4'
import { apiBase } from './link.mjs?v=0.2.0+dev.20261230.4'
import { declareAudio } from './call-audio.mjs?v=0.2.0+dev.20261230.4'
import { chime } from './chimes.mjs?v=0.2.0+dev.20261230.4'
import { keepAwake, onPhone } from './awake.mjs?v=0.2.0+dev.20261230.4'
import { clientLog } from './report.mjs?v=0.2.0+dev.20261230.4'
import { BUILD } from './build.mjs?v=0.2.0+dev.20261230.4'
import { Comeback } from './comeback.mjs?v=0.2.0+dev.20261230.4'
import { EMPTY, NO_PAST, OVER, broken, isActive as active, reduce } from './reduce.mjs?v=0.2.0+dev.20261230.4'
import { config, isReady, loadSettings } from './settings-store.mjs?v=0.2.0+dev.20261230.4'
import { chipDiag, refreshChip, refreshChipSoon } from './chip.mjs?v=0.2.0+dev.20261230.4'
import { VoiceFilter, limitsOf } from './voice-filter.mjs?v=0.2.0+dev.20261230.4'
import { watchPage } from './place.mjs?v=0.2.0+dev.20261230.4'

export { BUILD }
export { SHORTCUTS, placeOf } from './place.mjs?v=0.2.0+dev.20261230.4'
export { invalidateSettings, isReady, loadSettings } from './settings-store.mjs?v=0.2.0+dev.20261230.4'
export { chipDiag, refreshChip, setHostRefresh, setQueryClient } from './chip.mjs?v=0.2.0+dev.20261230.4'

const PAGE = '/apps/kiro-voice'
const ANSWER_MS = 45000 // from a started line to the backend's `listening`
const DEAF_MS = 250     // after a chime, for the room to be quiet again
const CHOSE_MS = 8000
const DIRECT_MS = 10000
const MISSED_MS = 10000 // how long "That was me" stays

let state = EMPTY
let call = null // { api, options, line, output, back, unwatch, begun, sounded, to, toDone, first, firstDone, direct, wait, slow }
const listeners = new Set()
export const levels = { in: 0, out: 0 }
export const drafts = new Map()

export const getState = () => state
export const isActive = (s = state) => active(s)
// The backend can be told things: also while it renews its own connection to the voice service.
const reachable = () => !!(call && call.line) && (state.status === 'listening' || (state.status === 'reconnecting' && call.begun && !call.back.busy))
export function subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn) }

function set(patch) {
  state = { ...state, ...patch }
  for (const fn of [...listeners]) try { fn() } catch (_) { /* one view's trouble is not another's */ }
  queueMicrotask(holdScreen)
}

const note = (event, msg = '') => clientLog({ module: 'call', event, storeBuild: BUILD, msg: [msg, call && call.line && call.line.health()].filter(Boolean).join(' ') })
const bare = (key) => String(key || '').replace(/^dashboard:/, '')
const cues = () => config().soundCues !== false
const reasonOf = (e) => { try { const b = JSON.parse(e.body); if (b && b.error) return String(b.error) } catch (_) { /* not JSON */ } return String((e && e.message) || e) }

// Asked for after a change of state, never within one: the browser may answer at once.
function holdScreen() {
  const on = onPhone() && !!call && !state.paused
  keepAwake(on, (what, why = '') => {
    if (!call) return
    note(`awake-${what}`, why)
    if (what !== 'released' && state.awake !== what) set({ awake: what })
  })
}

// -- a line of the call --------------------------------------------------------------------------------------------
// Opens a new one. Settles when the backend listens, or with what went wrong.
function openLine(again) {
  const c = call
  dropLine()
  if (config().onlyMyVoice && !c.filter) c.filter = new VoiceFilter({ api: c.api, limits: limitsOf(config()), tell: (e) => { if (call === c) ofVoice(e) } })
  return new Promise((done, fail) => {
    const line = c.line = new Line({ api: c.api, onEvent: (e) => { if (call === c && c.line === line) hear(e) } })
    const over = () => { clearTimeout(c.slow); c.wait = null }
    c.wait = { done: () => { over(); done() }, fail: (e) => { over(); if (c.line === line) dropLine(); fail(e) } }
    line.muted = state.muted || state.paused
    line.setOutput(c.output)
    const { provider, sessionKey, speakers, audio, mic } = c.options
    line.start({ provider, sessionKey, speakers, audio, mic, again, filter: c.filter }).then(
      () => { if (c.line === line && c.wait) c.slow = setTimeout(() => { if (c.line === line && c.wait) c.wait.fail(coded('Kiro Voice did not answer in time.', 'connect')) }, ANSWER_MS) },
      (e) => { if (c.line === line && c.wait) c.wait.fail(e) }) // nothing it says is heard from here on
  })
}
const coded = (message, code, more) => Object.assign(new Error(message), { code, ...more })

function dropLine() {
  const { line, wait } = call
  call.line = null
  if (line) line.close()
  if (wait) wait.fail(coded('The call ended.', 'closed'))
  levels.in = levels.out = 0
}

function hear(e) {
  const c = call
  switch (e.t) {
    case 'level': if (e.in !== undefined) levels.in = e.in; if (e.out !== undefined) levels.out = e.out; return
    case 'awake': c.back.awake(); return
    case 'mic_silent': note('mic-silent'); return
    case 'socket_closed': lost(e); return
    case 'error':
      if (state.starting) { end({ error: e.message || 'The call was refused.', code: e.code || 'connect' }, true); return }
      if (c.wait) { c.wait.fail(coded(e.message || 'The call was refused.', e.code || 'connect', { final: !!e.code && !['connect', 'offline', 'provider_closed'].includes(e.code) })); return }
      c.direct = null
      c.files = []
      break
    case 'closed':
      if (c.wait && c.back.busy && ['', 'provider_closed'].includes(e.reason || '')) { c.wait.fail(coded('The call was closed.', 'connect')); return }
      end({ ...reduce(state, e), ...(state.starting && !e.reason ? { code: 'connect' } : {}) }, true)
      return
    case 'transcript': if (e.text && (e.role === 'user' || document.visibilityState === 'hidden')) c.back.heard(); break
    case 'tasks': e = keepDirect(e); if (c.again) e = { ...e, past: state.past }; break // the past then holds what this call shows already
    case 'attached': e = { ...e, url: e.kind === 'file' ? pictureOf(c, e.name) : '' }; break
    case 'held': heldSound(e.kind); return
    default:
  }
  if (e.t === 'state' && e.state === 'listening' && c.wait) { listening(e); return }
  // A line that is still being tried says nothing about the call but its news.
  if (e.t === 'state' && c.back.busy) return
  set(reduce(state, e))
  if (e.t === 'chip' || e.t === 'state') tellHost()
  if (e.t === 'error') refreshChip()
}

// What the voice filter says. The backend must know that somebody speaks before it is known who: else a sound cue or news would cut into the owner's first word.
function ofVoice(e) {
  const c = call
  if (e.t !== 'filter') send(e)
  if (e.t === 'near') { c.near = e.on; return }
  set(reduce(state, e))
  if (e.t === 'filter' && e.state === 'failed') note('voice-filter', `why=(${e.why})`)
  if (e.t !== 'judged') return
  clearTimeout(c.missed)
  if (!state.missed) return
  if (cues() && !levels.out) chime('missed', c.output)
  c.missed = setTimeout(() => { if (call === c) set({ missed: null }) }, MISSED_MS)
}
export const talkWithoutFilter = () => { if (call && call.filter) call.filter.skip() }
export function wasMe() {
  const { missed } = state
  if (!missed || !call || !call.filter) return
  set({ missed: null })
  call.filter.wasMe(missed.id)
}

// An update that waits its turn. The person's own words are never cut off for it.
function heldSound(kind) {
  const c = call
  if (!cues() || (kind !== 'approval' && config().heldTick === false)) return
  const ms = chime(kind === 'approval' ? 'approval' : 'held', c.output)
  if (ms && state.chip !== 'hearing' && !c.near) c.line.muteUplink(ms + DEAF_MS)
}

function tellHost() {
  refreshChip()
  if (call && call.line) call.line.sendJson({ t: 'diag', ...chipDiag() })
}

// A new line begins with Kiro Voice. Until who was there before is back, the page goes on showing them.
function keepDirect(e) {
  const c = call
  const { direct } = c
  if (direct && e.directKey !== direct.key && Date.now() < direct.until) return { ...e, direct: state.direct, directKey: state.directKey }
  c.direct = null
  c.to = e.directKey || (c.toDone ? '' : c.to)
  return e
}

function listening(e) {
  const c = call
  const { wait } = c
  set({ ...reduce(state, e), since: state.since || Date.now(), error: '', code: '' })
  if (!c.begun) {
    c.begun = c.sounded = true
    const ms = cues() ? chime('start', c.output) : 0
    if (ms) c.line.muteUplink(ms + DEAF_MS)
  }
  if (!c.toDone) { c.toDone = true; if (c.to) c.line.sendJson({ t: 'connect', to: c.to }) }
  if (!c.firstDone) { c.firstDone = true; if (c.first) c.line.sendJson({ t: 'text', text: c.first }) }
  if (state.paused) applyPause()
  if (onPhone() && document.visibilityState === 'hidden') c.line.sendJson({ t: 'away', on: true })
  tellHost()
  wait.done()
}

// -- starting and ending ------------------------------------------------------------------------------------------
export async function start({ api, provider, sessionKey = '', speakers = '', audio, stay = false, first = '', to = '', mic = true }) {
  if (call) { set({ error: 'A call is running already. End it before you start another.' }); return }
  const c = call = { api, options: { provider, sessionKey, speakers, audio: audio || {}, mic }, output: config().outputDeviceId || '', to, first, line: null, files: [] }
  state.lines.forEach((l) => { if (l.url) URL.revokeObjectURL(l.url) })
  const { tasks, bots, sessions, sessionCount, sessionTotal, events, cards, past, ttfa } = state
  set({ ...EMPTY, tasks, bots, sessions, sessionCount, sessionTotal, events, cards, past, ttfa, provider, sessionKey, stay: !!stay, status: 'connecting', starting: true, noMic: !mic })
  c.back = new Comeback(comebackOf(c))
  c.unwatch = watchPage({ stay, sessionKey }, { left: () => stop('left'), gone: () => stop('left'),
    M: () => setMuted(!state.muted), P: () => setPaused(!state.paused), E: () => stop('ended') })
  try { await openLine(false) } catch (e) {
    if (call === c) end({ error: reasonOf(e), code: e.code || 'connect' }, true)
  }
}

function end(patch, sound) {
  const c = call
  if (!c) return
  if (patch.code === 'reload') loadSettings(c.api, true).catch(() => { /* the page asks again */ })     // they were changed elsewhere
  dropLine()
  c.back.stop()
  c.unwatch()
  clearTimeout(c.missed)
  call = null
  declareAudio('auto')
  if (sound && cues()) chime('end', c.output)
  set({ ...patch, ...OVER })
  refreshChip()
  refreshChipSoon()
}

export function stop(reason = 'stopped') {
  const c = call
  if (!c) return
  if (c.line) c.line.stop()
  end({ stopReason: reason, error: '', code: '' }, !!c.sounded && !c.back.busy)
}

export function ensureSession(key) { if (call && bare(call.options.sessionKey) !== bare(key)) stop('session') }

// -- a broken connection ------------------------------------------------------------------------------------------
function lost(e) {
  const c = call
  if (c.back.busy && c.wait && e.code !== 4001) { c.wait.fail(coded('The connection broke.', 'connect')); return }
  if (state.starting && e.code !== 4001) { end({ error: 'The connection to Kiro Voice broke.', code: 'connect' }, true); return }
  note('dropped', `code=${e.code}${e.why ? ` why=(${e.why})` : ''} away=${c.back.awaySeconds}s`)
  if (e.code === 4001 || state.paused || !(c.back.busy || ['listening', 'reconnecting'].includes(state.status))) { end(reduce(state, e), true); return }
  c.options = { ...c.options, mic: !state.noMic }
  c.begun = false
  c.again = true
  c.files = []
  c.toDone = false
  c.to = state.directKey || c.to || ''
  c.direct = c.to ? { key: c.to, until: Infinity } : null
  dropLine()
  set({ ...broken(state), status: 'reconnecting', mic: null, chip: '', tool: '', toolAt: 0, waitAt: 0, pending: null, pendingShownAt: 0, error: '', code: '' })
  refreshChip()
  c.back.lost()
}

const comebackOf = (c) => ({
  attempt: () => openLine(true),
  takeBack: () => dropLine(),
  running: reachable,
  idleMs: () => (Number(config().idleMinutes) || 3) * 60000,
  back: () => { if (c.direct) c.direct.until = Date.now() + DIRECT_MS; note('back', `away=${c.back.awaySeconds}s`) },
  failed: (e, n) => note('try-failed', `try=${n} code=${e.code || 'connect'} away=${c.back.awaySeconds}s`),
  giveUp: (e) => { note('gave-up', `code=${e.code || 'connect'}`); end(e.final ? { error: reasonOf(e), code: e.code } : { code: 'dropped' }, true) },
  tooLong: () => { note('gone', `away=${c.back.awaySeconds}s`); end({ stopReason: 'idle', error: '', code: '' }, document.visibilityState !== 'hidden') },
  away: (on, seconds) => {
    note(on ? 'hidden' : 'visible', on ? '' : `${seconds}s`)
    if (onPhone() && reachable()) c.line.sendJson({ t: 'away', on })
  },
  wake: () => { note('woken', `away=${c.back.awaySeconds}s`); const { line } = c; line.wake(state.paused).catch((e) => { if (call === c && c.line === line) micLost(e) }) },
})

function micLost(e) {
  if (e.code === 'closed') return
  note('mic-lost', `code=${e.code}`)
  set({ error: reasonOf(e), code: e.code || 'mic_busy', noMic: true, mic: null })
}

// -- during a call ------------------------------------------------------------------------------------------------
const applyMute = () => { if (call.line) call.line.muted = state.muted || state.paused }
function applyPause() {
  applyMute()
  if (!call.line) return
  call.line.hold(state.paused)
  call.line.sendJson({ t: 'pause', on: state.paused })
}

export function setMuted(on) {
  if (!call || state.noMic) return
  set({ muted: !!on })
  applyMute()
}

export function setPaused(on) {
  if (!call || state.starting || state.paused === !!on) return
  set({ paused: !!on })
  if (reachable()) applyPause()
}

export function sendText(text) {
  const said = String(text || '').trim()
  if (!said || !call || state.status !== 'listening') return
  if (state.paused) setPaused(false)
  call.back.heard()
  send({ t: 'text', text: said }) // the page shows it when the backend has taken it
}

const send = (message) => { if (call && call.line) call.line.sendJson(message) }
// `picture`: the address of a picture in this browser, for the conversation. The backend answers in the same order.
export function attach(kind, name, body, picture = '') {
  if (call) call.files.push({ name, picture })
  send({ t: 'attach', kind, name, body })
}
function pictureOf(c, name) {
  const i = c.files.findIndex((f) => f.name === name)
  return i < 0 ? '' : c.files.splice(i, 1)[0].picture
}

export const next = () => send({ t: 'next' })
export const stayOn = () => send({ t: 'stay' })

export function connect(to) {
  if (!call) return
  set({ error: '', code: '' })
  call.to = to || ''
  call.direct = null
  if (reachable()) send({ t: 'connect', to: call.to })
}

export async function micOn() {
  const c = call
  if (!c || !c.line || state.status !== 'listening') return
  const { line } = c
  set({ error: '', code: '' })
  try { await line.startMic(c.options.audio) } catch (e) { if (call === c && c.line === line) micLost(e) }
}

export function setOutput(id) {
  if (!call) return
  call.output = id || ''
  if (call.line) call.line.setOutput(call.output)
}

export const confirm = (event) => !!(call && call.line && state.pending) && call.line.confirm(state.pending, event)
export function reject() { if (call && call.line && state.pending) call.line.reject(state.pending) }
export function ptt(down) { if (call && call.line) call.line.ptt(down) }
export function tone() { if (call && call.line) call.line.tone() }

// -- the page -----------------------------------------------------------------------------------------------------
export function clearError() { if (!call) set({ error: '', code: '', stopReason: '' }) }
export function showError(text) { set({ error: String(text || ''), code: '' }) }

export function setTasks(view) {
  if (!view || (call && !state.sessionKey)) return
  const next = reduce(state, { ...view, t: 'tasks', ...(call ? { direct: state.direct, directKey: state.directKey } : {}) })
  if (!call && next.past.at !== state.past.at) next.lines = [] // they are in `past` now
  set(next)
}

export function forgetTalk(view) {
  if (call) return
  const next = view && Array.isArray(view.tasks) ? reduce(state, { ...view, t: 'tasks' }) : state
  set({ ...next, lines: [], past: (view && view.past) || NO_PAST })
}

export async function answer(api, item, text) {
  try { await api.post(`${apiBase}/tasks/reply`, { ...item.to, text, updated: item.stamp }) } catch (e) { return reasonOf(e) || 'The answer was not sent.' }
  const mine = { text, item }
  set({ answered: { ...state.answered, [item.fold]: mine }, about: item.task && state.about === item.task ? '' : state.about })
  setTimeout(() => {
    if (state.answered[item.fold] !== mine) return
    const { [item.fold]: _old, ...answered } = state.answered
    set({ answered })
  }, CHOSE_MS)
  return ''
}

// The owner pressed Allow or Reject on the card of one request. `mark` stands for exactly what the card showed. A second try with the same
// answer is the same press, so a request is never answered twice; after a lost connection that is safe to do.
const presses = new Map()
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, '0')).join('')
export async function approve(api, item, allow) {
  const { mark } = item.asks
  const which = `${mark} ${allow}`
  if (!presses.has(which)) presses.set(which, newId())
  try { await api.post(`${apiBase}/approvals`, { session: item.session, mark, answer: allow ? 'allow' : 'reject', press: presses.get(which) }) } catch (e) { return reasonOf(e) || 'It is not known whether this arrived. Look at the session.' }
  return ''
}

// Puts an item of Needs you away, or takes that back. A result is read; a question stays open in its session.
export async function dismiss(api, item, back = false) {
  try {
    if (item.isNew) await api.post(`${apiBase}/tasks/seen`, { task: item.task, updated: item.stamp })
    else await api.post(`${apiBase}/tasks/dismiss`, { ...item.to, updated: item.stamp, back })
  } catch (e) { return reasonOf(e) || 'It could not be dismissed.' }
  if (item.task && state.about === item.task) set({ about: '' })
  return ''
}

export async function startFromChip({ api, sessionKey, navigate, notify }) {
  let settings = null
  try { settings = await loadSettings(api, true) } catch (e) {
    const text = `Kiro Voice does not answer: ${reasonOf(e)}`
    showError(text)
    notify(text, { type: 'error' })
    return
  }
  if (!isReady(settings)) {
    notify('Set up Kiro Voice first.', { type: 'info' })
    navigate(PAGE)
    return
  }
  let deviceId = ''
  try { deviceId = localStorage.getItem('kiro-voice.micDeviceId') || '' } catch (_) { /* private window */ }
  const { provider, audioOutput } = settings.config
  await start({ api, provider, sessionKey, speakers: heardAloud(audioOutput), audio: { deviceId } })
  if (state.error) notify(state.error, { type: 'error' })
}
