import test from 'node:test'
import assert from 'node:assert/strict'
import './stubs/pages-setup.mjs'
const { bandPaths } = await import('../ui/dist/parts.mjs?v=dev')

// The sharpest corner between two pieces of a path, in degrees. The straight sides of the band are left out.
function corner(path, W) {
  let from = null
  let into = null
  let most = 0
  for (const [, op, rest] of path.matchAll(/([MLQHZ])([^MLQHZ]*)/g)) {
    const n = rest.trim().split(/[ ,]+/).map(Number)
    if (op === 'H') { from = [n[0], from[1]]; into = null; continue }
    if (op === 'Z') break
    const to = n.slice(-2)
    const mid = op === 'Q' ? n.slice(0, 2) : null
    const side = from && [0, W].includes(from[0]) && from[0] === to[0]
    if (!from || side) { from = to; into = null; continue }
    const angle = (a, b) => Math.atan2(b[1] - a[1], b[0] - a[0])
    const out = angle(from, mid || to)
    if (into !== null) { const d = Math.abs(out - into) % (Math.PI * 2); most = Math.max(most, Math.min(d, Math.PI * 2 - d)) }
    into = angle(mid || from, to)
    from = to
  }
  return most * 180 / Math.PI
}

test('the waves have no corners, however wide the window is', () => {
  for (const [W, H, mini] of [[300, 52, true], [366, 92], [760, 104], [1392, 104], [1960, 104], [3400, 104]]) for (const t of [0, 1.3, 7]) {
    const quiet = bandPaths(W, H, 0, t, mini)
    for (const path of quiet) assert.ok(corner(path, W) < 6, `${W} wide, quiet: ${corner(path, W)} degrees`)
    const loud = bandPaths(W, H, 1, t, mini)[0]
    assert.ok(corner(loud, W) < 6, `${W} wide, loud: ${corner(loud, W)} degrees`)
    assert.ok(!/NaN|undefined/.test(quiet.join() + loud))
  }
  assert.ok(corner('M0 0H40L40 10L20 0L0 10Z', 40) > 40, 'a corner is found')
})
