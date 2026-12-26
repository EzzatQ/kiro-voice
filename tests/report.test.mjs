import test, { mock } from 'node:test'
import assert from 'node:assert/strict'
import { install, show } from './stubs/call-env.mjs'

install()
mock.timers.enable({ apis: ['Date'], now: 1e12 })
const report = await import('../ui/dist/report.mjs?v=dev')
const copy = await import('../ui/dist/report.mjs?v=other')
const sent = []
const api = { post: async (url, body) => { sent.push([url, body]); throw new Error('the log is down') } }

test('waits for the api, ten at most, then sends', () => {
  for (let i = 0; i < 12; i++) assert.equal(report.clientLog({ module: 'm', event: 'e' + i }), false)
  report.setApi(api)
  assert.equal(sent.length, 10)
  assert.equal(sent[0][0], '/apps/kiro-voice/api/clientlog')
})
test('twenty a minute, the rest is dropped', () => {
  for (let i = 0; i < 10; i++) assert.equal(report.clientLog({ event: 'x' }), true)
  assert.equal(report.clientLog({ event: 'x' }), false)
  mock.timers.tick(60000)
  assert.equal(report.clientLog({ event: 'x' }), true)
})
test('exactly these fields, each within its limit', () => {
  const error = new Error('line one\nline two ' + 'x'.repeat(300))
  const p = report.payloadOf({ module: 'm'.repeat(40), event: 'e'.repeat(40), msg: 'other', error, storeBuild: 'b'.repeat(50), keys: Array(50).fill('k'.repeat(40)) })
  assert.deepEqual(Object.keys(p), ['build', 'page', 'module', 'event', 'msg', 'stack', 'storeBuild', 'keys'])
  assert.deepEqual([p.module.length, p.event.length, p.msg.length, p.storeBuild.length, p.keys.length, p.keys[0].length], [32, 24, 200, 40, 40, 32])
  assert.ok(p.msg.startsWith('line one line two'))
  assert.ok(p.stack.length > 0 && p.stack.length <= 3 && p.stack.every((l) => l.startsWith('at ') && l.length <= 160 && !l.includes('line two')))
  assert.equal(report.payloadOf({ msg: 'a\u0000b' }).msg, 'a b')
})
test('nothing it is given can make it throw', () => {
  assert.equal(typeof report.clientLog(null), 'boolean')
  assert.doesNotThrow(() => report.clientLog({ get msg() { throw new Error('no') } }))
})
test('one note per change of visibility, with two copies of the module', () => {
  mock.timers.tick(60000)
  copy.setApi(api)
  sent.length = 0
  show('hidden')
  show('visible')
  assert.deepEqual(sent.map(([, b]) => [b.module, b.event]), [['page', 'vis-hidden'], ['page', 'vis-visible']])
})
