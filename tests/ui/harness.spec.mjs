// The stand-in itself, and that the measures of lib/ see a fault when there is one.
import { expect, test } from './lib/base.mjs'

test('the panel beside a chat, and leaving the page', async ({ page, open }) => {
  await open({ panel: 'dashboard:chat-1' })
  await expect(page.getByRole('button', { name: 'Start talking' })).toBeVisible()
  expect(await page.locator('.kv').evaluate((el) => el.getBoundingClientRect().width)).toBeGreaterThan(335)
  expect(await page.locator('.kv').evaluate((el) => el.getBoundingClientRect().width)).toBeLessThanOrEqual(340)
  await page.evaluate(() => window.__leave())
  await expect(page.locator('.kv')).toHaveCount(0)
  await page.evaluate(() => window.__show())
  await expect(page.getByRole('button', { name: 'Start talking' })).toBeVisible()
})

test('a backend that fails', async ({ page, open }) => {
  await open({ fail: '/settings' })
  await expect(page.getByRole('alert')).toContainText('Kiro Voice does not answer')
  await page.evaluate(() => { window.__backend.state.fail = '' })
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('button', { name: 'Start call' })).toBeVisible()
})

test('the briefing opens a chat, and tells when it cannot', async ({ page, open }) => {
  await open({ tab: 'settings', at: 'knows' })
  await page.evaluate(() => { window.__launchFails = true })
  await page.getByRole('button', { name: 'Open the chat' }).click()
  await expect(page.getByRole('alert')).toContainText('The chat could not be opened.')
  await page.evaluate(() => { window.__launchFails = false })
  await page.getByRole('button', { name: 'Open the chat' }).click()
  await expect(page.getByText('Waiting for the briefing.')).toBeVisible()
  const launch = await page.evaluate(() => window.__launch)
  expect(launch[0].create).toMatchObject({ slotKey: 'kiro-voice-setup-main', agent: 'kirocrew' })
  expect(launch[1].open).toMatchObject({ slotKey: 'kiro-voice-setup-main', autoSend: false })
})

test('the measures see planted faults', async ({ page, open }) => {
  await open()
  const colours = await page.evaluate(() => ['white', 'rgb(118 118 118)', 'oklch(1 0 0)', 'color(srgb 0 0 0)', 'color-mix(in srgb, #000 50%, #fff)', 'rgba(255, 0, 0, .5)'].map((c) => window.__see.rgba(c).map((x) => Math.round(x * 10) / 10)))
  expect(colours).toEqual([[255, 255, 255, 1], [118, 118, 118, 1], [255, 255, 255, 1], [0, 0, 0, 1], [128, 128, 128, 1], [255, 0, 0, 0.5]])
  expect(await page.evaluate(() => window.__see.ratio([118, 118, 118], [255, 255, 255]))).toBeCloseTo(4.54, 2)

  await page.evaluate(() => {
    const box = document.createElement('div')
    box.innerHTML = `<style>#p{background:#fff;color:#000}#p-hover:hover{color:#ddd}#p button{outline:0!important}#p #p-weak{outline:2px solid #eee!important}</style><div id="p">
      <p id="p-faint" style="color:#999">faint</p><p style="opacity:.4" id="p-dim"><span>dim</span></p>
      <div style="position:relative;height:30px"><svg style="position:absolute;inset:0;width:100%;height:100%"><rect width="100%" height="100%" fill="#222"/></svg><span id="p-over" style="position:relative">over a drawing</span></div>
      <div style="position:relative;height:40px"><svg style="position:absolute;inset:0;width:100%;height:100%"><linearGradient id="p-fill" x2="0" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient><path d="M0 0H900V40H0z" fill="url(#p-fill)"/></svg><span id="p-low" style="position:absolute;bottom:0">low on a gradient</span></div>
      <button id="p-hover">hover</button><button id="p-skip" tabindex="-1">skip</button><button id="p-weak">weak</button>
      <div id="p-wide" style="width:3000px">wide</div><div id="p-stuck" style="height:20px;overflow-y:auto"><button disabled>x</button><div style="height:90px">long</div></div></div>`
    document.querySelector('.kv').append(box)
  })
  const see = await page.evaluate(() => {
    const s = window.__see
    const of = (id) => s.contrastOf(document.getElementById(id)).ratio
    const ring = (id) => { const el = document.getElementById(id); s.rest(); el.focus(); return s.focused().wrong }
    return { faint: of('p-faint'), dim: s.contrastOf(document.querySelector('#p-dim span')).ratio, over: of('p-over'), low: of('p-low'), none: ring('p-hover'), weak: ring('p-weak'), sideways: s.sideways().join(), stuck: s.stuck().join(), lines: s.unreadable('at rest', false, '#p').join() }
  })
  expect(see.faint).toBeCloseTo(2.85, 1)
  expect(see.dim).toBeLessThan(3)
  expect(see.over).toBeLessThan(1.5)
  expect(see.low).toBeLessThan(3)
  expect(see.none).toBe('no focus ring')
  expect(see.weak).toMatch(/^focus ring 1\.\d+:1$/)
  expect(see.sideways).toContain('crosses the edge')
  expect(see.stuck).toContain('div')
  expect(see.lines).toContain('faint')
  await page.locator('#p-hover').hover()
  expect(await page.evaluate(() => window.__see.unreadable('hover', true, '#p').join())).toContain('hover')
})
