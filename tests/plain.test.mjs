import test from 'node:test'
import assert from 'node:assert/strict'
import { plain } from '../ui/dist/plain.mjs'

const same = (from, to) => assert.equal(plain(from), to)

test('a link is shown by its name', () => {
  same('Sources: [Message format](https://docs.example/a), [Incident](https://docs.example/b).', 'Sources: Message format, Incident.')
  same('See [the page](/chat?sid=1) or [write](mailto:a@example.com)', 'See the page or write')
  same('[Wiki](https://en.example/Bat_(animal)) and ![a picture](https://x.example/p.png)', 'Wiki and a picture')
  same('[Named](https://x.example "A title") here', 'Named here')
})
test('a link that was cut off at the end, too', () => {
  same('Read [the report](https://docs.example/long/pa', 'Read the report')
  same('Read [the report](https://docs.example/long/pa…', 'Read the report')
  same('Read [the report](https://docs.example/a_(b', 'Read the report')
})
test('bold words, code and headings lose their signs', () => {
  same('**Next step:** tell me whether to delete `lamp_12` too.', 'Next step: tell me whether to delete lamp_12 too.')
  same('## Result\n**All `three` pass**, (**really**).', 'Result\nAll three pass, (really).')
  same('Run:\n```sh\nls **/*.js # all\n```\nThen stop.', 'Run:\nls **/*.js # all\nThen stop.')
  same('Use `**/*.js` and `[a](https://x.example)`', 'Use **/*.js and [a](https://x.example)')
})
test('also when the end was cut off', () => {
  same('**Next step: tell me wheth', 'Next step: tell me wheth')
  same('It is in `packages/serv', 'It is in packages/serv')
  same('```sh\nmake te', 'make te')
})
test('other text stays as it is', () => {
  for (const x of ['', 'Use list[0](x) here', '[ ] to do (later)', '[OPTIONS: a | b]', 'https://docs.example/a', 'f[a](b)', '[a]\n(https://x.example)', '2**3**4', 'src/**/*.mjs and lib/**/*.ts', '**/*.js and **/*.ts', 'a * b * c', '__init__', '#12 is open', 'C# 1', '- one\n- two', 'it`s']) same(x, x)
  same(undefined, '')
})
test('a hostile text does not take long', () => {
  const t = performance.now()
  for (const x of ['['.repeat(50000), '[a](https://'.repeat(5000), '[a](https://' + '('.repeat(50000), '[a](https://' + 'x'.repeat(100000) + ' ', '![a'.repeat(30000), '`'.repeat(100000), '`a'.repeat(50000), '**'.repeat(50000), '**a'.repeat(30000), '** a'.repeat(30000), '**' + 'a *'.repeat(30000), '```\n'.repeat(25000), '#'.repeat(100000)]) plain(x)
  assert.ok(performance.now() - t < 500, `${performance.now() - t} ms`)
})
