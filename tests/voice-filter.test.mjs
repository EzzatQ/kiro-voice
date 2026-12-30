import test, { beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { env, install } from './stubs/call-env.mjs'

install()
const { LIMITS, VoiceFilter, kind, limitsOf, taught } = await import('../ui/dist/voice-filter.mjs?v=dev')
const { MODEL } = await import('../ui/dist/voice-model.mjs?v=dev')

const settle = () => new Promise((go) => setTimeout(go, 5))
const voice = (more) => ({ model: MODEL, print: [1, 0], at: 1, ...more })
const loud = () => Int16Array.from({ length: 1600 }, (_, i) => (i % 2 ? 4000 : -4000)).buffer
const silent = (b) => new Int16Array(b).every((x) => x === 0)
let told
beforeEach(() => { told = []; env.phone = false })
const make = (voices, open = async () => async () => Float32Array.of(1, 0), more = {}) => new VoiceFilter({ api: { get: async () => ({ voices }) }, tell: (e) => told.push(e), open, ...more })
const states = () => told.filter((e) => e.t === 'filter').map((e) => e.state)

test('nobody is heard until it is ready, then only the owner', async () => {
  let ready
  const f = make({ computer: voice() }, () => new Promise((go) => { ready = go }))
  assert.ok(silent(f.hear(loud(), false)))
  await settle()
  ready(async () => Float32Array.of(1, 0))
  await settle()
  assert.deepEqual(states(), ['loading', 'on'])
  const out = []
  f.onto((list) => out.push(...list.filter((b) => !silent(b))))
  for (let i = 0; i < 5; i++) f.hear(new ArrayBuffer(3200), false)
  for (let i = 0; i < 20; i++) { const b = f.hear(loud(), false); if (!silent(b)) out.push(b); await settle() }
  assert.equal(out.length, 20)
})
test('without a voice, with one of another model, or when the model does not load, the microphone stays closed', async () => {
  for (const [voices, open, why] of [[{}, undefined, /does not know your voice/], [{ computer: voice({ model: 'older' }) }, undefined, /does not know your voice/], [{ computer: voice() }, async () => { throw new Error('no room') }, /no room/]]) {
    told = []
    const f = make(voices, open)
    await settle()
    assert.deepEqual(states(), ['loading', 'failed'])
    assert.match(told.at(-1).why, why)
    assert.ok(silent(f.hear(loud(), false)))
    const b = loud()
    f.skip()
    assert.equal(f.hear(b, false), b, 'only the owner can go on without it')
    assert.equal(states().at(-1), 'off')
  }
})
test('it goes by the limits that the owner chose', async () => {
  for (const [match, through] of [[0.6, false], [0.4, true]]) {
    const f = make({ computer: voice() }, async () => async () => Float32Array.of(0.5, 0.866), { limits: { match, short: match } })
    await settle()
    const out = []
    f.onto((list) => out.push(...list))
    for (let i = 0; i < 5; i++) f.hear(new ArrayBuffer(3200), false)
    for (let i = 0; i < 18; i++) { f.hear(loud(), false); await settle() }
    assert.equal(out.length > 0, through)
  }
})
test('a model that breaks during the call closes the microphone', async () => {
  const f = make({ computer: voice() }, async () => async () => { throw new Error('gone') })
  await settle()
  for (let i = 0; i < 5; i++) f.hear(new ArrayBuffer(3200), false)
  for (let i = 0; i < 15; i++) { assert.ok(silent(f.hear(loud(), false))); await settle() }
  assert.equal(states().at(-1), 'failed')
})
test('the phone has a voice of its own, and takes the one of the computer until then', async () => {
  const asked = []
  const open = async () => async () => { asked.push(1); return Float32Array.of(0, 1) }
  env.phone = true
  assert.equal(kind(), 'phone')
  for (const [voices, through] of [[{ computer: voice(), phone: voice({ print: [0, 1] }) }, true], [{ computer: voice() }, false]]) {
    const f = make(voices, open)
    await settle()
    const out = []
    f.onto((list) => out.push(...list))
    for (let i = 0; i < 5; i++) f.hear(new ArrayBuffer(3200), false)
    for (let i = 0; i < 18; i++) { f.hear(loud(), false); await settle() }
    assert.equal(out.length > 0, through)
  }
  assert.deepEqual([limitsOf(), limitsOf({ voiceMatch: 60, voiceShort: 30 })], [LIMITS, { match: 0.6, short: 0.3 }])
  assert.deepEqual([taught(null), taught({ voice: {} }), taught({ voice: { phone: 5 } })], [false, false, true])
})
