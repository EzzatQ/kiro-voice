import test, { beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { makeApi, settingsOf } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle } = await import('./stubs/react-tree.mjs')
const { reset, host, said } = await import('./stubs/pages-host.mjs')
const L = await import('../ui/dist/debug-log.mjs?v=dev')
const { default: Page } = await import('../ui/dist/index.mjs?v=dev')
const { EVENTS, LOGS } = await import('./ui/lib/debug-data.mjs')
beforeEach(() => { reset(); window.location.search = '' })

const events = L.named(EVENTS.filter((e) => e.kind))
const find = (title) => events.find((e) => L.describe(e).title === title).n
const opening = (conn, resumed) => ({ kind: 'connection', state: 'opening', conn, resumed })
const ready = (conn) => ({ kind: 'connection', state: 'ready', conn })
const sent = (conn, ...parts) => ({ kind: 'sent', conn, parts })
const start = (conn, text) => sent(conn, { what: 'instructions', text })
const log = (...list) => list.map((e, i) => ({ n: i + 1, t: i, ...e }))

test('the context grows with each event, and starts again with a new connection', () => {
  const at = (n) => L.contextAt(events, n)
  const result = at(find('To the voice: result of put_through'))
  assert.deepEqual(result.items.map((x) => x.label), ['You', 'The voice', 'You', 'The voice called put_through', 'Result of put_through'])
  assert.match(result.instructions.text, /^You are the voice of Kiro Crew/)
  const renewed = at(find('Connection 2 is in use'))
  assert.equal(renewed.conn, 2)
  assert.ok(renewed.items.every((x) => /^Carried over/.test(x.label)))
  assert.deepEqual(at(find('Connection 2 opens')).items, [])
})
test('a refused opening is not what the voice knew', () => {
  const list = log(opening(1), start(1, 'all'), { kind: 'connection', state: 'refused', conn: 1 }, opening(2), start(2, 'less'), ready(2), { kind: 'heard', conn: 2, text: 'Hi' })
  const c = L.contextAt(list, 7)
  assert.equal(c.instructions.text, 'less')
  assert.deepEqual(c.items.map((x) => x.text), ['Hi'])
})
test('a service that keeps the conversation keeps the context, past an attempt that failed', () => {
  const list = log(opening(1), start(1, 'old'), ready(1), { kind: 'heard', conn: 1, text: 'One' }, opening(2, true), { kind: 'connection', state: 'refused', conn: 2 }, opening(3, true), start(3, 'new'), ready(3), { kind: 'said', conn: 3, text: 'Two' })
  const c = L.contextAt(list, 10)
  assert.deepEqual([c.resumed, c.instructions.text, c.items.map((x) => x.text)], [true, 'new', ['One', 'Two']])
})
test('what was not sent is not known', () => {
  const list = log(opening(1), ready(1), { ...sent(1, { what: 'note', text: 'lost' }), failed: 'OSError' })
  assert.deepEqual(L.contextAt(list, 3).items, [])
  assert.equal(L.describe(list[2]).group, 'trouble')
})
test('rows: carried-over lines share one, and a filter shows one kind', () => {
  assert.ok(L.rowsOf(events).some((r) => r.title === 'To the voice: 3 carried-over lines'))
  assert.ok(L.rowsOf(events, 'talk').every((r) => r.group === 'talk'))
  assert.equal(L.describe({ kind: 'brand_new', a: 1 }).title, 'brand_new')
  assert.equal(L.describe(sent(1)).title, 'To the voice: another message')
})
test('the conversation: who spoke, who was on the line, and the steps folded', () => {
  const story = L.storyOf(LOGS[0], events)
  assert.deepEqual(story.filter((x) => x.type === 'say').slice(0, 3).map((x) => [x.who, x.name]), [['you', 'You'], ['voice', 'Kiro Voice'], ['you', 'You']])
  assert.deepEqual(story.filter((x) => x.type === 'line').map((x) => [x.line.kind, x.line.name]), [['session', 'Login page'], ['Bot', 'Research']])
  const all = story.flatMap((x) => (x.type === 'steps' ? x.events.map((e) => e.n) : [x.n]))
  assert.deepEqual(all.sort((a, b) => a - b), events.map((e) => e.n), 'nothing is lost')
  assert.match(L.stepsTitle(story.find((x) => x.type === 'steps' && x.events.some((e) => e.kind === 'tool')).events), /^put_through, start_task · \d+ steps$/)
})
test('the voice has the name of the session or Bot it speaks as', () => {
  const said = (text) => ({ kind: 'said', text })
  const list = log(said('a'), { kind: 'line', key: 'r', name: 'the Bot Research', as: true }, said('b'), { kind: 'update', source: 'session', name: 'Login page', status: 'done', text: 'c' }, { kind: 'line', key: 's', name: 'the task t2 (Tax form)' }, said('d'), { kind: 'fault', text: 'x' }, { kind: 'line', key: '', name: '' }, said('e'))
  const story = L.storyOf(LOGS[0], list)
  assert.deepEqual(story.filter((x) => x.type === 'say').map((x) => [x.who, x.name, x.text, !!x.update]), [['voice', 'Kiro Voice', 'a', false], ['other', 'Research', 'b', false], ['other', 'Login page', 'c', true], ['voice', 'Kiro Voice', 'd', false], ['voice', 'Kiro Voice', 'e', false]])
  assert.deepEqual(story.filter((x) => x.type === 'line').map((x) => x.line && x.line.name), ['Research', 'Tax form', null])
  assert.ok(story.some((x) => x.type === 'trouble'))
  const text = L.asText(LOGS[0], list)
  assert.match(text, /Research \(the voice speaks as it\)\n {4}b/)
  assert.match(text, /Kiro Voice\n {4}d/)
  assert.equal(L.storyOf({ type: 'direct', target: 'bot', name: 'Research', as: true }, log(said('hi')))[1].name, 'Research')
})
test('the text to share says why each thing happened', () => {
  const text = L.asText(LOGS[1], events)
  assert.match(text, /Call: Research \(Bot\)/)
  assert.match(text, /result of put_through {2}\[connection 1\] {2}\(because of #10\)/)
})
test('the button is there only in debug mode, and a log is read to its end', async () => {
  host.answers.navigate = (url) => { window.location.search = url.slice('/apps/kiro-voice'.length) }
  const id = LOGS[0].id
  const answers = { 'GET /settings': settingsOf(), 'GET /tasks': {}, 'GET /briefing': { at: 0, chat: {} }, 'GET /aws/profiles': { profiles: [], regions: [] }, 'GET /debug': { on: true, logs: LOGS },
    [`GET /debug/${id}?start=0`]: { events: EVENTS.slice(0, 5), next: 900, more: true, live: false }, [`GET /debug/${id}?start=900`]: { events: EVENTS.slice(5), next: 2000, more: false, live: false } }
  host.api = makeApi(answers)
  let ui = render(h(Page)); await settle()
  assert.ok(!ui.has('Debug logs'))
  ui.unmount()
  answers['GET /settings'] = settingsOf({ debugMode: true })
  ui = render(h(Page)); await settle()
  ui.button('Debug logs').props.onClick(); await settle()
  assert.match(ui.text(), /Debug mode is on/)
  window.location.search = `?tab=debug&at=${id}`; window.fire('popstate'); await settle(); await settle()
  assert.match(ui.text(), /End of the log/)
  assert.ok(said('navigate').length)
  ui.unmount()
})
