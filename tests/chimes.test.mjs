import test, { mock } from 'node:test'
import assert from 'node:assert/strict'
import { env, install, settle } from './stubs/call-env.mjs'
import { CHIME_MS, chime } from '../ui/dist/chimes.mjs?v=dev'

test('no Web Audio: no tone, no error', () => assert.equal(chime('start'), 0))

test('two notes, soft and quiet, then the context closes', async () => {
  install()
  mock.timers.enable({ apis: ['setTimeout'] })
  assert.equal(CHIME_MS, 300)
  assert.equal(chime('start'), 300)
  assert.deepEqual(env.tones.map((t) => t.frequency.value), [660, 880])
  const [a, b] = env.tones
  assert.ok(Math.abs(a.to - a.from - 0.14) < 1e-9 && Math.abs(b.from - a.to - 0.02) < 1e-9)
  assert.equal(chime('end', 'desk'), 300)
  await settle()
  assert.deepEqual(env.tones.slice(2).map((t) => t.frequency.value), [660, 440])
  assert.equal(env.contexts[1].sinkId, 'desk')
  mock.timers.tick(1000)
  assert.deepEqual(env.contexts.map((c) => c.state), ['closed', 'closed'])
  mock.timers.reset()
})
test('a browser that refuses is no error', () => {
  globalThis.AudioContext = class { constructor() { throw new Error('too many') } }
  assert.equal(chime('start'), 0)
})
