import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')
test('the character in the pages is the logo: the same waves and colours', () => {
  const icon = read('../assets/icon.svg')
  const parts = read('../ui/dist/parts.mjs')
  const waves = [...icon.matchAll(/ d="([^"]+)"/g)].map((m) => m[1])
  const colours = [...icon.matchAll(/(?:fill|stop-color)="(#[0-9a-f]{6})"/g)].map((m) => m[1])
  assert.equal(waves.length, 2)
  assert.equal(colours.length, 4)
  const rule = parts.match(/^\.kv-band,\.kv-ghost\{.*$/m)[0]
  for (const wave of waves) assert.ok(parts.includes(wave), wave)
  for (const colour of colours) assert.ok(rule.includes(colour), colour)
})
