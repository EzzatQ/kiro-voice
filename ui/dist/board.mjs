// Everything next to the call: what needs the owner, what is being worked on, and Find and History.
// Text from sessions is untrusted: it is only ever rendered as React text. An approval never gets an answer button.
import React, { useEffect, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.33'
import { plain } from './plain.mjs?v=0.1.0+dev.20261229.33'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.33'
import { Chevron, Choices, Ghost, Icon, read, stillMotion, write } from './parts.mjs?v=0.1.0+dev.20261229.33'

const h = React.createElement
const LS_NEEDS = 'kiro-voice.needsYou'
const LS_FOLDED = 'kiro-voice.folded'

export const ago = (at, now = Date.now()) => {
  const m = Math.round((now / 1000 - at) / 60)
  if (!(at > 1e9) || m < 0) return ''
  return m < 1 ? 'now' : m < 60 ? `${m} min` : m < 1440 ? `${Math.round(m / 60)} h` : m < 2880 ? 'Yesterday' : `${Math.round(m / 1440)} days`
}
const since = (at) => { const t = ago(at); return !t ? '' : t === 'now' ? 'just now' : t === 'Yesterday' ? 'yesterday' : t + ' ago' }
export const chatOf = (key) => '/chat?sid=' + encodeURIComponent(key)
const placeOfTask = (t) => (t.kind === 'session' || t.kind === 'chat' ? chatOf(t.target) : '')
const RESULT = { done: ['check', 'Done'], failed: ['cross', 'Did not work'], stopped: ['cross', 'Stopped'] }

// -- what needs the owner -----------------------------------------------------------------------------------------
// One list for tasks and sessions. An item keeps its place while it waits; a new one goes to the end.
const places = new Map() // id -> [order, open at first]
const OPEN_FIRST = 3
function asking(v, away) {
  const bot = (t) => (t.kind === 'bot' ? (v.bots.find((b) => b.id === t.target) || {}).name || t.target : '')
  const items = []
  for (const t of v.tasks) {
    const asks = t.status === 'question' || t.status === 'approval'
    if (!asks && (t.told || !RESULT[t.status])) continue
    if (!!t.dismissed !== away) continue
    items.push({ id: 't:' + t.id, task: t.id, to: { task: t.id }, stamp: t.updated, fold: `${t.id}@${t.updated}`, kind: t.status, title: t.title, by: bot(t),
      text: plain(t.detail), choices: t.status === 'question' ? t.choices || [] : [], at: t.updated, open: placeOfTask(t), canType: t.status === 'question' })
  }
  for (const s of v.sessions) {
    if (!['approval', 'question', 'choice'].includes(s.state) || !!s.dismissed !== away) continue
    // A question the session asks through its own form can only be answered there.
    items.push({ id: 's:' + s.key, to: { session: s.key }, stamp: s.at, fold: `${s.key}@${s.at}`, kind: s.state === 'approval' ? 'approval' : 'question', title: s.title, by: '',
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
  const first = places.size === 0
  let opened = 0
  for (const x of items) {
    const was = places.get(x.id)
    if (was && was.fold === x.fold) continue
    const asks = !RESULT[x.kind]
    places.set(x.id, { n: was ? was.n : places.size, fold: x.fold, open: asks && (!first || opened++ < OPEN_FIRST) })
  }
  return items.map((x) => ({ ...x, isNew: !!RESULT[x.kind], openFirst: places.get(x.id).open })).sort((a, b) => places.get(a.id).n - places.get(b.id).n)
}
export const forgetPlaces = () => places.clear()

// Which cards the owner folded or opened. Remembered with the time of the question, so a new question opens again.
export function useFolds() {
  const [folds, setFolds] = useState(() => {
    try { const x = JSON.parse(read(LS_FOLDED, '{}')); return Array.isArray(x) ? Object.fromEntries(x.map((id) => [id, 0])) : x && typeof x === 'object' ? x : {} } catch (_) { return {} }
  })
  const save = (patch) => { const next = Object.fromEntries(Object.entries({ ...folds, ...patch }).slice(-100)); write(LS_FOLDED, JSON.stringify(next)); setFolds(next) }
  const isOpen = (x) => (x.fold in folds ? folds[x.fold] === 1 : x.openFirst)
  return { isOpen, toggle: (x) => save({ [x.fold]: isOpen(x) ? 0 : 1 }), all: (items, open) => save(Object.fromEntries(items.map((x) => [x.fold, open ? 1 : 0]))) }
}

const MARK = { question: ['?', 'wait', 'Question'], approval: ['key', 'wait', 'Approval'], done: ['check', 'done', 'Done'], failed: ['cross', 'bad', 'Did not work'], stopped: ['cross', 'bad', 'Stopped'], working: ['', 'run', 'Working'] }
export function Mark({ kind }) {
  const [icon, tone, name] = MARK[kind] || ['', '', '']
  return h('span', { className: 'kv-mk ' + tone, ...(name ? { role: 'img', 'aria-label': name, title: name } : { 'aria-hidden': 'true' }) }, icon === '?' ? '?' : icon ? h(Icon, { name: icon }) : null)
}

// Answers one item: its buttons, and a line to type in.
export function Answer({ item, api, onSent, navigate, small = false }) {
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
        h('button', { type: 'submit', className: 'kv-go', disabled: busy || !text.trim(), 'aria-label': `Send answer to ${item.title}`, title: 'Send' }, h(Icon, { name: 'send' }))),
      item.open && navigate && h('button', { type: 'button', className: 'kv-b text', 'aria-label': `Open: ${item.title}`, onClick: () => navigate(item.open) }, 'Open')),
    err && h('div', { role: 'alert', className: 'kv-err' }, err))
}

const LONG = 200
function Result({ item, navigate }) {
  const [all, setAll] = useState(false)
  const long = item.text.length > LONG || item.text.split('\n').length > 3
  return h('div', { className: 'kv-it-b' },
    item.text && h('p', { className: 'kv-text' + (long && !all ? ' clip' : '') }, item.text),
    h('div', { className: 'kv-acts' },
      long && h('button', { type: 'button', className: 'kv-b', 'aria-expanded': all, onClick: () => setAll(!all) }, all ? 'Show less' : 'Read it'),
      item.open && navigate && h('button', { type: 'button', className: 'kv-b' + (long ? ' text' : ''), 'aria-label': `Open: ${item.title}`, onClick: () => navigate(item.open) }, 'Open')))
}

// What the call has told of an update: '' when nothing is known.
const HELD = { new: 'New', open: 'Heard, still open', unsure: 'Not confirmed' }
function heldOf(v, item) {
  if (item.chose) return {}
  if (!v.flow) return item.isNew ? { says: HELD.new, fresh: true } : {}
  const mine = v.flow.waiting.filter((x) => (x.task ? x.task === item.task : x.key === item.to.session))
  const state = ['new', 'unsure', 'open'].find((s) => mine.some((x) => x.state === s)) // one session can have several
  return { says: HELD[state] || '', fresh: state === 'new', next: mine.includes(v.flow.next) }
}

function Item({ item, held = {}, open, onFold, about, api, navigate, onSent, onDismiss, err }) {
  const asks = item.kind === 'question' || item.kind === 'approval'
  const live = about && !item.chose
  const body = item.chose ? h('p', { className: 'kv-text' }, `You chose: ${item.chose}`)
    : !asks ? h(Result, { item, navigate })
      : h('div', { className: 'kv-it-b' + (item.choices.length || item.canType ? ' two' : '') },
        h('div', null, live && h('div', { className: 'kv-asks-now' }, h(Ghost), 'The voice is asking about this'),
          item.text ? h('p', { className: 'kv-text' }, item.text) : item.kind === 'approval' && h('p', null, 'Wants to run a tool.')),
        item.kind === 'approval' || !item.canType ? h('div', { className: 'kv-acts' }, item.open && navigate && h('button', { type: 'button', className: 'kv-b',
          'aria-label': `${item.kind === 'approval' ? 'Open to approve' : 'Open to answer'}: ${item.title}`, onClick: () => navigate(item.open) }, item.kind === 'approval' ? 'Open to approve' : 'Open to answer'))
          : h(Answer, { item, api, navigate, onSent }))
  return h('li', { className: 'kv-it' + (live ? ' live' : '') }, h(Mark, { kind: item.chose ? 'working' : item.kind }),
    h('div', { className: 'kv-it-in' },
      h('button', { type: 'button', className: 'kv-it-t', 'aria-expanded': open, onClick: onFold },
        h('strong', null, item.title), held.next && h('span', { className: 'kv-tag' }, 'Next'), held.says && h('small', { className: held.fresh ? 'new' : '' }, held.says),
        h('small', null, item.chose ? 'Working' : RESULT[item.kind] ? RESULT[item.kind][1] : [item.by, ago(item.at)].filter(Boolean).join(', ')), h(Chevron)),
      !item.chose && h('button', { type: 'button', className: 'kv-it-x', 'aria-label': `Dismiss ${item.title}`, title: 'Dismiss', onClick: onDismiss }, h(Icon, { name: 'cross' })),
      err && h('div', { role: 'alert', className: 'kv-err' }, err),
      open && body))
}

const UNDO_MS = 8000
// Just dismissed: the row says so where it stood, so the list does not jump under the pointer.
function Gone({ item, onBack, err }) {
  const undo = useRef(null)
  useEffect(() => { undo.current.focus({ preventScroll: true }) }, [])
  return h('li', { className: 'kv-it gone' }, h('span'), h('div', { className: 'kv-gone' },
    h('span', { role: 'status' }, h('b', null, item.title), ' dismissed. The session still waits.'), h('button', { ref: undo, type: 'button', className: 'kv-b', 'aria-label': `Undo: ${item.title}`, onClick: onBack }, 'Undo'),
    err && h('div', { role: 'alert', className: 'kv-err' }, err)))
}
// The way back to what was dismissed.
function Away({ list, onBack }) {
  const [open, setOpen] = useState(false)
  if (!list.length) return null
  return h('div', { className: 'kv-away' }, h('button', { type: 'button', className: 'kv-fold', 'aria-expanded': open, onClick: () => setOpen(!open) }, h(Chevron), `${list.length} dismissed`),
    open && h('ul', { 'aria-label': 'Dismissed' }, list.map((x) => h('li', { key: x.id }, h('span', null, x.title), h('button', { type: 'button', className: 'kv-b text', 'aria-label': `Bring back: ${x.title}`, onClick: () => onBack(x) }, 'Bring back')))))
}

// The list takes the height that is free beside the call; a line under it says how much is out of sight.
// `onRows` hears how high all its rows are together.
function Scroll({ children, count, onRows }) {
  const ref = useRef(null)
  const [below, setBelow] = useState(0)
  const look = () => {
    const el = ref.current
    if (!el || !el.getBoundingClientRect) return
    const bottom = el.getBoundingClientRect().bottom
    const rows = el.lastElementChild ? el.lastElementChild.getBoundingClientRect().bottom - el.firstElementChild.getBoundingClientRect().top : 0
    onRows(Math.ceil(rows))
    // The line takes its room from the rows. Rows that fit without it are never cut for it, or it would keep itself there.
    setBelow(rows <= el.parentElement.clientHeight + 1 ? 0 : [...el.children].filter((x) => x.getBoundingClientRect().bottom > bottom + 8).length)
  }
  useEffect(look)
  useEffect(() => {
    if (typeof ResizeObserver === 'undefined' || !ref.current) return undefined
    const seen = new ResizeObserver(look)
    seen.observe(ref.current)
    return () => seen.disconnect()
  }, [count])
  return h('div', { className: 'kv-list' }, h('ul', { ref, className: 'kv-scroll', onScroll: look }, children),
    // Not a stop of the Tab key: the rows scroll the list by themselves, and this would vanish under the focus.
    below > 0 && h('button', { type: 'button', tabIndex: -1, className: 'kv-more', onClick: () => ref.current.scrollBy({ top: ref.current.clientHeight - 80, behavior: stillMotion() ? 'auto' : 'smooth' }) }, `${below} more below`))
}

// However little room there is, this much of the list stays: 470px of rows and the line under them.
const LEAST = 470
const MORE_LINE = 33
const HEADING = 42 // with its gap and the border of the list
const AWAY = 30 // the line that leads to what was dismissed
export function Needs({ v, items, api, navigate, onSent }) {
  const [shown, setShown] = useState(() => read(LS_NEEDS, '1') !== '0')
  const [rows, setRows] = useState(0)
  const folds = useFolds()
  const [gone, setGone] = useState([])
  const [errs, setErrs] = useState({})
  const timers = useRef([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  const drop = (x) => setGone((all) => all.filter((y) => y.fold !== x.fold))
  const put = async (x, back) => {
    const wrong = await store.dismiss(api, x, back)
    setErrs((all) => ({ ...all, [x.fold]: wrong }))
    if (wrong) return
    if (back) drop(x)
    else if (!x.isNew) { setGone((all) => [...all, x]); timers.current.push(setTimeout(() => drop(x), UNDO_MS)) }
    onSent()
  }
  const just = new Set(gone.map((x) => x.fold))
  const list = [...items.filter((x) => !just.has(x.fold)), ...gone].sort((a, b) => places.get(a.id).n - places.get(b.id).n)
  const away = dismissed(v).filter((x) => !just.has(x.fold))
  const foot = h(Away, { list: away, onBack: (x) => put(x, true) })
  const none = !items.some(folds.isOpen)
  const left = items.filter((x) => !x.chose && !just.has(x.fold)).length
  if (!list.length) return h('section', { 'aria-label': 'Needs you' }, h('div', { className: 'kv-sec' }, h('h2', { className: 'big' }, 'Needs you')), h('div', { className: 'kv-list kv-none' }, 'Nothing needs you.'), foot)
  return h('section', { className: 'kv-needs', style: { minHeight: shown ? HEADING + (away.length ? AWAY : 0) + (rows > LEAST ? Math.min(rows, LEAST + MORE_LINE) : rows) : undefined }, 'aria-label': 'Needs you' },
    h('div', { className: 'kv-sec' },
      h('h2', { className: 'big' }, h('button', { type: 'button', className: 'kv-fold', 'aria-expanded': shown, onClick: () => { write(LS_NEEDS, shown ? '0' : '1'); setShown(!shown) } },
        h(Chevron), h('span', null, 'Needs you', h('i', null, ' ', left)))),
      shown && items.length > 1 && h('button', { type: 'button', className: 'kv-b text', onClick: () => folds.all(items, none) }, none ? 'Expand all' : 'Collapse all')),
    shown && h(Scroll, { count: list.length, onRows: setRows }, list.map((x) => just.has(x.fold) ? h(Gone, { key: x.id, item: x, err: errs[x.fold], onBack: () => put(x, true) }) : h(Item, { key: x.id, onDismiss: () => put(x), err: errs[x.fold], item: x, held: heldOf(v, x), open: folds.isOpen(x), onFold: () => folds.toggle(x), about: !!v.about && v.about === x.task, api, navigate, onSent }))), shown && foot)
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
  const bot = (t) => (v.bots.find((b) => b.id === t.target) || {}).name || t.target
  const open = (to) => (to && navigate ? () => navigate(to) : null)
  return h('section', { 'aria-label': 'Working' }, h('div', { className: 'kv-sec' }, h('h2', null, 'Working', h('i', null, ' ', tasks.length + sessions.length))),
    h('ul', { className: 'kv-list' },
      tasks.map((t) => h(Row, { key: t.id, kind: 'working', name: t.title, onOpen: open(placeOfTask(t)),
        line: [t.kind === 'bot' ? `${bot(t)} is working` : '', plain(t.detail)].filter(Boolean).join(': ') || 'Working', talk: t.kind === 'bot' ? null : talk(t.target) })),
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
  const doing = (b) => { const t = v.tasks.find((x) => x.kind === 'bot' && x.target === b.id && x.status === 'working'); return t ? `Working on ${t.title}` : b.busy ? 'Working' : 'Free' }
  const total = Math.max(v.sessionTotal, v.sessions.length)
  return h(React.Fragment || 'div', null,
    h('div', { className: 'kv-field' }, h(Icon, { name: 'search' }), h('input', { ref: input, type: 'text', value: text, 'aria-label': 'Find a session or Bot', placeholder: 'Find a session or Bot', onChange: (e) => setText(e.target.value) }),
      text && h('button', { type: 'button', className: 'kv-go', 'aria-label': 'Clear', title: 'Clear', onClick: () => { setText(''); input.current.focus() } }, h(Icon, { name: 'cross' }))),
    h('div', { className: 'kv-list grow', role: 'region', 'aria-label': 'Sessions and Bots found' },
      bots.length + sessions.length > 0 ? h('ul', null,
        bots.map((b) => h(Row, { key: 'b' + b.id, kind: b.busy ? 'working' : '', name: b.name, bot: true, line: b.thread ? doing(b) : 'Open its chat once, then you can talk to it',
          onOpen: navigate ? () => navigate(b.agent ? '/members?member=' + encodeURIComponent(b.agent) : '/members') : null, talk: b.thread ? talk(b.id) : null })),
        sessions.map((s) => h(Row, { key: s.key, kind: s.state === 'working' ? 'working' : '', name: s.title, line: lineOf(s), onOpen: navigate ? () => navigate(chatOf(s.key)) : null, talk: talk(s.key) })))
        : h('p', { className: 'kv-none' }, !q ? 'No sessions yet. Ask for something on a call and it appears here.' : found ? `Nothing matches "${text.trim()}". Try one word of its name.` : 'Looking'),
      !q && total > sessions.length && h('button', { type: 'button', className: 'kv-more', onClick: () => input.current.focus() }, `${total} sessions. Type to search them all.`)))
}

// -- what happened ------------------------------------------------------------------------------------------------
const day = (d) => d.toDateString()
const hour = (at) => { const d = new Date(at * 1000); return day(d) === day(new Date()) ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : d.toLocaleDateString([], { day: 'numeric', month: 'short' }) }
export function happened(v) {
  const events = v.events.map((e) => ({ id: 'e' + e.id, at: e.at, name: e.name, line: e.what + (e.text ? ': ' + plain(e.text) : ''), open: chatOf(e.key), key: e.key }))
  const told = v.tasks.filter((t) => t.told && RESULT[t.status] && !events.some((e) => e.key === t.target))
    .map((t) => ({ id: t.id, at: t.updated, name: t.title, line: RESULT[t.status][1] + (t.detail ? ': ' + plain(t.detail).replace(/\s+/g, ' ').slice(0, 160) : ''), open: placeOfTask(t) }))
  return [...events, ...told].sort((a, b) => b.at - a.at)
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
.kv-scroll{flex:0 1 auto;min-height:0;overflow-y:auto;scrollbar-width:thin}
.kv-needs,.kv-needs>.kv-list{display:flex;flex-direction:column}
.kv-needs>.kv-list{flex:0 1 auto;min-height:0}
.kv-needs .kv-sec,.kv-needs .kv-more{flex:none}
.phone .kv-needs>.kv-list{max-height:${LEAST + MORE_LINE + 2}px}
.kv-it{position:relative;display:grid;grid-template-columns:20px minmax(0,1fr);gap:0 12px;padding:12px 16px}
.kv-it+.kv-it,.kv-row+.kv-row,.kv-ev+.kv-ev{border-top:1px solid var(--border,#8886)}
.kv-it.live{background:var(--accent-subtle,transparent)}
.kv-it.live::before{content:'';position:absolute;left:0;top:0;bottom:0;width:3px;background:var(--accent,#8238f7)}
.kv-mk{display:grid;place-items:center;flex:none;width:20px;height:20px;border-radius:50%;font-size:12px;line-height:1;font-weight:700}
.kv-mk .kv-ic{width:14px;height:14px;stroke-width:2.2}
.kv-mk.wait{background:var(--warn-subtle,transparent);color:color-mix(in srgb,var(--warn,#a80) 55%,var(--text-strong,CanvasText))}
.kv-mk.bad{color:var(--danger,#c33)}
.kv-mk.run::before{content:'';width:12px;height:12px;border-radius:50%;border:2.5px solid var(--border-strong,#888);border-top-color:var(--text,CanvasText);border-right-color:var(--text,CanvasText)}
.kv .kv-it-t{display:flex;align-items:baseline;gap:10px;width:100%;padding:0;border:0;background:none;text-align:left}
.kv-it-t strong{flex:1;min-width:0;font-weight:600;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv-it-t small{flex:none;max-width:45%}
.kv-it-t .new{color:var(--text-strong,inherit);font-weight:600}
.kv-it-t .kv-chev{align-self:center;color:var(--muted,inherit)}
.kv-it-in{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start}
.kv-it-in>:not(.kv-it-t,.kv-it-x){grid-column:1/-1}
.kv .kv-it-x{display:grid;place-items:center;width:32px;height:32px;margin:-6px -10px -6px 4px;padding:0;border:0;border-radius:8px;background:none;color:var(--muted,inherit)}
.kv .kv-it-x:hover{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit)}
.kv-it-x .kv-ic{width:16px;height:16px}
.kv-gone{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px}
.kv-gone span{flex:1;min-width:0;overflow-wrap:anywhere}
.kv-away{flex:none;padding-top:8px;font-size:13px}
.kv .kv-away .kv-fold{font-weight:400;color:var(--muted,inherit)}
.kv-away li{display:flex;align-items:center;gap:12px;padding-left:20px}
.kv-away li span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-it-b{display:grid;gap:10px;margin-top:4px}
.kv-it-b>div{min-width:0}
.kv-text{max-width:72ch;white-space:pre-line;overflow-wrap:anywhere}
.kv-text.clip{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
.kv-answer{display:grid;gap:10px}
.kv-type{display:flex;align-items:center;gap:8px}
.kv-type .kv-field{flex:1;min-width:0;max-width:420px}
@container kvl (min-width:660px){.kv-it-b.two{grid-template-columns:minmax(0,1fr) minmax(280px,46%);gap:12px 28px;align-items:start}}
.kv-asks-now{display:flex;align-items:center;gap:6px;font-size:12px;line-height:16px;color:var(--text-strong,inherit)}
.kv-asks-now .kv-ghost{width:16px;height:16px}
.kv-err{color:var(--danger-text,color-mix(in srgb,var(--danger,#c33) 55%,var(--text,#000)));font-size:13px;overflow-wrap:anywhere}
.kv .kv-more{display:block;width:100%;padding:8px;border:0;border-top:1px solid var(--border,#8886);background:var(--card,transparent);font-size:12px;line-height:16px}
.kv .kv-more:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-list :focus-visible{outline-offset:-2px}
.kv-row{display:flex;align-items:center;gap:12px;min-height:48px;padding:4px 8px 4px 16px}
.kv-row.on{background:var(--accent-subtle,transparent)}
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
@container kv (max-width:520px){.kv .kv-it-x{width:44px;height:44px;margin:-12px -14px -12px 0}.kv-row{min-height:56px}.kv .kv-talk{width:44px;height:44px}}
`
