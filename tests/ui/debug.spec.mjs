// Debug mode: the logs, one log, what the voice knew at a moment, sharing and deleting.
import { execFileSync } from 'node:child_process'
import { EVENTS, LOGS } from './lib/debug-data.mjs'
import { CALL } from './lib/call-data.mjs'
import { allRules, axe, noErrors, nothingSideways, readable, scrollersReached } from './lib/rules.mjs'
import { everyLook, expect, test } from './lib/base.mjs'

const call = (more = {}) => ({ debug: { logs: [{ ...LOGS[0], ...more }, ...LOGS.slice(1)], events: EVENTS } })
const isPhone = (page) => page.viewportSize().width < 760
// The steps behind the conversation are folded.
const steps = (time) => time.getByRole('button', { name: /^put_through.* steps$/ }).first().click()
const openLog = async (page) => { await page.getByRole('button', { name: /^Kiro Voice Dec|^Kiro Voice / }).first().click(); await expect(page.getByRole('heading', { level: 2, name: 'Kiro Voice' })).toBeVisible() }

everyLook((theme, size, look) => {
  test(`logs, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'debug' }, { size, call: call({ live: true }) })
    await expect(page.getByText('Debug mode is off.')).toBeVisible()
    await expect(page.getByText('Being written')).toBeVisible()
    await allRules(page, problems, 'list of logs')
  })

  test(`one log, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'debug' }, { size, call: call() })
    await openLog(page)
    const time = page.getByRole('group', { name: 'Timeline' })
    await expect(time.getByRole('button').last()).toHaveAttribute('aria-current', 'true')
    await allRules(page, problems, 'a log')
    await steps(time)
    await time.getByRole('button', { name: /result of put_through/ }).click()
    const side = page.getByRole('group', { name: 'Details' })
    await expect(side.getByRole('region', { name: 'Exact text' })).toContainText('The owner is connected to the session Login page')
    await expect(side.getByRole('list', { name: 'Added since the start' }).getByRole('listitem')).toHaveCount(5)
    await side.getByText('The message as it was sent').click()
    await expect(side.getByRole('region', { name: 'Message' })).toContainText('toolResult')
    await allRules(page, problems, 'a moment')
    // Its cause is one press away.
    await side.getByRole('button', { name: /The voice called put_through/ }).click()
    await expect(side.getByRole('heading', { name: 'The voice called put_through' })).toBeVisible()
    if (isPhone(page)) await expect(time).toBeHidden()
    await page.getByRole('button', { name: 'Go to the end' }).click()
    await expect(time).toBeVisible()
  })

  test(`share and delete, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'debug' }, { size, call: call() })
    await openLog(page)
    await page.getByRole('button', { name: 'Share', exact: true }).click()
    await allRules(page, problems, 'ways to share')
    await page.getByRole('button', { name: 'Share everything' }).click()
    await expect(page.getByRole('region', { name: 'What you share' })).toContainText('Kiro Voice debug log')
    expect(await page.evaluate(() => window.__backend.calls.some((c) => /share=1/.test(c.path)))).toBe(true)
    for (const rule of [nothingSideways, axe, scrollersReached, readable]) await rule(page, 'share')
    const saved = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Download' }).click()
    expect((await saved).suggestedFilename()).toBe(`kiro-voice-debug-${LOGS[0].id}.txt`)
    await page.getByRole('button', { name: 'Close', exact: true }).click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByText('Delete this log?')).toBeVisible()
    await page.getByRole('button', { name: 'Keep' }).click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('list', { name: 'Logs' }).getByRole('listitem')).toHaveCount(2)
    await page.getByRole('button', { name: 'Delete all' }).click()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByText('There are no logs yet.')).toBeVisible()
    await noErrors(problems, 'deleted')
  })
})

test('personal details become labels, and the person has the last word', async ({ page, open, problems }) => {
  for (const size of [{ width: 390, height: 844 }, { width: 1100, height: 480 }]) {
    await open({ tab: 'debug', theme: 'dark' }, { size, call: { ...call(), personal: { waits: true, found: [{ kind: 'project', texts: ['Changelog week', 'changelog'] }] } } })
    await openLog(page)
    await page.getByRole('button', { name: 'Share', exact: true }).click()
    await page.getByRole('button', { name: 'Hide personal details' }).click()
    await expect(page.getByText('The session waits for you.')).toBeVisible()
    const file = page.getByRole('region', { name: 'What you share' })
    await expect(file).toContainText('[project 1]')
    await expect(file).toContainText('call listening provider=gemini') // the diagnostics
    await expect(file).not.toContainText(/Login page|changelog/i)
    await allRules(page, problems, 'details hidden')
    await page.getByRole('checkbox', { name: /Login page/ }).uncheck()
    await expect(file).toContainText('Login page')
    await page.getByLabel('Hide another word or name').fill('goodbye')
    await page.getByRole('button', { name: 'Hide', exact: true }).click()
    await expect(file).toContainText('[hidden 1]')
    await expect(file).not.toContainText(/goodbye/i)
    const sent = await page.evaluate(() => window.__backend.calls.find((c) => c.path === '/personal' && c.method === 'POST').body.parts.join())
    expect(sent).toContain('Login page')
    await page.getByRole('button', { name: 'Back', exact: true }).last().click()
    await page.getByRole('button', { name: 'Leave out what was said' }).click()
    await expect(file).toContainText('characters)')
    await expect(file).not.toContainText(/Login page/)
  }
})

test('a check that fails or is cancelled gives no file', async ({ page, open }) => {
  await open({ tab: 'debug' }, { call: { ...call(), personal: { error: 'The session took too long.' } } })
  await openLog(page)
  await page.getByRole('button', { name: 'Share', exact: true }).click()
  await page.getByRole('button', { name: 'Hide personal details' }).click()
  await expect(page.getByRole('alert')).toContainText('The session took too long.')
  await expect(page.getByRole('region', { name: 'What you share' })).toHaveCount(0)
  await page.evaluate(() => { window.__callFixture.personal = { found: [] } })
  await page.getByRole('button', { name: 'Hide personal details' }).click()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect.poll(() => page.evaluate(() => window.__backend.calls.filter((c) => c.path === '/personal' && c.method === 'DELETE').length)).toBe(1)
  await expect(page.getByRole('button', { name: 'Share everything' })).toBeVisible()
})

const unzip = (path) => JSON.parse(execFileSync('python3', ['-c', "import json,sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); print(json.dumps({n:z.read(n).decode() for n in z.namelist()}))", path], { encoding: 'utf8' }))
const sent = (page, path, method) => page.evaluate(([p, m]) => window.__backend.calls.filter((c) => c.path === p && c.method === m).length, [path, method])

everyLook((theme, size, look) => {
  test(`share the chosen calls as a zip file, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'debug' }, { size, call: { ...call(), personal: { found: [{ kind: 'project', texts: ['Changelog week', 'changelog'] }] } } })
    await page.getByRole('button', { name: 'Share', exact: true }).click()
    const calls = page.getByRole('list', { name: 'Calls' }).getByRole('checkbox')
    await expect(calls).toHaveCount(LOGS.length)
    await expect(page.getByRole('button', { name: 'Next', exact: true })).toBeDisabled()
    await page.getByRole('checkbox', { name: 'All calls' }).check()
    await calls.nth(1).uncheck()
    await expect(page.getByText(`${LOGS.length - 1} of ${LOGS.length} chosen`)).toBeInViewport()
    await allRules(page, problems, 'choose calls')
    await page.getByRole('button', { name: 'Next', exact: true }).click()
    await allRules(page, problems, 'how much')
    await page.getByRole('button', { name: 'Hide personal details' }).click()
    const file = page.getByRole('region', { name: 'What you share' })
    await expect(file).toContainText('[project 1]')
    await allRules(page, problems, 'the zip file')
    await page.getByRole('combobox', { name: 'In the zip' }).selectOption('Diagnostics')
    await expect(file).toContainText('call listening provider=gemini')
    await expect(file).toContainText(/The browser that made this file:\s+browser: .*Chrome\/\d+ /)
    await expect(file).toContainText(/microphone allowed: \w+/)
    const saved = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Download zip' }).click()
    const got = await saved
    expect(got.suggestedFilename()).toMatch(/^kiro-voice-debug-\d{8}-\d{4}\.zip$/)
    const files = unzip(await got.path())
    expect(Object.keys(files)).toEqual([...LOGS.filter((_, i) => i !== 1).map((x) => `${x.id}.txt`), 'diagnostics.txt'])
    expect(files[`${LOGS[0].id}.txt`]).toContain('[project 1]')
    for (const text of Object.values(files)) expect(text).not.toMatch(/Login page|changelog/i)
    expect(await sent(page, '/personal', 'POST')).toBe(1)
    // Back keeps the choice of calls.
    await page.getByRole('button', { name: 'Back', exact: true }).last().click()
    await page.getByRole('button', { name: 'Back', exact: true }).last().click()
    await expect(page.getByText(`${LOGS.length - 1} of ${LOGS.length} chosen`)).toBeVisible()
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect(page.getByRole('list', { name: 'Logs' })).toBeVisible()
  })
})

test('a check that fails gives no zip file', async ({ page, open }) => {
  await open({ tab: 'debug' }, { call: { ...call(), personal: { error: 'The session took too long.' } } })
  await page.getByRole('button', { name: 'Share', exact: true }).click()
  await page.getByRole('checkbox', { name: 'All calls' }).check()
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await page.getByRole('button', { name: 'Hide personal details' }).click()
  await expect(page.getByRole('alert')).toContainText('The session took too long.')
  await expect(page.getByRole('button', { name: 'Download zip' })).toHaveCount(0)
})

test('turned on in Settings, the call page shows it', async ({ page, open }) => {
  await open({ tab: 'settings', keys: 'saved' }, { call: { ...CALL, ...call() } })
  await page.getByRole('switch', { name: 'Debug mode' }).click()
  await page.getByRole('button', { name: 'Open debug logs' }).click()
  await expect(page.getByText('Debug mode is on.')).toBeVisible()
  await page.getByRole('button', { name: 'Back', exact: true }).click()
  await page.getByRole('button', { name: 'Debug logs' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Debug logs' })).toBeVisible()
})

test('who is who: names, folded steps and the full list', async ({ page, open }) => {
  const events = [...EVENTS.slice(0, 31), { n: 40, t: 22, kind: 'line', conn: 2, key: 'research', name: 'the Bot Research', as: true }, { n: 41, t: 23, kind: 'said', conn: 2, text: 'Hi, Research here.' }, { n: 42, t: 24, kind: 'fault', conn: 2, text: 'HTTP 500' }]
  await open({ tab: 'debug' }, { call: { debug: { logs: LOGS, events } } })
  await openLog(page)
  const time = page.getByRole('group', { name: 'Timeline' })
  await expect(time.getByRole('button', { name: /^You 0:0\d What is going on/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /^Kiro Voice 0:0\d Two sessions/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /^R?\s?Research 0:23 Hi, Research here/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /^Changelog week session, update: finished/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /^Connected to Login page \(session\)/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /reported a problem/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /The voice called put_through/ })).toHaveCount(0)
  await time.getByRole('button', { name: /Research here/ }).click()
  await expect(page.getByRole('group', { name: 'Details' }).getByRole('heading', { name: 'Research', exact: true })).toBeVisible()
  await page.getByRole('combobox', { name: 'Show' }).selectOption('all')
  await expect(time.getByRole('button', { name: /The voice called put_through/ })).toBeVisible()
  await expect(time.getByRole('button', { name: /^0:23 Research/ })).toBeVisible()
})

test('in a low window the timeline and the details keep room', async ({ page, open }) => {
  await open({ tab: 'debug' }, { size: { width: 1100, height: 480 }, call: call() })
  await openLog(page)
  for (const name of ['Timeline', 'Details']) expect((await page.getByRole('group', { name }).boundingBox()).height, name).toBeGreaterThan(200)
})

test('a log that is being written goes on by itself', async ({ page, open }) => {
  await open({ tab: 'debug' }, { call: call({ live: true }) })
  await openLog(page)
  await page.evaluate(() => { window.__backend.state.call.debug.events.push({ n: 99, t: 70, kind: 'heard', conn: 2, text: 'One more thing.' }) })
  await expect(page.getByRole('group', { name: 'Timeline' }).getByRole('button').last()).toContainText('One more thing.')
  await expect(page.getByRole('group', { name: 'Details' })).toContainText('One more thing.')
})

// A call on the page, with a backend that only says it listens and which log is written. It makes no sound: the browser
// fetches audio worklets past the harness.
const start = async (page, open, { size, theme, log = LOGS[0].id } = {}) => {
  await page.addInitScript((debug) => {
    AudioWorklet.prototype.addModule = async () => {}
    window.AudioWorkletNode = class extends GainNode { constructor(ctx) { super(ctx); this.port = new MessageChannel().port1 } }
    window.WebSocket = class {
      constructor() { this.readyState = 0; this.bufferedAmount = 0; window.__sent = []; window.__ws = this; setTimeout(() => { this.readyState = 1; this.onopen() }, 10) }
      send(d) { if (typeof d === 'string') { window.__sent.push(JSON.parse(d)); if (JSON.parse(d).t === 'start') this.push({ t: 'state', state: 'listening', provider: 'nova', ...(debug ? { debug } : {}) }) } }
      push(o) { this.onmessage({ data: JSON.stringify(o) }) }
      close() { this.readyState = 3 }
    }
  }, log)
  await open({ theme, keys: 'saved' }, { size, call: { ...CALL, ...call({ live: true }) } })
  await page.getByRole('button', { name: 'Type instead' }).click()
  await expect(page.getByRole('button', { name: 'End call' })).toBeVisible()
  // The button is there before the connection is.
  await page.waitForFunction(() => window.__sent?.some((m) => m.t === 'start'))
  await push(page, { t: 'tasks', ...CALL, direct: '' }, { t: 'transcript', role: 'user', text: 'Connect me to the login page.' }, { t: 'turn_complete' })
}
const push = (page, ...events) => page.evaluate((list) => list.forEach((o) => window.__ws.push(o)), events)
const live = (page) => page.getByRole('region', { name: 'Live log' })
const boxOf = (at) => at.boundingBox()
const apart = (a, b) => a.x + a.width <= b.x + 1 || b.x + b.width <= a.x + 1 || a.y + a.height <= b.y + 1 || b.y + b.height <= a.y + 1

everyLook((theme, size, look) => {
  test(`live log during a call, ${look}`, async ({ page, open, problems }) => {
    await start(page, open, { size, theme })
    await expect(live(page)).toHaveCount(0)
    await page.getByRole('button', { name: 'Show live log' }).click()
    const time = live(page).getByRole('group', { name: 'Timeline' })
    await expect(time.getByRole('button').last()).toBeVisible()
    await page.evaluate(() => { window.__backend.state.call.debug.events.push({ n: 99, t: 70, kind: 'heard', conn: 2, text: 'One more thing.' }) })
    await expect(time.getByRole('button').last()).toContainText('One more thing.')
    await expect(time.getByRole('button').last()).toBeInViewport()
    for (const name of ['Mute', 'Pause', 'End call', 'Send']) expect(apart(await boxOf(live(page)), await boxOf(page.getByRole('button', { name, exact: true }))), `${name} stays free`).toBe(true)
    expect(apart(await boxOf(live(page)), await boxOf(page.locator('.kv-pane .kv-band')))).toBe(true)
    await allRules(page, problems, 'live log')
    await steps(time)
    await time.getByRole('button', { name: /result of put_through/ }).click()
    await expect(live(page).getByRole('group', { name: 'Details' }).getByRole('region', { name: 'Exact text' })).toContainText('The owner is connected to the session Login page')
    await allRules(page, problems, 'a moment, live')
    // What needs an OK is never behind it.
    await push(page, { t: 'pending', pendingId: 'p1', title: 'Login page', text: 'Run the tests again.', nonce: 'n' })
    await expect(page.getByText('Run the tests again.')).toBeInViewport()
    if (size.width < 760) await page.getByRole('button', { name: 'Hide live log' }).click()
    else { await live(page).getByRole('button', { name: 'Follow the call' }).focus(); await page.keyboard.press('Escape') }
    await expect(live(page)).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Show live log' })).toBeFocused()
    expect(await page.evaluate(() => window.__sent.filter((m) => ['stop', 'pause'].includes(m.t)))).toEqual([])
    await expect(page.getByRole('button', { name: 'End call' })).toBeVisible()
  })
})

test('the live log does not pull away who scrolled up, and stays as it was left', async ({ page, open }) => {
  await start(page, open)
  await page.getByRole('button', { name: 'Show live log' }).click()
  const time = live(page).getByRole('group', { name: 'Timeline' })
  await expect(time.getByRole('button').last()).toBeInViewport()
  await time.evaluate((el) => { el.scrollTop = 0; el.dispatchEvent(new Event('scroll')) })
  await page.evaluate(() => { window.__backend.state.call.debug.events.push({ n: 99, t: 70, kind: 'heard', conn: 2, text: 'One more thing.' }) })
  await expect(time.getByRole('button').last()).toContainText('One more thing.')
  expect(await time.evaluate((el) => el.scrollTop)).toBe(0)
  await page.getByRole('button', { name: 'End call' }).click()
  await expect(live(page)).toHaveCount(0)
  await page.getByRole('button', { name: 'Type instead' }).click()
  await expect(live(page)).toBeVisible()
  await page.getByRole('button', { name: 'Full page' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Debug logs' })).toBeVisible()
  await page.getByRole('button', { name: 'Back to the call' }).click()
  await expect(live(page)).toBeVisible()
})

test('a call without a log offers none', async ({ page, open }) => {
  await start(page, open, { log: '' })
  await expect(page.getByRole('button', { name: 'Show live log' })).toHaveCount(0)
})
