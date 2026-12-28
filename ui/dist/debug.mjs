// Debug mode: the logs of calls, and in each one what happened and what the voice knew at that moment.
import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261228.9'
import { clock, errText, useBeforePaint } from './parts.mjs?v=0.1.0+dev.20261228.9'
import { Tabs } from './board.mjs?v=0.1.0+dev.20261228.9'
import { GROUPS, asText, callName, contextAt, contextSize, describe, lengthOf, named, rowsOf, serviceName, sizeOf, when } from './debug-log.mjs?v=0.1.0+dev.20261228.9'

const h = React.createElement
const LIVE_MS = 1000
const LIST_MS = 5000
const SHOWN = 500
const gone = (e) => !!e && e.status === 404
const address = (id, start, share) => `${apiBase}/debug/${encodeURIComponent(id)}?start=${start}${share ? '&share=1' : ''}`

// Asks again after `ms` for as long as `fn` says so.
function useAgain(fn, ms, deps) {
  useEffect(() => {
    let timer = 0
    let over = false
    const run = async () => { if (await fn(() => over) && !over) timer = setTimeout(run, ms) }
    run()
    return () => { over = true; clearTimeout(timer) }
  }, deps)
}

function Sure({ label, question, yes, onYes }) {
  const [asked, setAsked] = useState(false)
  if (!asked) return h('button', { type: 'button', className: 'kv-b', onClick: () => setAsked(true) }, label)
  return h('span', { className: 'kv-acts', role: 'group', 'aria-label': question }, h('span', null, question),
    h('button', { type: 'button', className: 'kv-b', autoFocus: true, onClick: () => { setAsked(false); onYes() } }, yes), h('button', { type: 'button', className: 'kv-b text', onClick: () => setAsked(false) }, 'Keep'))
}

export function Logs({ api, go }) {
  const [d, setD] = useState(null)
  const [err, setErr] = useState('')
  const load = async (ask, over = () => false) => { try { const x = await ask; if (!over()) { setD(x); setErr('') } } catch (e) { if (!over()) setErr(errText(e)) } return true }
  useAgain((over) => load(api.get(`${apiBase}/debug`), over), LIST_MS, [api])
  const logs = d ? d.logs : []
  return h('div', { className: 'kv-dbg-list' }, h('div', { className: 'kv-dbg-in' },
    h('p', { className: 'kv-help' }, 'A log shows everything the voice was sent, what it did and what was said. Logs are kept on the computer that runs Kiro Crew.', d && (d.days ? ` Each is deleted ${d.days === 1 ? '1 day' : `${d.days} days`} after its call. ` : ' They stay until you delete them. '), d && h('button', { type: 'button', className: 'kv-b text', onClick: () => go('settings', 'saved') }, 'Change how long')),
    d && h('div', { className: 'kv-acts' }, h('span', { className: d.on ? 'kv-rec' : '' }, d.on ? 'Debug mode is on. New calls are logged.' : 'Debug mode is off. New calls are not logged.'), logs.length > 1 && h('small', null, `${logs.length} logs, ${sizeOf(logs.reduce((sum, x) => sum + x.bytes, 0))} in all`),
      h('button', { type: 'button', className: 'kv-b', onClick: () => go('settings', 'help') }, d.on ? 'Change' : 'Turn it on in Settings'),
      logs.length > 0 && h(Sure, { label: 'Delete all', question: `Delete ${logs.length === 1 ? 'this log' : `all ${logs.length} logs`}?`, yes: 'Delete', onYes: () => load(api.del(`${apiBase}/debug`)) })),
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    !d ? !err && h('p', { role: 'status' }, 'Loading') : !logs.length ? h('p', { className: 'kv-dbg-none' }, 'There are no logs yet.')
      : h('ul', { className: 'kv-list', 'aria-label': 'Logs' }, logs.map((x) => h('li', { key: x.id, className: 'kv-row' }, h('button', { type: 'button', className: 'kv-dbg-log', onClick: () => go('debug', x.id) },
        h('strong', null, callName(x)), h('small', null, [when(x.at), clock(x.seconds * 1000), serviceName(x), sizeOf(x.bytes)].filter(Boolean).join(' · ')), x.live && h('span', { className: 'kv-rec' }, 'Being written')))))))
}

function save(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
// The copy to give away is read again from the backend, which hides more in it than on this page.
async function shareable(api, id) {
  const rows = []
  for (let start = 0, more = true; more;) {
    const x = await api.get(address(id, start, true))
    rows.push(...x.events)
    start = x.next
    more = x.more
  }
  return asText(rows.find((e) => !e.kind) || {}, named(rows.filter((e) => e.kind)))
}

function Share({ api, id }) {
  const [say, setSay] = useState('')
  const [err, setErr] = useState('')
  const [text, setText] = useState('')
  const name = `kiro-voice-debug-${id}.txt`
  const make = async () => { setErr(''); setSay('Preparing'); try { setText(await shareable(api, id)); setSay('') } catch (e) { setSay(''); setErr(errText(e)) } }
  const copy = async () => { try { await navigator.clipboard.writeText(text); setSay('Copied') } catch (_) { setSay('Copying is blocked here. Download it instead.') } }
  const file = () => new File([text], name, { type: 'text/plain' })
  const phone = text && typeof File !== 'undefined' && navigator.canShare && navigator.canShare({ files: [file()] })
  const send = () => navigator.share({ files: [file()] }).catch(() => { /* closed without choosing */ })
  return h(React.Fragment, null,
    !text && h('button', { type: 'button', className: 'kv-b', disabled: say === 'Preparing', onClick: make }, 'Share'), say && h('small', { role: 'status' }, say), err && h('span', { role: 'alert', className: 'kv-err' }, err),
    text && h('div', { className: 'kv-dbg-share', role: 'region', 'aria-label': 'Share this log' },
      h('p', null, 'Saved keys, known kinds of keys, e-mail addresses, network addresses and your user name in paths are hidden. What was said, session names and session text are still in it, and so is a password that you said or typed. Read it before you give it to anybody.'),
      h('div', { className: 'kv-acts' }, phone && h('button', { type: 'button', className: 'kv-b', onClick: send }, 'Send'), h('button', { type: 'button', className: 'kv-b', onClick: () => save(name, text) }, 'Download'),
        h('button', { type: 'button', className: 'kv-b', onClick: copy }, 'Copy'), h('button', { type: 'button', className: 'kv-b text', onClick: () => { setText(''); setSay('') } }, 'Close')),
      h('pre', { tabIndex: 0, role: 'region', 'aria-label': 'What you share' }, text.length > 20000 ? text.slice(0, 20000) + '\n(The rest is in the file.)' : text)))
}

const Timeline = memo(function Timeline({ rows, chosen, follow, onPick }) {
  const box = useRef(null)
  const reading = useRef(false) // scrolled up: new events must not pull the page away
  const [all, setAll] = useState(false)
  const shown = all ? rows : rows.slice(-SHOWN)
  useBeforePaint(() => { reading.current = false }, [follow])
  useBeforePaint(() => { if (follow && !reading.current && box.current) box.current.scrollTop = box.current.scrollHeight }, [follow, rows])
  const scrolled = ({ currentTarget: el }) => { if (el.clientHeight) reading.current = el.scrollHeight - el.scrollTop - el.clientHeight > 40 }
  return h('div', { ref: box, className: 'kv-dbg-time', role: 'group', 'aria-label': 'Timeline', tabIndex: 0, onScroll: scrolled },
    shown.length < rows.length && h('button', { type: 'button', className: 'kv-b text', onClick: () => setAll(true) }, `Show ${rows.length - shown.length} earlier events`),
    shown.map(({ e, title, group }) => h('button', { key: e.n, type: 'button', className: `kv-dbg-ev ${group}`, 'aria-current': e.n === chosen ? 'true' : undefined, onClick: () => onPick(e.n) },
      h('span', { className: 'kv-dbg-t' }, clock(e.t * 1000)), h('span', { className: 'kv-dbg-what' }, h('b', null, title), h('small', null, describe(e).text.slice(0, 140))))),
    !rows.length && h('p', { className: 'kv-dbg-none' }, 'Nothing of this kind.'))
})

const Exact = ({ label, children }) => h('pre', { tabIndex: 0, role: 'region', 'aria-label': label }, children)

const Moment = memo(function Moment({ events, n, provider, onPick }) {
  const e = events.find((x) => x.n === n)
  const context = useMemo(() => contextAt(events, n), [events, n])
  if (!e) return h('p', { className: 'kv-dbg-none' }, 'Choose an event.')
  const { title, text } = describe(e)
  const cause = e.because && events.find((x) => x.n === e.because)
  const led = events.filter((x) => x.because === n).slice(0, 12)
  const link = (x) => h('button', { key: x.n, type: 'button', className: 'kv-b', onClick: () => onPick(x.n) }, `${clock(x.t * 1000)} ${describe(x).title}`)
  const part = (name, x, more) => x && h('details', { key: name, className: x.n === n ? 'new' : '', open: x.n === n || undefined }, h('summary', null, `${name}, ${more}`, x.n === n && h('em', null, 'added now')), h(Exact, { label: name }, x.text))
  return h('div', { className: 'kv-dbg-moment' },
    h('section', { 'aria-label': 'Event' }, h('h2', null, title), h('p', { className: 'kv-help' }, [`Event ${e.n}`, clock(e.t * 1000), e.conn && `connection ${e.conn}`, text && lengthOf(text)].filter(Boolean).join(' · ')),
      cause && h('div', { className: 'kv-acts' }, h('small', null, 'Because of'), link(cause)), led.length > 0 && h('div', { className: 'kv-acts' }, h('small', null, 'Led to'), led.map(link)),
      text && h(Exact, { label: 'Exact text' }, text), e.wire && h('details', null, h('summary', null, 'The message as it was sent'), h(Exact, { label: 'Message' }, JSON.stringify(e.wire, null, 2)))),
    h('section', { 'aria-label': 'Context' }, h('h2', null, 'What the voice knew at this moment'),
      !context.conn ? h('p', { className: 'kv-help' }, 'There was no connection yet.') : h(React.Fragment, null,
        h('p', { className: 'kv-help' }, `Connection ${context.conn}, ${contextSize(context).toLocaleString('en-US')} characters of text.${context.resumed ? ' The service kept the conversation of the connection before.' : ''}${provider === 'gemini' ? ' Gemini shortens its own memory in long calls and does not say what it left out.' : ''}`),
        part('Instructions', context.instructions, context.instructions && lengthOf(context.instructions.text)), part('Tools', context.tools, context.tools && String(context.tools.list.length)),
        h('ol', { className: 'kv-dbg-ctx', 'aria-label': 'Added since the start' }, context.items.map((x, i) => h('li', { key: i, className: x.n === n ? 'new' : '' }, h('b', null, x.label), h('small', null, clock(x.t * 1000), x.n === n && h('em', null, 'added now')),
          x.text.length > 400 ? h('details', null, h('summary', null, `${x.text.slice(0, 160)}… (${lengthOf(x.text)})`), h(Exact, { label: x.label }, x.text)) : h('p', null, x.text)))),
        !context.items.length && h('p', { className: 'kv-help' }, 'Nothing was added to the starting text yet.'))))
})

// The log as far as it is written; while the call runs it goes on.
function useLog(api, id) {
  const [head, setHead] = useState(null)
  const [events, setEvents] = useState([])
  const [live, setLive] = useState(false)
  const [err, setErr] = useState('')
  const next = useRef(0)
  useAgain(async (over) => {
    try {
      const fresh = []
      let x
      do { x = await api.get(address(id, next.current)); if (over()) return false; next.current = x.next; fresh.push(...x.events) } while (x.more)
      const first = fresh.find((e) => !e.kind)
      if (first) setHead(first)
      if (fresh.length) setEvents((was) => [...was, ...fresh.filter((e) => e.kind)])
      setLive(x.live); setErr('')
      return x.live
    } catch (e) { if (!over()) { setErr(gone(e) ? 'This log was deleted.' : errText(e)); setLive(false) } return !gone(e) }
  }, LIVE_MS, [api, id])
  return { head, events, live, err, setErr }
}

// The timeline and the details, side by side or one at a time.
function Reader({ log: { head, events, live }, children }) {
  const [picked, setPicked] = useState(0) // 0: the newest
  const [group, setGroup] = useState('all')
  const [tab, setTab] = useState('time')
  const known = useMemo(() => named(events), [events])
  const rows = useMemo(() => rowsOf(known, group), [known, group])
  const n = picked || (rows.length ? rows[rows.length - 1].e.n : 0)
  const pick = useCallback((x) => { setPicked(x); setTab('moment') }, [])
  return h(React.Fragment, null,
    h('div', { className: 'kv-dbg-pick' + (picked ? ' picked' : '') }, h('select', { className: 'kv-select', 'aria-label': 'Show', value: group, onChange: (e) => { setGroup(e.target.value); setPicked(0) } }, GROUPS.map(([v, text]) => h('option', { key: v, value: v }, text))),
      picked > 0 && h('button', { type: 'button', className: 'kv-b', onClick: () => { setPicked(0); setTab('time') } }, live ? 'Follow the call' : 'Go to the end'),
      h('div', { className: 'kv-dbg-tabs' }, h(Tabs, { label: 'Log', list: [['time', 'Timeline'], ['moment', 'Details']], value: tab, onChange: setTab, panel: 'kv-dbg-body' })), children),
    h('div', { id: 'kv-dbg-body', className: `kv-dbg-body ${tab}` }, h(Timeline, { rows, chosen: n, follow: !picked, onPick: pick }),
      h('div', { className: 'kv-dbg-side', role: 'group', 'aria-label': 'Details', tabIndex: 0 }, h(Moment, { events: known, n, provider: head && head.provider, onPick: pick }))))
}

// The log of the running call, on the call page. It only reads, so the call does not notice it.
export const Live = memo(function Live({ api, id, onFull, onClose }) {
  const log = useLog(api, id)
  return h('section', { className: 'kv-live', 'aria-label': 'Live log', onKeyDown: (e) => { if (e.key === 'Escape') onClose() } }, h('div', { className: 'kv-dbg' },
    log.err && h('p', { role: 'alert', className: 'kv-err' }, log.err),
    h(Reader, { log }, h('button', { type: 'button', className: 'kv-b text kv-live-full', onClick: onFull }, 'Full page'))))
})

export function Log({ api, id, go }) {
  const log = useLog(api, id)
  const { head, live, err, setErr } = log
  const remove = async () => { try { await api.del(`${apiBase}/debug/${encodeURIComponent(id)}`); go('debug') } catch (e) { if (gone(e)) go('debug'); else setErr(errText(e)) } }
  return h('div', { className: 'kv-dbg' },
    h('div', { className: 'kv-dbg-top' }, h('div', null, h('h2', { className: 'big' }, head ? callName(head) : 'Log'), head && h('p', { className: 'kv-help' }, [when(head.at), serviceName(head), head.language].filter(Boolean).join(' · '))),
      live && h('span', { className: 'kv-rec', role: 'status' }, 'Being written'), h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', onClick: () => go('debug') }, 'All logs'), h(Share, { key: id, api, id }), h(Sure, { label: 'Delete', question: 'Delete this log?', yes: 'Delete', onYes: remove }))),
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    h(Reader, { log }))
}

export const Debug = ({ api, id, go }) => (id ? h(Log, { key: id, api, id, go }) : h(Logs, { api, go }))

export const CSS = `
.kv-rec{display:inline-flex;align-items:center;gap:7px}
.kv-rec::before{content:'';flex:none;width:9px;height:9px;border-radius:50%;background:var(--danger,#c33)}
.kv-dbg-list{flex:1;min-height:0;overflow-y:auto;padding:4px 24px 24px}
.kv-dbg-in{display:grid;grid-template-columns:minmax(0,1fr);gap:14px;max-width:820px}
.kv-dbg-none{padding:12px 0;color:var(--muted,inherit)}
.kv .kv-dbg-log{display:flex;flex-wrap:wrap;align-items:center;gap:2px 14px;width:100%;padding:12px 16px;border:0;background:none;text-align:left}
.kv .kv-dbg-log:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv .kv-dbg-log:focus-visible,.kv .kv-dbg-ev:focus-visible{outline-offset:-2px}
.kv-dbg-log strong{flex:1 1 200px;min-width:0;font-weight:600;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv-dbg{flex:1;min-height:0;display:flex;flex-direction:column;gap:12px;padding:0 24px 16px}
.kv-dbg-top{flex:none;max-height:55%;overflow-y:auto;display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;padding:4px}
.kv-dbg-top>:first-child{flex:1 1 260px;min-width:0;overflow-wrap:anywhere}
.kv-dbg-top>.kv-acts{min-width:0}
.kv-dbg-share{flex:1 1 100%;order:9;display:grid;grid-template-columns:minmax(0,1fr);gap:10px;padding:12px 14px;border:1px solid var(--border,#8886);border-radius:12px}
.kv-dbg-pick{flex:none;display:flex;flex-wrap:wrap;gap:8px;padding:0 4px}
.kv-dbg-pick .kv-select{flex:0 1 260px;width:auto}
.kv-dbg-tabs{display:none}
.kv-dbg-body{flex:1;min-height:0;display:grid;grid-template-columns:minmax(260px,2fr) minmax(0,3fr);gap:16px}
.kv-dbg-time,.kv-dbg-side{min-height:0;overflow-y:auto;border:1px solid var(--border,#8886);border-radius:12px;scrollbar-width:thin}
.kv-dbg-side{padding:14px 16px}
.kv-dbg-time>.kv-dbg-none{padding:14px 16px}
.kv .kv-dbg-ev{display:grid;grid-template-columns:52px minmax(0,1fr);gap:8px;width:100%;padding:8px 12px;border:0;border-left:3px solid transparent;background:none;text-align:left}
.kv-dbg-ev+.kv-dbg-ev{border-top:1px solid var(--border,#8886)}
.kv .kv-dbg-ev:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv .kv-dbg-ev[aria-current]{background:var(--bg-hover,rgba(128,128,128,.2));border-left-color:var(--accent,#4a7dff)}
.kv-dbg-ev.trouble b::before{content:'! ';color:var(--danger-text,inherit)}
.kv-dbg-t{font-size:12px;color:var(--muted,inherit);font-variant-numeric:tabular-nums}
.kv-dbg-ev[aria-current] .kv-dbg-t,.kv-dbg-ev[aria-current] small,.kv-dbg-ev:hover .kv-dbg-t,.kv-dbg-ev:hover small{color:var(--text,inherit)}
.kv-dbg-what{min-width:0}
.kv-dbg-what b{display:block;font-weight:500;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv-dbg-what small{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.kv-dbg-moment,.kv-dbg-moment>section{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
.kv-dbg-moment{gap:22px}
.kv-dbg-moment .kv-b{white-space:normal;text-align:left;overflow-wrap:anywhere}
.kv-dbg pre{max-height:360px;margin:6px 0 0;padding:10px 12px;overflow:auto;border:1px solid var(--border,#8886);border-radius:8px;background:var(--bg-elevated,transparent);color:var(--text,inherit);font:12px/18px ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
.kv-dbg summary{cursor:pointer;overflow-wrap:anywhere}
.kv .kv-dbg-ctx{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}
.kv-dbg-ctx li{min-width:0;padding-left:10px;border-left:3px solid var(--border,#8886)}
.kv-dbg-ctx li.new,.kv-dbg details.new{border-left:3px solid var(--accent,#4a7dff);padding-left:10px}
.kv-dbg-ctx b{margin-right:8px;font-weight:600;color:var(--text-strong,inherit)}
.kv-dbg-ctx p{overflow-wrap:anywhere;white-space:pre-wrap}
.kv-dbg em{margin-left:8px;font-size:12px;font-style:normal;font-weight:600;color:var(--text-strong,inherit)}
.kv-live{min-width:0;min-height:0;display:flex;flex-direction:column;border:1px solid var(--border,#8886);border-radius:16px;background:var(--card,transparent);container:kv / inline-size}
.kv-live>.kv-dbg{padding:12px}
.kv-live .kv-dbg-pick{align-items:center}
.kv .kv-live-full{margin-left:auto}
.kv-body.logging{grid-template-rows:minmax(110px,2fr) minmax(0,3fr);row-gap:16px}
.kv-body.logging>.kv-pane{grid-column:1;grid-row:1 / -1}
.kv-body.logging>.kv-live{grid-column:2 / -1;grid-row:2}
.kv-in>.kv-live{flex:1 1 0;min-height:250px;margin:6px 12px 10px}
@container kv (max-width:759.98px){
.kv-dbg-list{padding:4px 12px 20px}
.kv-dbg{gap:8px;padding:0 12px 12px}
.kv-dbg-tabs{display:block;flex:1 1 180px}
.kv-dbg-tabs .kv-seg{display:grid;grid-template-columns:1fr 1fr}
.kv-dbg-tabs .kv-seg button{min-height:38px}
.kv-dbg-pick .kv-select{flex:1 1 150px}
.kv-dbg-body{grid-template-columns:minmax(0,1fr)}
.kv-dbg-body.time>.kv-dbg-side,.kv-dbg-body.moment>.kv-dbg-time{display:none}
.kv-live .kv-dbg-pick .kv-select{flex:1 1 90px;min-width:0}
.kv-live .kv-dbg-pick.picked .kv-select{display:none}
.kv-live .kv-dbg-tabs{flex:2 1 170px}
}
@container kv (max-width:399.98px){.kv-live>.kv-dbg{padding:8px}.kv-live .kv-live-full{display:none}}
`
