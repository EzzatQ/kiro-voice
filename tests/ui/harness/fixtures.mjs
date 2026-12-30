// The backend of Kiro Voice, in memory. Changes stay, so a saved setting is really there after the page asks again.
export const BASE = '/apps/kiro-voice/api'

const VENDORS = ['gemini', 'grok', 'openai', 'anthropic']
const REGIONS = ['us-east-1', 'us-west-2', 'eu-north-1', 'ap-northeast-1']
const CHAT = 'kiro-voice-setup-main'
const PROMPT = 'Read my earlier sessions and write a short briefing for the voice.'

const refusal = (status, error, code) => Object.assign(new Error(`HTTP ${status}`), { status, body: JSON.stringify(code ? { code, error } : { error }) })
const perVendor = (list, page) => Object.fromEntries(list.map((v) => [v, `https://${v}.example.com/${page}`]))

function usageOf(kind, geminiTier) {
  const use = (minutes, input, output, thoughts, usd, unknown = []) => ({ minutes, tokens: { input, output, thoughts }, cost: { usd, unknown } })
  const models = kind === 'empty' ? {} : {
    'gemini/gemini-4-live': { today: use(4.5, { audio: 6750, text: 1200 }, { audio: 2900, text: 310 }, 420, 0.0612), month: use(83.2, { audio: 124800, text: 22000 }, { audio: 51000, text: 5900 }, 7800, 1.18), total: use(212.4, { audio: 318600, text: 56000 }, { audio: 130000, text: 15000 }, 19900, 3.02) },
    'openai/gpt-realtime-2.1': { today: use(0, {}, {}, 0, 0), month: use(6.1, { audio: 3660, text: 900 }, { audio: 4100, text: 240 }, 0, null, ['audio in', 'audio out']), total: use(6.1, { audio: 3660, text: 900 }, { audio: 4100, text: 240 }, 0, 0.42, ['cached audio']) },
  }
  return { models, geminiTier, tooltip: 'Minutes count from the start of a call to its end.', pricesChecked: '2026-06-01', pricesStale: true, staleAfterDays: 90,
    sources: perVendor(['nova', 'gemini', 'grok', 'openai'], 'pricing'), vendorUsagePages: perVendor(['nova', 'gemini', 'grok', 'openai'], 'usage') }
}

export function createBackend({ keys = 'saved', usage = 'rows', fail = '', provider = 'gemini', voice = keys === 'none' ? '' : 'taught', only = '' } = {}) {
  const saved = (last4) => ({ set: !!last4, last4 })
  const state = {
    fail, usage,
    keys: Object.fromEntries(VENDORS.map((v) => [v, saved(v === 'gemini' && keys !== 'none' ? 'wxyz' : '')])),
    config: {
      provider, language: 'en-US', transcriptionLanguages: ['ar', 'fr'], followSpokenLanguage: false, audioOutput: 'headset', outputDeviceId: '', voiceName: {}, ownVoices: true, lineVoices: {}, soundCues: true, heldTick: true, greeting: true,
      idleMinutes: 3, dailyCapMinutes: 120, confirmBeforeSending: true, onlyMyVoice: !!only, voiceMatch: 46, voiceShort: 35, allowOtherSessions: false, improvePrompts: true, geminiTier: 'paid', patience: 'balanced', awsProfile: '', awsRegion: 'us-east-1', awsAccount: '', debugMode: false, debugDays: 0,
    },
    call: {},
    prints: {},       // a test has to teach it: only then there is a print to compare with
    voice: voice === 'taught' ? { computer: 1782000000, phone: 1782000000 } : {},
  }
  const calls = []

  // A test may set and change this at any time, also after the page has loaded.
  const call = () => (globalThis.__callFixture ? (state.call = globalThis.__callFixture) : state.call)
  const ready = () => call().ready ?? (state.config.provider === 'test' || (state.config.provider === 'nova' ? !!state.config.awsAccount : !!(state.keys[state.config.provider] || {}).set))
  const board = () => { const { tasks = [], bots = [], board: more = {} } = call(); return { tasks, bots, direct: '', ...more } }
  const briefing = () => ({ text: '', at: 0, receiving: true, ...call().briefing, prompt: PROMPT, chat: { slotKey: CHAT, agent: 'kirocrew', title: 'Briefing for Kiro Voice' } })

  const debug = () => (call().debug ||= { logs: [], events: [] })
  // A page of a log: here `start` counts events, there bytes.
  const debugLog = (method, id, query) => {
    const log = debug().logs.find((x) => x.id === id)
    if (!log) throw refusal(404, 'This log was deleted.', 'no_log')
    if (method === 'DELETE') { debug().logs = debug().logs.filter((x) => x !== log); return { ok: true } }
    const start = Number(query.get('start'))
    const events = debug().events.slice(start, start + 20)
    return { events, next: start + events.length, more: start + 20 < debug().events.length, live: log.live }
  }

  const answers = {
    'GET /settings': () => ({ ready: ready(), config: state.config, keys: state.keys, minutesToday: 4.5, voice: state.voice }),
    'PUT /settings': (patch) => { Object.assign(state.config, patch); return answers['GET /settings']() },
    'GET /voice': () => ({ voices: state.prints }),
    'PUT /voice': ({ kind, model, print }) => { state.prints[kind] = { model, print, at: 1782000000 }; state.voice[kind] = 1782000000; state.config.onlyMyVoice = true; return answers['GET /settings']() },
    'DELETE /voice': () => { state.voice = {}; state.prints = {}; state.config.onlyMyVoice = false; return answers['GET /settings']() },
    'PUT /settings/keys': ({ provider: p, key }) => {
      if (!VENDORS.includes(p)) throw refusal(400, 'Unknown service.')
      state.keys[p] = saved(String(key).slice(-4))
      return { ok: true }
    },
    'GET /usage': () => usageOf(state.usage, state.config.geminiTier),
    'GET /tasks': board,
    'GET /voices': () => ({ bots: [{ key: 'research', name: 'Research', voice: 'Puck' }, { key: 'planner', name: 'Trip planner', voice: 'Leda' }], sessions: [{ key: 's1', name: 'Login page', voice: 'Orus' }, { key: 's2', name: 'Weekly report', voice: 'Kore' }] }),
    'DELETE /talk': () => { call().board = { ...call().board, past: { at: 0, lines: [] } }; return board() },
    'POST /tasks/seen': ({ task }) => { const t = (call().tasks || []).find((x) => x.id === task); if (t) t.told = true; return { ok: true } },
    'POST /tasks/dismiss': ({ task, session, back }) => {
      const x = task ? (call().tasks || []).find((t) => t.id === task) : (board().sessions || []).find((s) => s.key === session)
      if (x) x.dismissed = !back
      return { ok: true }
    },
    'POST /approvals': ({ session, mark, answer }) => {
      const { tasks = [], board: { sessions = [] } = {} } = call()
      const x = tasks.find((t) => t.target === session && t.status === 'approval') || sessions.find((s) => s.key === session && s.state === 'approval')
      if (!x || !x.approval) throw refusal(409, 'It no longer waits. It was answered elsewhere, or its time ran out.', 'gone')
      if (x.approval.mark !== mark) throw refusal(409, 'The request changed. Read it again.', 'changed')
      x.approval = null; if (x.status) x.status = 'working'; else x.state = 'working'
      return { status: answer === 'allow' ? 'allowed' : 'rejected' }
    },
    'POST /tasks/reply': () => ({ status: 'sent' }),
    'POST /sessions/search': ({ text }) => ({ sessions: (board().sessions || []).filter((s) => s.title.toLowerCase().includes(String(text).toLowerCase())) }),
    'GET /briefing': briefing,
    'DELETE /briefing': () => { call().briefing = { ...call().briefing, text: '', at: 0 }; return briefing() },
    'POST /ws-ticket': () => ({ port: 1, ticket: 't' }),
    'GET /aws/profiles': () => ({ profiles: ['personal', 'work'], regions: REGIONS }),
    'POST /aws/account': () => ({ account: '123456789012' }),
    'POST /aws/check': () => { const code = call().awsFails; if (code) throw refusal(409, 'AWS refused the request.', code); return { ok: true } },
    'POST /aws/confirm': ({ profile, region, account }) => {
      Object.assign(state.config, { awsProfile: profile, awsRegion: region, awsAccount: account })
      call().ready = true
      return { ok: true }
    },
    'GET /diag': () => ({
      port: 1, principalKind: 'owner-session', envPresent: { KIROCREW_HOME: true, KIROCREW_PORT: true }, imports: { aiohttp: true, websockets: true, boto3: true },
      tls: [{ provider: 'gemini', host: 'gemini.example.com', ok: true }, { provider: 'grok', host: 'grok.example.com', ok: true }, { provider: 'openai', host: 'openai.example.com', ok: false, error: 'connection timed out' }],
      tokenExchange: { ok: true }, keysFileMode: '0600',
    }),
    'GET /diagnostics': () => ({ text: Array.from({ length: 40 }, (_, i) => `12:00:${String(i).padStart(2, '0')} call listening provider=gemini`).join('\n'), logPath: '/home/owner/.kirocrew/logs/kiro-voice.log', logPathShort: '~/.kirocrew/logs/kiro-voice.log' }),
    'POST /clientlog': () => ({ ok: true }),
    // The first look finds it working, the next one finished.
    'POST /personal': ({ parts }) => { call().personal = { looks: 0, parts: parts.length, ...call().personal }; return { id: 1, state: 'working', part: 1, parts: parts.length, waits: false } },
    'GET /personal': () => { const p = call().personal; if (p.error) return { id: 1, state: 'failed', error: p.error }; return p.looks++ ? { id: 1, state: 'done', found: p.found || [] } : { id: 1, state: 'working', part: 1, parts: p.parts, waits: !!p.waits } },
    'DELETE /personal': () => ({ id: 1, state: 'idle' }),
    'GET /debug': () => ({ on: !!state.config.debugMode, days: state.config.debugDays, logs: debug().logs }),
    'DELETE /debug': () => { debug().logs = []; return { on: !!state.config.debugMode, days: state.config.debugDays, logs: [] } },
  }

  async function handle(method, path, body) {
    calls.push({ method, path, body: body === undefined ? undefined : structuredClone(body) })
    if (state.fail && (state.fail === path || state.fail === `${method} ${path}`)) throw refusal(503, 'The backend is not available right now.')
    const forget = method === 'DELETE' && /^\/settings\/keys\/(\w+)$/.exec(path)
    const answer = forget && VENDORS.includes(forget[1]) ? () => { state.keys[forget[1]] = saved(''); return { ok: true } } : Object.hasOwn(answers, `${method} ${path}`) && answers[`${method} ${path}`]
    const [log, query] = path.split('?')
    if (log.startsWith('/debug/')) return structuredClone(debugLog(method, log.slice(7), new URLSearchParams(query)))
    if (!answer) throw new Error(`The fixtures do not know ${method} ${path}`)
    return structuredClone(answer(body))
  }
  return { state, calls, handle }
}
