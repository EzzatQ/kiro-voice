// What must stay within reach on a small screen.
import { CALL } from './lib/call-data.mjs'
import { expect, test } from './lib/base.mjs'

const LONG_CARD = { id: 'c1', title: 'Steps', kind: 'code', text: 'npm run build\n'.repeat(60) }
const show = async (page) => {
  await page.getByRole('button', { name: /^Needs you \d/ }).filter({ visible: true }).first().click()
  await expect(page.getByRole('region', { name: 'On your screen' })).toBeVisible()
}

for (const [width, height] of [[1280, 800], [1440, 900], [390, 844], [390, 640], [1280, 640], [1280, 720], [960, 540]]) {
  const low = width > 760 && height <= 760 ? 'in a low window' : 'under a long card'
  test(`Start call can be reached ${low}, ${width}x${height}`, async ({ page, open }) => {
    await open({ keys: 'saved' }, { size: { width, height }, call: { ...CALL, board: { ...CALL.board, cards: [LONG_CARD] } } })
    const start = page.getByRole('button', { name: /^(Start|Continue) call$/ })
    // Without scrolling: it stands on the page before and beside a card.
    for (const step of ['alone', 'beside a card']) {
      if (step !== 'alone') await show(page)
      const got = await start.evaluate((el) => {
        const r = el.getBoundingClientRect()
        return { top: r.top, bottom: r.bottom, window: innerHeight, onTop: el.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)) }
      })
      expect(got.bottom, step + JSON.stringify(got)).toBeLessThanOrEqual(height)
      expect(got.onTop, step + JSON.stringify(got)).toBe(true)
    }
  })
}

// 320 pixels is the narrowest screen a page has to fit (WCAG 1.4.10), and too narrow with any font.
test('a card keeps its buttons inside on a phone', async ({ page, open }) => {
  await open({ keys: 'saved' }, { size: { width: 320, height: 700 }, call: { ...CALL, board: { ...CALL.board, cards: [] } } })
  await show(page)
  const needs = page.getByRole('region', { name: 'Needs you' })
  const names = await needs.getByRole('listitem').getByRole('button', { name: /^Dismiss / }).evaluateAll((all) => all.map((b) => b.getAttribute('aria-label').slice(8)))
  expect(names.length).toBe(7)
  for (const name of names) {
    const row = needs.getByRole('listitem').filter({ has: page.getByRole('button', { name: `Dismiss ${name}`, exact: true }) }).locator('.kv-q-t')
    if (await row.getAttribute('aria-expanded') === 'false') await row.click()
    const key = page.getByRole('region', { name: 'Approvals' }).getByRole('button', { name: `Allow once: ${name}`, exact: true })
    await expect(key.or(page.getByRole('region', { name: 'On your screen' }).getByRole('heading', { name, exact: true }))).toBeVisible()
    const out = await page.locator('.kv-stage,.kv-appr,.kv-needs li').evaluateAll((boxes) => boxes.flatMap((box) => [...box.querySelectorAll('button,input')].filter((b) => b.getBoundingClientRect().right > box.getBoundingClientRect().right + 1).map((b) => b.getAttribute('aria-label') || b.textContent)))
    expect.soft(out, name).toEqual([])
    if (await key.count()) { await page.getByRole('button', { name: /^Approval: /, expanded: true }).click(); await show(page) }
  }
})
