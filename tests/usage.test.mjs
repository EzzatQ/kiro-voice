import test from 'node:test'
import assert from 'node:assert/strict'
import { failure, makeApi } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle, text } = await import('./stubs/react-tree.mjs')
const { Usage, costText, modelName, money, tokenSum } = await import('../ui/dist/usage.mjs?v=dev')

test('money, tokens and names', () => {
  assert.equal(money(0.99994), '$0.9999')
  assert.equal(money(1), '$1.00')
  assert.equal(costText({ usd: 0.5, unknown: [] }), 'about $0.5000')
  assert.equal(costText({ usd: 2.345, unknown: ['thinking'] }), 'about $2.35, price unknown for thinking')
  assert.equal(costText({ usd: null, unknown: ['audio'] }), 'price unknown for audio')
  assert.equal(costText(null), 'price unknown')
  assert.equal(tokenSum({ text: 3, audio: 4 }), 7)
  assert.equal(modelName('x/new'), 'x/new')
  assert.equal(modelName('constructor'), 'constructor')
  assert.equal(modelName('legacy'), 'Before models were counted separately')
})
const use = { minutes: 1.25, tokens: { input: { audio: 1000, text: 234 }, output: { audio: 50 }, thoughts: 7 }, cost: { usd: 0.0123, unknown: [] } }
const answer = { models: { 'grok/grok-voice-3.0': { today: use, month: { ...use, tokens: null }, total: use }, 'x/new': { today: use, month: use, total: use } }, tooltip: 'How it is counted', pricesChecked: '2026-01-01', pricesStale: true, staleAfterDays: 90, geminiTier: 'free',
  sources: { grok: 'https://x.ai/p', nova: 'javascript:alert(1)' }, vendorUsagePages: { openai: 'https://openai.com/u' } }
const open = async (ui) => { ui.get('details').props.onToggle({ currentTarget: { open: true } }); await settle() }
test('it is loaded when opened, and warns when the prices are old', async () => {
  const api = makeApi({ 'GET /usage': answer })
  const ui = render(h(Usage, { api }))
  assert.equal(api.asked.length, 0)
  await open(ui)
  const rows = ui.all('tr').map((r) => r.children.map(text))
  assert.deepEqual(rows[2], ['Today', '1.3', '1,234', '50', '7', 'about $0.0123'])
  assert.deepEqual(rows[3].slice(2, 5), ['–', '–', '–'])
  assert.match(ui.text(), /billed by the minute/)
  assert.match(ui.text(), /older than 90 days/)
  assert.match(ui.text(), /free tier/)
  assert.deepEqual(ui.all('a').map((a) => a.props.href), ['https://x.ai/p', 'https://openai.com/u'])
})
test('a failure can be tried again', async () => {
  const ui = render(h(Usage, { api: makeApi({ 'GET /usage': failure(500, { error: 'no' }) }) }))
  await open(ui)
  assert.ok(ui.has('Try again'))
})
