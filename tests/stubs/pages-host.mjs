// Stands in for the dashboard and for the call engine, whose modules have tests of their own.

export const host = {}
export const calls = []
const note = (name) => (...args) => { calls.push([name, ...args]); return host.answers[name] ? host.answers[name](...args) : undefined }
const listeners = new Set()
const EMPTY = { status: 'idle', provider: '', sessionKey: '', starting: false, stay: false, since: 0, lines: [], pending: null, error: '', code: '', notice: '', stopReason: '', meter: null, tool: '', toolAt: 0, waitAt: 0,
  mic: null, noMic: false, muted: false, paused: false, chip: '', awake: '', tasks: [], bots: [], sessions: [], sessionCount: 0, sessionTotal: 0, events: [], cards: [], past: { at: 0, seconds: 0, lines: [] }, direct: '', directKey: '', about: '', attached: [], answered: {} }
let state = EMPTY
export function reset() {
  calls.length = 0
  listeners.clear()
  state = EMPTY
  Object.assign(host, { answers: {}, info: { session: { sessionKey: 'dashboard:a1' } }, api: null, query: { client: true }, outputs: { supported: true, labelled: true, devices: [] }, inputs: [], ready: true })
}
export const setState = (more) => { state = { ...state, ...more }; [...listeners].forEach((fn) => fn()) }
export const said = (name) => calls.filter((c) => c[0] === name).map((c) => c.slice(1))
reset()

// @kirocrew/app-sdk and @tanstack/react-query
export const useAppInfo = () => host.info
export const useAppApi = () => host.api
export const useNavigate = () => note('navigate')
export const useNotify = () => note('notify')
export const useChatLauncher = () => ({ createChat: note('createChat'), openChat: note('openChat') })
export const useQueryClient = () => { if (!host.query) throw new Error('no client'); return host.query }

// store.mjs
export const BUILD = 'stub'
export const levels = { in: 0, out: 0 }
export const SHORTCUTS = [['Mute', 'M'], ['Pause', 'P'], ['End call', 'E']]
export const drafts = new Map()
export const getState = () => state
export const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }
export const isActive = (s = state) => s.starting || s.status === 'listening'
export const isReady = (s) => !!s.ready
export const loadSettings = async (api) => { calls.push(['loadSettings']); return api.get('/settings') }
export const [start, stop, ensureSession, confirm, reject, ptt, setTasks, setQueryClient, setHostRefresh, startFromChip, setOutput, connect, setMuted, setPaused, micOn, sendText, showError, talkWithoutFilter, wasMe] =
  ['start', 'stop', 'ensureSession', 'confirm', 'reject', 'ptt', 'setTasks', 'setQueryClient', 'setHostRefresh', 'startFromChip', 'setOutput', 'connect', 'setMuted', 'setPaused', 'micOn', 'sendText', 'showError', 'talkWithoutFilter', 'wasMe'].map(note)
// link, report, build, float
export const apiBase = '/apps/kiro-voice/api'
export const setApi = note('setApi')
export const clientLog = note('clientLog')
export const VERSION = '0.0.0'
export const setHome = note('setHome')
// voice-model
export const MODEL = 'stub-1'
export const openModel = note('openModel')
// devices, call-audio, chimes
export const listOutputs = async () => host.outputs
export const listInputs = async () => host.inputs
export const revealLabels = async () => { calls.push(['revealLabels']); return host.outputs }
export const isPresent = (id, list) => !id || list.some((d) => d.id === id)
export const openMic = note('openMic')
export class Mic {
  constructor(hear) { this.hear = hear }
  async open(asked) { calls.push(['Mic.open', asked]); host.mic = this }
  close() { calls.push(['Mic.close']) }
}
export const micError = (e) => e
export const chime = note('chime')
