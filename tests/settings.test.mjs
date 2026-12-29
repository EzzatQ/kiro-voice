import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { failure, makeApi, md, settingsOf } from './stubs/pages-setup.mjs'
const { createElement: h, render, settle, text } = await import('./stubs/react-tree.mjs')
const { host, reset, said } = await import('./stubs/pages-host.mjs')
const S = await import('../ui/dist/settings.mjs?v=dev')

// A page like index.mjs: `reload` brings what the backend has now.
let answers
function open(config, more, at) {
  let settings = settingsOf(config, more)
  const api = makeApi(answers)
  const reload = async () => { settings = settingsOf({ ...settings.config, ...(api.wrote().filter((x) => x[1] === '/settings').at(-1) || [])[2] }, more); ui.show(page()) }
  const page = () => h(S.Settings, { api, settings, reload, at })
  const ui = render(page())
  return { ui, api }
}
const choose = (ui, label, value) => ui.field(label).props.onChange({ target: { value } })
const options = (ui, label) => ui.field(label).children.map((o) => text(o))
const puts = (api) => api.wrote().filter((x) => x[1] === '/settings').map((x) => x[2])
const alerts = (ui) => ui.role('alert').map(text).join('')
beforeEach(() => { reset(); localStorage.clear(); mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'setInterval'] }); answers = { 'GET /briefing': { at: 0, receiving: true, chat: {}, prompt: 'p' }, 'GET /aws/profiles': { profiles: ['dev'], regions: ['us-east-1'] } } })

test('sections and exports other modules use', async () => {
  const { ui } = open()
  await settle()
  assert.deepEqual(ui.all('h2').map(text), S.SECTIONS.map((x) => x[1]))
  assert.deepEqual(S.SECTIONS.map((x) => x[0]), ['service', 'sound', 'who', 'language', 'knows', 'limits', 'session', 'saved', 'help'])
  assert.deepEqual(S.SERVICES.map((x) => x[0]), ['nova', 'gemini', 'grok', 'openai'])
  assert.match(S.CSS, /\.kv-card\{/)
  assert.match(S.CSS, /\.kv-select\{/)
  assert.equal(ui.button('Voice service').props['aria-current'], 'true')
})
test('it opens at a section', () => {
  const { ui } = open({}, {}, 'limits')
  assert.equal(ui.button('Limits and cost').props['aria-current'], 'true')
})
test('every control has a name, and its help is tied to it', async () => {
  const { ui } = open({ provider: 'openai' })
  await settle()
  const ids = new Set(ui.all((n) => n.props.id).map((n) => n.props.id))
  for (const n of ui.all((x) => ['input', 'select'].includes(x.type) && !['radio', 'checkbox'].includes(x.props.type))) assert.ok(n.props['aria-label'] || ui.all('label').some((l) => l.props.htmlFor === n.props.id), n.props.id)
  for (const n of ui.all((x) => x.props['aria-describedby'] || x.props['aria-labelledby'])) for (const k of ['aria-describedby', 'aria-labelledby']) if (n.props[k]) assert.ok(ids.has(n.props[k]), n.props[k])
})
test('a change saves only what changed, then says Saved for 2.5 seconds', async () => {
  const { ui, api } = open()
  ui.field('Spoken greeting').props.onClick()
  await settle()
  assert.deepEqual(puts(api), [{ greeting: false }])
  assert.equal(ui.field('Spoken greeting').props['aria-checked'], false)
  assert.match(ui.text(), /Saved(?! …)/)
  mock.timers.tick(2499); await settle()
  assert.ok(ui.role('status').some((n) => text(n) === 'Saved'))
  mock.timers.tick(1); await settle()
  assert.ok(!ui.role('status').some((n) => text(n) === 'Saved'))
})
test('a refused change shows the reason and goes back', async () => {
  answers['PUT /settings'] = failure(400, { error: 'Too long' })
  const { ui } = open()
  choose(ui, 'Daily limit', '600')
  await settle(1)
  assert.equal(ui.field('Daily limit').props.value, '600')
  await settle()
  assert.equal(ui.field('Daily limit').props.value, '60')
  assert.match(alerts(ui), /Too long/)
})
test('service: test is only listed when chosen; the free tier warns; openai says what is missing', async () => {
  let { ui, api } = open()
  assert.equal(options(ui, 'Service').length, 4)
  assert.match(ui.text(), new RegExp(S.FREE_TIER.slice(0, 40)))
  choose(ui, 'Service', 'grok'); await settle()
  assert.deepEqual(puts(api), [{ provider: 'grok' }])
  ui = open({ provider: 'test' }).ui
  assert.equal(options(ui, 'Service').at(-1), 'Test tone')
  ui = open({ geminiTier: 'paid' }).ui
  assert.ok(!ui.text().includes(S.FREE_TIER))
  ui = open({ provider: 'openai' }).ui
  assert.match(ui.text(), /gpt-realtime-2\.1/)
  assert.match(ui.text(), /there is no Anthropic key/)
  ui = open({ provider: 'openai', improvePrompts: false }).ui
  assert.doesNotMatch(ui.text(), /there is no Anthropic key/)
})
test('nova: who pays is closed when ready, open when not', async () => {
  let { ui } = open({ provider: 'nova' }); await settle()
  assert.match(ui.text(), /ending 3333/)
  assert.ok(!ui.text().includes('AWS profile'))
  ui.button('Change').props.onClick(); await settle()
  assert.match(ui.text(), /AWS profile/)
  assert.match(ui.text(), /Wait before answering/)
  ui = open({ provider: 'nova', awsAccount: '' }, { ready: false }).ui; await settle()
  assert.match(ui.text(), /AWS profile/)
})
test('a key is saved, leaves the input and is not shown again; it can be removed', async () => {
  const { ui, api } = open()
  const field = () => ui.field('Google API key')
  assert.equal(field().props.type, 'password')
  assert.equal(field().props.autoComplete, 'off')
  assert.match(ui.text(), /Saved …ab12/)
  assert.equal(ui.button('Save Google API key').props.disabled, true)
  field().props.onChange({ target: { value: '  secret ' } }); await settle()
  ui.button('Show Google API key').props.onClick(); await settle()
  assert.equal(field().props.type, 'text')
  ui.button('Save Google API key').props.onClick(); await settle()
  assert.deepEqual(api.wrote(), [['PUT', '/settings/keys', { provider: 'gemini', key: 'secret' }]])
  assert.equal(field().props.value, '')
  assert.equal(field().props.type, 'password')
  ui.button('Remove Google API key').props.onClick(); await settle()
  assert.deepEqual(api.wrote()[1], ['DELETE', '/settings/keys/gemini'])
})
test('a key that was refused stays in the input', async () => {
  answers['PUT /settings/keys'] = failure(400, { error: 'Not a key' })
  const { ui } = open()
  ui.field('Google API key').props.onChange({ target: { value: 'x' } }); await settle()
  ui.button('Save Google API key').props.onClick(); await settle()
  assert.equal(ui.field('Google API key').props.value, 'x')
  assert.match(alerts(ui), /Not a key/)
})
test('sound: a missing device stays chosen, the list follows, names can be asked for', async () => {
  host.outputs = { supported: true, labelled: false, devices: [{ id: 's1', label: 'Speaker 1' }] }
  localStorage.setItem('kiro-voice.micDeviceId', 'gone')
  host.inputs = [{ id: 'm1', label: 'Desk' }]
  const { ui, api } = open({ outputDeviceId: 'old' }); await settle()
  assert.deepEqual(options(ui, 'Microphone'), ['System default', 'Saved microphone (not connected)', 'Desk'])
  assert.deepEqual(options(ui, 'Speaker'), ['System default', 'Saved speaker (not connected)', 'Speaker 1'])
  host.outputs = { supported: true, labelled: true, devices: [{ id: 'old', label: 'Headphones' }] }
  host.inputs = [{ id: 'gone', label: 'Desk' }]
  ui.button('Show device names').props.onClick(); await settle()
  assert.deepEqual(options(ui, 'Speaker'), ['System default', 'Headphones'])
  assert.deepEqual(options(ui, 'Microphone'), ['System default', 'Desk'])
  assert.ok(!ui.has('Show device names'))
  host.outputs = { supported: true, labelled: true, devices: [] }
  md.fire('devicechange'); await settle()
  assert.deepEqual(options(ui, 'Speaker'), ['System default', 'Saved speaker (not connected)'])
  choose(ui, 'Microphone', ''); await settle()
  assert.equal(localStorage.getItem('kiro-voice.micDeviceId'), '')
  assert.deepEqual(api.wrote(), [])
  const n = md.count('devicechange'); ui.unmount()
  assert.equal(md.count('devicechange'), n - 1)
})
test('sound: a browser that cannot list speakers', async () => {
  host.outputs = { supported: false, labelled: false, devices: [] }
  const { ui } = open(); await settle()
  assert.equal(ui.field('Speaker').props.disabled, true)
  assert.match(ui.text(), /cannot list speakers/)
})
test('a new voice for one service keeps the voices of the others', async () => {
  const { ui, api } = open({ voiceName: { nova: 'leo' } })
  choose(ui, 'Voice', 'Kore'); await settle()
  assert.deepEqual(puts(api), [{ voiceName: { nova: 'leo', gemini: 'Kore' } }])
})
test('each Bot and session can get a voice of its own', async () => {
  answers['GET /voices'] = { bots: [{ key: 'research', name: 'Research', voice: 'Puck' }], sessions: [{ key: 's1', name: 'Login page', voice: 'Orus' }, { key: 's2', name: 'Weekly report', voice: 'Leda' }] }
  const { ui, api } = open({ lineVoices: { nova: { research: 'amy' }, gemini: { s2: 'Charon' } } })
  assert.ok(!ui.has('Research'))
  ui.button('Change who has which voice').props.onClick(); await settle()
  assert.equal(options(ui, 'Research')[0], 'Automatic: Puck (upbeat)')
  assert.equal(ui.field('Weekly report').props.value, 'Charon')
  choose(ui, 'Research', 'Fenrir'); await settle()
  assert.deepEqual(puts(api).at(-1), { lineVoices: { nova: { research: 'amy' }, gemini: { s2: 'Charon', research: 'Fenrir' } } })
  choose(ui, 'Another session', 's1'); await settle()
  choose(ui, 'Login page', 'Zephyr'); await settle()
  assert.equal(puts(api).at(-1).lineVoices.gemini.s1, 'Zephyr')
  choose(ui, 'Weekly report', ''); await settle()
  assert.equal('s2' in puts(api).at(-1).lineVoices.gemini, false)
  assert.equal(ui.field('Weekly report').props.value, '')
  ui.field('A voice for each Bot and session').props.onClick(); await settle()
  assert.deepEqual(puts(api).at(-1), { ownVoices: false })
  assert.ok(!ui.has('Change who has which voice'))
})
test('with several languages, Settings says why the voices of Amazon repeat', async () => {
  answers['GET /voices'] = { bots: [{ key: 'research', name: 'Research', voice: 'matthew' }], sessions: [] }
  for (const [others, says] of [[['de-DE'], true], [['en-GB'], false]]) {
    const { ui } = open({ provider: 'nova', language: 'en-US', transcriptionLanguages: others })
    ui.button('Change who has which voice').props.onClick(); await settle()
    assert.equal(/only two voices/.test(ui.text()), says)
  }
})
const box = (ui, name) => ui.get((n) => n.type === 'label' && text(n) === name).children[0]
test('languages: three others at most, removable, the default leaves the others', async () => {
  let { ui, api } = open({ transcriptionLanguages: ['de', 'fr'] })
  box(ui, 'Italian').props.onChange(); await settle()
  assert.deepEqual(puts(api).at(-1), { transcriptionLanguages: ['de', 'fr', 'it'] })
  assert.equal(box(ui, 'Spanish').props.disabled, true)
  assert.equal(box(ui, 'German').props.disabled, false)
  ui.button('Remove French').props.onClick(); await settle()
  assert.deepEqual(puts(api).at(-1), { transcriptionLanguages: ['de', 'it'] })
  choose(ui, 'Default language', 'de'); await settle()
  assert.deepEqual(puts(api).at(-1), { language: 'de', transcriptionLanguages: ['it'] })
  ui.get((n) => n.props['aria-label'] === 'Find a language').props.onChange({ target: { value: 'swed' } }); await settle()
  assert.deepEqual(ui.all((n) => n.props.type === 'checkbox').length, 1)
})
test('languages: one this vendor does not list stays chosen; a short list is named', async () => {
  const { ui } = open({ provider: 'nova', language: 'th', transcriptionLanguages: ['sw'] }); await settle()
  assert.equal(ui.field('Default language').props.value, 'th')
  assert.equal(options(ui, 'Default language')[0], 'Thai (not listed)')
  assert.match(text(ui.button('Remove Swahili')), /not listed/)
  assert.match(ui.text(), /made for .*Hindi/)
  assert.doesNotMatch(open().ui.text(), /is made for/)
})
test('limits: the usual times, and a stored other one', () => {
  const { ui } = open({ idleMinutes: 7, dailyCapMinutes: 90 })
  assert.deepEqual(options(ui, 'End a quiet call after'), ['1 minute', '3 minutes', '5 minutes', '7 minutes', '10 minutes', '15 minutes', '30 minutes'])
  assert.deepEqual(options(ui, 'Daily limit'), ['15 minutes', '30 minutes', '60 minutes', '90 minutes', '2 hours', '4 hours', '8 hours', '10 hours'])
  assert.match(ui.text(), /Used today: 12 minutes/)
})
test('the briefing: read, renew, forget, or why not', async () => {
  answers['GET /briefing'] = { at: Date.now() / 1000 - 7200, receiving: true, text: 'We shipped.', chat: { title: 'B' }, prompt: 'p' }
  answers['DELETE /briefing'] = { at: 0, receiving: false }
  const { ui, api } = open(); await settle()
  assert.match(ui.text(), /Written 2 h ago/)
  ui.button('Read it').props.onClick(); await settle()
  assert.match(ui.text(), /We shipped\./)
  assert.ok(ui.has('Renew'))
  ui.button('Forget').props.onClick(); await settle()
  assert.ok(api.asked.some((x) => x[0] === 'DELETE' && x[1] === '/briefing'))
  assert.match(ui.text(), /not receiving replies/)
  assert.ok(!ui.has('Open the chat'))
})
test('which section is on screen', () => {
  assert.equal(S.sectionAt([0, 300, 600], 0, false), 0)
  assert.equal(S.sectionAt([-300, 40, 300], 300, false), 1)
  assert.equal(S.sectionAt([-300, 41, 300], 300, false), 0)
  assert.equal(S.sectionAt([-300, 100, 200], 300, true), 2)
  assert.equal(S.sectionAt([0, 100, 200], 0, true), 0)
})
test('nothing goes to a chat route', async () => { assert.deepEqual(said('createChat'), []) })
