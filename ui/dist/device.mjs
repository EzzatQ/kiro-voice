// What a developer needs to know of the browser and the device. Nothing here says who the owner is or where.
import { BUILD } from './build.mjs?v=0.1.0+dev.20261229.24'

// Four numbers in a row look like a network address and would be hidden: the first one says enough.
const versions = (text) => String(text || '').replace(/(\d+)(?:\.\d+){3}/g, '$1')
const matches = (query) => { try { return !!globalThis.matchMedia && matchMedia(query).matches } catch (_) { return false } }
const yes = (x) => (x ? 'yes' : 'no')

// `sound`: what the microphone really opened with. Every value is a short text.
export function device(sound) {
  const n = globalThis.navigator || {}
  const link = n.connection || {}
  const { innerWidth: w = 0, innerHeight: ht = 0, devicePixelRatio: by = 1, screen: s = {} } = globalThis.window || {}
  return Object.fromEntries(Object.entries({
    browser: versions(n.userAgent),
    page: BUILD,
    window: `${w}x${ht} of ${s.width || 0}x${s.height || 0}, ${by} pixels per point`,
    touch: yes(n.maxTouchPoints > 0),
    installed: yes(matches('(display-mode: standalone)') || n.standalone),
    language: n.language,
    network: [link.effectiveType, link.rtt && `${link.rtt} ms`, n.onLine === false && 'offline'].filter(Boolean).join(', '),
    microphone: sound && [`echo cancellation ${sound.echoCancellation === false ? 'off' : 'on'}`, `noise suppression ${sound.noiseSuppression === false ? 'off' : 'on'}`, `automatic volume ${sound.autoGainControl === false ? 'off' : 'on'}`, sound.sampleRate && `${sound.sampleRate} Hz`].filter(Boolean).join(', '),
    speakers: sound && sound.speakers,
  }).filter(([, x]) => x).map(([key, x]) => [key, String(x).slice(0, 300)]))
}

// Rarely changing, but only the browser can say it: may the page use the microphone, and does the sound run?
export async function abilities() {
  const n = globalThis.navigator || {}
  let microphone = 'unknown'
  try { microphone = (await n.permissions.query({ name: 'microphone' })).state } catch (_) { /* not every browser tells */ }
  let kinds = []
  try { kinds = (await n.mediaDevices.enumerateDevices()).map((d) => d.kind) } catch (_) { /* none */ }
  const count = (kind) => kinds.filter((k) => k === kind).length
  return { 'microphone allowed': microphone, 'sound devices': `${count('audioinput')} microphones, ${count('audiooutput')} outputs`, 'secure page': yes(globalThis.isSecureContext), 'can compress': yes(typeof CompressionStream !== 'undefined') }
}
const NAME = { page: 'page build', installed: 'opened as an app' }
export const deviceLines = (x) => Object.entries(x || {}).map(([key, value]) => `${NAME[key] || key}: ${value}`)
