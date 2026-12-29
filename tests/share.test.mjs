import test from 'node:test'
import assert from 'node:assert/strict'
import './stubs/pages-setup.mjs'
const S = await import('../ui/dist/share.mjs?v=dev')
const L = await import('../ui/dist/debug-log.mjs?v=dev')
const { EVENTS, LOGS } = await import('./ui/lib/debug-data.mjs')

const hide = (text, ...groups) => S.hide(text, S.labelled(groups.map(([kind, ...texts]) => ({ kind, texts }))))
const events = L.named(EVENTS.filter((e) => e.kind))

test('one thing has one label, whatever its form', () => {
  assert.equal(hide("Dana Levi's build. DANA, dana_levi and Omar.", ['person', 'Dana', 'Dana Levi'], ['person', 'Omar']), "[person 1]'s build. [person 1], [person 1]_levi and [person 2].")
})
test('a short word counts only alone, a longer one also inside another', () => {
  assert.equal(hide('Ann has an annual plan for heronshop and Heron', ['person', 'Ann'], ['project', 'heron']), '[person 1] has an annual plan for [project 1]shop and [project 1]')
})
test('other scripts, spaces and signs', () => {
  assert.equal(hide('תגיד לדנה, a.b (c)', ['person', 'דנה'], ['project', 'a.b (c)']), 'תגיד ל[person 1], [project 1]')
  assert.equal(hide('Dana\n  Levi axb', ['person', 'Dana Levi'], ['project', 'a.b']), '[person 1] axb')
})
test('a name of one word that the app knows is replaced only as it is written', () => {
  assert.equal(S.hide('Build runs the build', S.labelled([{ kind: 'session', texts: ['Build'], exact: true }])), '[session 1] runs the build')
  assert.deepEqual(S.namesIn({ type: 'direct', target: 'bot', name: 'Research' }, [{ kind: 'line', name: 'the session Login page' }, { kind: 'line', name: '' }, { kind: 'line', name: 'the Bot Release notes' }, { kind: 'line', name: 'the task t2 (Tax form)' }, { kind: 'update', name: 'Login page' }]),
    [{ kind: 'bot', texts: ['Research'], exact: true }, { kind: 'session', texts: ['Login page'], exact: false }, { kind: 'bot', texts: ['Release notes'], exact: false }, { kind: 'session', texts: ['Tax form'], exact: false }])
})
test('each line is checked once, and what does not fit stays out', () => {
  const text = L.asText(LOGS[0], events)
  const { parts, rest } = S.partsOf(text + text)
  assert.equal(rest.size, 0)
  const lines = parts.join('\n').split('\n')
  assert.equal(new Set(lines).size, lines.length)
  assert.equal(S.without(text, rest), text)
  const long = '#1  0:01  You\n    ' + 'a'.repeat(50000) + '\n    short'
  const over = S.partsOf(long)
  assert.deepEqual(over.parts, ['You\nshort'])
  assert.equal(S.without(long, over.rest), '#1  0:01  You\n[left out: too much to check]\n    short')
  const many = Array.from({ length: 30000 }, (_, i) => `line ${i} שלום`).join('\n')
  const cut = S.partsOf(many)
  assert.ok(new TextEncoder().encode(JSON.stringify({ parts: cut.parts })).length < 512 * 1024)
  assert.ok(cut.parts.length <= 12 && cut.rest.size > 0)
})
test('without what was said, no word of it is left', () => {
  const secret = 'heron'
  const say = { text: secret }
  const list = [{ n: 1, t: 0, kind: 'heard', ...say }, { n: 2, t: 1, kind: 'tool', name: 'start_task', id: secret, args: { title: secret } }, { n: 3, t: 1, kind: 'tool_done', name: 'start_task', ok: false, seconds: 1, target: secret, error: { error: secret } },
    { n: 4, t: 1, kind: 'sent', parts: [{ what: 'instructions', ...say }, { what: 'tools', tools: [{ name: 'a_tool', description: secret, parameters: { secret } }] }, { what: 'result', name: 'start_task', ...say }] },
    { n: 5, t: 2, kind: 'update', name: secret, key: secret, status: 'done', ...say }, { n: 6, t: 2, kind: 'tidied', before: secret, after: secret, reason: secret }, { n: 7, t: 2, kind: 'chosen', key: secret }, { n: 8, t: 2, kind: 'brand_new', deep: { a: [secret] }, list: [secret] },
    { n: 9, t: 2, kind: 'fault', text: 'HTTP 500' }, { n: 10, t: 3, kind: 'draft', title: secret, ...say }, { n: 11, t: 3, kind: 'line', key: secret, name: secret }, { n: 12, t: 3, kind: 'attached', name: secret, chars: 5, id: 'x' }]
  const text = L.asText(...S.stepsOnly({ type: 'direct', target: 'session', name: secret, key: secret, at: 1, provider: 'nova' }, list))
  assert.doesNotMatch(text, /heron/)
  assert.match(text, /You\n {4}\(5 characters\)/)
  assert.match(text, /start_task did not work after 1 s/)
  assert.match(text, /HTTP 500/)
  assert.doesNotMatch(L.asText(...S.stepsOnly(LOGS[0], events)), /Login page|Changelog week/)
})
