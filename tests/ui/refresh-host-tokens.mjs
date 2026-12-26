// Takes the colours and radii of an installed dashboard into harness/host-tokens.css.
// node refresh-host-tokens.mjs [dist folder]   (or KIROCREW_DIST)
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const INSTALLED = '/Applications/KiroCrew.app/Contents/Resources/backend-dist/kirocrew-backend/lib/python3.12/site-packages/kiro_crew/static/dist'
const DARK = [':root', '[data-theme=dark]', '[data-theme=amber-dark]']
const LIGHT = ['[data-theme=light]', '[data-theme=amber-light]']
const RADII = ['sm', 'md', 'lg', 'xl']

export function tokensFrom(css, build) {
  const wanted = (list) => list.join()
  const blocks = [...css.replace(/\/\*[^]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [selector.trim().replace(/["'\s]/g, ''), body.trim()])
  const block = (list, name) => {
    const found = blocks.filter(([s, body]) => s === wanted(list) && body.includes('--')).map(([, body]) => body.replace(/;$/, ''))
    if (!found.length) throw new Error(`The ${name} colours were not found: no block "${wanted(list)}".`)
    return found.join(';').split(/;(?![^(]*\))/).map((x) => `  ${x.trim()};`).join('\n')
  }
  const radii = RADII.map((size) => {
    const m = new RegExp(`--radius-${size}:\\s*([^;}]+)`).exec(css)
    if (!m) throw new Error(`--radius-${size} was not found.`)
    return `  --radius-${size}: ${m[1].trim()};`
  })
  return `/* Tokens of the Kiro Crew dashboard, build ${build}. Written by refresh-host-tokens.mjs. */
:root, [data-theme=dark] {
${block(DARK, 'dark')}
}
[data-theme=light] {
${block(LIGHT, 'light')}
}
:root {
${radii.join('\n')}
}
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 system-ui, sans-serif; }
`
}

function main() {
  const dist = process.argv[2] || process.env.KIROCREW_DIST || INSTALLED
  const need = (what, fn) => { try { return fn() } catch (e) { throw new Error(`${what} was not found in ${dist} (${e.code || e.message}). Give the dashboard's dist folder as an argument or in KIROCREW_DIST.`) } }
  const files = need('The folder "assets"', () => readdirSync(join(dist, 'assets'))).filter((f) => /^first-load-shared-.*\.css$/.test(f))
  if (!files.length) throw new Error(`assets/first-load-shared-*.css was not found in ${dist}.`)
  const { buildId } = need('build-id.json', () => JSON.parse(readFileSync(join(dist, 'build-id.json'), 'utf8')))
  if (!buildId) throw new Error(`build-id.json in ${dist} has no buildId.`)
  const css = files.map((f) => readFileSync(join(dist, 'assets', f), 'utf8')).join('\n')
  writeFileSync(new URL('harness/host-tokens.css', import.meta.url), tokensFrom(css, buildId))
  console.log(`harness/host-tokens.css: build ${buildId}`)
}
if (process.argv[1] === fileURLToPath(import.meta.url)) try { main() } catch (e) { console.error(e.message); process.exitCode = 1 }
