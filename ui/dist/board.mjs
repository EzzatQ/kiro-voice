// Everything next to the call: what needs the owner, what is being worked on, and Find and History.
// Text from sessions is untrusted: it is only ever rendered as React text. An approval is answered in its own card, see approval.mjs.
import React, { useEffect, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.24'
import { plain } from './plain.mjs?v=0.1.0+dev.20261229.24'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.24'
import { Chevron, Choices, Ghost, Icon } from './parts.mjs?v=0.1.0+dev.20261229.24'

const h = React.createElement

export const ago = (at, now = Date.now()) => {
  const m = Math.round((now / 1000 - at) / 60)
  if (!(at > 1e9) || m < 0) return ''
  return m < 1 ? 'now' : m < 60 ? `${m} min` : m < 1440 ? `${Math.round(m / 60)} h` : m < 2880 ? 'Yesterday' : `${Math.round(m / 1440)} days`
}
export const since = (at) => { const t = ago(at); return !t ? '' : t === 'now' ? 'just now' : t === 'Yesterday' ? 'yesterday' : t + ' ago' }
export const chatOf = (key) => '/chat?sid=' + encodeURIComponent(key)
// A Bot is known by its id or by the key of the owner's chat with it, which has its short name inside.
const botOf = (v, t) => v.bots.find((b) => t.target && (b.id === t.target || b.thread === t.target))
const slugOf = (key) => (/^(?:dashboard:)?member-(.+?)\.memory-/.exec(key) || [])[1] || ''
const botName = (v, t) => (botOf(v, t) || {}).name || slugOf(t.target) || 'Bot'
export const placeOfBot = (agent) => (agent ? '/members?member=' + encodeURIComponent(agent) : '/members')
const placeOfTask = (v, t) => (t.kind === 'session' || t.kind === 'chat' ? chatOf(t.target) : placeOfBot((botOf(v, t) || {}).agent || slugOf(t.target)))
const RESULT = { done: ['check', 'Done'], failed: ['cross', 'Did not work'], stopped: ['cross', 'Stopped'] }

// -- what needs the owner -----------------------------------------------------------------------------------------
// One list for tasks and sessions. An item keeps its place while it waits; a new one goes to the end.
const places = new Map() // id -> its order
const inPlace = (a, b) => places.get(a.id) - places.get(b.id)
const foldOf = (id, at, asks) => `${id}@${at}${asks ? '@' + asks.mark : ''}` // another request of the same session is another item
function asking(v, away) {
  const items = []
  for (const t of v.tasks) {
    const asks = t.status === 'question' || t.status === 'approval'
    if (!asks && (t.told || !RESULT[t.status])) continue
    if (!!t.dismissed !== away) continue
    items.push({ id: 't:' + t.id, task: t.id, session: t.target, to: { task: t.id }, stamp: t.updated, fold: foldOf(t.id, t.updated, t.approval), asks: t.approval || null, kind: t.status, title: t.title, by: t.kind === 'bot' ? botName(v, t) : '',
      text: plain(t.detail), choices: t.status === 'question' ? t.choices || [] : [], at: t.updated, open: placeOfTask(v, t), canType: t.status === 'question' })
  }
  for (const s of v.sessions) {
    if (!['approval', 'question', 'choice'].includes(s.state) || !!s.dismissed !== away) continue
    // A question the session asks through its own form can only be answered there.
    items.push({ id: 's:' + s.key, session: s.key, to: { session: s.key }, stamp: s.at, fold: foldOf(s.key, s.at, s.approval), asks: s.approval || null, kind: s.state === 'approval' ? 'approval' : 'question', title: s.title, by: '',
      text: plain(s.said), choices: s.state === 'choice' ? s.choices : [], at: s.at, open: chatOf(s.key), canType: s.state === 'choice' && s.choices.length > 0 })
  }
  return items
}
// What the owner put away without an answer. Its session goes on waiting.
export const dismissed = (v) => asking(v, true)
export function waiting(v) {
  const items = asking(v, false)
  // An answer given a moment ago stays in its place, so the list does not jump under the pointer.
  for (const { text, item } of Object.values(v.answered)) {
    const i = items.findIndex((x) => x.id === item.id)
    if (i < 0) items.push({ ...item, chose: text })
    else if (items[i].fold === item.fold) items[i] = { ...items[i], chose: text }
  }
  for (const x of items) if (!places.has(x.id)) places.set(x.id, places.size)
  return items.map((x) => ({ ...x, isNew: !!RESULT[x.kind] })).sort(inPlace)
}
export const forgetPlaces = () => places.clear()

const MARK = { question: ['?', 'wait', 'Question'], approval: ['key', 'wait', 'Approval'], done: ['check', 'done', 'Done'], failed: ['cross', 'bad', 'Did not work'], stopped: ['cross', 'bad', 'Stopped'], working: ['', 'run', 'Working'] }
export function Mark({ kind }) {
  const [icon, tone, name] = MARK[kind] || ['', '', '']
  return h('span', { className: 'kv-mk ' + tone, ...(name ? { role: 'img', 'aria-label': name, title: name } : { 'aria-hidden': 'true' }) }, icon === '?' ? '?' : icon ? h(Icon, { name: icon }) : null)
}

// Answers one item: its buttons, and a line to type in.
export function Answer({ item, api, onSent, small = false }) {
  const [text, setText] = useState(() => store.drafts.get(item.fold) || '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const type = (t) => { setText(t); if (t) store.drafts.set(item.fold, t); else store.drafts.delete(item.fold) }
  const send = async (said) => {
    if (busy || !said.trim()) return
    setBusy(true); setErr('')
    const wrong = await store.answer(api, item, said.trim())
    setBusy(false)
    if (wrong) setErr(wrong); else { store.drafts.delete(item.fold); if (onSent) onSent() }
  }
  return h('div', { className: 'kv-answer' },
    item.choices.length > 0 && h(Choices, { list: item.choices, about: item.title, busy, onPick: send }),
    !small && item.canType && h('form', { className: 'kv-type', onSubmit: (e) => { e.preventDefault(); send(text) } },
      h('div', { className: 'kv-field' },
        h('input', { value: text, 'aria-label': `Answer ${item.title}`, placeholder: item.choices.length ? 'Or type an answer' : 'Type an answer', onChange: (e) => type(e.target.value) }),
        h('button', { type: 'submit', className: 'kv-go', disabled: busy || !text.trim(), 'aria-label': `Send answer to ${item.title}`, title: 'Send' }, h(Icon, { name: 'send' })))),
    err && h('div', { role: 'alert', className: 'kv-err' }, err))
}

// What the call has told of an update: '' when nothing is known.
const HELD = { new: 'New', open: 'Heard, still open', unsure: 'Not confirmed' }
export function heldOf(v, item) {
  if (item.chose) return {}
  if (!v.flow) return item.isNew ? { says: HELD.new, fresh: true } : {}
  const mine = v.flow.waiting.filter((x) => (x.task ? x.task === item.task : x.key === item.to.session))
  const state = ['new', 'unsure', 'open'].find((s) => mine.some((x) => x.state === s)) // one session can have several
  return { says: HELD[state] || '', fresh: state === 'new', next: mine.includes(v.flow.next) }
}

// One item in full, on the screen beside the call.
export function Focus({ item, held = {}, live, next, api, navigate, onSent, onDismiss, err }) {
  const asks = item.kind === 'question'
  const about = [next || held.next ? 'Next' : '', MARK[item.kind][2], item.by && item.by === item.title ? 'Bot' : item.by, asks ? ago(item.at) : held.says].filter(Boolean).join(' · ')
  const open = asks && !item.canType ? 'Open to answer' : item.by ? 'Open chat' : 'Open session'
  return h('div', { className: 'kv-focus', tabIndex: 0, role: 'group', 'aria-label': item.title },
    h('div', { className: 'kv-focus-k' }, h(Mark, { kind: item.chose ? 'working' : item.kind }), h('small', null, item.chose ? 'Working' : about)), h('h3', null, item.title),
    live && !item.chose && h('div', { className: 'kv-asks-now' }, h(Ghost), 'The voice is asking about this'),
    item.chose ? h('p', { className: 'kv-text' }, `You chose: ${item.chose}`) : [
      item.text && h('p', { key: 't', className: 'kv-text' }, item.text),
      asks && item.canType && h(Answer, { key: item.fold, item, api, onSent }),
      h('div', { key: 'a', className: 'kv-acts' }, item.open && navigate && h('button', { type: 'button', className: 'kv-b', 'aria-label': `${open}: ${item.title}`, onClick: () => navigate(item.open) }, open),
        h('button', { type: 'button', className: 'kv-b text', onClick: onDismiss }, 'Dismiss'))],
    err && h('div', { role: 'alert', className: 'kv-err' }, err))
}

// One item as one line. A press opens it on the screen above.
function Line({ item, held, on, live, onPick, onDismiss, err }) {
  return h('li', { className: 'kv-q' + (on ? ' on' : '') + (live ? ' live' : '') }, h(Mark, { kind: item.chose ? 'working' : item.kind }),
    h('button', { type: 'button', className: 'kv-q-t', 'aria-expanded': on, onClick: onPick }, h('strong', null, item.title), h('span', null, item.chose ? `You chose: ${item.chose}` : (item.text || (item.kind === 'approval' ? 'Wants to run a tool.' : '')).replace(/\s+/g, ' ').slice(0, 200))),
    held.next && h('span', { className: 'kv-tag' }, 'Next'), held.says && h('small', { className: held.fresh ? 'new' : '' }, held.says),
    h('small', null, item.chose ? 'Working' : RESULT[item.kind] ? RESULT[item.kind][1] : ago(item.at)),
    !item.chose && h('button', { type: 'button', className: 'kv-it-x', 'aria-label': `Dismiss ${item.title}`, title: 'Dismiss', onClick: onDismiss }, h(Icon, { name: 'cross' })),
    err && h('div', { role: 'alert', className: 'kv-err' }, err))
}

const UNDO_MS = 8000
// Just dismissed: the row says so where it stood, so the list does not jump under the pointer.
function Gone({ item, onBack, err }) {
  const undo = useRef(null)
  useEffect(() => { undo.current.focus({ preventScroll: true }) }, [])
  return h('li', { className: 'kv-gone' },
    h('span', { role: 'status' }, h('b', null, item.title), ' dismissed. The session still waits.'), h('button', { ref: undo, type: 'button', className: 'kv-b', 'aria-label': `Undo: ${item.title}`, onClick: onBack }, 'Undo'),
    err && h('div', { role: 'alert', className: 'kv-err' }, err))
}
// The way back to what was dismissed.
function Away({ list, onBack }) {
  const [open, setOpen] = useState(false)
  if (!list.length) return null
  return h('div', { className: 'kv-away' }, h('button', { type: 'button', className: 'kv-fold', 'aria-expanded': open, onClick: () => setOpen(!open) }, h(Chevron), `${list.length} dismissed`),
    open && h('ul', { 'aria-label': 'Dismissed' }, list.map((x) => h('li', { key: x.id }, h('span', null, x.title), h('button', { type: 'button', className: 'kv-b text', 'aria-label': `Bring back: ${x.title}`, onClick: () => onBack(x) }, 'Bring back')))))
}

// What was dismissed a moment ago, and why a dismissal failed.
export function useDismiss(api, onSent) {
  const [gone, setGone] = useState([])
  const [errs, setErrs] = useState({})
  const timers = useRef([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  const drop = (x) => setGone((all) => all.filter((y) => y.fold !== x.fold))
  const put = async (x, back = false) => {
    const wrong = await store.dismiss(api, x, back)
    setErrs((all) => ({ ...all, [x.fold]: wrong }))
    if (wrong) return
    if (back) drop(x)
    else if (!x.isNew) { setGone((all) => [...all.filter((y) => y.fold !== x.fold), x]); timers.current.push(setTimeout(() => drop(x), UNDO_MS)) }
    onSent()
  }
  return { gone, errs, put }
}

// The same Undo where the list is not in sight.
export const Undo = ({ away }) => away.gone.length > 0 && h('ul', { className: 'kv-list kv-undo' }, away.gone.map((x) => h(Gone, { key: 'gone:' + x.fold, item: x, err: away.errs[x.fold], onBack: () => away.put(x, true) })))

export function Needs({ v, items, away, sel, look, onPick }) {
  const just = new Set(away.gone.map((x) => x.fold))
  const list = [...items.filter((x) => !just.has(x.fold)), ...away.gone].sort(inPlace)
  const foot = h(Away, { list: dismissed(v).filter((x) => !just.has(x.fold)), onBack: (x) => away.put(x, true) })
  const left = list.filter((x) => !x.chose && !just.has(x.fold)).length
  return h('section', { className: 'kv-needs', 'aria-label': 'Needs you' }, h('div', { className: 'kv-sec' }, h('h2', null, 'Needs you', list.length > 0 && h('i', null, ' ', left))),
    !list.length ? h('div', { className: 'kv-list kv-none' }, 'Nothing needs you.') : h('ul', { className: 'kv-list' }, list.map((x) => (just.has(x.fold) ? h(Gone, { key: 'gone:' + x.fold, item: x, err: away.errs[x.fold], onBack: () => away.put(x, true) })
      : h(Line, { key: x.id, item: x, held: heldOf(v, x), on: sel === x.id || look === x.id, live: !!v.about && v.about === x.task && !x.chose, onPick: () => onPick(x.id), onDismiss: () => away.put(x), err: away.errs[x.fold] })))), foot)
}

// -- rows ---------------------------------------------------------------------------------------------------------
function Row({ kind = '', name, line, bot, onOpen, talk }) {
  return h('li', { className: 'kv-row' + (talk && talk.on ? ' on' : '') }, h(Mark, { kind }),
    h('button', { type: 'button', className: 'kv-row-t', title: name, disabled: !onOpen, onClick: onOpen }, h('span', null, name, bot && h('em', null, 'Bot')), line && h('small', null, line)),
    talk && h('button', { type: 'button', className: 'kv-talk', disabled: talk.off, 'aria-pressed': talk.on, 'aria-label': talk.on ? `Stop talking to ${name}` : `Talk to ${name}`,
      title: talk.on ? `Stop talking to ${name}` : `Talk to ${name}`, onClick: talk.go }, h(Icon, { name: talk.on ? 'cross' : 'talk' })))
}
const stepOf = (s) => [s.steps ? `Step ${s.steps}` : '', s.step].filter(Boolean).join(': ') || 'Working'

export function Working({ v, navigate, talk }) {
  const tasks = v.tasks.filter((t) => t.status === 'working')
  const sessions = v.sessions.filter((s) => s.state === 'working')
  if (!tasks.length && !sessions.length) return null
  const open = (to) => (to && navigate ? () => navigate(to) : null)
  return h('section', { 'aria-label': 'Working' }, h('div', { className: 'kv-sec' }, h('h2', null, 'Working', h('i', null, ' ', tasks.length + sessions.length))),
    h('ul', { className: 'kv-list' },
      tasks.map((t) => h(Row, { key: t.id, kind: 'working', name: t.title, onOpen: open(placeOfTask(v, t)),
        line: [t.kind === 'bot' ? `${botName(v, t)} is working` : '', plain(t.detail)].filter(Boolean).join(': ') || 'Working', talk: t.kind === 'bot' ? null : talk(t.target) })),
      sessions.map((s) => h(Row, { key: s.key, kind: 'working', name: s.title, line: stepOf(s), onOpen: open(chatOf(s.key)), talk: talk(s.key) }))))
}

// -- find a session or a Bot --------------------------------------------------------------------------------------
const ROWS = 8
const BOTS_FIRST = 4
const TYPE_MS = 250
const STATE = { approval: 'Needs approval', question: 'Has a question', choice: 'Has a question', interrupted: 'Interrupted' }
const lineOf = (s) => (s.state === 'working' ? stepOf(s) : [STATE[s.state] || since(s.at), s.said && (s.mine ? 'You: ' : '') + plain(s.said)].filter(Boolean).join(': '))

function Find({ v, api, navigate, talk }) {
  const [text, setText] = useState('')
  const [found, setFound] = useState(null) // null = not asked yet
  const q = text.trim().toLowerCase()
  const input = useRef(null)
  useEffect(() => {
    setFound(null)
    if (!q) return undefined
    let live = true
    const t = setTimeout(() => api.post(`${apiBase}/sessions/search`, { text: q }).then((r) => { if (live) setFound(r.sessions || []) }, () => { if (live) setFound([]) }), TYPE_MS)
    return () => { live = false; clearTimeout(t) }
  }, [q, api])
  const bots = q ? v.bots.filter((b) => b.name.toLowerCase().includes(q)) : v.bots.slice(0, BOTS_FIRST)
  // While the answer is on its way, what is already here is searched.
  const known = v.sessions.filter((s) => (s.title + ' ' + s.said).toLowerCase().includes(q))
  const sessions = q ? found || known : v.sessions.slice(0, ROWS - bots.length)
  const doing = (b) => { const t = v.tasks.find((x) => x.kind === 'bot' && botOf(v, x) === b && x.status === 'working'); return t ? `Working on ${t.title}` : b.busy ? 'Working' : 'Free' }
  const total = Math.max(v.sessionTotal, v.sessions.length)
  return h(React.Fragment || 'div', null,
    h('div', { className: 'kv-field' }, h(Icon, { name: 'search' }), h('input', { ref: input, type: 'text', value: text, 'aria-label': 'Find a session or Bot', placeholder: 'Find a session or Bot', onChange: (e) => setText(e.target.value) }),
      text && h('button', { type: 'button', className: 'kv-go', 'aria-label': 'Clear', title: 'Clear', onClick: () => { setText(''); input.current.focus() } }, h(Icon, { name: 'cross' }))),
    h('div', { className: 'kv-list grow', role: 'region', 'aria-label': 'Sessions and Bots found' },
      bots.length + sessions.length > 0 ? h('ul', null,
        bots.map((b) => h(Row, { key: 'b' + b.id, kind: b.busy ? 'working' : '', name: b.name, bot: true, line: b.thread ? doing(b) : 'Open its chat once, then you can talk to it',
          onOpen: navigate ? () => navigate(placeOfBot(b.agent)) : null, talk: b.thread ? talk(b.id) : null })),
        sessions.map((s) => h(Row, { key: s.key, kind: s.state === 'working' ? 'working' : '', name: s.title, line: lineOf(s), onOpen: navigate ? () => navigate(chatOf(s.key)) : null, talk: talk(s.key) })))
        : h('p', { className: 'kv-none' }, !q ? 'No sessions yet. Ask for something on a call and it appears here.' : found ? `Nothing matches "${text.trim()}". Try one word of its name.` : 'Looking'),
      !q && total > sessions.length && h('button', { type: 'button', className: 'kv-more', onClick: () => input.current.focus() }, `${total} sessions. Type to search them all.`)))
}

// What is worked on, in one line; a press shows the rows.
export const workOf = (v) => [...v.tasks.filter((t) => t.status === 'working'), ...v.sessions.filter((s) => s.state === 'working')].map((x) => x.title)
export function WorkLine(props) {
  const [open, setOpen] = useState(false)
  const all = workOf(props.v)
  if (open) return h(Working, props)
  return all.length > 0 && h('button', { type: 'button', className: 'kv-workline', onClick: () => setOpen(true) }, h('span', { className: 'kv-mk run', 'aria-hidden': 'true' }), h('b', null, `Working ${all.length}`), h('span', null, all.join(', ')), h(Chevron))
}

// -- what happened ------------------------------------------------------------------------------------------------
const day = (d) => d.toDateString()
const hour = (at) => { const d = new Date(at * 1000); return day(d) === day(new Date()) ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : d.toLocaleDateString([], { day: 'numeric', month: 'short' }) }
export function happened(v) {
  const events = v.events.map((e) => ({ id: 'e' + e.id, at: e.at, name: e.name, line: e.what + (e.text ? ': ' + plain(e.text) : ''), open: slugOf(e.key) ? placeOfBot(slugOf(e.key)) : chatOf(e.key), key: e.key }))
  const told = v.tasks.filter((t) => t.told && RESULT[t.status] && !events.some((e) => e.key === t.target))
    .map((t) => ({ id: t.id, at: t.updated, name: t.title, line: RESULT[t.status][1] + (t.detail ? ': ' + plain(t.detail).replace(/\s+/g, ' ').slice(0, 160) : ''), open: placeOfTask(v, t) }))
  return [...events, ...told].sort((a, b) => b.at - a.at)
}
// The newest of it, where there is nothing else to show.
export function Since({ v, active }) {
  const all = happened(v).filter((e) => active || !v.past.at || e.at > v.past.at).slice(0, 6)
  return all.length > 0 && h('div', { className: 'kv-since', tabIndex: 0, role: 'region', 'aria-label': 'Lately' }, h('h3', { className: 'kv-lab' }, !active && v.past.at ? 'Since your last call' : 'Lately'),
    h('ul', null, all.map((e) => h('li', { key: e.id, className: 'kv-ev' }, h('time', null, hour(e.at)), h('div', null, h('span', null, e.name), h('p', null, e.line))))))
}
function History({ v, navigate }) {
  const all = happened(v)
  const split = v.past.at > 0 ? all.filter((e) => e.at > v.past.at).length : 0
  if (!all.length) return h('div', { className: 'kv-list kv-none' }, 'Nothing has happened yet. What your sessions do while this page is open or a call runs appears here.')
  const row = (e) => h('li', { key: e.id, className: 'kv-ev' }, h('time', null, hour(e.at)),
    h('div', null, e.open && navigate ? h('button', { type: 'button', className: 'kv-ev-n', onClick: () => navigate(e.open) }, e.name) : h('span', null, e.name), h('p', null, e.line)))
  const part = (title, list) => list.length > 0 && h('section', { 'aria-label': title }, h('h3', { className: 'kv-lab' }, title), h('ul', null, list.map(row)))
  return h('div', { className: 'kv-list grow', tabIndex: 0, role: 'region', 'aria-label': 'What happened' },
    v.past.at > 0 ? [h('div', { key: 'n' }, part('Since your last call', all.slice(0, split))), h('div', { key: 'o' }, part('Earlier', all.slice(split)))] : h('ul', null, all.map(row)))
}

export function Tabs({ label, list, value, onChange, className = 'kv-seg', panel }) {
  const keys = (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]
    if (!d) return
    e.preventDefault()
    const i = (list.findIndex((x) => x[0] === value) + d + list.length) % list.length
    onChange(list[i][0]); e.currentTarget.children[i].focus()
  }
  return h('div', { className, role: 'tablist', 'aria-label': label, onKeyDown: keys }, list.map(([id, name]) =>
    h('button', { key: id, type: 'button', role: 'tab', id: `${panel}-${id}`, 'aria-controls': panel, 'aria-selected': id === value, tabIndex: id === value ? 0 : -1, onClick: () => onChange(id) }, name)))
}

export function Side({ v, api, navigate, talk }) {
  const [tab, setTab] = useState('find')
  return h('section', { className: 'kv-side', 'aria-label': 'Sessions and Bots' },
    h('div', { className: 'kv-sec' }, h(Tabs, { label: 'Sessions and Bots', list: [['find', 'Find'], ['history', 'History']], value: tab, onChange: setTab, panel: 'kv-side-panel' })),
    h('div', { id: 'kv-side-panel', className: 'kv-side-in', role: 'tabpanel', 'aria-labelledby': `kv-side-panel-${tab}` }, tab === 'find' ? h(Find, { v, api, navigate, talk }) : h(History, { v, navigate })))
}

export const CSS = `
.kv-sec{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:32px;margin-bottom:8px}
.kv .kv-fold{display:flex;align-items:center;gap:8px;padding:0;border:0;background:none;font-weight:600;text-align:left}
.kv-list{overflow:hidden;background:var(--card,transparent);border:1px solid var(--border,#8886);border-radius:12px;container:kvl / inline-size}
.kv-list.grow{overflow-y:auto;scrollbar-width:thin}
.kv-none,.kv .kv-list .kv-none{padding:18px 16px;overflow-wrap:anywhere}
.kv-q+.kv-q,.kv-gone+li,.kv-q+.kv-gone,.kv-row+.kv-row,.kv-ev+.kv-ev{border-top:1px solid var(--border,#8886)}
.kv-q{position:relative;display:flex;flex-wrap:wrap;align-items:center;gap:0 10px;min-height:44px;padding:0 6px 0 14px}
.kv-q.on,.kv-q.live{background:var(--accent-subtle,transparent)}
.kv-q.live::before{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--accent,#8238f7)}
.kv .kv-q-t{flex:1;min-width:0;align-self:stretch;display:flex;gap:10px;align-items:center;padding:0;border:0;background:none;text-align:left}
.kv-q-t>*{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-q-t strong{flex:0 1 auto;max-width:65%;font-weight:600;color:var(--text-strong,inherit)}
.kv-q-t span{flex:1 1 0;font-size:13px;color:var(--muted,inherit)}
.kv-q-t:hover strong{text-decoration:underline}
.kv-q small{flex:none}
.kv-q .new{color:var(--text-strong,inherit);font-weight:600}
.kv-q .kv-err,.kv-gone .kv-err{flex-basis:100%;padding-bottom:8px}
.kv-mk{display:grid;place-items:center;flex:none;width:20px;height:20px;border-radius:50%;font-size:12px;line-height:1;font-weight:700}
.kv-mk .kv-ic{width:14px;height:14px;stroke-width:2.2}
.kv-mk.wait{background:var(--warn-subtle,transparent);color:color-mix(in srgb,var(--warn,#a80) 55%,var(--text-strong,CanvasText))}
.kv-mk.bad{color:var(--danger,#c33)}
.kv-mk.run::before{content:'';width:12px;height:12px;border-radius:50%;border:2.5px solid var(--border-strong,#888);border-top-color:var(--text,CanvasText);border-right-color:var(--text,CanvasText)}
.kv .kv-it-x{display:grid;flex:none;place-items:center;width:32px;height:32px;padding:0;border:0;border-radius:8px;background:none;color:var(--muted,inherit)}
.kv .kv-it-x:hover{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit)}
.kv-it-x .kv-ic{width:16px;height:16px}
.kv-gone{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;min-height:44px;padding:5px 8px 5px 44px}
.kv-undo{flex:none}
.kv-undo .kv-gone{padding-left:14px}
.kv-gone span{flex:1;min-width:0;overflow-wrap:anywhere}
.kv-away{flex:none;padding-top:8px;font-size:13px}
.kv .kv-away .kv-fold{font-weight:400;color:var(--muted,inherit)}
.kv-away li{display:flex;align-items:center;gap:12px;padding-left:20px}
.kv-away li span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-text{max-width:72ch;white-space:pre-line;overflow-wrap:anywhere}
.kv-answer{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
.kv-type{display:flex;align-items:center;gap:8px}
.kv-type .kv-field{flex:1;min-width:0;max-width:420px}
.kv-asks-now{display:flex;align-items:center;gap:6px;font-size:12px;line-height:16px;color:var(--text-strong,inherit)}
.kv-asks-now .kv-ghost{width:16px;height:16px}
.kv-err{color:var(--danger-text,color-mix(in srgb,var(--danger,#c33) 55%,var(--text,#000)));font-size:13px;overflow-wrap:anywhere}
.kv .kv-more{display:block;width:100%;padding:8px;border:0;border-top:1px solid var(--border,#8886);background:var(--card,transparent);font-size:12px;line-height:16px}
.kv .kv-more:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-list :focus-visible{outline-offset:-2px}
.kv-row{display:flex;align-items:center;gap:12px;min-height:48px;padding:4px 8px 4px 16px}
.kv-row.on{background:var(--accent-subtle,transparent)}
.kv .kv-row.on small,.kv .kv-q:is(.on,.live) :is(small,span:not(.kv-mk,.kv-tag)){color:var(--text,inherit)}
.kv .kv-row-t{display:flex;flex-direction:column;flex:1;min-width:0;padding:0;border:0;background:none;text-align:left}
.kv-row-t>*{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-row-t:hover:not(:disabled)>span{text-decoration:underline}
.kv-row-t:disabled{color:inherit}
.kv-row em{margin-left:8px;padding:0 7px;border-radius:999px;background:var(--bg-hover,rgba(128,128,128,.2));font-size:11px;line-height:16px;font-style:normal}
.kv .kv-talk{display:grid;place-items:center;flex:none;width:36px;height:36px;padding:0;border:0;border-radius:50%;background:none;color:var(--muted,inherit)}
.kv .kv-talk:hover:not(:disabled),.kv .kv-row.on .kv-talk{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit)}
.kv .kv-talk:disabled{opacity:.45}
.kv-seg{display:inline-flex;gap:2px;padding:2px;border:1px solid var(--border,#8886);border-radius:999px;background:var(--bg-elevated,transparent)}
.kv-seg button{padding:5px 14px;border:0;border-radius:999px;background:none;font-size:12px;line-height:16px;font-weight:500}
.kv-seg [aria-selected=true]{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit);font-weight:600}
.kv-side{display:flex;flex-direction:column;min-height:0;min-width:0}
.kv-side-in{display:flex;flex-direction:column;gap:12px;min-height:0}
.kv-ev{display:grid;grid-template-columns:48px minmax(0,1fr);gap:10px;padding:10px 16px;font-size:13px}
.kv-ev time{font-size:12px;color:var(--muted,inherit);font-variant-numeric:tabular-nums}
.kv-ev p{color:var(--muted,inherit);overflow-wrap:anywhere;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.kv .kv-ev-n{padding:0;border:0;background:none;text-align:left;overflow-wrap:anywhere}
.kv .kv-ev-n:hover{text-decoration:underline}
.kv .kv-lab{padding:10px 16px 4px;font-size:12px;line-height:16px;font-weight:400;color:var(--muted,inherit)}
.kv-focus{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;align-content:start;padding:18px 20px;overflow-y:auto;scrollbar-width:thin}
.kv-focus-k{display:flex;align-items:center;gap:8px}
.kv .kv-focus h3{font-size:18px;line-height:24px;font-weight:600;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv .kv-workline{flex:none;display:flex;align-items:center;gap:10px;width:100%;min-height:44px;padding:0 14px;border:1px solid var(--border,#8886);border-radius:12px;background:var(--card,transparent);text-align:left}
.kv-workline b{font-weight:600;color:var(--text-strong,inherit)}
.kv-workline span:not(.kv-mk){flex:1;min-width:0;color:var(--muted,inherit);font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-since .kv-ev{grid-template-columns:66px minmax(0,1fr);padding-left:4px}
.kv .kv-since .kv-lab{padding-left:4px}
@container kv (max-width:520px){.kv-q{min-height:56px}.kv .kv-q-t{flex-direction:column;gap:0;align-items:stretch;justify-content:center}.kv-q-t strong{max-width:100%}.kv-q-t span{flex:none}.kv .kv-it-x{width:44px;height:44px}.kv-row{min-height:56px}.kv .kv-talk{width:44px;height:44px}}
`
