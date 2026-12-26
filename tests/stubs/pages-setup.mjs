// What the tests of the pages share: the stand-ins, a small window, and an api that remembers what was asked.
import { register } from 'node:module'
register('./pages-loader.mjs', import.meta.url)

export const events = () => {
  const map = new Map()
  return { addEventListener: (n, fn) => { if (!map.has(n)) map.set(n, new Set()); map.get(n).add(fn) }, removeEventListener: (n, fn) => map.get(n)?.delete(fn), fire: (n, e = {}) => [...(map.get(n) || [])].forEach((fn) => fn(e)), count: (n) => (map.get(n) || new Set()).size }
}
const store = new Map()
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), clear: () => store.clear() }
globalThis.window = { ...events(), location: { search: '', pathname: '/apps/kiro-voice' } }
globalThis.document = { ...events(), visibilityState: 'visible', activeElement: null }
export const md = events()
export const clip = []
Object.defineProperty(globalThis, 'navigator', { value: { mediaDevices: md, clipboard: { writeText: async (t) => { clip.push(t) } } }, configurable: true })

export const failure = (status, body) => Object.assign(new Error(`HTTP ${status}`), { status, body: JSON.stringify(body) })
export function makeApi(answers) {
  const asked = []
  const ask = (method) => async (url, body) => {
    const path = url.replace('/apps/kiro-voice/api', '')
    asked.push(body === undefined ? [method, path] : [method, path, body])
    const a = answers[`${method} ${path}`]
    const out = typeof a === 'function' ? a(body) : a
    if (out instanceof Error) throw out
    return out
  }
  return { asked, get: ask('GET'), post: ask('POST'), put: ask('PUT'), del: ask('DELETE'), wrote: () => asked.filter((x) => x[0] !== 'GET') }
}
export const settingsOf = (config = {}, more = {}) => ({ ready: true, minutesToday: 12.4, keys: { gemini: { set: true, last4: 'ab12' }, grok: { set: false }, openai: { set: false }, anthropic: { set: false } }, ...more,
  config: { provider: 'gemini', language: 'en-US', transcriptionLanguages: ['de'], followSpokenLanguage: true, audioOutput: 'headset', outputDeviceId: '', voiceName: {}, soundCues: true, greeting: true, idleMinutes: 3, dailyCapMinutes: 60, confirmBeforeSending: true,
    allowOtherSessions: false, improvePrompts: true, geminiTier: 'free', patience: 'balanced', awsProfile: 'dev', awsRegion: 'us-east-1', awsAccount: '111122223333', ...config } })
