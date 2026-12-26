// The voices and languages each vendor documents, in the vendor's own order, and how the page names them.
export const VOICES = {
  nova: ['tiffany', 'matthew', 'amy', 'olivia', 'kiara', 'arjun', 'ambre', 'florian', 'beatrice', 'lorenzo', 'tina', 'lennart', 'lupe',
    'carlos', 'carolina', 'leo'],
  gemini: ['Zephyr', 'Puck', 'Charon', 'Kore', 'Fenrir', 'Leda', 'Orus', 'Aoede', 'Callirrhoe', 'Autonoe', 'Enceladus', 'Iapetus',
    'Umbriel', 'Algieba', 'Despina', 'Erinome', 'Algenib', 'Rasalgethi', 'Laomedeia', 'Achernar', 'Alnilam', 'Schedar', 'Gacrux',
    'Pulcherrima', 'Achird', 'Zubenelgenubi', 'Vindemiatrix', 'Sadachbia', 'Sadaltager', 'Sulafat'],
  grok: ['ara', 'eve', 'leo', 'rex', 'sal'],
  openai: ['alloy', 'ash', 'ballad', 'coral', 'echo', 'sage', 'shimmer', 'verse', 'marin', 'cedar'],
}

export const LANGUAGES = {
  nova: ['en-US', 'en-GB', 'en-IN', 'en-AU', 'fr', 'it', 'de', 'es', 'pt', 'hi'],
  gemini: ['af', 'ak', 'sq', 'am', 'ar', 'hy', 'as', 'az', 'eu', 'be', 'bn', 'bs', 'bg', 'my', 'ca', 'ceb', 'zh-Hans', 'zh-Hant', 'hr',
    'cs', 'da', 'nl', 'en', 'en-US', 'en-GB', 'en-AU', 'en-IN', 'en-NG', 'en-SG', 'et', 'fo', 'fil', 'fi', 'fr', 'gl', 'ka', 'de',
    'el', 'gu', 'ha', 'he', 'hi', 'hu', 'is', 'id', 'ga', 'it', 'ja', 'kn', 'kk', 'km', 'rw', 'ko', 'ku', 'ky', 'lo', 'lv', 'lt',
    'mk', 'ms', 'ml', 'mt', 'mi', 'mr', 'mn', 'ne', 'no', 'nb', 'or', 'om', 'ps', 'fa', 'pl', 'pt-BR', 'pt-PT', 'pa', 'qu', 'ro',
    'rm', 'ru', 'sr', 'sd', 'si', 'sk', 'sl', 'so', 'st', 'es', 'sw', 'sv', 'tg', 'ta', 'te', 'th', 'tn', 'tr', 'tk', 'uk', 'ur',
    'uz', 'vi', 'cy', 'fy', 'wo', 'yo', 'zu'],
  grok: ['en', 'ar-EG', 'ar-SA', 'ar-AE', 'bn', 'zh', 'fr', 'de', 'hi', 'id', 'it', 'ja', 'ko', 'pt-BR', 'pt-PT', 'ru', 'es-MX', 'es-ES',
    'tr', 'vi'],
  openai: ['en', 'pl', 'de', 'fr', 'es', 'it', 'pt', 'nl', 'sv', 'no', 'da', 'fi', 'cs', 'sk', 'uk', 'ru', 'tr', 'ar', 'he', 'hi', 'ja',
    'ko', 'zh', 'id', 'vi', 'th', 'el', 'hu', 'ro', 'bg'],
}

// By vendor, because two of them have a voice of the same name. Google's words are its own; Amazon lists where a voice
// comes from; the others publish no word that could be checked.
export const VOICE_NOTES = {
  nova: {
    tiffany: 'US English, feminine', matthew: 'US English, masculine', amy: 'British English, feminine', olivia: 'Australian English, feminine',
    kiara: 'Indian English and Hindi, feminine', arjun: 'Indian English and Hindi, masculine', ambre: 'French, feminine', florian: 'French, masculine',
    beatrice: 'Italian, feminine', lorenzo: 'Italian, masculine', tina: 'German, feminine', lennart: 'German, masculine',
    lupe: 'Spanish, feminine', carlos: 'Spanish, masculine', carolina: 'Portuguese, feminine', leo: 'Portuguese, masculine',
  },
  gemini: {
    Zephyr: 'bright', Puck: 'upbeat', Charon: 'informative', Kore: 'firm', Fenrir: 'excitable', Leda: 'youthful', Orus: 'firm', Aoede: 'breezy',
    Callirrhoe: 'easy-going', Autonoe: 'bright', Enceladus: 'breathy', Iapetus: 'clear', Umbriel: 'easy-going', Algieba: 'smooth', Despina: 'smooth',
    Erinome: 'clear', Algenib: 'gravelly', Rasalgethi: 'informative', Laomedeia: 'upbeat', Achernar: 'soft', Alnilam: 'firm', Schedar: 'even',
    Gacrux: 'mature', Pulcherrima: 'forward', Achird: 'friendly', Zubenelgenubi: 'casual', Vindemiatrix: 'gentle', Sadachbia: 'lively',
    Sadaltager: 'knowledgeable', Sulafat: 'warm',
  },
  grok: {},
  openai: {},
}

export const MAX_OTHER_LANGUAGES = 3

const NAMES = new Intl.DisplayNames(['en'], { type: 'language', languageDisplay: 'standard', fallback: 'none' })
export function languageName(code) {
  try { return NAMES.of(code) || String(code) } catch (_) { return String(code) }
}

const named = {}
export function languageOptions(provider) {
  return named[provider] || (named[provider] = (LANGUAGES[provider] || []).map((code) => ({ code, name: languageName(code) })).sort((a, b) => a.name.localeCompare(b.name, 'en')))
}

const low = (code) => String(code || '').toLowerCase()
const base = (code) => low(code).split('-')[0]
export function matchLanguage(code, provider) {
  if (!code) return ''
  const list = LANGUAGES[provider] || []
  return list.find((x) => low(x) === low(code)) || list.find((x) => low(x) === base(code)) || list.find((x) => base(x) === base(code)) || ''
}

export function toggleOther(list, code, on, defaultCode) {
  const rest = list.filter((x) => low(x) !== low(code) && low(x) !== low(defaultCode))
  if (!on || low(code) === low(defaultCode)) return rest.slice(0, MAX_OTHER_LANGUAGES)
  if (list.some((x) => low(x) === low(code))) return list.filter((x) => low(x) !== low(defaultCode)).slice(0, MAX_OTHER_LANGUAGES)
  return rest.length < MAX_OTHER_LANGUAGES ? [...rest, code] : rest.slice(0, MAX_OTHER_LANGUAGES)
}

const title = (id) => id.charAt(0).toUpperCase() + id.slice(1)
export const voiceOptions = (provider) => (VOICES[provider] || []).map((id) => {
  const note = (VOICE_NOTES[provider] || {})[id]
  return { id, label: title(id) + (note ? ` (${note})` : '') }
})
