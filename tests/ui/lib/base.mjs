// The test of this folder: a page that is answered from the files, never from a network.
import { readFileSync } from 'node:fs'
import { extname, join, normalize, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test as base } from '@playwright/test'

export { expect }
const HERE = fileURLToPath(new URL('..', import.meta.url))
const DIST = fileURLToPath(new URL('../../../ui/dist', import.meta.url))
const ORIGIN = 'http://localhost'
const TYPES = { '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css' }
const LIBS = { '/harness/react.umd.js': 'react/umd/react.development.js', '/harness/react-dom.umd.js': 'react-dom/umd/react-dom.development.js' }

function fileOf(path) {
  if (path === '/') return join(HERE, 'harness/index.html')
  if (LIBS[path]) return join(HERE, 'node_modules', LIBS[path])
  for (const [prefix, folder] of [['/harness/', join(HERE, 'harness')], ['/apps/kiro-voice/ui/dist/', DIST]]) {
    const file = path.startsWith(prefix) && normalize(join(folder, path.slice(prefix.length)))
    if (file && file.startsWith(folder + sep)) return file
  }
  return ''
}

export const THEMES = ['light', 'dark']
export const SIZES = [{ width: 1100, height: 900 }, { width: 390, height: 844 }]
// Runs `fn(theme, size, name)` for each look the pages must work in.
export const everyLook = (fn) => { for (const theme of THEMES) for (const size of SIZES) fn(theme, size, `${theme} ${size.width}x${size.height}`) }

export const test = base.extend({
  // Everything that went wrong in the page. A test that expects trouble empties it.
  problems: [async ({ page }, use) => {
    const problems = []
    page.on('pageerror', (e) => problems.push(`page error: ${e.message}`))
    page.on('console', (m) => { if (m.type() === 'error') problems.push(`console: ${m.text()}`) })
    page.on('requestfailed', (r) => problems.push(`request failed: ${r.url()}`))
    await page.route('**/*', (route) => {
      const url = new URL(route.request().url())
      if (url.origin !== ORIGIN) { problems.push(`request to another place: ${url.origin}`); return route.abort() }
      try {
        const file = fileOf(decodeURIComponent(url.pathname))
        return route.fulfill({ status: 200, contentType: TYPES[extname(file)] || 'application/octet-stream', body: readFileSync(file) })
      } catch (_) { problems.push(`not found: ${url.pathname}`); return route.fulfill({ status: 404, body: '' }) }
    })
    await page.routeWebSocket(/./, (ws) => { problems.push(`WebSocket to ${ws.url()}`); ws.close() })
    await page.addInitScript({ path: join(HERE, 'lib/measure.js') })
    await use(problems)
    expect(problems, 'errors, failed requests, foreign addresses').toEqual([])
  }, { auto: true }],

  // open({ theme, tab, keys, ... }, { size, call }): the harness with these options, once it shows something.
  open: async ({ page, problems }, use) => {
    await use(async (options = {}, { size, call } = {}) => {
      if (size) await page.setViewportSize(size)
      if (call) await page.addInitScript((data) => { window.__callFixture = data }, call)
      await page.goto(`${ORIGIN}/?${new URLSearchParams(options)}`)
      await page.waitForFunction(() => window.__mounted || window.__mountError, null, { timeout: 10000 }).catch(() => {})
      expect(await page.evaluate(() => window.__mountError || (window.__mounted ? '' : 'nothing was mounted')), problems.join('\n')).toBe('')
      await expect(page.locator('.kv').first()).toBeVisible()
      await expect(page.getByText('Loading', { exact: true }).filter({ visible: true })).toHaveCount(0)
    })
  },
})
