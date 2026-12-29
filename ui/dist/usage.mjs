// Minutes, tokens and what they roughly cost, per model. Only documented prices count: a part without one is named, never guessed.
import React, { useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.33'
import { errText } from './parts.mjs?v=0.1.0+dev.20261229.33'

const h = React.createElement
const MODELS = {
  'nova/amazon.nova-2-5-sonic': 'Amazon Nova 2.5 Sonic', 'gemini/gemini-4-live': 'Gemini 4 Live', 'grok/grok-voice-3.0': 'Grok Voice 3.0', 'openai/gpt-realtime-2.1': 'OpenAI GPT Realtime 2.1',
  'gemini/gemini-3.5-flash-lite': 'Gemini 3.5 Flash-Lite, prompt cleanup', 'grok/grok-4.20-0309-non-reasoning': 'Grok 4.20, prompt cleanup', 'openai/gpt-4o-mini': 'GPT-4o mini, prompt cleanup (old)',
  'anthropic/claude-haiku-5-5': 'Claude Haiku 5.5, prompt cleanup', legacy: 'Before models were counted separately',
}
const BY_MINUTE = 'grok/grok-voice-3.0'
const VENDOR = { nova: 'AWS', gemini: 'Google', grok: 'xAI', openai: 'OpenAI', anthropic: 'Anthropic' }
const PERIODS = [['today', 'Today'], ['month', 'This month'], ['total', 'Total']]

export const modelName = (id) => (Object.hasOwn(MODELS, id) ? MODELS[id] : id)
export const money = (usd) => '$' + usd.toFixed(usd < 1 ? 4 : 2)
export function costText(cost) {
  const unknown = (cost && cost.unknown) || []
  if (!cost || typeof cost.usd !== 'number') return 'price unknown' + (unknown.length ? ` for ${unknown.join(', ')}` : '')
  return `about ${money(cost.usd)}` + (unknown.length ? `, price unknown for ${unknown.join(', ')}` : '')
}
export const tokenSum = (part) => Object.values(part || {}).reduce((s, n) => s + (Number(n) || 0), 0)
const count = (n) => Math.round(n).toLocaleString('en-US')

function links(before, urls) {
  const list = Object.entries(urls || {}).filter(([, url]) => /^https:\/\//.test(url))
  return list.length > 0 && h('span', null, before, list.map(([p, url], i) => h('span', { key: p }, i ? ', ' : ' ', h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, VENDOR[p] || p))), '.')
}

function Table({ models }) {
  return h('div', { className: 'kv-usage-scroll', tabIndex: 0, role: 'region', 'aria-label': 'Usage per model' }, h('table', null,
    h('thead', null, h('tr', null, ['Model', 'Minutes', 'Tokens in', 'Tokens out', 'Thinking', 'Estimated cost'].map((t) => h('th', { key: t, scope: 'col' }, t)))),
    Object.entries(models).map(([id, use]) => h('tbody', { key: id },
      h('tr', null, h('th', { colSpan: 6, scope: 'rowgroup' }, modelName(id), id === BY_MINUTE && h('small', null, ' billed by the minute'))),
      PERIODS.filter(([p]) => use[p]).map(([p, name]) => {
        const { minutes, tokens, cost } = use[p]
        const cell = (n) => h('td', null, tokens ? count(n()) : '–')
        return h('tr', { key: p }, h('th', { scope: 'row' }, name), h('td', null, (Number(minutes) || 0).toFixed(1)),
          cell(() => tokenSum(tokens.input)), cell(() => tokenSum(tokens.output)), cell(() => Number(tokens.thoughts) || 0), h('td', null, costText(cost)))
      })))))
}

export function Usage({ api }) {
  const [u, setU] = useState(null)
  const [err, setErr] = useState('')
  const load = () => { setErr(''); api.get(`${apiBase}/usage`).then(setU).catch((e) => setErr(errText(e))) }
  const any = u && Object.keys(u.models || {}).length > 0
  return h('details', { className: 'kv-usage', onToggle: (e) => { if (e.currentTarget.open) load() } }, h('summary', null, 'Usage and estimated cost'),
    h('div', { className: 'kv-usage-in' },
      err ? h('div', { role: 'alert' }, h('p', { className: 'kv-err' }, err), h('button', { type: 'button', className: 'kv-b', onClick: load }, 'Try again'))
        : !u ? h('p', { role: 'status' }, 'Loading')
          : h(React.Fragment, null,
            u.pricesStale && h('div', { className: 'kv-note warn' }, h('p', null, `The prices are older than ${u.staleAfterDays} days${u.pricesChecked ? ` (checked ${u.pricesChecked})` : ''}. `, links('See the current prices:', u.sources))),
            any ? h(Table, { models: u.models }) : h('p', null, 'No calls yet.'),
            u.geminiTier === 'free' && h('p', { className: 'kv-help' }, 'Your Gemini key is on the free tier, so Google does not bill these calls. The estimate shows what a paid key would cost.'),
            u.tooltip && h('p', { className: 'kv-help' }, u.tooltip),
            h('p', { className: 'kv-help' }, `Costs are estimates${!u.pricesStale && u.pricesChecked ? ` with prices checked ${u.pricesChecked}` : ''}. `, links('What you really pay:', u.vendorUsagePages)))))
}

export const CSS = `
.kv-usage summary{font-weight:500;cursor:pointer;color:var(--text-strong,inherit)}
.kv-usage-in{display:grid;grid-template-columns:minmax(0,1fr);gap:12px;margin-top:12px}
.kv-usage-scroll{overflow-x:auto;scrollbar-width:thin}
.kv-usage table{width:100%;border-collapse:collapse;font-size:13px;line-height:18px;font-variant-numeric:tabular-nums}
.kv-usage th,.kv-usage td{padding:5px 12px 5px 0;text-align:right;vertical-align:top;font-weight:400;white-space:nowrap}
.kv-usage td:last-child{padding-right:0;white-space:normal;min-width:120px}
.kv-usage th:first-child{text-align:left}
.kv-usage thead th{color:var(--muted,inherit);font-size:12px}
.kv-usage tbody th[scope=rowgroup]{padding-top:10px;border-top:1px solid var(--border,#8886);font-weight:600;color:var(--text-strong,inherit);white-space:normal}
.kv-usage a{color:inherit;text-decoration:underline}
`
