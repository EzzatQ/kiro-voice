import test from 'node:test'
import assert from 'node:assert/strict'
import { config, invalidateSettings, isReady, loadSettings } from '../ui/dist/settings-store.mjs?v=dev'

test('asked for once, again when forced or outdated, and after a failure', async () => {
  let n = 0
  const api = { get: async (url) => { assert.equal(url, '/apps/kiro-voice/api/settings'); n += 1; if (n === 1) throw new Error('down'); return { config: { n } } } }
  await assert.rejects(loadSettings(api), /down/)
  assert.deepEqual(config(), {})
  await loadSettings(api); await loadSettings(api)
  assert.equal(n, 2)
  await loadSettings(api, true)
  invalidateSettings()
  assert.equal(config().n, 3)
  assert.equal((await loadSettings(api)).config.n, 4)
})
test('an answer that was overtaken is not kept', async () => {
  const gives = []
  const api = { get: () => new Promise((go) => gives.push(go)) }
  const old = loadSettings(api, true)
  const next = loadSettings(api, true)
  await null
  gives[1]({ config: { n: 'new' } }); await next
  gives[0]({ config: { n: 'old' } }); await old
  assert.equal(config().n, 'new')
})
test('ready', () => {
  const s = { ready: false, config: { provider: 'nova' }, keys: { grok: { set: true }, openai: { set: false } } }
  assert.deepEqual([isReady(s), isReady({ ...s, ready: true }), isReady(s, 'test'), isReady(s, 'grok'), isReady(s, 'openai'), isReady(null)], [false, true, true, true, false, false])
  assert.equal(isReady({ config: { provider: 'grok' }, keys: { grok: { set: true } } }), true)
})
