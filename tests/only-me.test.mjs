import test from 'node:test'
import assert from 'node:assert/strict'
import { BANDS, alike, features, join, middle, unit } from '../ui/dist/voiceprint.mjs?v=dev'
import { Ear, O, OnlyMe, decide } from '../ui/dist/only-me.mjs?v=dev'

// In these tests a voice is a loudness: the print tells which part of the samples is the owner's.
const LOUD = { me: 3000, other: 6000, near: 4500 }
const frame = (who) => Int16Array.from({ length: 1600 }, (_, i) => (who ? (i % 2 ? 1 : -1) * LOUD[who] : 0)).buffer
const heard = (buffer) => Object.keys(LOUD).find((who) => new Int16Array(buffer)[1] === LOUD[who]) || ''
const SCORE = { me: 0.8, other: 0.1, near: 0.43 }
const prints = []
let score = SCORE
const print = async (samples) => {
  prints.push(samples.length / 16000)
  const sum = [0, 0, 0, 0], names = Object.keys(LOUD)
  for (let i = 1; i < samples.length; i += 1600) {
    const w = names.findIndex((who) => Math.abs(Math.abs(samples[i] * 32768) - LOUD[who]) < 1)
    if (w >= 0) { const x = score[names[w]]; sum[0] += x; sum[w + 1] += Math.sqrt(1 - x * x) }     // each differs from the owner in its own way
  }
  return unit(sum)
}
function make(more = {}) {
  const out = [], told = []
  prints.length = 0
  score = SCORE
  const only = new OnlyMe({ print, voice: Float32Array.from([1, 0, 0, 0]), send: (list) => list.forEach((b) => out.push(heard(b))), tell: (e) => told.push(e), ...more })
  const rest = () => new Promise((go) => setImmediate(go))
  // "me*20 -*10": frames of 100 ms. "-" is silence.
  const say = async (script, playing = false) => {
    for (const part of script.split(' ')) {
      const [who, times] = part.split('*')
      for (let i = 0; i < Number(times); i++) { out.push(heard(only.hear(frame(who === '-' ? '' : who), playing))); await rest() }
    }
  }
  const count = (who) => out.filter((x) => x === who).length
  return { only, out, told, say, count, judged: () => told.filter((e) => e.t === 'judged') }
}

test('the features are those the model was made with', () => {
  let x = 1
  const samples = Float32Array.from({ length: 8000 }, (_, i) => {
    x = Number((BigInt(x) * 1103515245n + 12345n) % 2147483648n)
    return 0.3 * Math.sin(2 * Math.PI * 220 * i / 16000) + 0.1 * Math.sin(2 * Math.PI * 1700 * i / 16000) + 0.05 * (x / 2 ** 30 - 1)
  })
  const { data, frames } = features(samples)
  assert.equal(frames, 48)
  // From kaldi-native-fbank 1.24.0: povey window, 80 bands, no dither, the mean of each band taken out.
  for (const [t, b, want] of [[0, 0, 1.387], [0, 10, 0.048], [5, 40, 0.232], [20, 22, -0.995], [47, 79, 0.189], [30, 3, 0.265]]) assert.ok(Math.abs(data[t * BANDS + b] - want) < 0.01, `${t}/${b}: ${data[t * BANDS + b]}`)
  assert.ok(Math.abs(alike(unit([3, 4]), unit([3, 4])) - 1) < 1e-6)
  assert.deepEqual([...join([Float32Array.of(1), Float32Array.of(2, 3)])], [1, 2, 3])
  assert.ok(alike(middle([unit([1, 0]), unit([0, 1])]), unit([1, 1])) > 0.999)
})
test('the owner comes through whole, from the first word on', async () => {
  const t = make()
  await t.say('-*5 me*30 -*10')
  assert.equal(t.count('me'), 30)
  assert.equal(t.judged()[0].verdict, 'you')
  assert.ok(prints[0] >= O.first)
})
test('somebody else does not come through, however long they speak, and silence goes out in their place', async () => {
  const t = make()
  await t.say('-*5 other*38 -*4 other*38 -*10 other*3 -*10')
  assert.equal(t.count('other'), 0)
  assert.equal(t.out.length, 108, 'the service keeps its sense of time')
  assert.deepEqual(t.judged().map((e) => e.verdict), ['other', 'other'])
  assert.deepEqual(t.judged().map((e) => 'id' in e), [false, false], 'nothing to press for a clear stranger')
})
test('somebody else who goes on where the owner stopped is noticed', async () => {
  const t = make()
  await t.say('-*5 me*20 other*50 -*10')
  assert.equal(t.count('me'), 20)
  assert.ok(t.count('other') < 25, `${t.count('other')} frames`)
  assert.equal(t.told.filter((e) => e.t === 'judged').length, 1)
})
test('words of somebody else just before the owner stay out', async () => {
  const t = make()
  await t.say('-*5 other*18 -*2 other*18 -*3 me*15 -*2 me*15 -*10')
  assert.ok(t.count('other') <= O.keep * 10, `${t.count('other')} frames`)
  assert.ok(t.count('me') >= 15, `${t.count('me')} frames`)     // its first second can be lost: it is heard together with theirs
})
test('a short word needs less right after a recognised sentence, and only then', async () => {
  const t = make()
  await t.say('-*5 near*4 -*10')
  assert.equal(t.count('near'), 0)
  await t.say('me*20 -*10 near*4 -*10')
  assert.equal(t.count('near'), 4)
  await t.say(`-*${O.trust * 10} near*4 -*10`)
  assert.equal(t.count('near'), 4, 'the time is over')
})
test('the time in which less is enough stands still while the voice talks', async () => {
  const t = make()
  await t.say('-*5 me*20 -*10')
  await t.say(`-*${O.trust * 20}`, true)
  await t.say('near*4 -*10')
  assert.equal(t.count('near'), 4)
})
test('a short word that needed less opens nothing for the next one', async () => {
  const t = make()
  await t.say('-*5 me*20 -*10')
  for (let i = 0; i < 12; i++) await t.say('near*4 -*10')
  assert.ok(t.count('near') < 32, `${t.count('near')} frames: nobody goes from word to word for good`)
  const before = t.count('near')
  await t.say('near*4 -*10')
  assert.equal(t.count('near'), before)
})
test('one lucky look does not let somebody else in, and the log can say what happened', async () => {
  let n = 0
  const lucky = [0.3, 0.5, 0.3, 0.44, 0.5, 0.2]      // never twice in a row over the limit
  const t = make({ print: async () => { const x = lucky[n++ % lucky.length]; return Float32Array.of(x, Math.sqrt(1 - x * x), 0, 0) } })
  await t.say('-*5 other*36 -*10')
  assert.equal(t.count('other'), 0)
  const [said] = t.judged()
  assert.deepEqual([said.verdict, said.rule, said.limit, said.learned], ['other', 'sentence', O.match, undefined])
  assert.deepEqual(said.looks.slice(0, 3), [[1.2, 0.3], [1.6, 0.5], [2, 0.3]])
})
test('somebody else who is a little like the owner does not get in with a short word after them', async () => {
  const t = make()
  score = { ...SCORE, near: 0.28 }        // as in the first real call with this filter
  await t.say('-*5 me*20 -*10 near*9 -*10')
  assert.equal(t.count('near'), 0)
  assert.equal(t.judged().at(-1).rule, 'after')
})
test('speech that ends after its first look is compared once more', async () => {
  for (const [second, sent] of [[0.6, 13], [0.3, 0]]) {
    let n = 0
    const t = make({ print: async () => { const x = n++ ? second : 0.6; return Float32Array.of(x, Math.sqrt(1 - x * x), 0, 0) } })
    await t.say('-*5 me*13 -*10')
    assert.equal(t.count('me'), sent)
  }
})
test('it learns only from what it is very sure of', async () => {
  const t = make()
  score = { ...SCORE, near: 0.55 }
  await t.say('-*5 near*30 -*10 me*30 -*10')
  assert.deepEqual(t.judged().map((e) => [e.verdict, e.learned]), [['you', false], ['you', true]])
})
test('the limits of the owner count, also when they move them while it listens', async () => {
  const t = make({ limits: { match: 0.42, short: 0.3 } })
  await t.say('-*5 near*20 -*10')
  assert.equal(t.count('near'), 20)
  t.only.limits({ match: 0.6, short: 0.6 })
  await t.say('near*20 -*10')
  assert.equal(t.count('near'), 20)
})
test('what was said before can be decided again under other limits', () => {
  const usual = { match: 0.46, short: 0.4 }
  const long = (...scores) => ({ rule: 'sentence', score: scores.at(-1), looks: scores.map((x, i) => [i, x]) })
  assert.deepEqual([long(0.5, 0.3, 0.5, 0.3), long(0.3, 0.5, 0.5, 0.3), long(0.3, 0.5)].map((x) => decide(x, usual)), [false, true, true])
  assert.deepEqual([{ rule: 'after', score: 0.42 }, { rule: 'short', score: 0.42 }].map((x) => decide(x, usual)), [true, false])
  assert.equal(decide({ rule: 'after', score: 0.42 }, { match: 0.4, short: 0.5 }), true, 'a short word never needs more than a sentence')
})
test('That was me: exactly the refused piece goes out, once', async () => {
  const t = make()
  await t.say('-*5 near*15 -*10')
  const [last] = t.judged()
  assert.deepEqual([last.verdict, t.count('near')], ['other', 0])
  assert.equal(t.only.wasMe('x'), false)
  assert.equal(t.only.wasMe(last.id), true)
  assert.equal(t.count('near'), 15)
  assert.equal(t.only.wasMe(last.id), false)
  await t.say('near*15 -*10')
  assert.equal(t.count('near'), 15, 'the press opens nothing for what comes after it')
})
test('it says at once that somebody speaks, and over the voice also whether it could be the owner', async () => {
  const t = make()
  await t.say('-*5 me*1')
  assert.deepEqual(t.told, [{ t: 'near', on: true }])
  await t.say('-*10 other*8 -*10', true)
  assert.ok(!t.told.some((e) => e.like))
  await t.say('me*8', true)
  assert.ok(t.told.some((e) => e.like))
  assert.equal(t.count('me') > 1, false, 'a likeness makes the voice quiet; no sound goes out for it')
  await t.say('-*10')
  assert.deepEqual(t.told.filter((e) => e.t === 'near').at(-1), { t: 'near', on: false })
})
test('it learns how the owner sounds in this call, and never away from what was taught', async () => {
  const t = make()
  score = { ...SCORE, me: 0.7 }
  await t.say('-*5 me*30 -*10')
  const once = t.judged()[0].score
  await t.say('me*30 -*10')
  assert.ok(t.judged()[1].score > once + 0.05, 'closer after a sentence')
  score = { ...SCORE, me: 0 }        // a voice that is nothing like the one that was taught
  await t.say('me*30 -*10')
  assert.equal(t.judged()[2].verdict, 'other')
})
test('a model that breaks lets nobody through and says so', async () => {
  const t = make({ print: async () => { throw new Error('gone') } })
  await t.say('-*5 me*30 -*10')
  assert.equal(t.count('me'), 0)
  assert.match(t.told.find((e) => e.t === 'failed').error, /gone/)
})
test('hear never waits, and a slow answer still sends all of it', async () => {
  const waiting = []
  const t = make({ print: (samples) => new Promise((go) => waiting.push(() => go(print(samples)))) })
  await t.say('-*5 me*30')
  assert.equal(waiting.length, 1, 'one question at a time')
  assert.equal(t.count('me'), 0)
  waiting[0]()
  await t.say('me*2')
  assert.equal(t.count('me'), 0, 'one look is not enough')
  waiting[1]()
  await t.say('me*1')
  assert.equal(t.count('me'), 33)
})
test('the ear knows a room that hums from speech', () => {
  const ear = new Ear()
  const hum = Float32Array.from({ length: 1600 }, (_, i) => 0.01 * Math.sin(i / 5))
  let last
  for (let i = 0; i < 30; i++) last = ear.speech(hum)
  assert.equal(last, false)
  assert.equal(ear.speech(hum.map((x) => x * 6)), true)
  assert.equal(new Ear().speech(new Float32Array(1600)), false)
})
