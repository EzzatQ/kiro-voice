// What waits for the owner's approval, at the foot of the conversation: what is asked in full, where it comes from, and the owner's own answer.
// Nothing but a press of these buttons answers one. The text of a request is untrusted: it is only ever rendered as React text, and all of it.
import React, { useEffect, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.19'
import { shown, parts } from './request.mjs?v=0.1.0+dev.20261229.19'
import { Chevron, Icon, useSteady } from './parts.mjs?v=0.1.0+dev.20261229.19'
import { ago, since } from './board.mjs?v=0.1.0+dev.20261229.19'

const h = React.createElement
const DONE_MS = 6000
const keyOf = (item) => `${item.id}@${item.asks ? item.asks.mark : ''}`

function Request({ asks }) {
  const all = parts(asks.input)
  const lines = all.reduce((n, [, text]) => n + text.split('\n').length, 0)
  return h('div', { className: 'kv-appr-what', tabIndex: 0, role: 'group', 'aria-label': 'The whole request' },
    h('p', { className: 'kv-appr-tool' }, h('strong', null, shown(asks.tool) || 'A tool'), asks.kind && h('small', null, shown(asks.kind)), lines > 8 && h('small', null, h('b', null, `${lines} lines`), ', scroll to read all')),
    all.map(([name, text], i) => h('div', { key: i }, name && h('small', null, shown(name)), h('pre', null, shown(text)))))
}

function Body({ item, busy, err, onAnswer, navigate, onDismiss }) {
  const { asks } = item
  const steady = useSteady(busy)
  const can = !!asks && asks.here
  const press = (allow) => (e) => { if (steady && !busy && e.nativeEvent.isTrusted) onAnswer(allow) }
  return h('div', { className: 'kv-appr-body' },
    h('div', { className: 'kv-appr-read' },
      asks && (asks.tool || asks.input) ? h(Request, { asks }) : h('p', null, 'What it wants to do can only be read in its chat.'),
      h('dl', null, h('dt', null, 'From'), h('dd', null, item.by ? `Your Bot${item.by === 'Bot' ? '' : ' ' + item.by}` : item.task ? 'A session that Kiro Voice follows' : 'A session of yours', since(item.at) ? `, asked ${since(item.at)}` : ''),
        asks && asks.purpose && [h('dt', { key: 'a' }, 'Why'), h('dd', { key: 'b' }, shown(asks.purpose))],
        item.text && [h('dt', { key: 'c' }, 'It said last'), h('dd', { key: 'd' }, item.text)])),
    err && h('div', { role: 'alert', className: 'kv-err' }, err),
    h('small', { className: 'kv-appr-note' }, can ? 'Allows this one time. The next request asks again.' : 'This one can only be answered in its own chat.'),
    h('div', { className: 'kv-acts' },
      can && h('button', { type: 'button', className: 'kv-b main', disabled: !steady || busy, 'aria-label': `Allow once: ${item.title}`, onClick: press(true) }, h(Icon, { name: 'check' }), 'Allow once'),
      can && h('button', { type: 'button', className: 'kv-b', disabled: !steady || busy, 'aria-label': `Reject: ${item.title}`, onClick: press(false) }, 'Reject'),
      item.open && navigate && h('button', { type: 'button', className: 'kv-b' + (can ? ' text' : ' main'), 'aria-label': `${can ? 'Open' : 'Open to approve'}: ${item.title}`, onClick: () => navigate(item.open) }, can ? 'Open' : 'Open to approve'),
      busy && h('small', { role: 'status' }, 'Sending'),
      h('button', { type: 'button', className: 'kv-it-x', 'aria-label': `Dismiss ${item.title}`, title: 'Dismiss', onClick: onDismiss }, h(Icon, { name: 'cross' }))))
}

// `open`: the id of the one shown in full.
export function Approvals({ items, open, onOpen, api, navigate, away, onSent }) {
  const [busy, setBusy] = useState('')
  const [errs, setErrs] = useState({}) // by item: a request that changed still says so on the new one
  const [done, setDone] = useState([])
  const timers = useRef([])
  useEffect(() => () => timers.current.forEach(clearTimeout), [])
  // Just answered, a task can say for a moment longer that it waits, without a request.
  const list = items.filter((x) => !done.some((d) => d.key === keyOf(x) || (d.id === x.id && !x.asks)))
  if (!list.length && !done.length) return null
  const answer = async (item, allow) => {
    const key = keyOf(item)
    setBusy(key); setErrs({})
    const wrong = await store.approve(api, item, allow)
    setBusy('')
    if (wrong) setErrs({ [item.id]: wrong })
    else {
      setDone((all) => [...all, { key, id: item.id, says: allow ? 'Allowed' : 'Rejected', title: item.title }])
      timers.current.push(setTimeout(() => setDone((all) => all.filter((d) => d.key !== key)), DONE_MS))
    }
    onSent()
  }
  return h('section', { className: 'kv-apprs' + (list.some((x) => x.id === open) ? ' open' : ''), 'aria-label': 'Approvals' },
    done.map((d) => h('div', { key: d.key, className: 'kv-appr-done', role: 'status' }, h(Icon, { name: d.says === 'Allowed' ? 'check' : 'cross' }), h('span', null, h('b', null, d.says), ' ', d.title))),
    list.map((x) => {
      const on = x.id === open
      const first = x.asks ? [x.asks.tool, parts(x.asks.input).map((p) => p[1]).join(' ')].filter(Boolean).join(': ') : ''
      return h('div', { key: x.id, className: 'kv-appr' + (on ? ' on' : '') },
        h('button', { type: 'button', className: 'kv-appr-top', 'aria-expanded': on, onClick: () => onOpen(on ? '' : x.id) }, h('span', { className: 'kv-mk wait', 'aria-hidden': 'true' }, h(Icon, { name: 'key' })),
          h('span', { className: 'kv-appr-t' }, h('strong', { title: x.title }, h('span', { className: 'kv-sr' }, 'Approval: '), x.title), !on && h('span', null, shown(first || x.text || 'Wants to run a tool.').replace(/\s+/g, ' ').slice(0, 200))),
          h('small', null, ago(x.at)), h('em', null, on ? 'Close' : 'Look'), h(Chevron)),
        on && h(Body, { key: keyOf(x), item: x, busy: busy === keyOf(x), err: errs[x.id] || away.errs[x.fold], navigate, onAnswer: (allow) => answer(x, allow), onDismiss: () => away.put(x) }),
        !on && errs[x.id] && h('div', { role: 'alert', className: 'kv-err' }, errs[x.id]))
    }))
}

export const CSS = `
.kv-apprs{flex:0 1 auto;min-height:0;display:flex;flex-direction:column;gap:6px;margin:4px 12px 8px;max-height:min(40%,240px);overflow-y:auto;scrollbar-width:thin}
.kv-apprs.open{max-height:none;overflow:hidden}
.kv-appr{flex:none;border:1px solid var(--warn,#a80);border-radius:12px;background:var(--bg-elevated,transparent)}
.kv-apprs.open .kv-appr:not(.on){display:none}
.kv-appr.on{flex:0 1 auto;min-height:0;display:flex;flex-direction:column;overflow-y:auto;scrollbar-width:thin}
.kv .kv-appr-top{flex:none;width:100%;display:flex;align-items:center;gap:10px;min-height:48px;padding:8px 12px;border:0;border-radius:11px;background:none;text-align:left;color:inherit;font:inherit;cursor:pointer}
.kv .kv-appr-top:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-appr-top:focus-visible,.kv-appr-what:focus-visible{outline-offset:-3px!important}
.kv-appr-t{flex:1;min-width:0;display:grid;font-size:14px;line-height:20px}
.kv-appr-t>*{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-appr.on .kv-appr-t strong{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;white-space:normal;overflow-wrap:anywhere}
.kv-appr-t strong{font-weight:600;color:var(--text-strong,inherit)}
.kv-appr-t>span{font-size:13px;color:var(--muted,inherit)}
.kv-appr-top small{flex:none}
.kv-appr-top em{flex:none;font-size:13px;font-style:normal;font-weight:600;color:var(--text-strong,inherit)}
.kv-appr-body{flex:0 1 auto;min-height:0;display:flex;flex-direction:column;gap:8px;padding:0 14px 12px}
.kv-appr-body>*{flex:none}
.kv-appr-body>.kv-appr-read{flex:0 1 auto;height:auto;min-height:84px;display:flex;flex-direction:column;gap:10px;overflow-y:auto;scrollbar-width:thin}
.kv-appr-read dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:3px 12px;margin:0;font-size:13px;line-height:19px}
.kv-appr-read dt{color:var(--muted,inherit)}
.kv-appr-read dd{margin:0;overflow-wrap:anywhere;color:var(--text,inherit);white-space:pre-wrap}
.kv-appr-what{display:grid;grid-template-columns:minmax(0,1fr);gap:8px;padding:10px 12px;border-radius:8px;background:var(--bg-hover,rgba(128,128,128,.2))}
.kv .kv-appr-what pre{margin:0;font:13px/20px ui-monospace,monospace;color:var(--text-strong,inherit);white-space:pre-wrap;overflow-wrap:anywhere}
.kv-appr-tool{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 8px;overflow-wrap:anywhere}
.kv-appr-done{flex:none;display:flex;align-items:center;gap:8px;min-height:36px;padding:4px 14px;font-size:14px;overflow-wrap:anywhere}
.kv-appr-done .kv-ic{width:16px;height:16px}
/* The open request comes before the conversation, and in a small window before all that the call can do without for a moment. */
.asks .kv-in{min-height:0}
.asks:is(.low,.phone) :is(.kv-between,.kv-foot>[role=group],.kv-clear){display:none}
.asks.low>.kv-pane>.kv-topic{display:none}
.low .kv-appr-body{gap:6px;padding-bottom:8px}
@media (max-height:760px){.kv-appr-note,.asks.phone>.kv-pane>.kv-topic{display:none}}
.kv .kv-appr .kv-acts>.kv-it-x{margin-left:auto}
.phone .kv-appr .kv-acts{gap:4px}
.kv .phone .kv-appr .kv-acts .kv-b{padding-left:10px;padding-right:10px}
`
