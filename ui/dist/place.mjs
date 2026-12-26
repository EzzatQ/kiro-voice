// What a call listens to on the page itself: where the person is, its keys, and the page going away.
export const SHORTCUTS = [['Mute', 'M'], ['Pause', 'P'], ['End call', 'E']]
const LOOK_MS = 1000

const params = (location) => new URLSearchParams(location.search || '')
export function placeOf(location) {
  const q = params(location)
  const path = location.pathname || ''
  return `${path}?sid=${q.get('sid') || ''}` + (path === '/members' ? `&member=${q.get('member') || ''}` : '')
}

// `on`: { left, gone, M, P, E }. Without `stay` the call ends where the person leaves. Returns what takes it all off.
export function watchPage({ stay, sessionKey }, on) {
  const own = String(sessionKey || '').replace(/^dashboard:/, '')
  let place = placeOf(location)
  let off = false
  const look = () => {
    const now = placeOf(location)
    if (off || now === place) return
    // A new session gets its own id in the address a moment after it began.
    const named = own && !/\?sid=[^&]/.test(place) && params(location).get('sid') === own
    if (named) place = now; else on.left()
  }
  const keys = (e) => {
    const letter = /^Key([MPE])$/.exec(e.code || '')
    if (!letter || !e.altKey || !e.shiftKey || e.ctrlKey || e.metaKey || e.repeat) return
    e.preventDefault()
    on[letter[1]]()
  }
  const timer = stay ? 0 : setInterval(look, LOOK_MS)
  window.addEventListener('keydown', keys)
  window.addEventListener('pagehide', on.gone)
  return () => { off = true; clearInterval(timer); window.removeEventListener('keydown', keys); window.removeEventListener('pagehide', on.gone) }
}
