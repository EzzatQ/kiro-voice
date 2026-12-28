// Giving a debug log to somebody else: one file with the diagnostics and the log. Personal details become labels, or
// what was said stays out altogether. The person sees the whole file before anything leaves the page.
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261228.13'
import { errText } from './parts.mjs?v=0.1.0+dev.20261228.13'
import { asText, lengthOf, named } from './debug-log.mjs?v=0.1.0+dev.20261228.13'

const h = React.createElement
const POLL_MS = 2000
const PART = 40000          // characters a session reads at once
const MOST = 400000         // bytes that are checked; the request may not be larger
const LEFT_OUT = '[left out: too much to check]'

// -- the text -----------------------------------------------------------------------------------------------------
// A line without the number and time of its event, which make every line different.
const bare = (line) => line.replace(/^#\d+ {2}[\d:]+ {2}/, '').replace(/ {2}\(because of #\d+\)$/, '').trim()

// Every line once, in parts. What is over the limit is not checked, and `rest` keeps it out of the file.
export function partsOf(text) {
  const parts = []
  const rest = new Set()
  const seen = new Set()
  const bytes = new TextEncoder()
  let part = ''
  let size = 0
  for (const line of text.split('\n').map(bare)) {
    if (!line || seen.has(line)) continue
    seen.add(line)
    size += bytes.encode(JSON.stringify(line)).length
    if (size > MOST || line.length > PART) { rest.add(line); continue }
    if (part.length + line.length + 1 > PART) { parts.push(part); part = '' }
    part += (part ? '\n' : '') + line
  }
  if (part) parts.push(part)
  return { parts, rest }
}
export const without = (text, rest) => (rest.size ? text.split('\n').map((line) => (rest.has(bare(line)) ? LEFT_OUT : line)).join('\n') : text)

// Names the app knows by itself: who was on the line.
export function namesIn(head, events) {
  const found = new Map()
  const add = (name, plain) => { const kind = /^the Bot /i.test(name) ? 'bot' : plain; const text = String(name || '').trim().replace(/^the (session|Bot|conductor chat) /i, ''); if (text.length > 2 && !found.has(text)) found.set(text, { kind, texts: [text], exact: !/\s/.test(text) }) }
  if (head.type !== 'orchestrator') add(head.name, head.target === 'bot' ? 'bot' : 'session') // "the session Login page" is how a line names it
  for (const e of events) {
    if (e.kind === 'line' || e.kind === 'update') add(e.name, 'session')
    if (e.kind === 'draft') add(e.title, 'session')
    if (e.kind === 'attached') add(e.name, 'attachment')
  }
  return [...found.values()]
}

// The same thing gets the same label everywhere, so the log can still be followed.
export function labelled(groups) {
  const counts = {}
  return groups.map((g) => { counts[g.kind] = (counts[g.kind] || 0) + 1; return { ...g, label: `[${g.kind} ${counts[g.kind]}]` } })
}
const escaped = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+')
// A short Latin word counts only as a whole word. Elsewhere a name may have a prefix or an ending grown onto it.
const pattern = (text) => (text.length < 5 && /^[\p{Script=Latin}\p{N}\s]+$/u.test(text) ? `(?<![\\p{L}\\p{N}])${escaped(text)}(?![\\p{L}\\p{N}])` : escaped(text))
export function hide(text, groups) {
  const all = groups.flatMap((g) => g.texts.map((t) => ({ text: t, label: g.label, exact: g.exact }))).sort((a, b) => b.text.length - a.text.length)
  if (!all.length) return text
  const flat = (t) => t.replace(/\s+/g, ' ')
  const exact = new Map(all.filter((x) => x.exact).map((x) => [flat(x.text), x.label]))
  const any = new Map(all.filter((x) => !x.exact).map((x) => [flat(x.text).toLowerCase(), x.label]))
  return text.replace(new RegExp(all.map((x) => pattern(x.text)).join('|'), 'giu'), (hit) => any.get(flat(hit).toLowerCase()) || exact.get(flat(hit)) || hit)
}

// Only what the app itself did: steps, times, sizes and errors. A field that is not named here loses its text.
const OWN = new Set(['n', 't', 'call', 'conn', 'because', 'kind', 'state', 'status', 'source', 'failed', 'code', 'tag', 'method'])
const ERRORS = { connection: 'reason', renew: 'reason', stop: 'reason', draft_gone: 'reason', error: 'text', fault: 'text', tool: 'name', tool_done: 'name' }
const size = (x) => { const text = typeof x === 'string' ? x : JSON.stringify(x); return text ? `(${lengthOf(text)})` : '' }
export function stepsOnly(head, events) {
  const { format, id, at, type, target, provider, model, language, again } = head
  return [{ format, id, at, type, target, provider, model, language, again, name: 'name left out' }, events.map((e) => Object.fromEntries(Object.entries(e).map(([key, x]) => {
    if (OWN.has(key) || typeof x === 'number' || typeof x === 'boolean' || ERRORS[e.kind] === key) return [key, x]
    if (key === 'parts') return [key, x.map((p) => ({ what: p.what, ...(p.role ? { role: p.role } : {}), ...(p.name ? { name: p.name } : {}), ...(p.tools ? { tools: p.tools.map((t) => ({ name: t.name, description: '', parameters: '' })) } : { text: size(p.text || '') }) }))]
    return [key, x === null || x === undefined ? '' : size(x)]
  })))]
}

// -- the panel ----------------------------------------------------------------------------------------------------
async function read(api, id) {
  const rows = []
  for (let start = 0, more = true; more;) {
    const x = await api.get(`${apiBase}/debug/${encodeURIComponent(id)}?start=${start}&share=1`)
    rows.push(...x.events)
    start = x.next
    more = x.more
  }
  let report = ''
  try { report = (await api.get(`${apiBase}/diagnostics`)).text || '' } catch (_) { report = 'The diagnostics could not be read.' }
  return { head: rows.find((e) => !e.kind) || {}, events: named(rows.filter((e) => e.kind)), report }
}

function save(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const NOTE = {
  labels: 'A model looked for personal details, and each one has a label such as [person 1]. The same label always means the same thing.',
  steps: 'What was said, names and the texts of sessions are left out. Only their length is given.',
}
const file = (log, note) => `${log}\n\n${'='.repeat(60)}\nDiagnostics\n${'='.repeat(60)}\n${note}\n`

function Found({ groups, off, onOff, onAdd }) {
  const [more, setMore] = useState('')
  const add = (e) => { e.preventDefault(); const text = more.trim(); if (text.length > 1) { onAdd(text); setMore('') } }
  return h('div', { className: 'kv-share-found' },
    groups.length > 0 && h('ul', { 'aria-label': 'Hidden' }, groups.map((g) => { const key = g.texts.join('\n'); return h('li', { key }, h('label', null, h('input', { type: 'checkbox', checked: !off.has(key), onChange: () => onOff(key) }), h('span', null, g.texts.join(', ')), h('small', null, g.label))) })),
    h('form', { onSubmit: add, className: 'kv-share-add' }, h('div', { className: 'kv-field' }, h('input', { type: 'text', value: more, 'aria-label': 'Hide another word or name', placeholder: 'Hide another word or name', autoComplete: 'off', onChange: (e) => setMore(e.target.value) })), h('button', { type: 'submit', className: 'kv-b', disabled: more.trim().length < 2 }, 'Hide')))
}

function Result({ id, text, children }) {
  const [say, setSay] = useState('')
  const name = `kiro-voice-debug-${id}.txt`
  const copy = async () => { try { await navigator.clipboard.writeText(text); setSay('Copied') } catch (_) { setSay('Copying is blocked here. Download it instead.') } }
  const made = () => new File([text], name, { type: 'text/plain' })
  const phone = typeof File !== 'undefined' && navigator.canShare && navigator.canShare({ files: [made()] })
  const send = () => navigator.share({ files: [made()] }).catch(() => { /* closed without choosing */ })
  return h(React.Fragment, null,
    h('div', { className: 'kv-acts' }, phone && h('button', { type: 'button', className: 'kv-b', onClick: send }, 'Send'), h('button', { type: 'button', className: 'kv-b', onClick: () => save(name, text) }, 'Download'),
      h('button', { type: 'button', className: 'kv-b', onClick: copy }, 'Copy'), children, say && h('small', { role: 'status' }, say)),
    h('pre', { tabIndex: 0, role: 'region', 'aria-label': 'What you share' }, text.length > 200000 ? text.slice(0, 200000) + '\n(The rest is in the file.)' : text))
}

export function Share({ api, id }) {
  const [open, setOpen] = useState(false)
  const [way, setWay] = useState('') // '', labels, steps, all
  const [log, setLog] = useState(null)
  const [job, setJob] = useState(null)
  const [found, setFound] = useState(null)
  const [mine, setMine] = useState([])
  const [off, setOff] = useState(new Set())
  const [err, setErr] = useState('')
  const turn = useRef(0)
  const rest = useRef(new Set())
  const running = useRef(false)
  const cancel = () => { turn.current++; if (running.current) { running.current = false; api.del(`${apiBase}/personal`).catch(() => { /* it ends by itself */ }) } }
  useEffect(() => cancel, [])
  const back = () => { cancel(); setWay(''); setJob(null); setFound(null); setMine([]); setOff(new Set()); setErr('') }
  const plain = (x) => asText(x.head, x.events)
  const choose = async (which) => {
    const now = ++turn.current
    const stale = () => now !== turn.current
    setErr(''); setWay(which)
    try {
      const x = await read(api, id)
      if (stale()) return
      setLog(x)
      if (which !== 'labels') return
      const text = plain(x)
      const { parts, rest: over } = partsOf(text)
      rest.current = over
      running.current = true
      let s = await api.post(`${apiBase}/personal`, { parts })
      const own = s.id
      while (s.state === 'working' && s.id === own && !stale()) {
        setJob(s)
        await new Promise((r) => setTimeout(r, POLL_MS))
        if (!stale()) s = await api.get(`${apiBase}/personal`)
      }
      if (stale()) return
      running.current = false
      setJob(null)
      if (s.id !== own || s.state !== 'done') throw new Error(s.error || 'The check was stopped.')
      const named = new Set(s.found.flatMap((g) => g.texts.map((t) => t.toLowerCase())))
      setFound([...namesIn(x.head, x.events).filter((g) => !named.has(g.texts[0].toLowerCase())), ...s.found])
    } catch (e) { if (!stale()) { running.current = false; setJob(null); setWay(''); setErr(errText(e)) } }
  }
  const groups = useMemo(() => (found ? labelled([...found, ...mine]) : []), [found, mine])
  const text = useMemo(() => {
    if (!log || !way || (way === 'labels' && !found)) return ''
    if (way === 'steps') return file(asText(...stepsOnly(log.head, log.events), NOTE.steps), log.report)
    if (way === 'all') return file(plain(log), log.report)
    return hide(file(without(asText(log.head, log.events, NOTE.labels), rest.current), log.report), groups.filter((g) => !off.has(g.texts.join('\n'))))
  }, [log, way, found, groups, off])
  const flip = (key) => setOff((was) => { const next = new Set(was); if (!next.delete(key)) next.add(key); return next })
  const close = () => { back(); setOpen(false) }
  if (!open) return h('button', { type: 'button', className: 'kv-b', onClick: () => setOpen(true) }, 'Share')
  const option = (which, title, help) => h('li', null, h('button', { type: 'button', className: 'kv-b', onClick: () => choose(which) }, title), h('p', { className: 'kv-help' }, help))
  return h('div', { className: 'kv-dbg-share', role: 'region', 'aria-label': 'Share this log' },
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    !way ? h(React.Fragment, null, h('p', null, 'You get one file with this log and the diagnostics of the app. Nothing is sent until you send it yourself. Keys, e-mail and network addresses are always hidden.'),
      h('ul', { className: 'kv-share-ways' },
        option('labels', 'Hide personal details', 'A session on your own Kiro Crew reads the log and finds names, companies, projects, places and the like. Each becomes a label such as [person 1]. It can take a few minutes, and the session stays in your Kiro Voice folder until you delete it.'),
        option('steps', 'Leave out what was said', 'Only steps, times, sizes and errors stay. Good for a crash or a delay, not for a wrong answer.'),
        option('all', 'Share everything', 'With what was said, session names and session text.')),
      h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b text', onClick: close }, 'Close')))
      : !text ? h('div', { className: 'kv-acts' }, h('span', { role: 'status' }, job ? (job.waits ? 'The session waits for you. Open it in Kiro Crew, under Kiro Voice.' : `Looking for personal details${job.parts > 1 ? `, part ${job.part} of ${job.parts}` : ''}`) : 'Preparing'), h('button', { type: 'button', className: 'kv-b text', onClick: back }, 'Cancel'))
        : h(React.Fragment, null,
          h('p', null, way === 'labels' ? `${groups.length ? 'These details are hidden.' : 'No personal details were found.'} A model can miss something, so read the file before you give it to anybody.` : way === 'steps' ? 'What was said is left out. Error messages are still in it, so look through the file before you give it to anybody.' : 'What was said, session names and session text are in it, and so is a password that you said or typed. Read it before you give it to anybody.'),
          way === 'labels' && rest.current.size > 0 && h('p', { className: 'kv-note' }, 'This log is very long. The part that was not checked is left out.'),
          way === 'labels' && h(Found, { groups, off, onOff: flip, onAdd: (t) => setMine((was) => [...was, { kind: 'hidden', texts: [t] }]) }),
          h(Result, { id, text }, h('button', { type: 'button', className: 'kv-b text', onClick: back }, 'Back'), h('button', { type: 'button', className: 'kv-b text', onClick: close }, 'Close'))))
}

export const CSS = `
.kv-dbg-share{flex:1 1 100%;order:9;display:grid;grid-template-columns:minmax(0,1fr);gap:10px;padding:12px 14px;border:1px solid var(--border,#8886);border-radius:12px}
.kv-dbg:has(.kv-dbg-share)>:is(.kv-dbg-pick,.kv-dbg-body){display:none}
.kv-dbg:has(.kv-dbg-share)>.kv-dbg-top{flex:1;max-height:none;align-content:flex-start}
.kv-dbg .kv-dbg-share pre{max-height:max(260px,60vh)}
.kv .kv-share-ways{display:grid;gap:12px}
.kv-share-ways li{display:grid;gap:4px;justify-items:start}
.kv-share-found{display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
.kv .kv-share-found ul{display:grid;gap:2px;max-height:180px;overflow-y:auto}
.kv-share-found label{display:flex;align-items:center;gap:10px;min-height:32px;overflow-wrap:anywhere}
.kv-share-found label>span{min-width:0}
.kv-share-found input[type=checkbox]{flex:none;width:16px;height:16px;margin:0;accent-color:var(--accent,#4a7dff)}
.kv-share-add{display:flex;gap:8px}
.kv-share-add .kv-field{flex:1;min-width:0;max-width:340px}
`
