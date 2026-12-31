// Reads the debug log of a call: a title for each event, and what the voice knew at any moment. No page here.
import { deviceLines } from './device.mjs?v=0.2.0+dev.20261231.1'
import { clock } from './parts.mjs?v=0.2.0+dev.20261231.1'

export const GROUPS = [['story', 'Conversation'], ['all', 'Every event'], ['sent', 'Sent to the voice'], ['talk', 'Heard and said'], ['work', 'Tools, updates and sessions'], ['link', 'Connection'], ['trouble', 'Problems']]
const SERVICE = { nova: 'Amazon Nova', gemini: 'Gemini', grok: 'Grok', openai: 'OpenAI', test: 'Test tone' }
const TARGET = { session: 'session', bot: 'Bot', conductor: 'conductor chat' }

const json = (x) => (typeof x === 'string' ? x : JSON.stringify(x, null, 2))
const pretty = (s) => { try { const x = JSON.parse(s); return x && typeof x === 'object' ? JSON.stringify(x, null, 2) : s } catch (_) { return s } }
const parts = (e) => (e.kind === 'sent' && !e.failed && e.parts) || []

export const callName = (head) => (head.type === 'orchestrator' ? 'Kiro Voice' : `${head.name || head.key || 'No session'}${TARGET[head.target] ? ` (${TARGET[head.target]})` : ''}`)
export const serviceName = (head) => SERVICE[head.provider] || head.provider || ''
export const sizeOf = (bytes) => (bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1000))} KB` : `${(bytes / 1e6).toFixed(1)} MB`)
export const lengthOf = (text) => `${text.length.toLocaleString('en-US')} ${text.length === 1 ? 'character' : 'characters'}`

const PART = {
  instructions: () => 'instructions', tools: (p) => (p.tools.length === 1 ? '1 tool' : `${p.tools.length} tools`), settings: () => 'settings', microphone: () => 'microphone opened', goodbye: () => 'goodbye',
  history: (p) => `carried over, ${p.role === 'voice' ? 'the voice' : 'you'}`, note: () => 'note', result: (p) => (p.name ? `result of ${p.name}` : 'tool result'), ask: () => 'asked it to speak',
}
const partText = (p) => (p.what === 'tools' ? p.tools.map((t) => `${t.name}: ${t.description}\n${json(t.parameters)}`).join('\n\n') : p.what === 'result' ? pretty(p.text) : p.text || '')
const heading = (p) => { const s = PART[p.what](p); return s[0].toUpperCase() + s.slice(1) }
const STATE = { opening: (e) => `Connection ${e.conn} opens${e.resumed ? ', and the service still knows the conversation' : ''}`, ready: (e) => `Connection ${e.conn} is in use`, refused: (e) => `Connection ${e.conn} was refused`, closed: (e) => `Connection ${e.conn} closed` }
const WHY = { stopped: 'you ended it', page_closed: 'the page was closed', replaced: 'another call began', idle: 'nobody spoke', daily_cap: 'the daily limit', provider_closed: 'the voice service ended it', model_requested: 'you asked the voice to stop' }

const of100 = (x) => Math.round(100 * x)
const RULE = { sentence: 'A sentence', short: 'A short word on its own', after: 'A short word soon after you' }
const JUDGED = { you: 'Voice filter: this was you', part: 'Voice filter: you, then somebody else', other: 'Voice filter: held back, not your voice', pressed: 'You pressed "That was me", and it was sent' }
// kind -> [group, title, text]
const KIND = {
  connection: (e) => [e.state === 'refused' ? 'trouble' : 'link', (STATE[e.state] || (() => `Connection ${e.conn}: ${e.state}`))(e), e.reason],
  sent: (e) => {
    const p = e.parts || []
    const what = p.map((x) => PART[x.what](x)).join(', ') || 'another message'
    const text = p.length === 1 ? partText(p[0]) : p.filter(partText).map((x) => `${heading(x)}\n${partText(x)}`).join('\n\n')
    return e.failed ? ['trouble', `Not sent (${e.failed}): ${what}`, text] : ['sent', `To the voice: ${what}`, text]
  },
  heard: (e) => ['talk', 'You', e.text],
  said: (e) => ['talk', 'The voice', e.text],
  over: (e) => ['talk', 'Sound came through the voice, taken for yours', `Loudness of the microphone ${e.level}, of the voice ${e.sound}, echo expected ${Math.round(100 * e.echo)}% of it.`],
  hush: (e) => ['talk', e.on ? 'You talk over the voice: it is quiet' : 'The voice goes on where it was', e.on ? '' : 'The voice service noticed nobody, so it was perhaps a noise.'],
  judged: (e) => ['talk', JUDGED[e.verdict] || e.verdict, [`${e.seconds} s of speech, ${of100(e.score)} of 100 alike to your voice.`, e.limit && `${RULE[e.rule] || 'It'} needs ${of100(e.limit)}${e.rule === 'sentence' ? ' twice in a row' : ''}.`,
    e.looks && `Compared: ${e.looks.map(([at, x]) => `${of100(x)} after ${at} s`).join(', ')}.`, e.learned && 'The filter learned from it.'].filter(Boolean).join('\n')],
  leftover: (e) => ['talk', 'Left out: the rest of the old answer', `${e.seconds} s of sound came after the interruption.`],
  cut: (e) => ['talk', 'You spoke over the voice', e.by === 'app' ? 'The app stopped the rest: the voice service had finished already.' : e.by ? 'The voice service heard you and stopped.' : ''],
  turn: (e) => ['talk', 'The voice finished', `Speech of the voice: ${e.voice} s. Microphone sound sent since the last turn: ${e.microphone} s.`],
  tool: (e) => ['work', `The voice called ${e.name}`, json(e.args)],
  tool_done: (e) => [e.ok ? 'work' : 'trouble', `${e.name} ${e.ok ? 'finished' : 'did not work'} after ${e.seconds} s`, [e.target, e.error && json(e.error)].filter(Boolean).join('\n')],
  tools_dropped: (e) => ['work', 'The voice service withdrew a tool call', (e.ids || []).join('\n')],
  update: (e) => ['work', `Update from ${e.name || e.key || 'the session'}: ${e.status}`, e.text],
  to_session: (e) => ['work', `Kiro Voice wrote to ${e.to}`, e.text],
  line: (e) => ['work', e.key || e.name ? `On the line: ${e.name || e.key}` : 'On the line: Kiro Voice itself', ''],
  chosen: (e) => ['work', e.key ? `You chose ${e.key} on the page` : 'You chose Kiro Voice on the page', ''],
  typed: (e) => ['talk', 'You typed', e.text],
  attached: (e) => ['work', `You attached ${e.name}`, `${e.chars} characters, id ${e.id}`],
  draft: (e) => ['work', `Waits for your yes: a message to ${e.title || 'the session'}`, e.text],
  draft_gone: (e) => ['work', 'The waiting message is gone', e.reason],
  relayed: (e) => ['work', `Passed on to the session${e.queued ? ', waits its turn' : ''}`, e.asSpoken && e.asSpoken !== e.text ? `${e.text}\n\nAs you said it:\n${e.asSpoken}` : e.text],
  tidied: (e) => ['work', e.rewritten ? 'Your words were tidied up' : 'Your words were left as they are', `Before:\n${e.before}\n\nAfter:\n${e.after}${e.reason ? `\n\nReason: ${e.reason}` : ''}`],
  reminder: (e) => ['work', 'Kiro Voice corrected the voice', e.text],
  language: (e) => ['work', `Language changed to ${e.tag}`, e.method],
  pause: (e) => ['link', e.on ? 'You paused the call' : 'You resumed the call', ''],
  rest: () => ['link', 'The connection rests during the pause', ''],
  renew: (e) => ['link', 'A new connection is needed', e.reason],
  error: (e) => ['trouble', 'You were shown an error', e.text],
  fault: (e) => ['trouble', 'The voice service reported a problem', e.text],
  stop: (e) => ['link', `The call ends: ${WHY[e.reason] || e.reason}`, ''],
  end: () => ['link', 'End of the log', ''],
  full: () => ['trouble', 'The log is full, so nothing more was written', ''],
}
export function describe(e) {
  const [group, title, text] = (KIND[e.kind] || (() => ['link', e.kind, json(e)]))(e)
  return { group, title, text: String(text || '') }
}

// Nova answers a tool by its id only: the name is in the call.
export function named(events) {
  const names = new Map(events.filter((e) => e.kind === 'tool').map((e) => [e.id, e.name]))
  return events.map((e) => (e.kind === 'sent' && (e.parts || []).some((p) => p.what === 'result' && !p.name && names.has(p.id))
    ? { ...e, parts: e.parts.map((p) => (p.what === 'result' && !p.name ? { ...p, name: names.get(p.id) } : p)) } : e))
}

// Rows of the timeline. A renewal sends the conversation line by line; those lines share one row, which stands for the last.
export function rowsOf(events, group = 'all') {
  const rows = []
  const old = (e) => parts(e).length > 0 && parts(e).every((p) => p.what === 'history')
  for (const e of events) {
    const { group: own, title } = describe(e)
    if (group !== 'all' && own !== group) continue
    const last = rows[rows.length - 1]
    if (old(e) && last && last.lines && last.e.conn === e.conn) { last.e = e; last.lines += 1; last.title = `To the voice: ${last.lines} carried-over lines` } else rows.push({ e, title, group: own, lines: old(e) ? 1 : 0 })
  }
  return rows
}

// What the voice had been given, and had heard and said, up to and with event `n`, on the connection that event belongs to.
export function contextAt(events, n) {
  const at = events.find((e) => e.n === n)
  const known = events.filter((e) => e.n <= n)
  const conn = (at && at.conn) || 0
  const opened = (c) => known.find((e) => e.kind === 'connection' && e.conn === c && e.state === 'opening')
  const used = (c) => known.some((e) => e.kind === 'connection' && e.conn === c && e.state === 'ready')
  const chain = conn ? [conn] : []
  for (let c = conn; c && opened(c) && opened(c).resumed;) { do c -= 1; while (c && !used(c)); if (c) chain.push(c) }
  const context = { conn, resumed: chain.length > 1, instructions: null, tools: null, items: [] }
  const add = (e, label, text) => context.items.push({ n: e.n, t: e.t, label, text })
  for (const e of known) {
    if (!chain.includes(e.conn)) continue
    if (e.kind === 'heard') add(e, 'You', e.text)
    if (e.kind === 'said') add(e, 'The voice', e.text)
    if (e.kind === 'tool') add(e, `The voice called ${e.name}`, json(e.args))
    for (const p of parts(e)) {
      if (p.what === 'instructions') context.instructions = { n: e.n, t: e.t, text: p.text }
      else if (p.what === 'tools') context.tools = { n: e.n, t: e.t, list: p.tools, text: partText(p) }
      else if (p.what === 'history' || p.what === 'note' || p.what === 'result') add(e, heading(p), partText(p))
    }
  }
  return context
}
export const contextSize = (c) => (c.instructions ? c.instructions.text.length : 0) + (c.tools ? c.tools.text.length : 0) + c.items.reduce((sum, x) => sum + x.text.length, 0)

export const when = (at) => new Date(at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
export function asText(head, events, note = 'Keys, e-mail addresses, network addresses and user names in paths are hidden.') {
  const by = speakers(storyOf(head, events))
  const top = [`Kiro Voice debug log`, `Call: ${callName(head)}`, `Started: ${new Date(head.at * 1000).toISOString()}`, `Voice service: ${serviceName(head)} ${head.model || ''}`.trim(), `Language: ${head.language || ''}`,
    ...(head.app ? [`App: ${head.app}`, `Kiro Crew: ${head.crew}`] : []), ...(head.device ? ['Browser and sound of this call:', ...deviceLines(head.device).map((x) => `  ${x}`)] : []),
    '', 'Each event has a number and the time since the start. "Because of" names the event that led to it.', '"To the voice" is the text that was sent.', note]
  return [...top, ...events.map((e) => {
    const { title: plain, text } = describe(e)
    const title = e.kind === 'said' ? by.get(e.n).name + (by.get(e.n).who === 'other' ? ' (the voice speaks as it)' : '') : plain
    return `\n#${e.n}  ${clock(e.t * 1000)}  ${title}${e.conn ? `  [connection ${e.conn}]` : ''}${e.because ? `  (because of #${e.because})` : ''}${text ? '\n' + text.split('\n').map((l) => '    ' + l).join('\n') : ''}`
  })].join('\n') + '\n'
}

// Who is who. A name such as "the session Login page" or "the task t2 (Login page)" is how the app tells the voice about it.
export function lineOf(name) {
  const m = /^the (session|Bot|conductor chat|task)\s+(.+)$/s.exec(name || '')
  if (!m) return { name: name || '', kind: '' }
  const task = m[1] === 'task' && /^\S+ \((.+)\)$/s.exec(m[2])
  return { name: task ? task[1] : m[2], kind: m[1] === 'task' ? 'session' : m[1] }
}
const SAYS = { done: 'finished', question: 'has a question', approval: 'waits for your approval', failed: 'did not work' }
const PLAIN = new Set(['cut', 'hush', 'pause', 'language', 'attached', 'renew', 'stop'])

// The log as a conversation: who spoke, who was on the line, and the technical steps between two lines folded into one row.
export function storyOf(head, events) {
  const story = []
  const direct = head && head.type === 'direct'
  let line = direct ? { name: head.name || head.key || '', kind: TARGET[head.target] || '', as: !!head.as } : null
  if (line) story.push({ type: 'line', n: 0, t: 0, line })
  let ended = [] // the end of a turn waits for the next steps: alone it says little
  let steps = null // what belongs together stays together, also past the line it changed
  const say = (e, who, name, text, more = {}) => {
    if (who !== 'app') steps = null
    const last = story[story.length - 1]
    story.push({ type: 'say', n: e.n, t: e.t, who, name, text: String(text || ''), again: !!last && last.type === 'say' && last.who === who && last.name === name && !more.tag, ...more })
  }
  for (const e of events) {
    const { group, title, text } = describe(e)
    if (group === 'trouble') { steps = null; story.push({ type: 'trouble', n: e.n, t: e.t, title, text }) } else if (e.kind === 'heard') say(e, 'you', 'You', e.text)
    else if (e.kind === 'typed') say(e, 'you', 'You', e.text, { tag: 'typed' })
    else if (e.kind === 'said') say(e, line && line.as ? 'other' : 'voice', line && line.as ? line.name : 'Kiro Voice', e.text)
    else if (e.kind === 'update') say(e, 'other', e.name || e.key || 'The session', e.text, { tag: `update: ${SAYS[e.status] || e.status}`, kind: e.source === 'bot' ? 'Bot' : 'session', update: true })
    else if (e.kind === 'to_session' || e.kind === 'relayed') say(e, 'app', `Sent to ${e.to || (line && line.name) || 'the session'}`, e.text)
    else if (e.kind === 'draft') say(e, 'app', `Waits for your yes: to ${e.title || 'the session'}`, e.text)
    else if (e.kind === 'line') {
      const to = e.name || e.key ? { ...lineOf(e.name || e.key), as: !!e.as } : null
      if (to || line) story.push({ type: 'line', n: e.n, t: e.t, line: to })
      line = to
    } else if (PLAIN.has(e.kind)) { steps = null; story.push({ type: 'plain', n: e.n, t: e.t, title }) }
    else {
      if (e.kind === 'turn' && !steps) { ended.push(e); continue }
      if (!steps) { story.push(steps = { type: 'steps', n: e.n, t: e.t, events: ended }); ended = [] }
      steps.events.push(e)
    }
  }
  if (ended.length) story.push({ type: 'steps', n: ended[0].n, t: ended[0].t, events: ended })
  return story
}
export const speakers = (story) => new Map(story.filter((x) => x.type === 'say').map((x) => [x.n, x]))
export function stepsTitle(events) {
  const tools = [...new Set(events.filter((e) => e.kind === 'tool').map((e) => e.name))]
  const count = `${events.length} ${events.length === 1 ? 'step' : 'steps'}`
  return tools.length ? `${tools.join(', ')} · ${count}` : events.some((e) => e.kind === 'connection') ? `Connection · ${count}` : count
}
