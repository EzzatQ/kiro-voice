// The voice filter's model in a real browser, under the rules that Kiro Crew has for its page and for the files of an app.
import { createServer } from 'node:http'
import { readFileSync, statSync } from 'node:fs'
import { extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

const DIST = fileURLToPath(new URL('../../ui/dist', import.meta.url))
const AT = '/apps/kiro-voice/ui/dist/'
const PAGE = "default-src 'self'; script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; worker-src 'self' blob:; object-src 'none'"
const FILE = "default-src 'none'; sandbox"       // so a worker that is loaded straight from the folder can do nothing
const TYPES = { '.mjs': 'text/javascript', '.js': 'text/javascript', '.json': 'application/json' }
const MOST = 8 * 1024 * 1024

test('the voice model opens under the rules of Kiro Crew, and comes from the browser the second time', async ({ page }) => {
  const asked = [], refused = []
  const server = createServer((request, answer) => {
    const { pathname } = new URL(request.url, 'http://x')
    if (pathname === '/') { answer.writeHead(200, { 'content-type': 'text/html', 'content-security-policy': PAGE }); answer.end('<title>x</title>'); return }
    const file = join(DIST, pathname.slice(AT.length)), type = TYPES[extname(file)]
    asked.push(pathname.slice(AT.length))
    try {
      if (!type || !pathname.startsWith(AT) || statSync(file).size > MOST) throw new Error('refused')
      const body = readFileSync(file)
      answer.writeHead(200, { 'content-type': type, 'content-security-policy': FILE, 'x-content-type-options': 'nosniff', 'cache-control': 'no-cache' })
      answer.end(body)
    } catch (_) { if (pathname !== '/favicon.ico') refused.push(pathname); answer.writeHead(404); answer.end() }
  })
  await new Promise((go) => server.listen(0, '127.0.0.1', go))
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  const look = () => page.evaluate(async (at) => {
    const { openModel } = await import(`${at}voice-model.mjs`)
    const print = await openModel()
    const hum = (f) => new Float32Array(24000).map((_, i) => 0.3 * Math.sin(i * f) * (1 + Math.sin(i / 900)))
    const [a, b, c] = [await print(hum(0.05)), await print(hum(0.05)), await print(hum(0.4))]
    const alike = (x, y) => x.reduce((s, v, i) => s + v * y[i], 0)
    return { size: a.length, same: alike(a, b), other: alike(a, c) }
  }, AT)
  try {
    await page.goto(`http://127.0.0.1:${server.address().port}/`)
    const first = await look()
    expect(first.size).toBe(192)
    expect(first.same).toBeCloseTo(1, 4)
    expect(first.other).toBeLessThan(0.99)
    asked.length = 0
    await page.reload()
    expect((await look()).same).toBeCloseTo(1, 4)
    expect(asked.filter((name) => name.endsWith('.json')), 'loaded once').toEqual([])
    expect([refused, errors]).toEqual([[], []])
  } finally { server.close() }
})
