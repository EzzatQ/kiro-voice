// What Settings does, by keyboard and by hand, in every theme and size.
import { everyLook, expect, test } from './lib/base.mjs'

const config = (page) => page.evaluate(() => window.__backend.state.config)
const unreadable = (page, where) => page.evaluate((inside) => window.__see.unreadable('now', false, inside), where)
const accent = (page) => page.evaluate(() => { const s = window.__see; return s.rgba(getComputedStyle(document.querySelector('.kv')).getPropertyValue('--accent').trim()).slice(0, 3).map(Math.round) })
const background = (button) => button.evaluate((el) => window.__see.rgba(getComputedStyle(el).backgroundColor).slice(0, 3).map(Math.round))
const contrast = (button) => button.evaluate((el) => window.__see.contrastOf(el).ratio)

const SWITCHES = [['Tick for updates', 'heldTick'], ['Call sounds', 'soundCues'], ['A voice for each Bot and session', 'ownVoices'], ['Spoken greeting', 'greeting'], ['Answer only my voice', 'onlyMyVoice'], ['Confirm before sending', 'confirmBeforeSending'], ['Allow other sessions', 'allowOtherSessions'], ['Improve my prompts', 'improvePrompts'], ['Debug mode', 'debugMode']]
const CHOICES = [['Kind of key', 'geminiTier', { Free: 'free', Paid: 'paid' }], ['I listen with', 'audioOutput', { Headset: 'headset', Speakers: 'speakers' }], ['The voice answers in', 'followSpokenLanguage', { 'The language I speak': true, 'Always English (United States)': false }]]
const PATIENCE = ['Wait before answering', 'patience', { Long: 'patient', Medium: 'balanced', Short: 'quick' }]
const KEYS = { gemini: 'Google API key', grok: 'xAI API key', openai: 'OpenAI API key' }

async function checkChoice(page, [label, key, options]) {
  const group = page.getByRole('radiogroup', { name: label })
  const names = Object.keys(options)
  const now = async () => names.findIndex((n) => options[n] === before[key])
  const before = await config(page)
  const start = await now()
  const radio = (i) => group.getByRole('radio', { name: names[(i + names.length) % names.length], exact: true })
  const stops = () => group.getByRole('radio').evaluateAll((all) => all.filter((r) => r.tabIndex >= 0 && (r.type !== 'radio' || r.checked)).length)
  const is = async (i, how) => {
    const wanted = options[names[(i + names.length) % names.length]]
    await expect.soft.poll(async () => [await radio(i).isChecked(), (await config(page))[key]], { message: `${label}: ${how} selects and saves`, timeout: 1000 }).toEqual([true, wanted])
    expect.soft(await stops(), `${label}: one tab stop after ${how}`).toBe(1)
  }
  expect.soft(await group.getByRole('radio').count()).toBe(names.length)
  expect.soft(await stops(), `${label}: one tab stop`).toBe(1)
  await radio(start).focus()
  await page.keyboard.press('ArrowRight')
  await expect.soft(radio(start + 1), `${label}: the arrow moves the focus`).toBeFocused()
  await is(start + 1, 'ArrowRight')
  await page.keyboard.press('ArrowLeft')
  await is(start, 'ArrowLeft')
  await radio(start + 1).focus()
  await page.keyboard.press('Space')
  await is(start + 1, 'Space')
  await radio(start).focus()
  await page.keyboard.press('Enter')
  await is(start, 'Enter')
}

everyLook((theme, size, look) => {
  const settings = (options) => ({ theme, tab: 'settings', ...options })

  test(`switches, ${look}`, async ({ page, open }) => {
    await open(settings(), { size })
    await expect(page.getByRole('switch')).toHaveCount(SWITCHES.length)
    for (const [name, key] of SWITCHES) {
      const it = page.getByRole('switch', { name, exact: true })
      const was = (await config(page))[key]
      await it.focus()
      for (const [press, wanted] of [['Space', !was], ['Enter', was]]) {
        await page.keyboard.press(press)
        await expect(it, `${name}: ${press}`).toBeChecked({ checked: wanted })
        await expect.poll(async () => (await config(page))[key], `${name}: ${press} saves`).toBe(wanted)
        await expect(it).toBeFocused()
      }
    }
    expect(await page.evaluate(() => window.__backend.calls.filter((c) => c.method === 'PUT').map((c) => Object.keys(c.body).join()))).toEqual(SWITCHES.flatMap(([, key]) => [key, key]))
  })

  test(`choices, ${look}`, async ({ page, open }) => {
    await open(settings(), { size })
    await expect(page.getByRole('radiogroup')).toHaveCount(CHOICES.length)
    for (const choice of CHOICES) await test.step(choice[0], () => checkChoice(page, choice))
    await page.getByLabel('Service', { exact: true }).selectOption('nova')
    await test.step(PATIENCE[0], () => checkChoice(page, PATIENCE))
  })

  test(`keys, ${look}`, async ({ page, open }) => {
    await open(settings({ keys: 'none' }), { size })
    for (const [provider, label] of Object.entries(KEYS)) {
      await test.step(label, async () => {
        const secret = `secret-${provider}-0123456789-${provider.slice(0, 2)}42`
        await page.getByLabel('Service', { exact: true }).selectOption(provider)
        const field = page.getByLabel(label, { exact: true })
        await expect(field).toBeVisible()
        for (const other of Object.values(KEYS)) if (other !== label) await expect(page.getByLabel(other, { exact: true })).toHaveCount(0)
        await expect(field).toHaveAttribute('type', 'password')
        await expect(field).toHaveAttribute('autocomplete', 'off')
        await field.fill(secret)
        await page.getByRole('button', { name: `Show ${label}` }).click()
        await expect(field).toHaveAttribute('type', 'text')
        await page.getByRole('button', { name: `Hide ${label}` }).click()
        await expect(field).toHaveAttribute('type', 'password')
        await page.getByRole('button', { name: `Show ${label}` }).click()
        await page.getByRole('button', { name: `Save ${label}` }).click()
        await expect(field).toHaveValue('')
        await expect(field).toHaveAttribute('type', 'password')
        await expect(page.getByText(`…${secret.slice(-4)}`)).toBeVisible()
        const left = await page.evaluate((start) => document.documentElement.outerHTML.includes(start) || [...document.querySelectorAll('input,textarea')].some((x) => x.value.includes(start)) || JSON.stringify([{ ...localStorage }, { ...sessionStorage }]).includes(start), secret.slice(0, -4))
        expect(left, 'the key is still in the page').toBe(false)
        await page.getByRole('button', { name: `Remove ${label}` }).click()
        await expect(page.getByText(`…${secret.slice(-4)}`)).toHaveCount(0)
        await expect(page.getByRole('button', { name: `Remove ${label}` })).toHaveCount(0)
        expect(await page.evaluate((p) => window.__backend.state.keys[p].set, provider)).toBe(false)
      })
    }
  })

  test(`the Anthropic key, ${look}`, async ({ page, open }) => {
    await open(settings(), { size })
    const field = page.getByLabel('Anthropic API key', { exact: true })
    const note = page.locator('.kv-note', { hasText: 'Anthropic' })
    await expect(field).toHaveCount(0)
    await expect(note).toHaveCount(0)
    await page.getByLabel('Service', { exact: true }).selectOption('openai')
    await expect(field).toHaveAttribute('type', 'password')
    await expect(field).toHaveAttribute('autocomplete', 'off')
    await expect(note).toBeVisible()
    expect.soft(await unreadable(page, '.kv-note')).toEqual([])
    await expect.soft(page.getByRole('status').filter({ hasText: 'no Anthropic key' }), 'the note about the missing key has the role status').toHaveCount(1, { timeout: 1000 })
    await field.fill('secret-anthropic-9876')
    await page.keyboard.press('Enter')
    await expect(page.getByText('…9876')).toBeVisible()
    await expect(note).toHaveCount(0)
  })

  test(`saved, not saved, free tier, ${look}`, async ({ page, open }) => {
    await open(settings(), { size })
    const greeting = page.getByRole('switch', { name: 'Spoken greeting' })
    await greeting.click()
    await expect(page.getByRole('status').filter({ hasText: /^Saved$/ })).toBeVisible()
    expect.soft(await unreadable(page, '.kv-say'), '"Saved"').toEqual([])
    await page.evaluate(() => { window.__backend.state.fail = 'PUT /settings' })
    await greeting.click()
    const alert = page.getByRole('alert')
    await expect(alert).toContainText('The backend is not available right now.')
    await expect(greeting, 'a refused change goes back').toBeChecked({ checked: false })
    expect.soft(await unreadable(page, '.kv-say'), 'the error').toEqual([])
    await page.evaluate(() => { window.__backend.state.fail = '' })
    await page.getByRole('radio', { name: 'Free' }).check()
    const warning = page.getByText('With a free key, Google may use')
    await expect(warning).toBeVisible()
    await expect(alert, 'a save that works takes the error away').toHaveCount(0)
    expect.soft(await unreadable(page, '.kv-note'), 'the warning').toEqual([])
  })

  test(`there and back, and the main button, ${look}`, async ({ page, open }) => {
    await open({ theme }, { size })
    const start = page.getByRole('button', { name: 'Start call' })
    const colour = await accent(page)
    const good = async (button, what) => { expect.soft(await background(button), `${what}: accent colour`).toEqual(colour); expect.soft(await contrast(button), what).toBeGreaterThanOrEqual(4.5) }
    await good(start, 'at rest')
    await start.hover()
    await good(start, 'on hover')

    await page.getByRole('button', { name: 'Settings', exact: true }).click()
    await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
    const save = page.getByRole('button', { name: 'Save Google API key' })
    await expect(save).toBeDisabled()
    expect.soft(await contrast(save), 'disabled').toBeGreaterThanOrEqual(4.5)
    await page.getByLabel('Google API key', { exact: true }).fill('x')
    await good(save, 'Save')
    await page.getByRole('button', { name: 'Back', exact: true }).click()
    await expect(start).toBeVisible()
    await page.goBack()
    await expect(page.getByRole('heading', { level: 1, name: 'Settings' })).toBeVisible()
    await page.goForward()
    await expect(start).toBeVisible()
  })
})

test('a time for debug logs that would delete some now asks first', async ({ page, open }) => {
  const ended = (days) => ({ at: Date.now() / 1000 - days * 86400 - 60, seconds: 60, live: false })
  await open({ tab: 'settings' }, { call: { debug: { logs: [{ id: 'a', ...ended(2) }, { id: 'b', ...ended(10) }, { id: 'c', ...ended(40) }, { id: 'd', ...ended(50), live: true }], events: [] } } })
  const row = page.getByLabel('Delete debug logs')
  const days = async () => (await config(page)).debugDays
  await expect(row).toHaveValue('0')
  await row.selectOption('After 90 days')
  await expect.poll(days).toBe(90)
  await row.selectOption('After 7 days')
  await expect(page.getByRole('alert')).toContainText('2 logs older than 7 days will be deleted now.')
  expect(await days()).toBe(90)
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(row).toHaveValue('90')
  await row.selectOption('After 30 days')
  await expect(page.getByRole('alert')).toContainText('1 log older than 30 days')
  await page.getByRole('button', { name: 'Delete and save' }).click()
  await expect.poll(days).toBe(30)
  await expect(page.getByRole('alert')).toHaveCount(0)
  await row.selectOption('Never')
  await expect.poll(days).toBe(0)
})

test('stop when I talk belongs to speakers', async ({ page, open }) => {
  await open({ tab: 'settings', keys: 'saved' }, {})
  const it = page.getByRole('switch', { name: 'Stop when I talk' })
  await expect(it).toHaveCount(0)
  await page.getByRole('radio', { name: 'Speakers' }).check()
  await expect(it).toBeChecked()
  await it.click()
  await expect.poll(async () => (await config(page)).audioOutput).toBe('speakers-only')
  await expect(page.getByRole('radio', { name: 'Speakers' })).toBeChecked()
  await it.click()
  await expect.poll(async () => (await config(page)).audioOutput).toBe('speakers')
})
