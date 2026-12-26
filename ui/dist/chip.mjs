// The colour of the Talk chip. The dashboard reads it from the backend, and only when it is told to.
const EVERY_MS = 250
const LATER_MS = [350, 1500]

let host = null
let client = null
let wrong = ''
let count = 0
let last = -Infinity
let timer = 0

const failed = (e) => { wrong = String((e && e.message) || e) }

export function setHostRefresh(fn) { host = typeof fn === 'function' ? fn : null }
export function setQueryClient(next, error) { client = next || null; if (error) failed(error) }

function now() {
  timer = 0
  last = Date.now()
  count += 1
  if (host) try { host() } catch (e) { failed(e) }
  if (client) try { Promise.resolve(client.invalidateQueries({ queryKey: ['session-control-status'], refetchType: 'all' })).catch(failed) } catch (e) { failed(e) }
}

export function refreshChip() {
  if (timer) return
  const wait = last + EVERY_MS - Date.now()
  if (wait > 0) timer = setTimeout(now, wait); else now()
}

// The backend hears of the end of a call a moment later than the page: ask again when it knows.
export function refreshChipSoon() { for (const ms of LATER_MS) setTimeout(refreshChip, ms) }

export const chipDiag = () => ({ qc: !!client, host: !!host, refreshes: count, err: wrong.slice(0, 120) })
