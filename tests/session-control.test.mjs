import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { makeApi } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle } = await import('./stubs/react-tree.mjs')
const { calls, host, reset, said, setState } = await import('./stubs/pages-host.mjs')
const Chip = (await import('../ui/dist/session-control.mjs?v=dev')).default

let at = 1e12
beforeEach(() => { reset(); at += 10000; mock.timers.reset(); mock.timers.enable({ apis: ['Date'], now: at }); host.api = makeApi({}) })
const click = (key = 'dashboard:a1', onClose = () => calls.push(['close'])) => render(h(Chip, { session: { sessionKey: key }, onClose }))
const order = () => calls.map((c) => c[0]).filter((n) => ['close', 'stop', 'ensureSession', 'startFromChip'].includes(n))

test('a click closes the popover, then starts', async () => {
  const ui = click(); await settle()
  assert.equal(ui.text(), '')
  assert.deepEqual(order(), ['close', 'ensureSession', 'startFromChip'])
  assert.equal(said('startFromChip')[0][0].sessionKey, 'dashboard:a1')
  assert.equal(typeof said('setHostRefresh')[0][0], 'function')
  assert.deepEqual(said('setQueryClient')[0], [host.query, null])
  const load = said('clientLog').find((x) => x[0].event === 'load')[0]
  assert.equal(load.storeBuild, 'stub')
  assert.ok(load.keys.includes('startFromChip'))
})
test('a click during its call stops it; during another it starts here', () => {
  for (const s of [{ starting: true }, { status: 'listening' }, { status: 'reconnecting' }]) {
    reset(); mock.timers.tick(1000)
    setState({ sessionKey: 'a1', ...s }); click()
    assert.deepEqual(order(), ['close', 'stop'])
  }
  reset(); mock.timers.tick(1000)
  setState({ sessionKey: 'b2', status: 'listening' }); click()
  assert.deepEqual(order(), ['close', 'ensureSession', 'startFromChip'])
})
test('two mounts within 400 ms are one click', () => {
  click(); mock.timers.tick(399); click()
  assert.equal(said('startFromChip').length, 1)
  assert.equal(order().filter((x) => x === 'close').length, 2)
  mock.timers.tick(1); click()
  assert.equal(said('startFromChip').length, 2)
})
test('helpers that throw do not stop Talk; no query client is told', () => {
  for (const n of ['setApi', 'setHostRefresh', 'setQueryClient', 'ensureSession', 'clientLog']) host.answers[n] = () => { throw new Error('old') }
  host.query = null
  click()
  assert.equal(said('startFromChip').length, 1)
  assert.match(said('setQueryClient')[0][1].message, /no client/)
})
test('the call shows beside the chat only once it begins, with the name of the Bot', async () => {
  host.api = makeApi({ 'GET /tasks': { tasks: [] } })
  render(h(Chip, { session: { sessionKey: 'dashboard:member-x', member: { name: 'Planner' } }, onClose: () => {} })); await settle()
  assert.deepEqual(said('setSession'), [])
  const [o] = said('startFromChip')[0]
  assert.equal(o.member, 'Planner')
  o.onStart(); await settle()
  assert.equal(said('setSession').length, 1)
  assert.deepEqual(said('setTasks'), [[{ tasks: [] }]])
})
test('errors name both builds', async () => {
  host.answers.startFromChip = async () => { throw new Error('nope') }
  click(); await settle()
  assert.match(said('notify')[0][0], /chip stub, store stub\): nope/)
  mock.timers.tick(1000)
  host.answers.startFromChip = () => { throw new Error('odd') }
  assert.throws(() => click(), /chip stub, store stub\): odd/)
})
