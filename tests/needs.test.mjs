import test from 'node:test'
import assert from 'node:assert/strict'
import './stubs/pages-setup.mjs'
const { waiting, forgetPlaces, happened } = await import('../ui/dist/board.mjs?v=dev')

const CHAT = 'member-lamp-keeper.memory-member-lamp-keeper-0123456789abcdef0123456789abcdef'
const task = (more) => ({ id: 't1', title: 'Lamps', kind: 'bot', target: CHAT, status: 'question', detail: 'Which one?', choices: [], told: true, updated: 3, ...more })
const view = (tasks, bots = []) => ({ tasks, bots, sessions: [], answered: {}, events: [] })
const one = (t, bots) => { forgetPlaces(); return waiting(view([t], bots))[0] }

test('a Bot has its name and its chat, by whichever id a task knows it', () => {
  const bot = { id: 'lamps', name: 'Lamp keeper', thread: CHAT, agent: 'lamp-keeper' }
  for (const target of ['lamps', CHAT]) {
    const x = one(task({ target }), [bot])
    assert.equal(x.by, 'Lamp keeper')
    assert.equal(x.open, '/members?member=lamp-keeper')
  }
})
test('a Bot that is not in the list shows its short name, never the long id', () => {
  const x = one(task())
  assert.deepEqual([x.by, x.open], ['lamp-keeper', '/members?member=lamp-keeper'])
  assert.deepEqual([one(task({ target: 'x-1' })).by, one(task({ target: 'x-1' })).open], ['Bot', '/members'])
})
test('everything that waits leads to where it came from', () => {
  for (const kind of ['bot', 'session', 'chat']) for (const status of ['question', 'approval', 'done', 'failed', 'stopped']) assert.ok(one(task({ kind, status, told: false })).open, kind + status)
  assert.equal(one(task({ kind: 'session', target: 'chat-1' })).open, '/chat?sid=chat-1')
  assert.equal(happened(view([task({ status: 'done' })]))[0].open, '/members?member=lamp-keeper')
})
