// The rules every page keeps. Each is a step of its own, and all of them are looked at even when one fails.
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { expect, test } from './base.mjs'

const axeSource = readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8')
const none = (list, what) => expect.soft(list, what).toEqual([])

export const noErrors = (problems, at) => test.step(`no errors: ${at}`, async () => none([...problems], `errors: ${at}`))
export const nothingSideways = (page, at) => test.step(`nothing sticks out: ${at}`, async () => none(await page.evaluate(() => window.__see.sideways()), `sideways: ${at}`))
export const scrollersReached = (page, at) => test.step(`scrolling boxes by keyboard: ${at}`, async () => none(await page.evaluate(() => window.__see.stuck()), `scroll boxes without keyboard: ${at}`))

export const axe = (page, at) => test.step(`axe: ${at}`, async () => {
  if (!await page.evaluate(() => !!window.axe)) await page.evaluate(axeSource)
  const found = await page.evaluate(() => window.axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'], resultTypes: ['violations'] }))
  none(found.violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(' ')} (${v.help})`)), `axe: ${at}`)
})

// Every state a control can be in. The browser itself is told to show it, so no pointer has to travel.
const STATES = { hover: ['hover'], pressed: ['hover', 'active'], focused: ['focus', 'focus-visible', 'focus-within'] }
export const readable = (page, at) => test.step(`contrast: ${at}`, async () => {
  const bad = await page.evaluate(() => window.__see.unreadable('at rest'))
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('DOM.enable')
  await cdp.send('CSS.enable')
  const { root } = await cdp.send('DOM.getDocument', { depth: 0 })
  const selector = await page.evaluate(() => window.__see.controls)
  const { nodeIds } = await cdp.send('DOM.querySelectorAll', { nodeId: root.nodeId, selector })
  for (const [state, forcedPseudoClasses] of Object.entries(STATES)) {
    await Promise.all(nodeIds.map((nodeId) => cdp.send('CSS.forcePseudoState', { nodeId, forcedPseudoClasses }).catch(() => { /* the page has taken it away */ })))
    bad.push(...await page.evaluate((s) => window.__see.unreadable(s, true), state))
  }
  await cdp.detach() // also ends the forced states
  bad.push(...await page.evaluate(() => {
    const off = [...document.querySelectorAll('.kv button,.kv input,.kv select,.kv textarea')].filter((el) => !el.disabled)
    off.forEach((el) => { el.disabled = true })
    const list = window.__see.unreadable('disabled', true)
    off.forEach((el) => { el.disabled = false })
    return list
  }))
  none(bad, `contrast under 4.5:1: ${at}`)
})

const MOST = 400
export const keyboard = (page, at) => test.step(`Tab: ${at}`, async () => {
  const wanted = await page.evaluate(() => {
    const first = Object.assign(document.createElement('button'), { id: 'before-all' })
    document.body.prepend(first)
    window.__see.rest()
    first.focus()
    return window.__see.stops()
  })
  const visits = []
  for (let i = 0; i < MOST; i++) {
    await page.keyboard.press('Tab')
    const now = await page.evaluate(async () => {
      for (let frame = 0; frame < 3; frame++) await new Promise(requestAnimationFrame) // the page settles after a scroll
      return window.__see.focused()
    })
    if (!now) break
    visits.push(now)
  }
  await page.evaluate(() => document.getElementById('before-all').remove())
  const times = (id) => visits.filter((v) => v.id === id).length
  none([...wanted.filter((w) => times(w.id) !== 1).map((w) => `${w.what}: reached ${times(w.id)} times`)], `Tab reaches each control once: ${at}`)
  none(visits.filter((v) => v.wrong).map((v) => `${v.what}: ${v.wrong}`), `focus rings: ${at}`)
})

export async function allRules(page, problems, at) {
  await noErrors(problems, at)
  await nothingSideways(page, at)
  await axe(page, at)
  await scrollersReached(page, at)
  await readable(page, at)
  await keyboard(page, at)
}
