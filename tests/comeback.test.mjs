import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { install, settle, show } from './stubs/call-env.mjs'
import { Comeback } from '../ui/dist/comeback.mjs?v=dev'

let log
let tries
let back
// In steps: within one tick every timer sees the time at its end, which is what a sleeping computer looks like.
const pass = async (ms) => { for (; ms > 1000; ms -= 1000) mock.timers.tick(1000); mock.timers.tick(ms); await settle() }
const count = (x) => log.filter((l) => l === x).length
beforeEach(() => {
  install(); mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'setInterval', 'Date'], now: 1e12 })
  log = []; tries = []
  back = new Comeback({ attempt: () => new Promise((yes, no) => { log.push('try'); tries.push({ yes, no: (code) => no(Object.assign(new Error('x'), { code })) }) }), takeBack: () => log.push('takeBack'), wake: () => log.push('wake'), back: () => log.push('back'),
    giveUp: () => { log.push('giveUp'); back.stop() }, tooLong: () => { log.push('tooLong'); back.stop() }, away: () => {}, failed: () => {}, idleMs: () => 180000, running: () => !back.busy })
})

test('tries after 0, 1.5, 4 and 8 s, then gives up', async () => {
  back.lost()
  assert.equal(count('try'), 1)
  let n = 1
  for (const ms of [1500, 4000, 8000]) {
    tries.at(-1).no('connect'); await settle()
    await pass(ms - 1); assert.equal(count('try'), n)
    await pass(1); assert.equal(count('try'), ++n)
  }
  tries.at(-1).no('mic_busy'); await settle()
  assert.equal(count('giveUp'), 1)
})
test('a microphone that wants a tap gives up at once', async () => {
  back.lost()
  tries[0].no('mic_blocked'); await settle()
  assert.deepEqual(log, ['try', 'giveUp'])
})
test('breaking again within 30 s begins at the second try', async () => {
  back.lost(); tries[0].yes(); await settle()
  assert.equal(count('back'), 1)
  await pass(29999)
  back.lost()
  assert.equal(count('try'), 1)
  await pass(1500)
  assert.equal(count('try'), 2)
  tries[1].yes(); await settle()
  await pass(30000)
  back.lost()
  assert.equal(count('try'), 3)
  back.stop()
})
test('only while the page can be seen; hiding takes a try back uncounted', async () => {
  show('hidden'); back.lost()
  await pass(20000)
  assert.equal(count('try'), 0)
  show('visible')
  assert.equal(count('try'), 1)
  for (let i = 0; i < 6; i++) { show('hidden'); await settle(); show('visible') }
  assert.deepEqual([count('try'), count('takeBack'), count('giveUp')], [7, 6, 0])
  tries[0].yes(); await settle() // the first one, long taken back
  assert.equal(count('back'), 0)
  tries.at(-1).no('connect'); await settle()
  await pass(1000)
  show('hidden'); show('visible') // coming back does not wait
  assert.equal(count('try'), 8)
  back.stop()
})
test('away longer than the limit in all', async () => {
  show('hidden')
  await pass(100000)
  back.lost()
  await pass(79999)
  assert.equal(count('tooLong'), 0)
  await pass(1)
  assert.equal(count('tooLong'), 1)
})
test('away before the loss counts at once; words behind the lock start it anew', async () => {
  show('hidden')
  await pass(170000)
  back.heard()
  await pass(170000)
  back.lost()
  assert.equal(count('tooLong'), 0)
  await pass(10000)
  assert.equal(count('tooLong'), 1)
})
test('awake ends the time away', async () => {
  show('hidden'); await pass(170000); show('visible')
  assert.equal(count('wake'), 1)
  back.awake()
  assert.equal(back.awaySeconds, 0)
  await pass(20000)
  back.lost()
  assert.equal(count('tooLong'), 0)
  back.stop()
})
test('wakes after 3 s hidden, not after less', async () => {
  show('hidden'); await pass(2999); show('visible')
  assert.equal(count('wake'), 0)
  show('hidden'); await pass(3000); show('visible')
  assert.equal(count('wake'), 1)
  back.stop()
})
test('a gap in the clock of more than 90 s means the computer slept', async () => {
  await pass(5000)
  mock.timers.tick(90000)
  assert.equal(count('wake'), 0)
  mock.timers.tick(90001)
  assert.equal(count('wake'), 1)
  assert.equal(back.awaySeconds, 90)
  back.stop()
})
test('stopping takes everything off', async () => {
  back.lost()
  tries[0].no('connect'); await settle()
  back.stop()
  assert.equal(document.count(), 0)
  await pass(300000)
  assert.deepEqual(log, ['try'])
})
