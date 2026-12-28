// Needs you in a low window: what fits is shown whole, and the line under the list counts what is out of sight.
import { CALL } from './lib/call-data.mjs'
import { expect, test } from './lib/base.mjs'

const WAITING = CALL.tasks.filter((t) => t.status !== 'working')
// What is worked on and the sessions under it fill the column, so Needs you gets no more than its least height.
const day = (tasks) => ({ ...CALL, tasks: [...tasks, ...CALL.tasks.filter((t) => t.status === 'working')], board: { ...CALL.board, sessions: CALL.board.sessions.filter((s) => ['working', 'idle'].includes(s.state)) } })
// Width, height and zoom. The zoomed ones are a window of 1920x1080; 390x640 is a phone.
const LOW = [[1280, 640, 1], [1280, 560, 1], [1536, 864, 1.25], [1280, 720, 1.5], [960, 540, 2], [390, 640, 1]]

const listOf = (page) => page.getByRole('region', { name: 'Needs you' }).getByRole('list').evaluate((ul) => {
  const box = ul.getBoundingClientRect()
  const hidden = [...ul.children].filter((li) => li.getBoundingClientRect().bottom > box.bottom + 8).length
  const line = ul.parentElement.querySelector('.kv-more')
  return { height: Math.round(box.height), rows: ul.scrollHeight, hidden, line: line ? line.textContent : '' }
})
// The list measures itself and draws again: wait until it says the same twice.
async function settled(page) {
  let last = ''
  await expect(async () => { const now = JSON.stringify(await listOf(page)); const same = now === last; last = now; expect(same).toBe(true) }).toPass({ intervals: [100] })
  return JSON.parse(last)
}

for (const [width, height, zoom] of LOW) test.describe(`${width}x${height} at ${zoom * 100}%`, () => {
  const size = { width, height }
  test.use({ deviceScaleFactor: zoom })
  for (const task of WAITING) test(`one card is whole, ${task.id} ${task.status}`, async ({ page, open }) => {
    await open({ keys: 'saved' }, { size, call: day([task]) })
    const list = await settled(page)
    expect(list.line, JSON.stringify(list)).toBe('')
    expect(list.rows, JSON.stringify(list)).toBeLessThanOrEqual(list.height + 1)
  })

  test('several cards scroll', async ({ page, open }) => {
    const more = WAITING.map((t) => ({ ...t, id: t.id + 'b', target: t.target + 'b' }))
    await open({ keys: 'saved' }, { size, call: day([...WAITING, ...more]) })
    const needs = page.getByRole('region', { name: 'Needs you' })
    const expandAll = needs.getByRole('button', { name: 'Expand all' })
    if (await expandAll.count()) await expandAll.click()
    const first = await settled(page)
    expect(first.height).toBeGreaterThan(400)
    expect(first.hidden).toBeGreaterThan(0)
    expect(first.line).toBe(`${first.hidden} more below`)
    await needs.locator('.kv-more').click()
    const next = await settled(page)
    expect(next.hidden).toBeLessThan(first.hidden)
    expect(next.line).toBe(next.hidden ? `${next.hidden} more below` : '')
    await needs.getByRole('list').evaluate((ul) => ul.scrollTo(0, ul.scrollHeight))
    await expect(needs.locator('.kv-more')).toHaveCount(0)
  })
})

// Near its least height the line itself decides if the rows fit, so it must not come and go.
test('the line stays or goes for good at every height of the rows', async ({ page, open }) => {
  for (const width of [1280, 390]) {
    await open({ keys: 'saved' }, { size: { width, height: 640 }, call: day([WAITING[0]]) })
    const list = page.getByRole('region', { name: 'Needs you' }).getByRole('list')
    for (let rows = 440; rows <= 540; rows += 5) {
      // A scroll makes the page measure again.
      await list.evaluate((ul, px) => { ul.firstElementChild.style.minHeight = px + 'px'; ul.dispatchEvent(new Event('scroll')) }, rows)
      const got = await settled(page)
      expect.soft(got.line, `${width}, rows of ${rows}: ${JSON.stringify(got)}`).toBe(got.hidden ? '1 more below' : '')
      if (rows <= 500) expect.soft(got.hidden, `${width}, rows of ${rows}: ${JSON.stringify(got)}`).toBe(0)
    }
  }
})
