// The rules of rules.mjs for the three pages, in both themes, on a desk and on a phone.
import { CALL } from './lib/call-data.mjs'
import { allRules, axe, noErrors, nothingSideways, readable, scrollersReached } from './lib/rules.mjs'
import { everyLook, expect, test } from './lib/base.mjs'

everyLook((theme, size, look) => {
  test(`settings, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'settings', keys: 'saved' }, { size, call: CALL })
    await noErrors(problems, 'settings')
    await nothingSideways(page, 'settings')
    await scrollersReached(page, 'settings')
    await page.getByText('Usage and estimated cost').click()
    await expect(page.getByRole('region', { name: 'Usage per model' })).toBeVisible()
    await page.getByRole('button', { name: 'Read it', exact: true }).click()
    await page.getByRole('button', { name: 'Check for problems' }).click()
    await page.getByText('Technical details').click()
    await page.getByRole('button', { name: 'Make a report' }).click()
    await expect(page.getByRole('region', { name: 'Report' })).toBeVisible()
    await allRules(page, problems, 'settings, everything open')
  })

  test(`settings with Nova, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, tab: 'settings', provider: 'nova', usage: 'empty' }, { size })
    await page.getByLabel('AWS profile').selectOption('work')
    await expect(page.getByRole('button', { name: 'Use this account' })).toBeVisible()
    for (const rule of [nothingSideways, axe, scrollersReached, readable]) await rule(page, 'an account is chosen')
    await page.evaluate(() => { window.__callFixture = { awsFails: 'aws_signin' } })
    await page.getByRole('button', { name: 'Use this account' }).click()
    await expect(page.getByRole('alert')).toContainText('aws sso login')
    await noErrors(problems, 'the sign-in expired')
    for (const rule of [nothingSideways, axe, readable]) await rule(page, 'the sign-in expired')
  })

  test(`call page, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, keys: 'saved' }, { size, call: CALL })
    await expect(page.getByRole('region', { name: 'Needs you' }).getByText('Fix the login test')).toBeVisible()
    await allRules(page, problems, 'call page')
    await test.step('rows and cards', async () => {
      const middle = async (role, name) => { const b = await page.getByRole('region', { name: 'Working' }).getByRole(role, { name }).boundingBox(); return b.y + b.height / 2 }
      expect.soft(Math.abs(await middle('button', 'Talk to Speed up the build') - await middle('button', /^Speed up the build/)), 'a row keeps its Talk button beside the name').toBeLessThan(12)
      const card = (name) => page.getByRole('region', { name: 'On your screen' }).getByRole('button', { name }).evaluate((el) => getComputedStyle(el).backgroundColor)
      expect.soft(await card('The failing test'), 'the open card looks different from the others').not.toBe(await card('Release page'))
    })
    await page.getByRole('tab', { name: 'History' }).click()
    await page.getByRole('button', { name: 'Expand all' }).or(page.getByRole('button', { name: 'Collapse all' })).click()
    for (const rule of [nothingSideways, axe, scrollersReached, readable]) await rule(page, 'history, cards folded')
  })

  test(`empty call page, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, keys: 'saved' }, { size })
    await expect(page.getByText('Nothing needs you.')).toBeVisible()
    await noErrors(problems, 'empty call page')
    for (const rule of [nothingSideways, axe, scrollersReached, readable]) await rule(page, 'empty call page')
  })

  test(`set-up, ${look}`, async ({ page, open, problems }) => {
    await open({ theme, keys: 'none' }, { size })
    await expect(page.getByRole('heading', { name: 'Set up your first call' })).toBeVisible()
    await allRules(page, problems, 'who pays')
    await page.getByRole('button', { name: /^Change:/ }).first().click()
    await expect(page.getByRole('button', { name: /Grok Voice/ })).toBeVisible()
    for (const rule of [nothingSideways, axe, scrollersReached, readable]) await rule(page, 'who runs the voice')
    await page.getByRole('button', { name: /Gemini 4 Live/ }).click()
    await page.getByLabel('Google API key', { exact: true }).fill('test-key-abcd')
    await page.getByRole('button', { name: 'Save Google API key' }).click()
    await page.getByRole('button', { name: 'Next' }).click()
    await expect(page.getByRole('heading', { name: 'Ready when you are' })).toBeVisible()
    await allRules(page, problems, 'ready')
  })
})

test('Tab brings a control that is half out of its box into view', async ({ page, open }) => {
  await open({ tab: 'settings', keys: 'saved' }, { size: { width: 360, height: 844 }, call: CALL })
  const menu = page.getByRole('navigation', { name: 'Settings' })
  const buttons = await menu.getByRole('button').all()
  await buttons[0].focus()
  for (const [i, button] of buttons.entries()) {
    if (i) await page.keyboard.press('Tab')
    await expect(button).toBeFocused()
    const [b, row] = [await button.boundingBox(), await menu.boundingBox()]
    expect.soft(b.x, `${await button.textContent()}: left`).toBeGreaterThan(row.x)
    expect.soft(b.x + b.width, `${await button.textContent()}: right`).toBeLessThan(row.x + row.width)
  }
})
