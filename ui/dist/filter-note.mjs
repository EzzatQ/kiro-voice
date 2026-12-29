// What the voice filter has to say during a call: that it is not ready, that it cannot run, or that it held something back.
import React from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.28'

const h = React.createElement

// { title, text, button, act, alert }, or null.
export function filterSays(v) {
  const f = v.filter
  if (!f || v.noMic || v.muted || v.paused) return null
  if (f.state === 'loading') return { title: 'Your voice filter is loading', text: 'The microphone opens by itself when it is ready.' }
  if (f.state === 'failed') return { title: 'Your voice filter did not start', text: `The microphone stays closed, so that nobody else is heard. ${f.why || ''}`.trim(), button: 'Talk without it in this call', act: store.talkWithoutFilter, alert: true }
  if (f.state === 'off') return { title: 'Voice filter off in this call', text: 'Anybody near the microphone is heard.' }
  if (v.missed) return { title: 'Held back', text: `${v.missed.seconds} seconds that did not sound like you.`, button: 'That was me', act: store.wasMe }
  return null
}

export function FilterNote({ v }) {
  const says = filterSays(v)
  return says && h('div', { className: 'kv-filter' + (says.alert ? ' alert' : ''), role: says.alert ? 'alert' : 'status' },
    h('p', null, h('strong', null, says.title), ' ', says.text),
    says.button && h('button', { type: 'button', className: 'kv-b', onClick: says.act }, says.button))
}

export const CSS = `
.kv-filter{flex:none;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 12px;margin:0 16px 10px;padding:8px 8px 8px 14px;border:1px solid var(--border-strong,#888);border-radius:12px;background:var(--bg-elevated,transparent);font-size:13px;line-height:18px;overflow-wrap:anywhere}
.kv-filter.alert{border-color:var(--warn,#a80)}
.kv-filter p{flex:1 1 200px;min-width:0}
`
