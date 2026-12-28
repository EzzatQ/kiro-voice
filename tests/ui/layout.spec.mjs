// What must stay within reach on a small screen. test.fail marks what does not work yet: see "Broken now" in evals/behaviours.md.
import { CALL } from './lib/call-data.mjs'
import { expect, test } from './lib/base.mjs'

const LONG_CARD = { id: 'c1', title: 'Steps', kind: 'code', text: 'npm run build\n'.repeat(14) }

async function startIsReached(page, open, size) {
  await open({ keys: 'saved' }, { size, call: { ...CALL, board: { ...CALL.board, cards: [LONG_CARD] } } })
  await expect(page.getByRole('region', { name: 'On your screen' })).toBeVisible()
  const start = page.getByRole('button', { name: /^(Start|Continue) call$/ })
  // With the wheel, as a person would. scrollIntoView and Tab also move boxes that a mouse cannot scroll.
  await page.mouse.move(size.width / 4, size.height / 2)
  for (let i = 0; i < 20 && (await start.boundingBox()).y + 60 > size.height; i++) {
    await page.mouse.wheel(0, 100)
    await page.waitForTimeout(50)
  }
  const got = await start.evaluate((el) => {
    const r = el.getBoundingClientRect()
    return { top: r.top, bottom: r.bottom, window: innerHeight, onTop: el.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)) }
  })
  expect(got.bottom, JSON.stringify(got)).toBeLessThanOrEqual(size.height)
  expect(got.onTop, JSON.stringify(got)).toBe(true)
}

for (const [width, height] of [[1280, 800], [1440, 900], [390, 844], [390, 640]]) {
  test(`Start call can be reached under a long card, ${width}x${height}`, ({ page, open }) => startIsReached(page, open, { width, height }))
}
for (const [width, height] of [[1280, 640], [1280, 720]]) {
  test(`Start call can be reached in a low window, ${width}x${height}`, async ({ page, open }) => {
    test.fail()
    await startIsReached(page, open, { width, height })
  })
}

// 320 pixels is the narrowest screen a page has to fit (WCAG 1.4.10), and too narrow with any font.
test('a card keeps its buttons inside on a phone', async ({ page, open }) => {
  test.fail()
  await open({ keys: 'saved' }, { size: { width: 320, height: 700 }, call: CALL })
  const needs = page.getByRole('region', { name: 'Needs you' })
  await expect(needs.getByRole('listitem').first()).toBeVisible()
  const out = await needs.getByRole('button').evaluateAll((all) => all.filter((b) => b.closest('li') && b.getBoundingClientRect().right > b.closest('li').getBoundingClientRect().right + 1).map((b) => b.getAttribute('aria-label') || b.textContent))
  expect(out).toEqual([])
})
