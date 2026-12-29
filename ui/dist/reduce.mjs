// What each message of a call changes on the page. Pure: a state and an event give the next state.
const LINES = 80
const NUMBERS = 20
const ATTACHED = 6

export const NO_PAST = { at: 0, seconds: 0, lines: [] }
export const EMPTY = {
  planned: '', ending: false, // what the voice is about to say; its turn is over, but not its captions
  status: 'idle', provider: '', sessionKey: '', starting: false, stay: false, since: 0,
  lines: [], pending: null, pendingShownAt: 0, error: '', code: '', notice: '', stopReason: '', meter: null, echo: null,
  tool: '', toolAt: 0, waitAt: 0, mic: null, noMic: false, muted: false, paused: false, chip: '', ttfa: [], awake: '',
  tasks: [], bots: [], sessions: [], sessionCount: 0, sessionTotal: 0, events: [], cards: [], past: NO_PAST,
  direct: '', directKey: '', about: '', attached: [], answered: {}, debugLog: '', flow: null,
  filter: null, missed: null, // the voice filter, and speech it refused that may have been the owner's
}
// What ends with a call, whatever ended it.
export const OVER = { planned: '', ending: false, status: 'idle', starting: false, pending: null, pendingShownAt: 0, tool: '', toolAt: 0, waitAt: 0, mic: null, chip: '', muted: false, paused: false, direct: '', directKey: '', about: '', debugLog: '', flow: null, filter: null, missed: null }

export const isActive = (s) => !!s.starting || s.status === 'listening'
const inCall = (s) => isActive(s) || s.status === 'reconnecting'
const add = (lines, line) => [...lines, line].slice(-LINES)
const swap = (lines, i, line) => lines.map((l, n) => (n === i ? line : l))
// The line broke: what was said stays, and what comes next is a new line. Nothing can be moved on to until the call is back.
const finish = (lines) => lines.map((l) => (l.done ? l : { ...l, done: true }))
export const broken = (s) => ({ planned: '', ending: false, lines: finish(s.lines), flow: s.flow && { ...s.flow, phase: '', until: 0, left: 0 } })

const contents = ({ t: _t, ...rest }) => rest

// Where a piece of an answer goes on: a tool that ran in the middle of a sentence does not break the line.
const SENTENCE_END = /[.!?…:;]["'”’)\]*]*$/
function openLine(lines, role) {
  let i = lines.length - 1
  while (role === 'assistant' && i > 0 && lines[i].role === 'did') i -= 1
  const l = lines[i]
  if (!l || l.role !== role || l.done || l.itemId) return -1
  return i === lines.length - 1 || !SENTENCE_END.test(l.text.trim()) ? i : -1
}

// Two sentences that come without a space between them.
const join = (said, text) => said + (/[a-z)][.!?]$/.test(said) && /^[A-Z]/.test(text) ? ' ' : '') + text

function transcript(s, { role, text = '', final = false, cumulative = false, itemId }, now) {
  const heard = text.trim() ? { waitAt: role === 'user' ? now : role === 'assistant' ? 0 : s.waitAt } : {}
  if (itemId) {
    const i = s.lines.findIndex((l) => l.itemId === itemId && l.role === role)
    if (i >= 0 && s.lines[i].final && !final) return s
    const line = { role, text, done: !!final, itemId, final: !!final }
    if (i < 0) return text ? { ...s, ...heard, lines: add(s.lines, line) } : s
    return { ...s, ...heard, lines: swap(s.lines, i, { ...line, text: text || s.lines[i].text }) }
  }
  const i = openLine(s.lines, role)
  if (i < 0) return text.trim() ? { ...s, ...heard, lines: add(s.lines, { role, text, done: !!final }) } : s
  const said = s.lines[i].text
  return { ...s, ...heard, lines: swap(s.lines, i, { role, text: cumulative ? text || said : join(said, text), done: !!final }) }
}

function board(s, e) {
  const list = (x) => (Array.isArray(x) ? x : [])
  const sessionCount = e.sessionCount ?? 0
  const next = { ...s, loaded: true, tasks: list(e.tasks), bots: list(e.bots), sessions: list(e.sessions), events: list(e.events), cards: list(e.cards),
    sessionCount, sessionTotal: e.sessionTotal ?? sessionCount, past: e.past || s.past, direct: (e.direct || '').replace(/^the task \S+ \((.*)\)$/s, 'the task $1'), directKey: e.directKey || '' }
  if (next.direct !== s.direct && inCall(s)) next.lines = add(s.lines, { role: 'break', text: `${next.direct || 'Kiro Voice'} is on the line`, done: true })
  return next
}

// What the call is about, whether this is a moment to switch, and the updates that are held back. Null before the backend tells.
function flow(e, now) {
  const waiting = (Array.isArray(e.waiting) ? e.waiting : []).filter((x) => x && x.title)
  const line = e.line || '' // put through to somebody: what waits elsewhere is for Kiro Voice, and only counted
  if (line) {
    const keys = waiting.filter((x) => x.key === line && x.kind === 'approval')
    return { line, title: (e.topic && e.topic.title) || '', phase: 'busy', until: 0, left: 0, waiting, fresh: waiting.filter((x) => x.state === 'new' && x.key !== line).length, next: null,
      approval: keys.length ? { title: keys[0].title, count: keys.length } : null }
  }
  const others = waiting.filter((x) => x.state === 'new' && !(e.topic && e.topic.key && x.key === e.topic.key)) // more on this subject comes by itself
  return { line, title: (e.topic && e.topic.title) || '', phase: e.phase || '', until: Number.isFinite(e.left) ? now + e.left * 1000 : 0, left: Number.isFinite(e.left) ? e.left : 0, waiting,
    fresh: others.length, next: others[0] || null, approval: e.approval || null }
}

const SINK = { fallback: 'Your chosen speaker is not connected. The system’s speaker is used.', unsupported: 'This browser cannot choose a speaker. The system’s speaker is used.' }

export function reduce(s, e, now = Date.now()) {
  switch (e.t) {
    case 'transcript': return { ...transcript(s, e, now), ...(e.role === 'assistant' && s.planned.startsWith((e.text || '').trim()) ? { planned: s.planned.slice(e.text.trim().length).trim() } : {}) }
    case 'turn_complete': return { ...s, waitAt: 0, ending: !!s.planned, lines: s.planned ? s.lines : finish(s.lines) }
    case 'interrupted': return { ...s, planned: '', ending: false, lines: s.ending ? finish(s.lines) : s.lines }
    case 'planned': return { ...s, planned: e.text || '', ...(!e.text && s.ending ? { ending: false, lines: finish(s.lines) } : {}) }
    case 'state': return { ...s, status: e.state, provider: e.provider || s.provider, starting: e.state === 'connecting' && s.starting, debugLog: e.debug || s.debugLog }
    case 'closed': return { ...s, ...OVER, stopReason: e.reason || '' }
    case 'socket_closed': return { ...s, ...OVER,
      ...(e.code === 4001 ? { code: 'moved', error: 'Voice moved to a newer window.' } : { code: s.code || (inCall(s) ? 'dropped' : '') }) }
    case 'error': return { ...s, ...(s.starting ? OVER : {}), error: e.message || 'Something went wrong.', code: e.code || '' }
    case 'pending': return { ...s, pending: e, pendingShownAt: s.pending && s.pending.pendingId === e.pendingId ? s.pendingShownAt : now }
    case 'pending_cleared': return s.pending && s.pending.pendingId === e.pendingId ? { ...s, pending: null, pendingShownAt: 0 } : s
    case 'sent': return { ...s, ...(s.pending && e.pendingId && s.pending.pendingId !== e.pendingId ? {} : { pending: null, pendingShownAt: 0 }), notice: e.title ? `Sent to ${e.title}.` : 'Sent.' }
    case 'relayed': return { ...s, lines: add(s.lines, { role: 'sent', text: e.text || '', queued: !!e.queued, rewritten: !!e.rewritten, asSpoken: !!e.asSpoken, done: true }) }
    case 'chip': return { ...s, chip: e.state || '', waitAt: e.state === 'speaking' ? 0 : s.waitAt }
    case 'sink': return SINK[e.result] ? { ...s, notice: SINK[e.result] } : s
    case 'meter': return { ...s, meter: contents(e) }
    case 'filter': return { ...s, filter: contents(e), missed: null }
    case 'judged': return { ...s, missed: e.id ? { id: e.id, seconds: e.seconds } : e.verdict === 'other' ? s.missed : null }
    case 'echo': return { ...s, echo: contents(e) }
    case 'mic': return { ...s, mic: contents(e), noMic: false }
    case 'ttfa': return Number.isFinite(e.ms) ? { ...s, ttfa: [...s.ttfa, e.ms].slice(-NUMBERS) } : s
    case 'tasks': return board(s, e)
    case 'topic': return { ...s, flow: flow(e, now) }
    case 'announce': return { ...s, about: e.task || '' }
    case 'typed': return { ...s, waitAt: now, lines: add(s.lines, { role: 'user', text: e.text || '', done: true, typed: true }) }
    case 'attached': return { ...s, lines: add(s.lines, { role: 'file', kind: e.kind, text: e.name || '', url: e.url || '', done: true }), attached: [...s.attached, { id: e.id, name: e.name, kind: e.kind }].slice(-ATTACHED) }
    case 'tool':
      if (e.status === 'start') return { ...s, tool: e.name, toolAt: now, waitAt: 0 }
      return { ...s, tool: '', toolAt: 0, waitAt: now, lines: e.ok === false ? s.lines : add(s.lines, { role: 'did', name: e.name, text: e.target || '', done: true }) }
    default: return s
  }
}
