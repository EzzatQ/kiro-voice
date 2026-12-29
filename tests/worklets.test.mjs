import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'

function load(name) {
  const posts = []
  let made = null
  const known = {}
  class AudioWorkletProcessor { constructor() { this.port = { onmessage: null, postMessage: (m, t) => posts.push([m, t]) } } }
  vm.runInNewContext(readFileSync(new URL(`../ui/dist/${name}`, import.meta.url), 'utf8'), { AudioWorkletProcessor, registerProcessor: (n, c) => { known[n] = c }, Int16Array, Math })
  const [id] = Object.keys(known)
  made = new known[id]()
  return { id, posts, node: made }
}
const play = (s, blocks) => { const out = []; for (let i = 0; i < blocks; i++) { const block = new Float32Array(128); s.node.process([], [[block]]); out.push(...block) } return out }

test('the microphone comes in transferred frames of 1600, clamped', () => {
  const m = load('mic-worklet.js')
  assert.equal(m.id, 'kv-mic')
  m.node.process([[]])
  const loud = new Float32Array(128).fill(2)
  const low = new Float32Array(128).fill(-2)
  for (let i = 0; i < 12; i++) m.node.process([[loud, low]])
  assert.equal(m.posts.length, 0)
  m.node.process([[low]])
  const [[buffer, transfer]] = m.posts
  assert.equal(buffer.byteLength, 3200)
  assert.equal(transfer[0], buffer)
  const s = new Int16Array(buffer)
  assert.deepEqual([s[0], s[1535], s[1536], s[1599]], [32767, 32767, -32768, -32768])
})
test('a minute of speech in a burst plays complete and in order', () => {
  const s = load('speaker-worklet.js')
  const total = 24000 * 60
  for (let at = 0; at < total; at += 12000) s.node.port.onmessage({ data: Int16Array.from({ length: 12000 }, (_, i) => (at + i) % 30000).buffer })
  const out = play(s, Math.ceil(total / 128) + 2)
  let wrong = 0
  for (let i = 0; i < total; i++) if (Math.round(out[i] * 32768) !== i % 30000) wrong += 1
  assert.equal(wrong, 0)
  assert.ok(out.slice(total).every((x) => x === 0))
  assert.equal(s.posts.filter(([m]) => m.idle).length, 1)
})
test('says how loud it is every 100 ms, only while it sounds', () => {
  const s = load('speaker-worklet.js')
  play(s, 100)
  assert.equal(s.posts.filter(([m]) => !m.wave).length, 0)
  s.node.port.onmessage({ data: new Int16Array(4800).fill(-16384).buffer })
  play(s, 100)
  const levels = s.posts.filter(([m]) => m.level !== undefined).map(([m]) => m.level)
  assert.ok(levels.length >= 1 && levels.length <= 2 && levels.every((x) => x === 0.5))
})
test('flushing empties it and says so once', () => {
  const s = load('speaker-worklet.js')
  s.node.port.onmessage({ data: { flush: true } })
  assert.equal(s.posts.length, 0)
  s.node.port.onmessage({ data: new Int16Array(4800).fill(1000).buffer })
  play(s, 1)
  s.node.port.onmessage({ data: { flush: true } })
  assert.ok(play(s, 5).every((x) => x === 0))
  assert.equal(s.posts.filter(([m]) => m.idle).length, 1)
})
test('says how loud each 20 ms were, also in silence', () => {
  const s = load('speaker-worklet.js')
  play(s, 19)
  assert.equal(JSON.stringify(s.posts), '[[{"wave":[0,0,0,0,0]},null]]')
  s.node.port.onmessage({ data: new Int16Array(24000).fill(-1000).buffer })
  play(s, 60)
  assert.equal(String(s.posts.filter(([m]) => m.wave).at(-1)[0].wave.map(Math.round)), '1000,1000,1000,1000,1000')
})
test('held back, it is silent and keeps its place; flushing ends that', () => {
  const s = load('speaker-worklet.js')
  const say = (data) => s.node.port.onmessage({ data })
  say(new Int16Array(1280).fill(1000).buffer)
  assert.ok(play(s, 1).every((x) => x > 0))
  say({ hush: true })
  say(new Int16Array(128).fill(2000).buffer)
  assert.ok(play(s, 40).every((x) => x === 0))
  assert.equal(s.posts.filter(([m]) => m.idle).length, 0)
  say({ hush: false })
  assert.equal(play(s, 12).filter((x) => x > 0).length, 1280)
  say({ hush: true })
  say({ flush: true })
  say(new Int16Array(128).fill(1000).buffer)
  assert.ok(play(s, 1).every((x) => x > 0))
})
