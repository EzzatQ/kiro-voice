// Small notes from the page to the backend's log, for finding out later what went wrong. Never what was said.
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.12'
import { BUILD, PAGE_ID } from './build.mjs?v=0.1.0+dev.20261229.12'

const WAITING = 10
const PER_MINUTE = 20
// One for the page, however many copies of this module it has.
const page = globalThis.__kiroVoiceReport ||= { api: null, queue: [], sent: [], watching: false }

const clean = (value, limit) => String(value ?? '').replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, ' ').slice(0, limit)
function framesOf(error) {
  const stack = String((error && error.stack) || '').replace(String((error && error.message) || ''), '')
  return stack.split('\n').map((l) => l.trim()).filter((l) => /^at |@/.test(l)).slice(0, 3).map((l) => clean(l, 160))
}

export function payloadOf({ module, event, msg, error, storeBuild, keys } = {}) {
  return { build: clean(BUILD, 40), page: clean(PAGE_ID, 16), module: clean(module, 32), event: clean(event, 24), msg: clean(error ? error.message || error : msg, 200),
    stack: framesOf(error), storeBuild: clean(storeBuild, 40), keys: (Array.isArray(keys) ? keys : []).slice(0, 40).map((k) => clean(k, 32)) }
}

function send(payload) {
  const now = Date.now()
  page.sent = page.sent.filter((at) => now - at < 60000)
  if (page.sent.length >= PER_MINUTE) return false
  page.sent.push(now)
  Promise.resolve(page.api.post(`${apiBase}/clientlog`, payload)).catch(() => {})
  return true
}

export function clientLog(fields) {
  try {
    const payload = payloadOf(fields)
    if (page.api) return send(payload)
    if (page.queue.length < WAITING) page.queue.push(payload)
  } catch (_) { /* a note is never worth an error */ }
  return false
}

export function setApi(api) {
  page.api = api || null
  if (!api) return
  for (const payload of page.queue.splice(0)) try { send(payload) } catch (_) { /* as above */ }
}

if (!page.watching && typeof document !== 'undefined' && document.addEventListener) {
  page.watching = true
  document.addEventListener('visibilitychange', () => clientLog({ module: 'page', event: document.visibilityState === 'hidden' ? 'vis-hidden' : 'vis-visible' }))
}
