import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { env, install, micNode, settle, speakerNode } from './stubs/call-env.mjs'
import { Mic, Speaker, declareAudio, micError, openMic } from '../ui/dist/call-audio.mjs?v=dev'

beforeEach(() => { install(); mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout'] }); Object.assign(env, { mics: [], contexts: [], nodes: [], stuck: false, refuseMic: [], refuseSink: [], holdMic: null }) })

test('each refusal has its code and a sentence', () => {
  const of = (name) => micError(new DOMException('x', name)).code
  assert.equal(micError(null).code, 'no_https')
  assert.deepEqual(['NotAllowedError', 'SecurityError', 'NotFoundError', 'OverconstrainedError', 'NotReadableError', 'AbortError'].map(of), ['mic_blocked', 'mic_blocked', 'no_mic', 'no_mic', 'mic_busy', 'mic_busy'])
  assert.match(micError(null).message, /HTTPS/)
  const e = micError(new Error('x'))
  assert.equal(micError(e), e)
})
test('a chosen microphone that is gone gives way to any other', async () => {
  env.refuseMic = ['OverconstrainedError']
  await openMic({ deviceId: { exact: 'gone' }, noiseSuppression: true })
  assert.deepEqual(env.asked, { noiseSuppression: true })
  env.refuseMic = ['NotAllowedError']
  await assert.rejects(openMic({ deviceId: { exact: 'x' } }), { name: 'NotAllowedError' })
  navigator.mediaDevices = undefined
  await assert.rejects(openMic({}), { code: 'no_https' })
})
test('opens as asked, gives frames, and closes everything', async () => {
  const frames = []
  const mic = new Mic((f) => frames.push(f))
  const got = await mic.open({ deviceId: 'desk', echoCancellation: false })
  assert.deepEqual(env.asked, { deviceId: { exact: 'desk' }, echoCancellation: false, noiseSuppression: true, autoGainControl: true, channelCount: 1 })
  assert.deepEqual(got, { echoCancellation: true, noiseSuppression: false, autoGainControl: true, sampleRate: 48000 })
  assert.equal(env.contexts[0].sampleRate, 16000)
  assert.match(env.contexts[0].modules[0], /mic-worklet\.js\?v=.+$/)
  micNode().say('frame')
  assert.deepEqual(frames, ['frame'])
  assert.equal(mic.ended, false)
  mic.close()
  assert.deepEqual([mic.ended, env.contexts[0].state], [true, 'closed'])
})
test('a microphone that comes after the end is released at once', async () => {
  let give
  env.holdMic = new Promise((go) => { give = go })
  const mic = new Mic(() => {})
  const opening = assert.rejects(mic.open({}), { code: 'closed' })
  mic.close()
  give()
  await opening
  assert.equal(env.mics[0].readyState, 'ended')
  assert.equal(env.contexts.length, 0)
})
test('a context that waits for a touch is not waited for, and resumes at the next one', async () => {
  env.stuck = true
  const s = new Speaker({ onIdle() {}, onLevel() {}, onSink() {} })
  let opened = false
  s.open('').then(() => { opened = true })
  await settle()
  assert.equal(opened, false)
  mock.timers.tick(1000)
  await settle()
  assert.equal(opened, true)
  env.stuck = false
  const before = env.contexts[0].resumes
  document.fire('pointerup')
  document.fire('touchend')
  await settle()
  assert.deepEqual([env.contexts[0].resumes - before, env.contexts[0].state, document.count()], [1, 'running', 0])
  s.close()
})
test('the speaker plays, flushes, holds, and tells', async () => {
  const told = []
  const s = new Speaker({ onIdle: () => told.push('idle'), onLevel: (l) => told.push(l), onSink: (r) => told.push(r) })
  env.refuseSink = ['gone']
  await s.open('gone')
  assert.equal(env.contexts[0].sampleRate, 24000)
  const buffer = new ArrayBuffer(4)
  s.play(buffer)
  s.flush()
  assert.deepEqual(speakerNode().got, [buffer, { flush: true }])
  speakerNode().say({ level: 0.5 })
  speakerNode().say({ idle: true })
  await s.use('desk')
  assert.deepEqual(told, ['fallback', 0.5, 'idle'])
  await s.hold(true)
  assert.equal(env.contexts[0].state, 'suspended')
  await s.run()
  assert.equal(env.contexts[0].state, 'suspended')
  await s.hold(false)
  assert.equal(env.contexts[0].state, 'running')
  s.close()
  assert.equal(env.contexts[0].state, 'closed')
})
test('declaring what the page does is never an error', () => {
  declareAudio('play-and-record')
  assert.equal(navigator.audioSession.type, 'play-and-record')
  navigator.audioSession = Object.freeze({ type: 'auto' })
  assert.doesNotThrow(() => declareAudio('auto'))
  navigator.audioSession = undefined
  assert.doesNotThrow(() => declareAudio('auto'))
})
