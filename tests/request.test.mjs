import test from 'node:test'
import assert from 'node:assert/strict'
import { parts, shown } from '../ui/dist/request.mjs'

test('a request shows by name, with its line breaks', () => {
  assert.deepEqual(parts('{\n  "command": "cd a\\nmake",\n  "timeout": 5\n}'), [['command', 'cd a\nmake'], ['timeout', '5']])
  assert.deepEqual(parts('{"edit": {"path": "a"}}'), [['edit', '{\n  "path": "a"\n}']])
})
test('nothing of it is left out: what does not read back word for word stays as it came', () => {
  for (const raw of ['{"command": "rm -r data", "command": "ls"}', '{"n": 1.0}', '{"a": 1} and more', '[1, 2]', '"x"', '- old\n+ new', '{}x', '{"a":"\\u0062"}']) assert.deepEqual(parts(raw), [['', raw]])
  assert.deepEqual(parts(''), [])
  assert.deepEqual(parts('{"a b": "c d"}'), [['a b', 'c d']])
})
test('what draws nothing or turns the text around shows by its number', () => {
  assert.equal(shown('rm\u202e a\u200bb\r\u00a0c\u0000\u{e0041}'), 'rm[U+202E] a[U+200B]b[U+000D][U+00A0]c[U+0000][U+E0041]')
  assert.equal(shown('line one\n\tline two ❤️ ß 日本'), 'line one\n\tline two ❤️ ß 日本')
  assert.equal(shown(undefined), '')
})
