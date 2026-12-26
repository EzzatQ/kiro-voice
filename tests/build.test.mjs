import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const file = new URL('../ui/dist/build.mjs', import.meta.url)
test('the release tool finds its three lines', () => {
  const text = readFileSync(file, 'utf8')
  for (const name of ['VERSION', 'BUILD', 'UI_HASH']) assert.match(text, new RegExp(`^export const ${name} = '[^']+'$`, 'm'))
})
test('every copy of the module has the same page id', async () => {
  const a = await import(file.href + '?v=dev')
  const b = await import(file.href + '?v=next')
  assert.match(a.PAGE_ID, /^[a-z0-9]{8}$/)
  assert.equal(a.PAGE_ID, b.PAGE_ID)
})
