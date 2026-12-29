import test, { beforeEach } from 'node:test'
import assert from 'node:assert/strict'
import { clip, failure, makeApi, settingsOf } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle } = await import('./stubs/react-tree.mjs')
const { reset } = await import('./stubs/pages-host.mjs')
const { Checks, Report, findings } = await import('../ui/dist/checks.mjs?v=dev')
beforeEach(reset)

const good = { ok: { tokenExchange: { ok: true }, tls: { gemini: { ok: true } } } }
const says = (s, d, a = null) => findings(s, d, a).map((l) => [l.ok, l.text])
test('what the lines say', () => {
  assert.deepEqual(says(settingsOf(), good), [[true, 'Kiro Voice answers'], [true, 'It reaches Kiro Crew'], [true, 'Google can be reached']])
  assert.deepEqual(says(settingsOf(), { ok: { tokenExchange: { ok: false }, tls: { gemini: { ok: false } } } }).map((x) => x[0]), [true, false, false])
  assert.deepEqual(says(settingsOf(), { bad: failure(502, {}) }), [[false, 'Kiro Voice does not answer']])
  assert.ok(says(settingsOf({}, { ready: false }), good).some((x) => x[1] === 'The voice service is not set up'))
  const nova = settingsOf({ provider: 'nova' })
  assert.ok(says(nova, good, { ok: {} }).some((x) => x[0] && /can use Nova/.test(x[1])))
  const [bad] = findings(nova, good, { bad: failure(400, { error: 'expired', code: 'aws_signin' }) }).filter((x) => !x.ok)
  assert.equal(bad.text, 'Your AWS sign-in expired')
  assert.equal(bad.command, 'aws sso login --profile dev')
  assert.equal(findings(nova, good, { bad: new Error('odd') }).at(-1).todo, 'odd')
})
test('nova is asked only when it is ready, without a body', async () => {
  for (const [config, more, posts] of [[{ provider: 'nova' }, {}, 1], [{ provider: 'nova' }, { ready: false }, 0], [{}, {}, 0]]) {
    const api = makeApi({ 'GET /diag': good.ok, 'POST /aws/check': {} })
    const ui = render(h(Checks, { api, settings: settingsOf(config, more) }))
    ui.button('Check for problems').props.onClick(); await settle()
    assert.deepEqual(api.wrote(), posts ? [['POST', '/aws/check']] : [])
    assert.match(ui.text(), /Technical details/)
  }
})
test('the report: made, copied, with the path of the log; a failure says why', async () => {
  let ui = render(h(Report, { api: makeApi({ 'GET /diagnostics': { text: 'all fine', logPath: '/tmp/kv.log' } }) }))
  assert.match(ui.text(), /leaves out your keys, conversations, session titles and your name/)
  assert.match(ui.text(), /Open the form on GitHub ?\. Everybody can read what you post there/)
  ui.button('Make a report').props.onClick(); await settle()
  assert.match(ui.text(), /all fine/)
  assert.match(ui.text(), /\/tmp\/kv\.log/)
  ui.button('Copy').props.onClick(); await settle()
  assert.equal(clip.at(-1), 'all fine')
  ui = render(h(Report, { api: makeApi({ 'GET /diagnostics': failure(500, { error: 'broken' }) }) }))
  ui.button('Make a report').props.onClick(); await settle()
  assert.match(ui.text(), /broken/)
})
