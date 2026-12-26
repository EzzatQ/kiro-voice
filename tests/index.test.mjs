import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { failure, makeApi, settingsOf } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle, text } = await import('./stubs/react-tree.mjs')
const { host, reset, said, setState } = await import('./stubs/pages-host.mjs')
const I = await import('../ui/dist/index.mjs?v=dev')
const Panel = (await import('../ui/dist/panel.mjs?v=dev')).default

const answers = {}
beforeEach(() => {
  reset(); mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'setInterval'] })
  window.location.search = ''
  Object.assign(answers, { 'GET /settings': settingsOf(), 'GET /tasks': {}, 'GET /briefing': { at: 0, chat: {} }, 'GET /aws/profiles': { profiles: [], regions: [] } })
  host.api = makeApi(answers)
  host.answers.navigate = (url) => { window.location.search = url.slice('/apps/kiro-voice'.length) }
})
const open = async () => { const ui = render(h(I.default)); await settle(); return ui }
const title = (ui) => text(ui.get('h1'))
const loads = () => said('loadSettings').length

test('the address names the view', () => {
  assert.equal(I.initialTab('?tab=settings&at=limits'), 'settings')
  assert.equal(I.initialTab('?tab=other'), 'call')
  assert.equal(I.initialTab(''), 'call')
  assert.equal(I.sectionOf('?tab=settings&at=limits'), 'limits')
})
test('call, Settings, back; settings are read fresh each time and the small control is told', async () => {
  const ui = await open()
  assert.ok(ui.has('Start call'))
  assert.equal(loads(), 1)
  assert.equal(said('setHome').at(-1)[0], true)
  assert.equal(said('clientLog')[0][0].storeBuild, 'stub')
  ui.button('Settings').props.onClick(); await settle()
  assert.equal(title(ui), 'Settings')
  assert.deepEqual(said('navigate'), [['/apps/kiro-voice?tab=settings']])
  assert.equal(loads(), 2)
  assert.equal(said('setHome').at(-1)[0], false)
  window.location.search = ''; window.fire('popstate'); await settle()
  assert.ok(ui.has('Start call'))
  assert.equal(loads(), 3)
  said('setHome').at(-1)[1](); await settle()
  ui.unmount()
  assert.deepEqual(said('setHome').at(-1), [false])
  assert.equal(window.count('popstate'), 0)
})
test('it opens at a section, and says "Back to the call" while one runs', async () => {
  window.location.search = '?tab=settings&at=limits'
  setState({ status: 'listening', stay: true })
  const ui = await open()
  assert.equal(ui.button('Limits and cost').props['aria-current'], 'true')
  assert.ok(ui.has('Back to the call'))
})
test('set-up is shown until the first call', async () => {
  answers['GET /settings'] = settingsOf({}, { ready: false })
  const ui = await open()
  assert.match(ui.text(), /Set up your first call/)
  answers['GET /settings'] = settingsOf()
  ui.button('Settings').props.onClick(); await settle()
  ui.button('Back').props.onClick(); await settle()
  assert.match(ui.text(), /Google API key|Use the saved key|Sound check/)
  setState({ starting: true }); await settle()
  setState({ starting: false }); await settle()
  assert.ok(ui.has('Start call'))
})
test('not answering, then again', async () => {
  answers['GET /settings'] = failure(502, { error: 'down' })
  const ui = await open()
  assert.match(ui.text(), /does not answer.*down/)
  assert.equal(said('setHome').at(-1)[0], false)
  answers['GET /settings'] = settingsOf()
  ui.button('Try again').props.onClick(); await settle()
  assert.ok(ui.has('Start call'))
})
test('the head is marked during a call, so that a narrow screen can hide it', async () => {
  setState({ status: 'listening', stay: true })
  const ui = await open()
  assert.match(ui.get('header').props.className, /live/)
})
test('the tab beside a session: logs its load and never starts', async () => {
  let ui = render(h(Panel)); await settle()
  assert.deepEqual(said('clientLog')[0][0], { module: 'panel', event: 'load', storeBuild: 'stub' })
  assert.match(ui.text(), /Talk to this session/)
  assert.deepEqual(said('start'), [])
  host.info = {}
  host.query = null
  ui = render(h(Panel))
  assert.match(ui.text(), /Open a session/)
})
