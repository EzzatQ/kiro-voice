// Keeps a phone's screen on while a call runs: a locked phone stops the page, and with it the call. The browser takes
// the lock away whenever the page is hidden, so it is asked for again each time the page is back.

let want = false
let lock = null // what the browser gave, a request on its way, or null
let tell = () => {}

// Only on a touch screen: a computer's screen may go dark during a call without harm.
export const onPhone = () => !!(globalThis.matchMedia && matchMedia('(pointer: coarse)').matches)

async function ask() {
  if (!want || lock || document.visibilityState !== 'visible') return
  if (!navigator.wakeLock) { tell('unsupported'); return }
  const mine = lock = {}
  try {
    const got = await navigator.wakeLock.request('screen')
    if (!want || lock !== mine) { got.release().catch(() => {}); return } // the call ended meanwhile
    lock = got
    got.addEventListener('release', () => { if (lock === got) { lock = null; tell('released') } })
    tell('on')
  } catch (e) { // battery saver, or the page was hidden just now
    if (lock !== mine) return
    lock = null
    tell('refused', (e && e.name) || '')
  }
}

// `said` hears 'on', 'released', 'refused' and 'unsupported'.
export function keepAwake(on, said) {
  if (said) tell = said
  if (want === on) return
  want = on
  if (on) { ask(); return }
  const had = lock
  lock = null
  if (had && had.release) had.release().catch(() => {})
}

if (typeof document !== 'undefined' && document.addEventListener) document.addEventListener('visibilitychange', ask)
