// When the side of the call page opens and closes by itself.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { SHUT, follow } from '../ui/dist/follow.mjs'

const ask = (id, at = 1) => ({ id, fold: `${id}@${at}` })
const step = (s, { asks = [], here = asks, cards = [], busy = false }) => follow(s, { asks, here, cards, busy })
const seen = step(SHUT, { asks: [ask('a')], cards: [{ id: 'c0' }] })

test('what waited before is no news', () => {
  assert.equal(seen.open, false)
  assert.equal(step(seen, { asks: [ask('a')], cards: [{ id: 'c0' }] }), seen)
})

test('a new question opens it and is the one shown; settled, it closes', () => {
  const s = step(seen, { asks: [ask('a'), ask('b')] })
  assert.deepEqual([s.open, s.sel, s.by], [true, 'b', ['b@1']])
  const chosen = step(s, { asks: [ask('a')], here: [ask('a'), ask('b')] })
  assert.equal(chosen.open, true, 'what was chosen, or the Undo, stands for a moment')
  assert.deepEqual([step(chosen, { asks: [ask('a')] }).open, step(chosen, { asks: [ask('a')] }).sel], [false, ''])
})

test('the same session with a newer question is news', () => {
  assert.equal(step(seen, { asks: [ask('a', 2)] }).open, true)
})

test('it stays while one of what opened it is left, and for the owner', () => {
  let s = step(seen, { asks: [ask('a'), ask('b')] })
  s = step(s, { asks: [ask('a'), ask('b')], cards: [{ id: 'c1' }] })
  assert.equal(s.sel, '', 'a card shows itself')
  s = step(s, { asks: [ask('a')], cards: [{ id: 'c1' }] })
  assert.equal(s.open, true)
  assert.equal(step(s, { asks: [ask('a')] }).open, false)
  const mine = { ...seen, open: true, by: ['owner'] }
  assert.equal(step(mine, { asks: [] }).open, true)
})

test('nothing opens while someone types or reads back, also not later', () => {
  const s = step(seen, { asks: [ask('a'), ask('b')], busy: true })
  assert.equal(s.open, false)
  assert.equal(step(s, { asks: [ask('a'), ask('b')] }).open, false)
})

test('sessions that come later than the rest are no news, a question after that is', () => {
  const of = (id) => ({ ...ask(id), to: { session: id } })
  let s = follow(SHUT, { asks: [], here: [], cards: [], busy: false, sessions: false })
  s = follow(s, { asks: [of('x')], here: [of('x')], cards: [], busy: false, sessions: true })
  assert.equal(s.open, false)
  assert.equal(follow(s, { asks: [of('x'), of('y')], here: [], cards: [], busy: false, sessions: true }).open, true)
})
