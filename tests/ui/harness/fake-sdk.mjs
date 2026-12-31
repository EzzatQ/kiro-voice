// Stands in for @kirocrew/app-sdk. The app's own API is answered by the fixtures, in the page.
import { BASE, createBackend } from './fixtures.mjs'

const query = new URLSearchParams(location.search)
const ask = (name) => query.get(name) || undefined
const backend = window.__backend = createBackend({ keys: ask('keys'), usage: ask('usage'), fail: ask('fail'), provider: ask('provider') })
window.__went = []
window.__launch = []
window.__notes = []

const call = (method) => (url, body) => {
  if (!url.startsWith(BASE + '/')) return Promise.reject(new Error(`Not an address of this app: ${url}`))
  return backend.handle(method, url.slice(BASE.length), body)
}
const refuse = async (answer) => { if (!answer.ok) throw Object.assign(new Error(`HTTP ${answer.status}`), { status: answer.status, body: await answer.text() }); return answer }
// What streams or uploads goes to a real server; in the tests there is none.
const raw = (url, init) => fetch(url, init).then(refuse)
const api = { get: call('GET'), put: call('PUT'), post: call('POST'), del: call('DELETE'), raw, request: (url, init) => raw(url, init).then((r) => r.json()) }

// The app's own addresses keep the options of the harness, so that a reload and "back" work.
const HOME = '/apps/kiro-voice'
function navigate(to) {
  window.__went.push(to)
  const url = new URL(to, location.origin)
  if (url.pathname !== HOME || query.get('panel') || query.get('chat')) return
  const next = new URLSearchParams(location.search)
  for (const name of ['tab', 'at']) if (url.searchParams.has(name)) next.set(name, url.searchParams.get(name)); else next.delete(name)
  history.pushState(null, '', `/?${next}`)
}

const launcher = {
  createChat: async (create) => {
    if (window.__launchFails) throw new Error('The chat could not be opened.')
    window.__launch.push({ create })
    return create.slotKey
  },
  openChat: (open) => { window.__launch.push({ open }) },
}
const info = { name: 'kiro-voice', version: '0.0.0', session: { sessionKey: query.get('panel') || query.get('chat') || '' } }
const theme = { theme: document.documentElement.dataset.theme }
const notify = (text, options) => { window.__notes.push({ text, options }) }

export const useAppApi = () => api
export const useNavigate = () => navigate
export const useChatLauncher = () => launcher
export const useNotify = () => notify
export const useAppInfo = () => info
export const useTheme = () => theme
export const useAppEvents = () => {}
