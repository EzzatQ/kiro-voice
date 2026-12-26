import test, { mock } from 'node:test'
import assert from 'node:assert/strict'
import { install } from './stubs/call-env.mjs'
import { SHORTCUTS, placeOf, watchPage } from '../ui/dist/place.mjs?v=dev'

install()
mock.timers.enable({ apis: ['setInterval'] })
const go = (pathname, search = '') => { Object.assign(location, { pathname, search }); mock.timers.tick(1000) }

test('a place is the path and the session, for members also who', () => {
  const p = (pathname, search) => placeOf({ pathname, search })
  assert.equal(p('/chat', '?sid=a&x=1'), p('/chat', '?x=2&sid=a'))
  assert.notEqual(p('/chat', '?sid=a'), p('/chat', '?sid=b'))
  assert.notEqual(p('/members', '?member=a'), p('/members', '?member=b'))
  assert.equal(p('/chat', '?member=a'), p('/chat', ''))
})
test('leaving counts, a session getting its own id does not', () => {
  let left = 0
  go('/chat')
  const off = watchPage({ stay: false, sessionKey: 'dashboard:s1' }, { left: () => { left += 1 }, gone() {} })
  go('/chat', '?sid=s1')
  assert.equal(left, 0)
  go('/chat', '?sid=s2')
  assert.equal(left, 1)
  off()
  go('/other')
  assert.equal(left, 1)
  assert.equal(window.count(), 0)
  watchPage({ stay: true }, { left: () => { left += 1 } })()
})
test('a page of no session leads to the session of the call; between sessions it is leaving', () => {
  let left = 0
  for (const [path, search] of [['/', ''], ['/new', ''], ['/members', '?member=x']]) {
    go(path, search)
    const off = watchPage({ stay: false, sessionKey: 'dashboard:s1' }, { left: () => { left += 1 }, gone() {} })
    go('/chat', '?sid=s1')
    assert.equal(left, 0)
    off()
  }
  go('/chat', '?sid=other')
  const off = watchPage({ stay: false, sessionKey: 's1' }, { left: () => { left += 1 }, gone() {} })
  go('/chat', '?sid=s1')
  assert.equal(left, 1)
  off()
})
test('the keys, only with Alt and Shift', () => {
  const hit = []
  const off = watchPage({ stay: true }, { gone: () => hit.push('gone'), M: () => hit.push('M'), P: () => hit.push('P'), E: () => hit.push('E') })
  const base = { altKey: true, shiftKey: true }
  for (const [, k] of SHORTCUTS) assert.equal(window.fire('keydown', { ...base, code: 'Key' + k }).prevented, true)
  for (const more of [{ altKey: false }, { shiftKey: false }, { ctrlKey: true }, { metaKey: true }, { repeat: true }, { code: 'KeyX' }]) window.fire('keydown', { ...base, code: 'KeyM', ...more })
  window.fire('pagehide')
  assert.deepEqual(hit, ['M', 'P', 'E', 'gone'])
  off()
})
