// Needs you in a low window: one item is whole on the screen, and every row of a long list can be reached.
import { CALL } from './lib/call-data.mjs'
import { expect, test } from './lib/base.mjs'

const WAITING = CALL.tasks.filter((t) => t.status !== 'working')
const day = (tasks) => ({ ...CALL, tasks: [...tasks, ...CALL.tasks.filter((t) => t.status === 'working')], board: { ...CALL.board, cards: [], sessions: CALL.board.sessions.filter((s) => ['working', 'idle'].includes(s.state)) } })
// Width, height and zoom. The zoomed ones are a window of 1920x1080; 390x640 is a phone.
const LOW = [[1280, 640, 1], [1280, 560, 1], [1536, 864, 1.25], [1280, 720, 1.5], [960, 540, 2], [390, 640, 1]]

async function show(page) {
  await page.getByRole('button', { name: /^Needs you \d/ }).filter({ visible: true }).first().click()
  await expect(page.getByRole('region', { name: 'On your screen' })).toBeVisible()
}

for (const [width, height, zoom] of LOW) test.describe(`${width}x${height} at ${zoom * 100}%`, () => {
  const size = { width, height }
  test.use({ deviceScaleFactor: zoom })
  for (const task of WAITING) test(`one card is whole, ${task.id} ${task.status}`, async ({ page, open }) => {
    await open({ keys: 'saved' }, { size, call: day([task]) })
    if (task.status === 'approval') await page.getByRole('button', { name: /^Approval: / }).click()
    else await show(page)
    const got = await page.locator('.kv-focus,.kv-appr').evaluate((el) => ({ all: el.scrollHeight, room: el.clientHeight, bottom: el.getBoundingClientRect().bottom, last: [...el.querySelectorAll('button')].at(-1).getBoundingClientRect().bottom }))
    expect(got.all, JSON.stringify(got)).toBeLessThanOrEqual(got.room + 1)
    expect(got.last, JSON.stringify(got)).toBeLessThanOrEqual(got.bottom)
  })

  test('several cards scroll', async ({ page, open }) => {
    const more = ['b', 'c', 'd'].flatMap((x) => WAITING.map((t) => ({ ...t, id: t.id + x, target: t.target + x })))
    await open({ keys: 'saved' }, { size, call: day([...WAITING, ...more]) })
    await show(page)
    const needs = page.getByRole('region', { name: 'Needs you' })
    const line = page.locator('.kv-slim button')
    if (await line.count()) await line.click()
    const rows = needs.getByRole('listitem')
    await expect(rows).toHaveCount(20)
    await expect(rows.first()).toBeVisible()
    const at = await page.locator('.kv-under,.kv-sheet').boundingBox()
    await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2)
    const seen = () => rows.last().evaluate((el) => { const r = el.getBoundingClientRect(); return el.contains(document.elementFromPoint(r.left + 60, r.top + r.height / 2)) })
    expect(await seen(), 'it does not fit').toBe(false)
    await expect(async () => { await page.mouse.wheel(0, 100); await page.waitForTimeout(50); expect(await seen()).toBe(true) }).toPass({ intervals: [20], timeout: 8000 })
  })
})
