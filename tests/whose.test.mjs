import test from 'node:test'
import assert from 'node:assert/strict'
import './stubs/pages-setup.mjs'
const { whose } = await import('../ui/dist/parts.mjs?v=dev')
const v = (more) => ({ sessionKey: '', member: '', direct: '', directKey: '', sessions: [{ key: 'a1', title: 'Billing' }], bots: [{ id: 'research', name: 'Research', thread: 'member-research' }], ...more })
const is = (more, kind, name) => assert.deepEqual(whose(v(more)), { kind, name })

test('the general call, one session, one Bot', () => {
  is({}, '', 'Kiro Voice')
  is({ sessionKey: 'dashboard:a1' }, 'Session', 'Billing')
  is({ sessionKey: 'a1' }, 'Session', 'Billing')
  is({ sessionKey: 'dashboard:member-research' }, 'Bot', 'Research')
})
test('a name that is not known yet, or only by the dashboard', () => {
  is({ sessionKey: 'dashboard:new' }, 'Session', 'This session')
  is({ sessionKey: 'dashboard:member-x' }, 'Bot', 'This Bot')
  is({ sessionKey: 'dashboard:x', member: 'Planner' }, 'Bot', 'Planner')
})
test('put through from the general call', () => {
  is({ direct: 'the Bot Research', directKey: 'research' }, 'Bot', 'Research')
  is({ direct: 'the session Billing', directKey: 'dashboard:a1' }, 'Session', 'Billing')
  is({ direct: 'the Bot Research and reading', directKey: 'research' }, 'Bot', 'Research and reading') // as the rest of the page calls it
  is({ direct: 'the task Clean up', directKey: 't9' }, 'Session', 'Clean up')
})
