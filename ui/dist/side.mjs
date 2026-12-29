// What stands beside the conversation, and when it opens: a card from the voice or one item in full, then Needs you and what is worked on.
// The page starts with the conversation alone. The owner opens the rest, or it opens by itself for something new.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { Icon } from './parts.mjs?v=0.1.0+dev.20261229.28'
import { SEEN, SHUT, cardId, follow } from './follow.mjs?v=0.1.0+dev.20261229.28'
import { Focus, heldOf } from './board.mjs?v=0.1.0+dev.20261229.28'

const h = React.createElement

// -- when it opens ------------------------------------------------------------------------------------------------
let state = SHUT
const heard = new Set()
const set = (next) => { if (next !== state) { state = next; heard.forEach((f) => f()) } }
const subscribe = (f) => { heard.add(f); return () => heard.delete(f) }
export const sideState = () => state
export const useSideState = () => useSyncExternalStore(subscribe, sideState, sideState)
export const openSide = (sel = '') => set({ ...state, sel, open: true, by: [...state.by.filter((x) => x !== 'owner'), 'owner'] })
export const closeSide = () => set({ ...state, open: false, by: [], sel: '', drawer: false })
export const takeOff = (id) => set({ ...state, off: [...state.off, id].slice(-SEEN) })
export const showAgain = (id) => set({ ...state, off: state.off.filter((x) => x !== id) })
export const cardsOf = (v, side = state) => v.cards.filter((c) => !side.off.includes(c.id))
export const setDrawer = (drawer) => set({ ...state, drawer })
// The owner looks at something: from here on it does not close by itself.
export const pick = (id) => set({ ...state, open: true, by: [...state.by.filter((x) => x !== 'owner'), 'owner'], sel: state.sel === id ? '' : id })

// Someone who types or reads back is not interrupted.
function isBusy() {
  const at = document.activeElement
  if (at && at.closest && at.closest('.kv') && at.matches('input:not([type=file]),textarea') && at.value) return true
  const log = document.querySelector('.kv-log')
  return !!log && log.scrollHeight - log.scrollTop - log.clientHeight >= 40
}
export function useSide(v, items, gone, here) {
  const s = useSideState()
  useEffect(() => { // after every drawing: cheap, and nothing is missed
    if (!v.loaded) return
    const was = state
    set(follow(state, { asks: items.filter((x) => x.kind === 'question' && !x.chose && here(x)), here: [...items, ...gone], cards: cardsOf(v), busy: isBusy(), sessions: v.sessions.length > 0 }))
    if (was.open && !state.open && document.activeElement && document.activeElement.closest('.kv-beside,.kv-sheet')) requestAnimationFrame(toButton)
  })
  return s
}
// The button that opens the side: where the focus goes when the side is gone.
function toButton() { const b = [...document.querySelectorAll('.kv-side-key,.kv-pull')].find((el) => el.offsetParent); if (b) b.focus() }

// -- what is on the screen ----------------------------------------------------------------------------------------
// A widget is made for its own chat. Here its title stands, and its code only for who wants it.
const WIDGET = /<mcwidget\b([^>]*)>([\s\S]*?)(?:<\/mcwidget>|$)/g
export function pieces(text) {
  const out = []
  let from = 0
  for (const m of text.matchAll(WIDGET)) {
    if (text.slice(from, m.index).trim()) out.push({ text: text.slice(from, m.index).trim() })
    out.push({ widget: (/\btitle="([^"]*)"/.exec(m[1]) || [])[1] || 'Widget', text: m[2].trim() })
    from = m.index + m[0].length
  }
  if (text.slice(from).trim() || !out.length) out.push({ text: from ? text.slice(from).trim() : text })
  return out
}
const Piece = ({ widget, text }) => (widget === undefined ? h('div', null, text) : h('div', { className: 'kv-widget' }, h('strong', null, widget), h('small', null, 'A widget. It works in the chat it was made in.'), h('details', null, h('summary', null, 'Code'), h('pre', null, text))))


function Card({ card, onOff }) {
  const [note, setNote] = useState('')
  const copy = async () => { try { await navigator.clipboard.writeText(card.text); setNote('Copied') } catch (_) { setNote('Copying is blocked here. Select the text instead.') } }
  return h(React.Fragment, null, h('h3', { className: 'kv-sr' }, card.title),
    card.kind === 'link' ? h('div', { className: 'kv-stage-text' }, h('a', { href: card.text, target: '_blank', rel: 'noopener noreferrer' }, card.text))
      : h(card.kind === 'code' ? 'pre' : 'div', { className: 'kv-stage-text', tabIndex: 0, role: 'group', 'aria-label': card.title }, card.kind === 'code' ? card.text : pieces(card.text).map((x, i) => h(Piece, { key: i, ...x }))),
    h('div', { className: 'kv-stage-acts' }, h('button', { type: 'button', className: 'kv-b', onClick: copy }, 'Copy'), h('button', { type: 'button', className: 'kv-b text', onClick: onOff }, 'Take it off'), h('small', { role: 'status' }, note)))
}

// The cards of the voice and the item the owner opened, one at a time. Without either: the question that comes next.
export function Stage({ v, items: all, sel, api, navigate, onSent, away, since }) {
  const [id, setId] = useState('')
  const items = all.filter((x) => x.kind !== 'approval') // these stand at the foot of the conversation
  const cards = cardsOf(v)
  const newest = cards.length ? cards[0].id : ''
  useEffect(() => { setId('') }, [newest, sel])
  const picked = items.find((x) => x.id === sel)
  const tabs = [...cards.map((c) => ({ id: cardId(c), title: c.title, card: c })), ...(picked ? [{ id: picked.id, title: picked.title, item: picked }] : [])]
  const at = tabs.find((x) => x.id === id) || tabs.find((x) => x.id === sel) || tabs[0]
  const next = v.about ? null : items.find((x) => heldOf(v, x).next)
  const item = at ? at.item : items.find((x) => x.task && x.task === v.about) || next || items.find((x) => !x.isNew) || items[0]
  const focus = item && h(Focus, { key: item.id, item, held: heldOf(v, item), next: item === next, live: !!v.about && v.about === item.task, api, navigate, onSent, onDismiss: () => away.put(item), err: away.errs[item.fold] })
  const lost = v.cards.filter((c) => !cards.includes(c))
  const back = lost.length > 0 && h('div', { className: 'kv-stage-back' }, lost.map((c) => h('button', { key: c.id, type: 'button', className: 'kv-b text', onClick: () => showAgain(c.id) }, `Show ${c.title}`)))
  if (!focus && !at && !since && !back) return null
  return h('section', { className: 'kv-stage' + (cards.length ? '' : ' fit'), 'aria-label': 'On your screen' },
    cards.length > 0 && tabs.length > 1 ? h('div', { className: 'kv-stage-tabs', role: 'group', 'aria-label': 'On your screen' }, tabs.map((x) => h('button', { key: x.id, type: 'button', 'aria-pressed': x === at, title: x.title, onClick: () => setId(x.id) }, h(Icon, { name: x.card ? 'page' : 'talk' }), h('span', null, x.title))))
      : at && at.card && h('div', { className: 'kv-stage-name', 'aria-hidden': 'true' }, h(Icon, { name: 'page' }), at.title),
    at && at.card ? h(Card, { key: at.id, card: at.card, onOff: () => { setId(''); takeOff(at.card.id) } }) : focus, back, !at && since)
}

// Find and History, over what is beside the conversation and never over the conversation.
export function Drawer({ children }) {
  const box = useRef(null)
  useEffect(() => { box.current.querySelector('input').focus(); return () => { const b = document.querySelector('.kv-drawer-key'); if (b) b.focus() } }, [])
  return h('aside', { ref: box, className: 'kv-drawer', 'aria-label': 'Sessions', onKeyDown: (e) => { if (e.key === 'Escape') setDrawer(false) } },
    h('div', { className: 'kv-sec' }, h('h2', { className: 'big' }, 'Sessions'), h('button', { type: 'button', className: 'kv-it-x', 'aria-label': 'Close', title: 'Close', onClick: () => setDrawer(false) }, h(Icon, { name: 'cross' }))), children)
}

export const CSS = `
.kv-beside{position:relative;min-width:0;min-height:0;display:flex}
.kv-right{position:relative;flex:1;min-width:0;min-height:0;display:flex;flex-direction:column;gap:14px}
.kv-stage{flex:1 1 0;min-height:160px;display:flex;flex-direction:column;border:1px solid var(--border,#8886);border-radius:16px;background:var(--card,transparent);overflow:hidden}
.kv-stage.fit{flex:0 1 auto;min-height:0;max-height:62%}
.low .kv-stage.fit{flex:1 1 0;max-height:none}
.kv-stage>.kv-focus{flex:0 1 auto;min-height:0}
.low .kv-focus{gap:8px;padding:12px 18px}
.kv-stage-tabs,.kv-stage-name{flex:none;display:flex;gap:4px;padding:8px;border-bottom:1px solid var(--border,#8886);overflow-x:auto;scrollbar-width:none}
.kv-stage-name{gap:6px;padding:12px 18px;font-size:13px;font-weight:600;color:var(--text-strong,inherit);overflow-wrap:anywhere}
.kv-stage-name .kv-ic,.kv-stage-tabs .kv-ic{width:16px;height:16px}
.kv .kv-stage-tabs button{display:inline-flex;align-items:center;gap:6px;flex:0 1 auto;min-width:72px;max-width:280px;min-height:32px;padding:4px 10px;border:0;border-radius:8px;background:none;font-size:13px;color:var(--muted,inherit)}
.kv-stage-tabs button span{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv .kv-stage-tabs [aria-pressed=true]{flex-shrink:0;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit);font-weight:600}
.kv-stage-tabs :focus-visible{outline-offset:-2px}
.kv-stage-text{flex:1 1 auto;min-height:0;margin:0;overflow-y:auto;padding:16px 20px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:15px;line-height:23px;scrollbar-width:thin}
.kv-stage-text>div{max-width:80ch}
.kv-stage-text a{color:var(--accent-ink,inherit)}
.kv-stage-text:focus-visible,.kv-focus:focus-visible,.kv-since:focus-visible{outline-offset:-3px!important}
.kv .kv-stage pre{font:13px/20px ui-monospace,monospace}
.kv-stage-acts,.kv-stage-back{flex:none;display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:8px 12px 12px 18px}
.kv-stage-back{padding:4px 12px 8px}
.kv-widget{display:grid;gap:2px;margin:8px 0;padding:8px 12px;border:1px solid var(--border-strong,var(--border,#888));border-radius:8px}
.kv-widget summary{cursor:pointer}
.kv .kv-widget pre{max-width:100%;margin:4px 0 0;white-space:pre-wrap}
.kv-since{flex:1 9999 auto;min-height:0;overflow-y:auto;padding:8px 16px 12px;scrollbar-width:thin}
.kv-focus+.kv-since{border-top:1px solid var(--border,#8886)}
.kv-under{flex:1 1 0;min-height:0;display:flex;flex-direction:column;gap:20px;overflow-y:auto;padding:3px;margin:-3px;scrollbar-width:thin}
.kv-under>*{flex:none}
.kv-stage:not(.fit)+.kv-under{flex:0 1 auto;max-height:46%}
.kv-slim{flex:none;display:flex}
.kv .kv-slim .kv-b{flex:1;min-width:0;justify-content:flex-start;gap:10px;min-height:44px;padding:0 14px;border:1px solid var(--border,#8886);border-radius:12px;background:var(--card,transparent)}
.kv-slim span{flex:1;min-width:0;text-align:left;color:var(--muted,inherit);overflow:hidden;text-overflow:ellipsis}
.kv-slim b{font-weight:600;color:var(--text-strong,inherit)}
.kv-under.over{position:absolute;left:0;right:0;bottom:56px;max-height:calc(100% - 56px);margin:0;padding:12px;border:1px solid var(--border-strong,#888);border-radius:16px;background:var(--bg-elevated,Canvas);box-shadow:0 12px 40px rgba(0,0,0,.5);z-index:5}
.kv-right>.kv-live{flex:1.2 1 0;min-height:0}
.kv-drawer{position:absolute;inset:0 0 0 auto;z-index:10;width:min(100%,420px);display:flex;flex-direction:column;padding:14px 16px;border:1px solid var(--border-strong,#888);border-radius:16px;background:var(--bg-elevated,Canvas);box-shadow:-16px 0 48px rgba(0,0,0,.4)}
.kv-drawer>.kv-side{flex:1}
.kv .kv-side-key .dot,.kv-pull.waits b::before{content:'';display:inline-block;flex:none;width:8px;height:8px;border-radius:50%;background:var(--warn,#a80)}
.kv-pull.waits b::before{margin-right:8px;vertical-align:1px}
/* On a phone it stands between the conversation and the keys. */
.kv .kv-pull{flex:none;display:flex;align-items:center;gap:10px;min-height:44px;margin:4px 14px 8px;padding:0 14px;border:1px solid var(--border-strong,#888);border-radius:12px;background:var(--bg-elevated,transparent);text-align:left}
.kv-pull b{flex:none;font-weight:600;color:var(--text-strong,inherit)}
.kv-pull span{flex:1;min-width:0;color:var(--muted,inherit);font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-pull em{font-style:normal;font-size:13px;font-weight:600}
.kv-sheet{flex:0 1 auto;min-height:0;max-height:300px;display:flex;flex-direction:column;margin:0 14px 4px}
.kv-sheet .kv-stage{flex:0 1 auto;min-height:0;max-height:none;border-color:var(--accent-ink,#8238f7)}
.kv-sheet .kv-focus{gap:8px;padding:12px 14px}
.kv-sheet .kv-stage-text{padding:12px 14px}
.kv-sheet.full{flex:1 1 0;max-height:none;gap:20px;margin:26px 14px 4px;overflow-y:auto;scrollbar-width:thin}
.kv-topic+.kv-sheet.full{margin-top:12px}
.kv-sheet.full>*{flex:none}
.kv-sheet.full .kv-stage:not(.fit){max-height:300px}
.kv-sheet.full .kv-stage{border-color:var(--border,#8886)}
.phone .kv-in{min-height:96px}
@container kv (max-width:759.98px){.kv .kv-b.kv-side-key,.kv .kv-b.kv-drawer-key{display:none}}
`
