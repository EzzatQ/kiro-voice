import test, { beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { makeApi } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle } = await import('./stubs/react-tree.mjs')
const { calls, host, reset, said } = await import('./stubs/pages-host.mjs')
const { Teach } = await import('../ui/dist/teach.mjs?v=dev')
const { TryVoice, moved } = await import('../ui/dist/try-voice.mjs?v=dev')
const { FilterNote, filterSays } = await import('../ui/dist/filter-note.mjs?v=dev')

beforeEach(reset)
const loud = (level = 4000) => Int16Array.from({ length: 1600 }, (_, i) => (i % 2 ? level : -level)).buffer
const quiet = () => new ArrayBuffer(3200)
async function hears(buffer, times) { for (let i = 0; i < times; i++) { host.mic.hear(buffer()); await settle() } }
async function open(print) {
  host.answers = { openModel: async () => print }
  const done = []
  const api = makeApi({ 'PUT /voice': { config: { onlyMyVoice: true }, voice: { computer: 5 } } })
  const ui = render(h(Teach, { api, onDone: (view) => done.push(view) }))
  const opened = said('Mic.open').length
  ui.button('Teach it my voice').props.onClick()
  await settle()
  assert.match(ui.text(), /quiet place/)
  assert.equal(said('Mic.open').length, opened, 'the microphone waits for Start')
  ui.button('Start').props.onClick()
  await settle()
  return { ui, api, done }
}

const talks = async () => { for (let i = 0; i < 3; i++) { await hears(loud, 40); await hears(quiet, 6) } }

test('it listens to 12 seconds and keeps only the print', async () => {
  const { ui, api, done } = await open(async () => Float32Array.of(0.6, 0.8))
  assert.match(ui.text(), /Read this aloud/)
  await hears(quiet, 5)
  await hears(loud, 40); await hears(quiet, 6); await hears(loud, 40); await hears(quiet, 6); await hears(loud, 39)
  assert.match(ui.text(), /Read this aloud/)
  assert.deepEqual(api.wrote(), [])
  await hears(loud, 1)
  const [[method, path, body]] = api.wrote()
  assert.deepEqual([method, path, body.kind, body.model, body.print.length], ['PUT', '/voice', 'computer', 'stub-1', 2])
  assert.equal(done.length, 1)
  assert.match(ui.text(), /It knows your voice now/)
  assert.ok(calls.some((c) => c[0] === 'Mic.close'))
})
test('two voices save nothing', async () => {
  let n = 0
  const mixed = await open(async () => (n++ % 2 ? Float32Array.of(1, 0) : Float32Array.of(-1, 0.01)))
  await hears(quiet, 5); await talks()
  assert.match(mixed.ui.text(), /one voice/)
  assert.deepEqual(mixed.api.wrote(), [])
})
test('after a yes it begins with the quiet place, comes back there when it fails, and lets the owner change their mind', async () => {
  let n = 0, left = 0
  host.answers = { openModel: async () => async () => (n++ % 2 ? Float32Array.of(1, 0) : Float32Array.of(-1, 0.01)) }
  const ui = render(h(Teach, { api: makeApi({}), begin: true, onCancel: () => { left += 1 } }))
  assert.match(ui.text(), /quiet place.*On most mornings/s)
  ui.button('Start').props.onClick()
  await settle()
  await hears(quiet, 5); await talks()
  assert.match(ui.text(), /quiet place.*one voice/s)
  ui.button('Not now').props.onClick()
  await settle()
  assert.equal(left, 1)
})
test('cancelling lets go of the microphone; a silent one is named', async () => {
  const { ui } = await open(async () => Float32Array.of(1, 0))
  await hears(quiet, 85)
  assert.match(ui.text(), /right microphone/)
  ui.button('Cancel').props.onClick()
  await settle()
  assert.equal(said('Mic.close').length, 1)
  assert.ok(ui.button('Teach it my voice'))
})
// Loudness tells the voices apart here: 4000 is the owner, 9000 somebody else.
const scored = (who) => async (samples) => { const x = who[Math.round(Math.max(...samples.slice(-1600)) * 32768) > 6000 ? 'other' : 'me']; return Float32Array.of(x, Math.sqrt(1 - x * x)) }
const other = () => loud(9000)
async function trying(print, more = {}) {
  host.answers = { openModel: async () => print }
  const saved = []
  const api = makeApi({ 'GET /voice': { voices: { computer: { model: 'stub-1', print: [1, 0], at: 1 } } } })
  const ui = render(h(TryVoice, { api, config: { voiceMatch: 46, voiceShort: 40 }, onLimits: (patch) => saved.push(patch), ...more }))
  return { ui, saved, api }
}
test('the test says yes to the owner and no to somebody else, and a moved limit decides again and is saved', async () => {
  const { ui, saved, api } = await trying(scored({ me: 1, other: 0.5 }))
  assert.equal(said('Mic.open').length, 0, 'the microphone waits for the press')
  ui.button('Test it').props.onClick()
  await settle(); await settle()
  assert.equal(said('Mic.open').length, 1)
  await hears(quiet, 5); await hears(loud, 20); await hears(quiet, 8)
  assert.match(ui.text(), /Yes, that is you/)
  await hears(other, 20); await hears(quiet, 8)
  assert.match(ui.text(), /2 yes, 0 no/, '0.5 is over the usual limit')
  const slider = ui.all((x) => x.type === 'input' && x.props.type === 'range')
  assert.equal(slider.length, 2)
  slider[0].props.onChange({ target: { value: '60' } })
  await settle()
  assert.match(ui.text(), /1 yes, 1 no/)
  await hears(other, 20); await hears(quiet, 8)
  assert.match(ui.text(), /No, held back/)
  assert.match(ui.text(), /1 yes, 2 no/)
  await new Promise((go) => setTimeout(go, 550))
  assert.deepEqual(saved, [{ voiceMatch: 60, voiceShort: 40 }])
  assert.deepEqual(api.wrote(), [], 'nothing else is kept')
  ui.button('Stop listening').props.onClick()
  await settle()
  assert.ok(said('Mic.close').length >= 1)
})
test('marking one wrong counts it; the usual limits come back with a press', async () => {
  const { ui } = await trying(scored({ me: 0.65, other: 0.5 }), { start: true, config: { voiceMatch: 50, voiceShort: 40 } })
  await settle(); await settle()
  await hears(quiet, 5); await hears(loud, 20); await hears(quiet, 8)
  ui.button('Wrong').props.onClick()
  await settle()
  assert.match(ui.text(), /1 marked wrong/)
  ui.all((x) => x.type === 'input')[0].props.onChange({ target: { value: '70' } })
  await settle()
  assert.match(ui.text(), /0 yes, 1 no\./, 'a limit that decides it as the owner said is no longer wrong')
  ui.button('Back to the usual limits').props.onClick()
  await settle()
  assert.match(ui.text(), /46 of 100/)
})
test('a test that cannot run says why and closes the microphone', async () => {
  const { ui } = await trying(async () => { throw new Error('gone') }, { start: true })
  await settle(); await settle()
  await hears(quiet, 5); await hears(loud, 20)
  assert.match(ui.text(), /gone/)
  assert.ok(ui.button('Test it'))
})
test('a short word never needs more than a sentence', () => {
  assert.deepEqual(moved({ match: 0.46, short: 0.4 }, 'match', 0.3), { match: 0.3, short: 0.3 })
  assert.deepEqual(moved({ match: 0.46, short: 0.4 }, 'short', 0.6), { match: 0.6, short: 0.6 })
  assert.deepEqual(moved({ match: 0.46, short: 0.4 }, 'short', 0.3), { match: 0.46, short: 0.3 })
})
test('what a call says about the filter', () => {
  const on = { filter: { state: 'on' } }
  assert.equal(filterSays({}), null)
  assert.equal(filterSays(on), null)
  assert.match(filterSays({ filter: { state: 'loading' } }).title, /loading/)
  const failed = filterSays({ filter: { state: 'failed', why: 'No room.' } })
  assert.deepEqual([failed.alert, failed.button], [true, 'Talk without it in this call'])
  assert.match(failed.text, /stays closed.*No room\./)
  assert.match(filterSays({ filter: { state: 'off' } }).text, /Anybody near/)
  assert.equal(filterSays({ ...on, missed: { id: 1, seconds: 2.4 } }).button, 'That was me')
  assert.equal(filterSays({ ...on, muted: true, missed: { id: 1, seconds: 2 } }), null)
})
test('its buttons', () => {
  const ui = render(h(FilterNote, { v: { filter: { state: 'on' }, missed: { id: 1, seconds: 2 } } }))
  ui.button('That was me').props.onClick()
  assert.equal(said('wasMe').length, 1)
  const failed = render(h(FilterNote, { v: { filter: { state: 'failed' } } }))
  failed.button('Talk without it in this call').props.onClick()
  assert.equal(said('talkWithoutFilter').length, 1)
})
