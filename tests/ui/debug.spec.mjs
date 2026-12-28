// Debug mode: the logs, one log, what the voice knew at a moment, sharing and deleting.
import { EVENTS, LOGS } from './lib/debug-data.mjs'
import { CALL } from './lib/call-data.mjs'
import { allRules, axe, noErrors, nothingSideways, readable, scrollersReached } from './lib/rules.mjs'
import { everyLook, expect, test } from './lib/base.mjs'

const call = (more = {}) => ({ debug: { logs: [{ ...LOGS[0], ...more }, ...LOGS.slice(1)], events: EVENTS } })
const isPhone = (page) => page.viewportSize().width < 760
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
    await page.getByRole('button', { name: 'Share' }).click()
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

test('turned on in Settings, the call page shows it', async ({ page, open }) => {
  await open({ tab: 'settings', keys: 'saved' }, { call: { ...CALL, ...call() } })
  await page.getByRole('switch', { name: 'Debug mode' }).click()
  await page.getByRole('button', { name: 'Open debug logs' }).click()
  await expect(page.getByText('Debug mode is on.')).toBeVisible()
  await page.getByRole('button', { name: 'Back', exact: true }).click()
  await page.getByRole('button', { name: 'Debug logs' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Debug logs' })).toBeVisible()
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
