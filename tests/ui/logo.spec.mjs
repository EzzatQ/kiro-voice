// The top of the call is the logo: a body and two darker waves, in the logo's own purple.
import { expect, everyLook, test } from './lib/base.mjs'
import { CALL } from './lib/call-data.mjs'

const band = (page) => page.locator('.kv-band').first()
const colour = (page, part, name) => band(page).locator(part).evaluate((e, name) => getComputedStyle(e)[name], name)

everyLook((theme, size, look) => {
  test(`the band is the logo, ${look}`, async ({ page, open }) => {
    await open({ theme, keys: 'saved' }, { size })
    for (const part of ['.body', '.back', '.front', '.face']) await expect(band(page).locator(part)).toHaveAttribute('d', /^M[\d.]/)
    // Every gradient that a shape asks for is there once.
    const fills = await page.locator('.kv-wave .body, .kv-ghost .body').evaluateAll((all) => all.map((e) => document.querySelectorAll(e.getAttribute('fill').slice(4, -1)).length))
    expect(fills.length).toBeGreaterThan(0)
    expect(new Set(fills)).toEqual(new Set([1]))
    // The accent of the dashboard does not change it.
    const before = await colour(page, '.front', 'fill')
    await page.addStyleTag({ content: ':root,:root *{--accent:#ff0000!important;--accent-subtle:#ff000033!important}' })
    expect(await colour(page, '.front', 'fill')).toBe(before)
    // While it speaks it has the dark waves of the icon and white eyes.
    await band(page).evaluate((e) => { e.className = 'kv-band speaking' })
    expect(await colour(page, '.front', 'fill')).toBe('rgb(60, 17, 134)')
    expect(await colour(page, '.back', 'fill')).toBe('rgb(99, 34, 203)')
    // Words can be read on every colour the band takes.
    for (const state of ['speaking', 'grey', 'warn', '']) {
      await band(page).evaluate((e, state) => { e.className = 'kv-band ' + state }, state)
      expect(await page.evaluate((state) => window.__see.unreadable(state, false, '.kv-band'), state)).toEqual([])
    }
  })
  test(`no colour comes from the accent of the dashboard, ${look}`, async ({ page, open }) => {
    for (const options of [{ keys: 'saved' }, { keys: 'none' }, { tab: 'settings', keys: 'saved' }]) {
      await open({ theme, ...options }, { size, call: CALL })
      await page.addStyleTag({ content: '*,*::before,*::after{transition:none!important;animation:none!important}' })
      const [before, after] = await page.evaluate(() => {
        const colours = () => [...document.querySelectorAll('.kv, .kv *')].filter((e) => !e.closest('style')).map((e) => {
          const s = getComputedStyle(e)
          return [e.tagName, s.color, s.backgroundColor, s.borderColor, s.outlineColor, s.fill, s.stroke, s.boxShadow, s.accentColor].join(' ')
        })
        const first = colours()
        const other = document.createElement('style')
        other.textContent = ':root,[data-theme]{--accent:#ff0000!important;--accent-fg:#00ff00!important;--accent-hover:#ff0000!important;--accent-subtle:#ff000033!important;--ok:#ff0000!important;--ring:#ff0000!important}'
        document.head.append(other)
        return [first, colours()]
      })
      expect(after).toEqual(before)
    }
  })
})
