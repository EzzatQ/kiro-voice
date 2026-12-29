// Giving debug logs to somebody else: one log as a text file, or the calls that the person chooses as a zip file, with
// the diagnostics. Personal details become labels, or what was said stays out altogether. The person sees every file
// before anything leaves the page.
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.22'
import { clock, errText } from './parts.mjs?v=0.1.0+dev.20261229.22'
import { asText, callName, lengthOf, lineOf, named, serviceName, sizeOf, when } from './debug-log.mjs?v=0.1.0+dev.20261229.22'
import { abilities, device, deviceLines } from './device.mjs?v=0.1.0+dev.20261229.22'
import { zip } from './zip.mjs?v=0.1.0+dev.20261229.22'

const h = React.createElement
const POLL_MS = 2000
const PART = 40000          // characters a session reads at once
const REQUEST = 400000      // bytes in one search, and
const PARTS = 12            // parts in it: the backend takes no more
const MOST = 4 * REQUEST    // bytes that are checked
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
// The parts, a search at a time.
export function searchesOf(parts) {
  const list = []
  let size = 0
  for (const part of parts) {
    const bytes = new TextEncoder().encode(JSON.stringify(part)).length
    if (!list.length || size + bytes > REQUEST || list[list.length - 1].length === PARTS) { list.push([]); size = 0 }
    list[list.length - 1].push(part)
    size += bytes
  }
  return list
}
// Searches do not know of each other. What two of them found under the same text is one thing, and gets one label.
export function joined(groups) {
  const result = []
  for (const g of groups) {
    const has = new Set(g.texts.map((t) => t.toLowerCase()))
    const same = result.filter((x) => x.texts.some((t) => has.has(t.toLowerCase())))
    const [first] = same
    if (!first) { result.push({ ...g, texts: [...g.texts] }); continue }
    first.texts = [...new Set([...same, g].flatMap((x) => x.texts))]
    for (const x of same.slice(1)) result.splice(result.indexOf(x), 1)
  }
  return result
}
export const without = (text, rest) => (rest.size ? text.split('\n').map((line) => (rest.has(bare(line)) ? LEFT_OUT : line)).join('\n') : text)

// Names the app knows by itself: who was on the line.
export function namesIn(head, events) {
  const found = new Map()
  const add = (name, plain) => { const line = lineOf(String(name || '').trim()); const kind = line.kind === 'Bot' ? 'bot' : plain; const text = line.name; if (text.length > 2 && !found.has(text)) found.set(text, { kind, texts: [text], exact: !/\s/.test(text) }) }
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
  const { format, id, at, type, target, provider, model, language, again, app, crew, device: from } = head
  return [{ format, id, at, type, target, provider, model, language, again, app, crew, device: from, name: 'name left out' }, events.map((e) => Object.fromEntries(Object.entries(e).map(([key, x]) => {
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
  return [rows.find((e) => !e.kind) || {}, named(rows.filter((e) => e.kind))]
}
async function diagnostics(api) {
  let text = 'The diagnostics could not be read.'
  try { text = (await api.get(`${apiBase}/diagnostics`)).text || '' } catch (_) { /* the rest still helps */ }
  return `The browser that made this file:\n${deviceLines({ ...device(), ...await abilities() }).map((x) => `  ${x}`).join('\n')}\n\n${text}`
}

function save(name, blob) {
  const url = URL.createObjectURL(blob)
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
const stamp = (d) => { const two = (x) => String(x).padStart(2, '0'); return `${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}` }

function Found({ groups, off, onOff, onAdd }) {
  const [more, setMore] = useState('')
  const add = (e) => { e.preventDefault(); const text = more.trim(); if (text.length > 1) { onAdd(text); setMore('') } }
  return h('div', { className: 'kv-share-found' },
    groups.length > 0 && h('ul', { 'aria-label': 'Hidden' }, groups.map((g) => { const key = g.texts.join('\n'); return h('li', { key }, h('label', null, h('input', { type: 'checkbox', checked: !off.has(key), onChange: () => onOff(key) }), h('span', null, g.texts.join(', ')), h('small', null, g.label))) })),
    h('form', { onSubmit: add, className: 'kv-share-add' }, h('div', { className: 'kv-field' }, h('input', { type: 'text', value: more, 'aria-label': 'Hide another word or name', placeholder: 'Hide another word or name', autoComplete: 'off', onChange: (e) => setMore(e.target.value) })), h('button', { type: 'submit', className: 'kv-b', disabled: more.trim().length < 2 }, 'Hide')))
}

// `files`: what is given away, as { name, title, text() }. One is a text file, several are a zip file.
function Result({ files, many, children }) {
  const [say, setSay] = useState('')
  const [at, setAt] = useState(0)
  const [name] = useState(() => (many ? `kiro-voice-debug-${stamp(new Date())}.zip` : files[0].name))
  const text = useMemo(() => files[at].text(), [files, at])
  const type = many ? 'application/zip' : 'text/plain'
  const make = async () => (many ? zip(files.map((f) => ({ name: f.name, text: f.text() }))) : new Blob([text], { type }))
  const tried = (fn) => async () => { setSay(''); try { await fn() } catch (e) { if (e.name !== 'AbortError') setSay('That did not work. Download it instead.') } } // aborted: closed without choosing
  const copy = async () => { await navigator.clipboard.writeText(text); setSay('Copied') }
  const phone = useMemo(() => typeof File !== 'undefined' && navigator.canShare && navigator.canShare({ files: [new File(['x'], name, { type })] }), [name, type])
  const send = async () => navigator.share({ files: [new File([await make()], name, { type })] })
  return h(React.Fragment, null,
    h('div', { className: 'kv-acts' }, phone && h('button', { type: 'button', className: 'kv-b', onClick: tried(send) }, 'Send'), h('button', { type: 'button', className: 'kv-b main', onClick: tried(async () => save(name, await make())) }, many ? 'Download zip' : 'Download'),
      !many && h('button', { type: 'button', className: 'kv-b', onClick: tried(copy) }, 'Copy'), children, say && h('small', { role: 'status' }, say)),
    many && h('div', { className: 'kv-share-file' }, h('span', { id: 'kv-share-in' }, 'In the zip'), h('select', { className: 'kv-select', 'aria-labelledby': 'kv-share-in', value: at, onChange: (e) => setAt(Number(e.target.value)) }, files.map((f, i) => h('option', { key: f.name, value: i }, f.title)))),
    h('pre', { key: at, tabIndex: 0, role: 'region', 'aria-label': 'What you share' }, text.length > 200000 ? text.slice(0, 200000) + '\n(The rest is in the file.)' : text))
}

// How much is told of the calls `ids`, and the result. `many`: as a zip file.
function Give({ api, ids, many, onClose, onBack }) {
  const [way, setWay] = useState('') // '', labels, steps, all
  const [logs, setLogs] = useState(null) // { files: [{ name, title, text }], report }
  const [job, setJob] = useState('')
  const [found, setFound] = useState(null)
  const [mine, setMine] = useState([])
  const [off, setOff] = useState(new Set())
  const [err, setErr] = useState('')
  const turn = useRef(0)
  const rest = useRef(new Set())
  const running = useRef(false)
  const cancel = () => { turn.current++; if (running.current) { running.current = false; api.del(`${apiBase}/personal`).catch(() => { /* it ends by itself */ }) } }
  useEffect(() => cancel, [])
  const back = () => { cancel(); setWay(''); setLogs(null); setJob(''); setFound(null); setMine([]); setOff(new Set()); setErr('') }
  const choose = async (which) => {
    const now = ++turn.current
    const stale = () => now !== turn.current
    setErr(''); setWay(which)
    try {
      const files = []
      const names = new Map()
      const texts = []
      for (const [i, id] of ids.entries()) {
        if (many) setJob(`Reading call ${i + 1} of ${ids.length}`)
        const [head, events] = await read(api, id)
        if (stale()) return
        files.push({ name: `${many ? '' : 'kiro-voice-debug-'}${id}.txt`, title: `${callName(head)}, ${when(head.at)}`, text: which === 'steps' ? asText(...stepsOnly(head, events), NOTE.steps) : asText(head, events, NOTE[which]) })
        if (which !== 'labels') continue
        texts.push(asText(head, events))
        for (const g of namesIn(head, events)) if (!names.has(g.texts[0])) names.set(g.texts[0], g)
      }
      const report = await diagnostics(api)
      if (stale()) return
      setJob('')
      setLogs({ files, report })
      if (which !== 'labels') return
      const { parts, rest: over } = partsOf(texts.join('\n'))
      rest.current = over
      const all = []
      let before = 0
      for (const search of searchesOf(parts)) {
        running.current = true
        let s = await api.post(`${apiBase}/personal`, { parts: search })
        const own = s.id
        while (s.state === 'working' && s.id === own && !stale()) {
          setJob(s.waits ? 'The session waits for you. Open it in Kiro Crew, under Kiro Voice.' : `Looking for personal details${parts.length > 1 ? `, part ${before + s.part} of ${parts.length}` : ''}`)
          await new Promise((r) => setTimeout(r, POLL_MS))
          if (!stale()) s = await api.get(`${apiBase}/personal`)
        }
        if (stale()) return
        running.current = false
        if (s.id !== own || s.state !== 'done') throw new Error(s.error || 'The check was stopped.')
        all.push(...s.found)
        before += search.length
      }
      setJob('')
      const one = joined(all)
      const known = new Set(one.flatMap((g) => g.texts.map((t) => t.toLowerCase())))
      setFound([...[...names.values()].filter((g) => !known.has(g.texts[0].toLowerCase())), ...one])
    } catch (e) { if (!stale()) { running.current = false; setJob(''); setWay(''); setErr(errText(e)) } }
  }
  const groups = useMemo(() => (found ? labelled([...found, ...mine]) : []), [found, mine])
  const files = useMemo(() => {
    if (!logs || !way || (way === 'labels' && !found)) return null
    const hidden = groups.filter((g) => !off.has(g.texts.join('\n')))
    const plain = (text) => (way === 'labels' ? hide(without(text, rest.current), hidden) : text)
    // The name of a call stands in the list of files on this page only, never in the zip.
    if (!many) return logs.files.map((f) => ({ ...f, text: () => plain(file(f.text, logs.report)) }))
    return [...logs.files.map((f) => ({ ...f, text: () => plain(f.text) })), { name: 'diagnostics.txt', title: 'Diagnostics', text: () => plain(logs.report) }]
  }, [logs, way, found, groups, off, many])
  const flip = (key) => setOff((was) => { const next = new Set(was); if (!next.delete(key)) next.add(key); return next })
  const option = (which, title, help) => h('li', null, h('button', { type: 'button', className: 'kv-b', onClick: () => choose(which) }, title), h('p', { className: 'kv-help' }, help))
  const looked = many ? 'look through the files' : 'read the file'
  return h(React.Fragment, null,
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    !way ? h(React.Fragment, null, h('p', null, `You get one ${many ? `zip file with ${ids.length === 1 ? '1 call' : `${ids.length} calls`}` : 'file with this log'} and the diagnostics of the app. Nothing is sent until you send it yourself. Keys, e-mail and network addresses are always hidden.`),
      h('ul', { className: 'kv-share-ways' },
        option('labels', 'Hide personal details', `A session on your own Kiro Crew reads the ${many ? 'logs' : 'log'} and finds names, companies, projects, places and the like. Each becomes a label such as [person 1]${many ? ', the same one in every call' : ''}. It can take a few minutes${many ? ', longer for many calls' : ''}, and the session stays in your Kiro Voice folder until you delete it.`),
        option('steps', 'Leave out what was said', 'Only steps, times, sizes and errors stay. Good for a crash or a delay, not for a wrong answer.'),
        option('all', 'Share everything', 'With what was said, session names and session text.')),
      h('div', { className: 'kv-acts' }, onBack && h('button', { type: 'button', className: 'kv-b text', onClick: onBack }, 'Back'), h('button', { type: 'button', className: 'kv-b text', onClick: onClose }, 'Close')))
      : !files ? h('div', { className: 'kv-acts' }, h('span', { role: 'status' }, job || 'Preparing'), h('button', { type: 'button', className: 'kv-b text', onClick: back }, 'Cancel'))
        : h(React.Fragment, null,
          h('p', null, way === 'labels' ? `${groups.length ? 'These details are hidden.' : 'No personal details were found.'} A model can miss something, so ${looked} before you give it to anybody.` : way === 'steps' ? `What was said is left out. Error messages are still in it, so look through the ${many ? 'files' : 'file'} before you give it to anybody.` : `What was said, session names and session text are in it, and so is a password that you said or typed. ${many ? 'Look through the files' : 'Read it'} before you give it to anybody.`),
          way === 'labels' && rest.current.size > 0 && h('p', { className: 'kv-note' }, many ? 'This is very much text. The part that was not checked is left out. With fewer calls, more of each stays in.' : 'This log is very long. The part that was not checked is left out.'),
          way === 'labels' && h(Found, { groups, off, onOff: flip, onAdd: (t) => setMine((was) => [...was, { kind: 'hidden', texts: [t] }]) }),
          h(Result, { files, many }, h('button', { type: 'button', className: 'kv-b text', onClick: back }, 'Back'), h('button', { type: 'button', className: 'kv-b text', onClick: onClose }, 'Close'))))
}

// In one log.
export function Share({ api, id }) {
  const [open, setOpen] = useState(false)
  if (!open) return h('button', { type: 'button', className: 'kv-b', onClick: () => setOpen(true) }, 'Share')
  return h('div', { className: 'kv-dbg-share', role: 'region', 'aria-label': 'Share this log' }, h(Give, { api, ids: [id], onClose: () => setOpen(false) }))
}

// On the list of logs: which calls, then how much of them.
export function ShareCalls({ api, logs, onClose }) {
  const [chosen, setChosen] = useState(new Set())
  const [ids, setIds] = useState(null)
  const picked = logs.filter((x) => chosen.has(x.id)) // one may have been deleted since
  const flip = (id) => setChosen((was) => { const next = new Set(was); if (!next.delete(id)) next.add(id); return next })
  const all = picked.length === logs.length
  const box = (checked, onChange, title, about, some) => h('label', null, h('input', { type: 'checkbox', checked, onChange, ref: (el) => { if (el) el.indeterminate = !!some } }), h('span', null, h('strong', null, title), about && h('small', null, about)))
  return h('section', { className: 'kv-dbg-share', 'aria-label': 'Share debug logs' }, h('h2', { className: 'big' }, 'Share debug logs'),
    ids ? h(Give, { api, ids, many: true, onClose, onBack: () => setIds(null) }) : h(React.Fragment, null,
      h('p', null, 'Choose the calls that go into the zip file.'),
      h('div', { className: 'kv-share-all' }, box(all, () => setChosen(new Set(all ? [] : logs.map((x) => x.id))), 'All calls', '', picked.length > 0 && !all)),
      h('ul', { className: 'kv-share-calls', 'aria-label': 'Calls' }, logs.map((x) => h('li', { key: x.id }, box(chosen.has(x.id), () => flip(x.id), callName(x), [when(x.at), clock(x.seconds * 1000), serviceName(x), sizeOf(x.bytes), x.live && 'being written'].filter(Boolean).join(' · '))))),
      h('div', { className: 'kv-acts kv-share-next' }, h('button', { type: 'button', className: 'kv-b main', disabled: !picked.length, onClick: () => setIds(picked.map((x) => x.id)) }, 'Next'), h('button', { type: 'button', className: 'kv-b text', onClick: onClose }, 'Cancel'),
        h('small', { role: 'status' }, picked.length ? `${picked.length} of ${logs.length} chosen, ${sizeOf(picked.reduce((sum, x) => sum + x.bytes, 0))}` : 'Nothing chosen yet'))))
}

export const CSS = `
.kv-dbg-share{flex:1 1 100%;order:9;display:grid;grid-template-columns:minmax(0,1fr);gap:10px;padding:12px 14px;border:1px solid var(--border,#8886);border-radius:12px}
.kv-dbg:has(.kv-dbg-share)>:is(.kv-dbg-pick,.kv-dbg-body){display:none}
.kv-dbg:has(.kv-dbg-share)>.kv-dbg-top{flex:1;max-height:none;align-content:flex-start}
:is(.kv-dbg,.kv-dbg-in) .kv-dbg-share pre{max-height:max(260px,60vh)}
.kv .kv-share-ways{display:grid;gap:12px}
.kv-share-ways li{display:grid;gap:4px;justify-items:start}
.kv-share-found{display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
.kv .kv-share-found ul{display:grid;gap:2px;max-height:180px;overflow-y:auto}
.kv-share-found label{display:flex;align-items:center;gap:10px;min-height:32px;overflow-wrap:anywhere}
.kv-share-found label>span{min-width:0}
.kv-share-found input[type=checkbox]{flex:none;width:16px;height:16px;margin:0;accent-color:var(--accent,#8238f7)}
.kv .kv-share-calls{display:grid;grid-template-columns:minmax(0,1fr)}
.kv-share-calls li{border-top:1px solid var(--border,#8886)}
.kv-share-calls label,.kv-share-all label{display:flex;align-items:center;gap:12px;min-height:44px;padding:8px 4px;cursor:pointer}
.kv-share-calls label:hover,.kv-share-all label:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-share-calls span,.kv-share-all span{display:flex;flex-wrap:wrap;gap:2px 14px;flex:1;min-width:0;align-items:baseline}
.kv-share-calls strong{flex:1 1 200px;min-width:0;font-weight:600;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv-share-calls label:hover small{color:var(--text,inherit)}
.kv-dbg-share input[type=checkbox]{flex:none;width:18px;height:18px;margin:0;accent-color:var(--accent,#8238f7)}
.kv-share-next{position:sticky;bottom:-24px;padding:10px 0;background:var(--bg,Canvas);border-top:1px solid var(--border,#8886)}
.kv-share-file{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.kv-share-file .kv-select{flex:0 1 420px;min-width:0;width:auto}
.kv-share-add{display:flex;gap:8px}
.kv-share-add .kv-field{flex:1;min-width:0;max-width:340px}
`
