import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { api, env, frame, install, last, micNode, settle, speakerNode } from './stubs/call-env.mjs'
import { Line } from '../ui/dist/line.mjs?v=dev'

let events
const make = () => new Line({ api, onEvent: (e) => { events.push(e); throw new Error('a view broke') } })
const of = (t) => events.filter((e) => e.t === t)
const pass = async (ms) => { mock.timers.tick(ms); await settle() }
const sounds = () => last().frames.filter((f) => f.type === 0)
async function started(more = {}) {
  const line = make()
  await line.start({ provider: 'nova', sessionKey: 'k', audio: { deviceId: 'desk' }, ...more })
  await pass(100)
  return line
}
beforeEach(() => { install(); mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1e12 }); events = []; Object.assign(env, { mics: [], contexts: [], nodes: [], streams: [], calls: [], stuck: false, refuseMic: [], refuseSink: [], refuseStream: null, refuseUp: [], holdMic: null }); api.open = true })
const quiet = () => { assert.ok(env.mics.every((t) => t.readyState === 'ended')); assert.ok(env.contexts.every((c) => c.state === 'closed')) }

test('starts in order and says what it opened', async () => {
  const line = await started({ again: true })
  const { device, ...first } = last().said[0]
  assert.match(device.microphone, /echo cancellation on, noise suppression off, automatic volume on, 48000 Hz/)
  assert.deepEqual(first, { t: 'start', again: true, provider: 'nova', sessionKey: 'k', timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone })
  assert.deepEqual(of('mic'), [{ t: 'mic', echoCancellation: true, noiseSuppression: false, autoGainControl: true, sampleRate: 48000 }])
  assert.equal(navigator.audioSession.type, 'play-and-record')
  line.close()
  quiet()
})
test('a phone that allows sound only with an open microphone gets it after a start', async () => {
  const line = make()
  env.stuck = true
  let give
  env.holdMic = new Promise((go) => { give = go })
  const ready = line.start({ audio: {} })
  await settle(); await pass(3000)
  env.stuck = false
  give(); env.holdMic = null
  await settle(); await pass(3000)
  await ready
  await settle()
  assert.equal(speakerNode().ctx.state, 'running')
  line.close()
})
test('a typed call opens no microphone until it is asked to', async () => {
  const line = await started({ mic: false })
  assert.equal(env.mics.length, 0)
  assert.equal(navigator.audioSession.type, 'auto')
  await line.startMic()
  assert.equal(env.asked.deviceId.exact, 'desk')
  line.close()
  quiet()
})
test('a start that fails releases everything and has a code', async () => {
  env.refuseMic = ['NotAllowedError']
  await assert.rejects(started({ audio: {} }), { code: 'mic_blocked' })
  quiet()
  await settle()
  assert.equal(last().frames.at(-1).type, 2)
  env.refuseStream = new Error('no net')
  await assert.rejects(started(), { code: 'connect' })
  quiet()
})
test('closing during a start leaves nothing open', async () => {
  api.open = false
  const line = make()
  const starting = assert.rejects(line.start({ audio: {} }), { code: 'closed' })
  await settle()
  line.close()
  last().say({ t: '_open', id: 'x'.repeat(32) })
  await starting
  await pass(1500)
  assert.equal(last().gone, true)
  quiet()
  api.open = true
  let give
  env.holdMic = new Promise((go) => { give = go })
  const other = make()
  const asking = assert.rejects(other.start({ audio: {} }), { code: 'closed' })
  await settle()
  other.close()
  give()
  await asking
  quiet()
})
test('levels, and silence when muted', async () => {
  const line = await started()
  micNode().say(frame(3000))
  assert.equal(of('level').at(-1).in, 0.5)
  micNode().say(frame(20000))
  assert.equal(of('level').at(-1).in, 1)
  line.muted = true
  micNode().say(frame(3000))
  assert.equal(of('level').at(-1).in, 0)
  await pass(100)
  assert.deepEqual(sounds().map((f) => new Int16Array(f.bytes.buffer)[0]), [3000, 20000, 0])
  assert.equal(sounds()[2].bytes.length, 3200)
  line.close()
})
test('frames are dropped while the uplink is deaf or too full', async () => {
  const line = await started()
  line.muteUplink(550)
  micNode().say(frame(3000))
  await pass(549)
  micNode().say(frame(3000))
  await pass(1)
  assert.equal(sounds().length, 0)
  env.refuseUp = ['hang']
  for (let i = 0; i < 60; i++) micNode().say(frame(3000))
  await pass(8000)
  await pass(200)
  await pass(100)
  assert.equal(sounds().length, 41) // 40 are 128,000 bytes: the next still fits under the limit
  line.close()
})
test('time to the first sound counts from the last speech, once', async () => {
  const line = await started()
  micNode().say(frame(601))
  mock.timers.tick(200)
  micNode().say(frame(600))
  mock.timers.tick(300)
  last().sound(frame(1, 10)); last().sound(frame(2, 10))
  await settle()
  micNode().say(frame(5000)) // the voice still speaks
  last().sound(frame(3, 10))
  await settle()
  assert.deepEqual(of('ttfa'), [{ t: 'ttfa', ms: 500 }])
  assert.deepEqual(speakerNode().got.map((b) => new Int16Array(b)[0]), [1, 2, 3])
  speakerNode().say({ level: 0.4 })
  speakerNode().say({ idle: true })
  await pass(100)
  assert.deepEqual(of('level').slice(-2), [{ t: 'level', out: 0.4 }, { t: 'level', out: 0 }])
  assert.deepEqual(last().told('playback'), [{ t: 'playback', idle: true }])
  line.close()
})
test('interrupted flushes; closed lets go of the microphone too', async () => {
  const line = await started()
  last().say({ t: 'interrupted' })
  await settle()
  assert.deepEqual(speakerNode().got, [{ flush: true }])
  last().say({ t: 'closed', reason: 'idle' })
  await settle()
  assert.equal(env.mics[0].readyState, 'ended')
  assert.deepEqual(of('closed'), [{ t: 'closed', reason: 'idle' }])
  line.close()
})
test('a lost connection releases the sound and is told once', async () => {
  const line = await started()
  last().say({ t: '_close', code: 4001 })
  await settle()
  assert.deepEqual(of('socket_closed'), [{ t: 'socket_closed', code: 4001, why: 'closed by the app' }])
  quiet()
  line.drop(); line.close()
  assert.equal(of('socket_closed').length, 1)
})
test('only a real click confirms', async () => {
  const line = await started()
  const pending = { pendingId: 'p', nonce: 'n' }
  assert.equal(line.confirm(pending, { isTrusted: false }), false)
  assert.equal(line.confirm(pending, undefined), false)
  assert.equal(line.confirm(null, { isTrusted: true }), false)
  assert.equal(line.confirm(pending, { isTrusted: true }), true)
  line.reject(pending)
  await pass(100)
  assert.deepEqual(last().said.slice(1), [{ t: 'confirm', pendingId: 'p', nonce: 'n' }, { t: 'reject', pendingId: 'p' }])
  line.close()
})
test('stop says so before it hangs up', async () => {
  const line = await started()
  line.stop(); line.close()
  await pass(100)
  assert.deepEqual(last().frames.slice(1).map((f) => (f.json ? f.json.t : f.type)), ['stop', 2])
  quiet()
})
test('wake: without a new awake the line counts as lost', async () => {
  const line = await started()
  last().say({ t: 'awake' })
  await settle()
  line.wake()
  micNode().say(frame(1))
  await pass(4999)
  assert.equal(last().told('wake').length, 1)
  assert.equal(of('socket_closed').length, 0)
  await pass(1)
  assert.deepEqual(of('socket_closed'), [{ t: 'socket_closed', code: 1006, why: 'no sign of life' }])
  quiet()
})
test('wake: answered, sound runs again unless held', async () => {
  const line = await started()
  env.contexts[0].state = 'suspended'
  line.wake(true)
  await settle()
  assert.equal(env.contexts[0].state, 'suspended')
  line.wake(false)
  await pass(100)
  micNode().say(frame(1))
  last().say({ t: 'awake' })
  await settle()
  await pass(10000)
  assert.equal(env.contexts[0].state, 'running')
  assert.equal(of('socket_closed').length, 0)
  assert.equal(env.mics.length, 1)
  line.close()
})
test('wake: a microphone the phone ended opens again, but never on a hidden page', async () => {
  const line = await started()
  env.mics[0].readyState = 'ended'
  await line.wake()
  assert.equal(env.mics.length, 2)
  assert.equal(env.mics[1].readyState, 'live')
  env.mics[1].readyState = 'ended'
  let give
  env.holdMic = new Promise((go) => { give = go })
  const waking = line.wake()
  await settle()
  document.visibilityState = 'hidden'
  give(); env.holdMic = null
  await waking
  assert.equal(env.mics[2].readyState, 'ended')
  assert.equal(of('mic').length, 2)
  await line.wake()
  assert.equal(env.mics.length, 3)
  document.visibilityState = 'visible'
  await line.wake()
  assert.equal(env.mics[3].readyState, 'live')
  env.mics[3].readyState = 'ended'
  env.refuseMic = ['NotReadableError']
  await assert.rejects(line.wake(), { code: 'mic_busy' })
  await line.wake() // the next time it is tried again
  assert.equal(env.mics.at(-1).readyState, 'live')
  line.close()
  quiet()
})
test('wake: only zeros for 2.5 s opens the microphone again', async () => {
  const line = await started()
  line.wake()
  await settle()
  last().say({ t: 'awake' })
  micNode().say(frame(0))
  await pass(2499)
  assert.equal(env.mics.length, 1)
  await pass(1)
  assert.equal(of('mic_silent').length, 1)
  assert.deepEqual(env.mics.map((t) => t.readyState), ['ended', 'live'])
  line.wake()
  await settle()
  micNode().say(frame(1))
  await pass(2500)
  line.wake()
  await pass(1000)
  line.wake() // a newer one takes over
  await pass(1500)
  assert.equal(of('mic_silent').length, 1)
  document.visibilityState = 'hidden'
  await pass(1000)
  assert.equal(env.mics.length, 2)
  line.close()
  await pass(5000)
  quiet()
})
test('health says what runs and when the microphone last gave a sound', async () => {
  const line = await started()
  micNode().say(frame(0))
  assert.equal(line.health(), 'track=live mic=running speaker=running link=open sound=never')
  micNode().say(frame(1))
  mock.timers.tick(4000)
  assert.match(line.health(), / sound=4s$/)
  line.close()
  assert.match(line.health(), /track=none .*link=closed/)
})
test('a chosen speaker that is gone is told', async () => {
  env.refuseSink = ['gone']
  const line = make()
  line.setOutput('gone')
  await line.start({ audio: {}, mic: false })
  assert.deepEqual(of('sink'), [{ t: 'sink', result: 'fallback' }])
  line.close()
})

const wave = (level) => speakerNode().say({ wave: Array(5).fill(level) })
const loudest = (f) => Math.max(...new Int16Array(f.bytes.slice().buffer))
test('with speakers, echo goes on as silence and the owner is let through while the voice plays', async () => {
  const line = await started({ speakers: 'speakers' })
  const step = async (played, heard) => { wave(played); micNode().say(frame(heard)); await pass(100) }
  for (let i = 0; i < 10; i++) await step(3000, 150)
  assert.equal(sounds().length, 10)
  assert.ok(sounds().slice(1).every((f) => loudest(f) === 0))
  for (let i = 0; i < 3; i++) await step(3000, 3000)
  assert.equal(loudest(sounds().at(-1)), 3000)
  assert.deepEqual(last().told('over'), [{ t: 'over', level: 3000, sound: 3000, echo: last().told('over')[0].echo }])
  line.close()
})
test('with the voice filter only what it lets through goes up; push to talk goes past it', async () => {
  let give
  const heard = []
  const filter = { onto: (send) => { give = send }, reset: () => heard.push('reset'), hear: (buffer, playing) => { heard.push(playing); return new ArrayBuffer(buffer.byteLength) } }
  const line = await started({ filter })
  assert.equal(last().said[0].filter, true, 'the backend is told')
  const first = () => new Int16Array(sounds().at(-1).bytes.buffer)[0]
  micNode().say(frame(3000)); await pass(100)
  assert.deepEqual([first(), heard.at(-1)], [0, false])
  give([frame(1000), frame(1100)]); await pass(100)
  assert.deepEqual(sounds().slice(-2).map((f) => new Int16Array(f.bytes.buffer)[0]), [1000, 1100])
  line.ptt(true)
  assert.equal(heard.at(-1), 'reset')
  micNode().say(frame(3000)); await pass(100)
  assert.equal(first(), 3000)
  line.ptt(false)
  micNode().say(frame(3000)); await pass(100)
  assert.equal(first(), 0)
  line.muted = true
  const before = sounds().length
  give([frame(1000)]); await pass(100)
  assert.equal(sounds().length, before, 'nothing late goes out of a closed microphone')
  line.close()
})
test('push to talk and a pause hold nothing back; a headset never does', async () => {
  const line = await started({ speakers: 'speakers' })
  const step = async () => { wave(3000); micNode().say(frame(150)); await pass(100); return loudest(sounds().at(-1)) }
  await step()
  assert.equal(await step(), 0)
  line.ptt(true)
  assert.equal(await step(), 150)
  line.ptt(false)
  await step()
  assert.equal(await step(), 0)
  await line.hold(true)
  assert.equal(await step(), 150)
  line.close()
  const other = await started()
  await step()
  assert.equal(await step(), 150)
  other.close()
})
test('speakers without interrupting: only silence while the voice plays, all of it afterwards', async () => {
  const line = await started({ speakers: 'speakers-only' })
  const step = async (played) => { wave(played); micNode().say(frame(3000)); await pass(100); return loudest(sounds().at(-1)) }
  for (let i = 0; i < 12; i++) assert.equal(await step(3000), 0)
  for (let i = 0; i < 8; i++) await step(0)
  assert.equal(await step(0), 3000)
  assert.deepEqual(last().told('over'), [])
  line.close()
})
