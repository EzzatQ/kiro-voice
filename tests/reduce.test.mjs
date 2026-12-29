import test from 'node:test'
import assert from 'node:assert/strict'
import { EMPTY, reduce } from '../ui/dist/reduce.mjs?v=dev'

const run = (s, ...events) => events.reduce((a, e) => reduce(a, e, 5000), s)
const live = { ...EMPTY, status: 'listening' }
const says = (role, text, more) => ({ t: 'transcript', role, text, ...more })
const words = (s) => s.lines.map((l) => [l.role, l.text])

test('words go on the last line while it is open and of the same speaker', () => {
  let s = run(live, says('user', 'hel'), says('user', 'lo'), says('assistant', 'Hi'), says('user', 'and'))
  assert.deepEqual(words(s), [['user', 'hello'], ['assistant', 'Hi'], ['user', 'and']])
  s = run(s, says('user', 'and then', { cumulative: true, final: true }), says('user', 'more'))
  assert.deepEqual(words(s), [['user', 'hello'], ['assistant', 'Hi'], ['user', 'and then'], ['user', 'more']])
})
test('what the voice says after a tool is a line of its own', () => {
  const s = run(live, says('assistant', 'Let me check.'), { t: 'tool', name: 'read_session', status: 'done', target: 'Docs' }, says('assistant', 'It is done.'))
  assert.deepEqual(s.lines.map((l) => l.text), ['Let me check.', 'Docs', 'It is done.'])
})
test('one line for each item and role', () => {
  let s = run(live, says('user', 'a', { itemId: '1' }), says('user', 'b', { itemId: '2' }), says('user', 'aa', { itemId: '1', final: true }), says('user', 'x', { itemId: '1' }), says('assistant', 'y', { itemId: '1' }))
  assert.deepEqual(words(s), [['user', 'aa'], ['user', 'b'], ['assistant', 'y']])
  s = run(s, says('user', 'AA', { itemId: '1', final: true }))
  assert.equal(s.lines[0].text, 'AA')
})
test('waiting begins with the owner and ends with the voice', () => {
  let s = run(live, says('user', 'a'))
  assert.equal(s.waitAt, 5000)
  assert.equal(run(s, says('assistant', 'b')).waitAt, 0)
  s = run(s, { t: 'turn_complete' })
  assert.deepEqual([s.waitAt, s.lines[0].done], [0, true])
  assert.equal(run(s, says('user', 'c')).lines.length, 2)
})
test('keeps the last 80 lines', () => {
  const s = run(live, ...Array.from({ length: 100 }, (_, i) => says('user', `${i}`, { final: true })))
  assert.deepEqual([s.lines.length, s.lines[0].text], [80, '20'])
})
test('state, closed, socket_closed, error', () => {
  const starting = { ...EMPTY, status: 'connecting', starting: true }
  const s = run(starting, { t: 'state', state: 'listening', provider: 'nova' })
  assert.deepEqual([s.status, s.starting, s.provider], ['listening', false, 'nova'])
  const pending = { ...s, pending: { pendingId: 1 } }
  assert.deepEqual((({ status, pending: p, stopReason }) => [status, p, stopReason])(run(pending, { t: 'closed', reason: 'idle' })), ['idle', null, 'idle'])
  const dropped = run(pending, { t: 'socket_closed', code: 1006 })
  assert.deepEqual([dropped.status, dropped.pending, dropped.code], ['idle', null, 'dropped'])
  const moved = run({ ...s, code: 'x' }, { t: 'socket_closed', code: 4001 })
  assert.equal(moved.code, 'moved')
  assert.match(moved.error, /newer window/)
  assert.equal(run({ ...s, code: 'daily_cap' }, { t: 'socket_closed', code: 1006 }).code, 'daily_cap')
  assert.equal(run(EMPTY, { t: 'socket_closed', code: 1006 }).code, '')
  assert.deepEqual((({ status, error, code }) => [status, error, code])(run(s, { t: 'error', message: 'm', code: 'c' })), ['listening', 'm', 'c'])
  assert.deepEqual((({ status, starting: x }) => [status, x])(run(starting, { t: 'error', message: 'm' })), ['idle', false])
})
test('the log of a call is known until the call is over', () => {
  const s = run({ ...EMPTY, status: 'connecting', starting: true }, { t: 'state', state: 'listening', debug: 'a' }, { t: 'state', state: 'reconnecting' }, { t: 'state', state: 'listening' })
  assert.equal(s.debugLog, 'a')
  assert.equal(run(s, { t: 'state', state: 'listening', debug: 'b' }).debugLog, 'b')
  assert.equal(run(s, { t: 'closed' }).debugLog, '')
})
test('what waits for an OK', () => {
  const s = run(live, { t: 'pending', pendingId: 'p', title: 'T' })
  assert.deepEqual([s.pending.title, s.pendingShownAt], ['T', 5000])
  assert.equal(run(s, { t: 'pending_cleared', pendingId: 'other' }).pending.pendingId, 'p')
  assert.equal(run(s, { t: 'pending_cleared', pendingId: 'p' }).pending, null)
  const sent = run(s, { t: 'sent', title: 'T' })
  assert.deepEqual([sent.pending, sent.notice], [null, 'Sent to T.'])
  const l = run(s, { t: 'relayed', text: 'x', queued: true, rewritten: false, asSpoken: true }).lines[0]
  assert.deepEqual([l.role, l.text, l.queued, l.rewritten, l.asSpoken], ['sent', 'x', true, false, true])
})
test('chip, sink, meter, echo, mic, ttfa', () => {
  const s = run({ ...live, waitAt: 9, noMic: true }, { t: 'chip', state: 'hearing' })
  assert.deepEqual([s.chip, s.waitAt], ['hearing', 9])
  assert.equal(run(s, { t: 'chip', state: 'speaking' }).waitAt, 0)
  assert.match(run(s, { t: 'sink', result: 'fallback' }).notice, /not connected/)
  assert.match(run(s, { t: 'sink', result: 'unsupported' }).notice, /cannot choose/)
  assert.deepEqual(run(s, { t: 'meter', minutesToday: 3, capMinutes: 60 }).meter, { minutesToday: 3, capMinutes: 60 })
  assert.deepEqual(run(s, { t: 'echo', risk: 1 }).echo, { risk: 1 })
  const m = run(s, { t: 'mic', sampleRate: 1 })
  assert.deepEqual([m.mic, m.noMic], [{ sampleRate: 1 }, false])
  assert.deepEqual(run(s, ...Array.from({ length: 25 }, (_, ms) => ({ t: 'ttfa', ms }))).ttfa, Array.from({ length: 20 }, (_, i) => i + 5))
})
test('the board, and who is on the line', () => {
  const past = { at: 1, seconds: 2, lines: [] }
  let s = run({ ...live, past }, { t: 'tasks', tasks: [1], sessionCount: 4 })
  assert.deepEqual([s.tasks, s.bots, s.sessions, s.events, s.cards, s.past, s.sessionTotal, s.lines.length], [[1], [], [], [], [], past, 4, 0])
  s = run(s, { t: 'tasks', direct: 'Ada', directKey: 'k', sessionTotal: 9, sessionCount: 4 })
  assert.deepEqual([s.directKey, s.sessionTotal, s.lines[0].role], ['k', 9, 'break'])
  assert.match(s.lines[0].text, /Ada/)
  assert.match(run(s, { t: 'tasks' }).lines[1].text, /Kiro Voice/)
  assert.equal(run(EMPTY, { t: 'tasks', direct: 'Ada' }).lines.length, 0)
  assert.equal(run(s, { t: 'announce', task: 'T1' }).about, 'T1')
})
test('the topic, what waits, and the moment to move on', () => {
  const waiting = [{ id: 1, key: 'a', title: 'Login test', kind: 'question', state: 'open' }, { id: 3, key: 'c', title: 'Form colours', kind: 'done', state: 'unsure' }, { id: 2, key: 'b', title: 'Weekly report', kind: 'done', state: 'new' }, null]
  const s = run(live, { t: 'topic', topic: { key: 'a', title: 'Login test' }, phase: 'rest', left: 20, waiting, approval: null })
  assert.deepEqual([s.flow.title, s.flow.phase, s.flow.until, s.flow.fresh, s.flow.next.title], ['Login test', 'rest', 25000, 1, 'Weekly report'])
  const own = run(s, { t: 'topic', topic: { key: 'b', title: 'Weekly report' }, phase: 'busy', left: null, waiting, approval: null })
  assert.deepEqual([own.flow.fresh, own.flow.next], [0, null], 'more on this subject is no reason to move on')
  const line = run(s, { t: 'topic', topic: { key: 'a', title: 'Login test' }, line: 'a', phase: 'stay', left: null, waiting: [...waiting, { id: 4, key: 'b', title: 'Weekly report', kind: 'approval', state: 'new' }], approval: { title: 'Weekly report', count: 1 } })
  assert.deepEqual([line.flow.fresh, line.flow.next, line.flow.approval], [2, null, null], 'put through, what waits elsewhere is only counted')
  assert.deepEqual(run(s, { t: 'topic', topic: { key: 'a', title: 'Login test' }, line: 'a', waiting: [{ id: 5, key: 'a', title: 'Login test', kind: 'approval', state: 'open' }] }).flow.approval, { title: 'Login test', count: 1 })
  const quiet = run(s, { t: 'topic', topic: { key: '', title: '' }, phase: '', left: null })
  assert.deepEqual([quiet.flow.title, quiet.flow.until, quiet.flow.waiting, quiet.flow.next, quiet.flow.approval], ['', 0, [], null, null])
  assert.equal(run(s, { t: 'closed' }).flow, null)
})
test('what the voice plans to say shows at once, and never stays as said', () => {
  const said = (text) => ({ t: 'transcript', role: 'assistant', text })
  const plan = (text) => ({ t: 'planned', text })
  const s = run(live, plan('One two. Three four.'), said('One two.'))
  assert.deepEqual([s.lines.map((l) => l.text), s.planned], [['One two.'], 'Three four.'])
  const after = run(s, { t: 'turn_complete' }, said('Three four.'), plan(''))
  assert.deepEqual([after.lines.map((l) => [l.text, l.done]), after.planned], [[['One two. Three four.', true]], ''], 'the last caption comes after the end of the turn')
  for (const end of [{ t: 'interrupted' }, plan(''), { t: 'socket_closed', code: 1006 }]) {
    const cut = run(s, { t: 'turn_complete' }, end)
    assert.deepEqual([cut.planned, cut.lines.map((l) => l.text)], ['', ['One two.']], end.t)
  }
  assert.equal(run(s, { t: 'turn_complete' }, plan(''), said('Something new.')).lines.length, 2)
})
test('two sentences keep a space, and a task is named without its number', () => {
  const it = (text) => ({ t: 'transcript', role: 'assistant', text })
  assert.equal(run(live, it('It is ready.'), it('It is on your screen, version 1.'), it('5 of it.')).lines[0].text, 'It is ready. It is on your screen, version 1.5 of it.')
  assert.equal(run(live, { t: 'tasks', direct: 'the task t2ab (Shop (large) page)' }).direct, 'the task Shop (large) page')
})
test('a tool in the middle of a sentence does not break the line, and silence makes none', () => {
  const it = (text) => ({ t: 'transcript', role: 'assistant', text })
  const did = { t: 'tool', status: 'done', ok: true, name: 'show_card' }
  assert.deepEqual(run(live, it('The list has '), did, { t: 'transcript', role: 'user', text: ' ' }, it('three rows. ')).lines.map((l) => [l.role, l.text]), [['assistant', 'The list has three rows. '], ['did', '']])
  assert.equal(run(live, it('I will look. '), did, it('Three rows. ')).lines.length, 3, 'a new sentence comes after the tool')
  assert.equal(run(live, it('The list '), { t: 'turn_complete' }, did, it('Three rows. ')).lines.length, 3, 'so does a new turn')
})
test('typed, attached and tools', () => {
  const s = run(live, { t: 'typed', text: 'x' })
  assert.deepEqual([s.lines[0], s.waitAt], [{ role: 'user', text: 'x', done: true, typed: true }, 5000])
  assert.deepEqual(run(live, ...[1, 2, 3, 4, 5, 6, 7].map((id) => ({ t: 'attached', id, name: 'n', kind: 'file' }))).attached.map((a) => a.id), [2, 3, 4, 5, 6, 7])
  const on = run(s, { t: 'tool', name: 'read_session', status: 'start' })
  assert.deepEqual([on.tool, on.toolAt, on.waitAt], ['read_session', 5000, 0])
  const off = run(on, { t: 'tool', name: 'read_session', status: 'done', target: 'Docs' })
  assert.deepEqual([off.tool, off.toolAt, off.waitAt, off.lines[1]], ['', 0, 5000, { role: 'did', name: 'read_session', text: 'Docs', done: true }])
  assert.equal(run(on, { t: 'tool', name: 'x', status: 'done', ok: false }).lines.length, 1)
})
test('an unknown message changes nothing', () => assert.equal(reduce(live, { t: 'new' }), live))
