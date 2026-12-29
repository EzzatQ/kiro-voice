import test, { afterEach, beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { failure, makeApi, settingsOf } from './stubs/pages-setup.mjs'
const { createElement: h, render: draw, settle } = await import('./stubs/react-tree.mjs')
const { host, reset, said, setState } = await import('./stubs/pages-host.mjs')
const { ConfirmCard, VoiceControls, sameSession } = await import('../ui/dist/session-panel.mjs?v=dev')

const drawn = []
const render = (el) => { const ui = draw(el); drawn.push(ui); return ui }
afterEach(() => drawn.splice(0).forEach((ui) => ui.unmount()))
beforeEach(() => { reset(); document.visibilityState = 'visible'; mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'setInterval', 'Date'], now: 1e12 }) })
const pending = { pendingId: 'p1', title: 'Login tests', text: 'Run them', keyTail: 'f00d', relay: false, targetPendingApproval: false }
const KEY = 'dashboard:a1'
const send = (ui) => ui.button('Send')
const tick = async (ms) => { mock.timers.tick(ms); await settle() }

test('no card without a request', () => { assert.equal(render(h(ConfirmCard, { pending: null })).text(), '') })
test('the card names the session and opens Send after 1.5 seconds', async () => {
  const ui = render(h(ConfirmCard, { pending }))
  assert.equal(ui.role('alertdialog').length, 1)
  assert.match(ui.text(), /Login tests.*f00d/)
  assert.match(ui.text(), /Run them/)
  assert.match(ui.text(), /The voice wrote this/)
  await tick(1499)
  assert.equal(send(ui).props.disabled, true)
  send(ui).props.onClick({ nativeEvent: {} })
  assert.deepEqual(said('confirm'), [])
  await tick(1)
  assert.equal(send(ui).props.disabled, false)
  const click = { isTrusted: true }
  send(ui).props.onClick({ nativeEvent: click }); await settle()
  assert.equal(said('confirm')[0][0], click)
  assert.equal(ui.role('alertdialog').length, 1)
  assert.equal(send(ui).props.disabled, true)
  ui.button('Cancel').props.onClick()
  assert.equal(said('reject').length, 1)
})
test('the card says when it starts a session and how many wait behind it', async () => {
  const ui = render(h(ConfirmCard, { pending: { ...pending, title: 'Trip plan', newSession: true, behind: 2 } }))
  assert.match(ui.text(), /Start a new session: Trip plan\?/)
  assert.match(ui.text(), /2 more after this/)
})
test('another card starts again, and a hidden page does not count', async () => {
  const ui = render(h(ConfirmCard, { pending }))
  await tick(1500)
  ui.show(h(ConfirmCard, { pending: { ...pending, pendingId: 'p2', relay: true, targetPendingApproval: true } }))
  assert.equal(send(ui).props.disabled, true)
  assert.match(ui.text(), /your own words/)
  assert.match(ui.text(), /waiting for your approval/)
  document.visibilityState = 'hidden'; document.fire('visibilitychange'); await tick(5000)
  assert.equal(send(ui).props.disabled, true)
  document.visibilityState = 'visible'; document.fire('visibilitychange'); await tick(1499)
  assert.equal(send(ui).props.disabled, true)
  await tick(1)
  assert.equal(send(ui).props.disabled, false)
  ui.unmount()
  assert.equal(document.count('visibilitychange'), 0)
})

const nav = []
const open = async (answers = {}) => { nav.length = 0; const api = makeApi({ 'GET /settings': settingsOf(), 'GET /tasks': { tasks: [] }, ...answers }); const ui = render(h(VoiceControls, { api, sessionKey: KEY, navigate: (x) => nav.push(x) })); await settle(); return { ui, api } }
test('ready: names the session, starts only when asked, and ends with the page', async () => {
  setState({ sessions: [{ key: 'a1', title: 'Billing' }] })
  const { ui } = await open()
  assert.deepEqual(said('ensureSession'), [[KEY]])
  assert.equal(said('setTasks').length, 1)
  assert.match(ui.text(), /Talk to Billing/)
  assert.deepEqual(said('start'), [])
  ui.button('Start talking').props.onClick()
  const [o] = said('start')[0]
  assert.equal(o.sessionKey, KEY)
  assert.equal(o.stay, false)
  assert.equal(o.provider, 'gemini')
})
test('a call that stays is left alone; the general one can be opened', async () => {
  setState({ status: 'listening', stay: true })
  const { ui } = await open()
  assert.deepEqual(said('ensureSession'), [])
  assert.match(ui.text(), /You are talking to Kiro Voice/)
  ui.button('Open the call').props.onClick()
  assert.deepEqual(nav, ['/apps/kiro-voice'])
  ui.button('Talk to this session').props.onClick()
  assert.equal(said('stop').length, 1)
  assert.equal(said('start').length, 1)
})
test('not answering, then answering; not set up', async () => {
  let first = true
  let { ui } = await open({ 'GET /settings': () => (first ? failure(502, { error: 'down' }) : settingsOf({}, { ready: false })) })
  assert.match(ui.text(), /does not answer.*down/)
  first = false
  ui.button('Try again').props.onClick(); await settle()
  ui.button('Set it up').props.onClick()
  assert.deepEqual(nav, ['/apps/kiro-voice'])
})
test('after a failure it says what to do, for this session only', async () => {
  setState({ sessionKey: 'a1', code: 'no_key', error: 'missing', lines: [{ role: 'user', text: 'hello', done: true }] })
  let { ui } = await open()
  assert.match(ui.text(), /The API key is missing/)
  assert.match(ui.text(), /hello/)
  ui.button('Add the key').props.onClick()
  assert.deepEqual(nav, ['/apps/kiro-voice?tab=settings&at=service'])
  setState({ sessionKey: 'other' })
  ui = (await open()).ui
  assert.doesNotMatch(ui.text(), /missing|hello/)
})
test('in the call: the words, notices and the card, even when settings cannot be read', async () => {
  setState({ status: 'listening', sessionKey: KEY, since: 1, lines: [{ role: 'user', text: 'hello' }], notice: 'Speaker is gone', error: 'Too fast', pending })
  const { ui } = await open({ 'GET /settings': failure(500, {}) })
  for (const s of [/hello/, /Speaker is gone/, /Too fast/, /Login tests/, /End call/]) assert.match(ui.text(), s)
})
test('holding Space talks, but not in a field or on a button', async () => {
  setState({ status: 'listening', sessionKey: KEY, since: 1 })
  const { ui } = await open()
  const key = (inside, more = {}) => ({ code: 'Space', target: { closest: () => inside }, preventDefault() { this.stopped = true }, ...more })
  window.fire('keydown', key({}))
  window.fire('keydown', key(null, { altKey: true }))
  window.fire('keydown', key(null, { repeat: true }))
  assert.deepEqual(said('ptt'), [])
  window.fire('keydown', key(null)); window.fire('keydown', key(null, { repeat: true }))
  assert.deepEqual(said('ptt'), [[true]])
  window.fire('keyup', key(null))
  assert.deepEqual(said('ptt'), [[true], [false]])
  window.fire('keydown', key(null)); window.fire('blur')
  window.fire('keydown', key(null)); ui.unmount()
  assert.deepEqual(said('ptt').at(-1), [false])
  assert.equal(window.count('keydown'), 0)
})
test('keys with and without the prefix are one session', () => { assert.ok(sameSession('dashboard:a', 'a')); assert.ok(!sameSession('a', 'b')) })
