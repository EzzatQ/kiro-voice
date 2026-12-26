import test from 'node:test'
import assert from 'node:assert/strict'
import { LANGUAGES, MAX_OTHER_LANGUAGES, VOICES, VOICE_NOTES, languageName, languageOptions, matchLanguage, toggleOther, voiceOptions } from '../ui/dist/languages.mjs?v=dev'

test('each note is about a voice that is offered', () => {
  for (const [p, notes] of Object.entries(VOICE_NOTES)) for (const id of Object.keys(notes)) assert.ok(VOICES[p].includes(id), id)
})
test('names', () => {
  assert.equal(languageName('en-US'), 'English (United States)')
  assert.equal(languageName('de'), 'German')
  assert.equal(languageName('xx'), 'xx')
  assert.equal(languageName('not a code'), 'not a code')
  const names = languageOptions('gemini').map((x) => x.name)
  assert.equal(names.length, LANGUAGES.gemini.length)
  assert.deepEqual(names, [...names].sort((a, b) => a.localeCompare(b, 'en')))
  assert.deepEqual(languageOptions('nobody'), [])
})
test('a stored code finds its entry: same, base, other country, none', () => {
  assert.equal(matchLanguage('EN-us', 'nova'), 'en-US')
  assert.equal(matchLanguage('en-US', 'openai'), 'en')
  assert.equal(matchLanguage('en', 'nova'), 'en-US')
  assert.equal(matchLanguage('pt-AO', 'grok'), 'pt-BR')
  assert.equal(matchLanguage('th', 'nova'), '')
  assert.equal(matchLanguage('', 'nova'), '')
  assert.equal(matchLanguage('en', 'nobody'), '')
})
test('other languages: at most three, never the default', () => {
  assert.equal(MAX_OTHER_LANGUAGES, 3)
  assert.deepEqual(toggleOther(['de', 'fr'], 'it', true, 'en'), ['de', 'fr', 'it'])
  assert.deepEqual(toggleOther(['de', 'fr', 'it'], 'es', true, 'en'), ['de', 'fr', 'it'])
  assert.deepEqual(toggleOther(['de'], 'EN', true, 'en'), ['de'])
  assert.deepEqual(toggleOther(['de', 'en'], 'fr', true, 'en'), ['de', 'fr'])
  assert.deepEqual(toggleOther(['de', 'fr'], 'DE', false, 'en'), ['fr'])
  assert.deepEqual(toggleOther(['de', 'fr'], 'de', true, 'en'), ['de', 'fr'])
})
test('voices carry a word on how they sound where the vendor gives one', () => {
  assert.deepEqual(voiceOptions('gemini')[0], { id: 'Zephyr', label: 'Zephyr (bright)' })
  assert.deepEqual(voiceOptions('grok')[2], { id: 'leo', label: 'Leo' })
  assert.match(voiceOptions('nova').at(-1).label, /^Leo \(Portuguese/)
  assert.deepEqual(voiceOptions('test'), [])
})
