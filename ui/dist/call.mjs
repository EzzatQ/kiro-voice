// The call page: one voice on the left, what needs the owner next to it, and every session and Bot one search away.
// State lives in store.mjs, so leaving this page does not end the call.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.28'
import { Approvals, CSS as APPROVAL } from './approval.mjs?v=0.1.0+dev.20261229.28'
import { ConfirmCard } from './session-panel.mjs?v=0.1.0+dev.20261229.28'
import { CSS as FILTER, FilterNote } from './filter-note.mjs?v=0.1.0+dev.20261229.28'
import { heardAloud } from './gate.mjs?v=0.1.0+dev.20261229.28'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.28'
import { Back, Band, CallBand, Chevron, MoveOn, TalkingTo, TopicLine, isHere, Icon, Keys, LS_MIC, Menu, Transcript, errText, inCall, nameOf, read, useBeforePaint, useCaptions } from './parts.mjs?v=0.1.0+dev.20261229.28'
import { Answer, Needs, Side, Since, Undo, WorkLine, Working, useDismiss, waiting, workOf } from './board.mjs?v=0.1.0+dev.20261229.28'
import { CSS as BESIDE, Drawer, Stage, cardsOf, closeSide, openSide, pick, useSide } from './side.mjs?v=0.1.0+dev.20261229.28'
import { Trouble, trouble } from './trouble.mjs?v=0.1.0+dev.20261229.28'

const h = React.createElement
const POLL_MS = 5000
const DAY = 86400
const LOW = 0.8 // of the daily limit: from here on the page says how much is left

// `@` offers tasks, Bots and sessions. The name goes into the text as typed, so the voice reads it like any other word.
export function mentions(text, caret, v) {
  const m = /(^|\s)@([\w -]{0,30})$/.exec(text.slice(0, caret))
  if (!m) return null
  const q = m[2].toLowerCase()
  const all = [...v.bots.map((b) => ({ key: 'b' + b.id, label: b.name, hint: 'Bot' })),
    ...v.tasks.map((t) => ({ key: t.id, label: t.title, hint: 'Task' })),
    ...v.sessions.map((s) => ({ key: s.key, label: s.title, hint: 'Session' }))]
  const items = all.filter((x) => x.label.toLowerCase().startsWith(q)).slice(0, 6)
  return items.length ? { from: caret - m[2].length, items } : null
}

const DRAFT = 'call'
const MAX_ROWS = 5
function TextBox({ api, v, listed }) {
  const active = !v.starting && v.status !== 'reconnecting'
  const [text, setValue] = useState(() => store.drafts.get(DRAFT) || '')
  const setText = (t) => { store.drafts.set(DRAFT, t); setValue(t) }
  const [caret, setCaret] = useState(0)
  const [pick, setPick] = useState(0)
  const [note, setNote] = useState('')
  const box = useRef(null)
  const file = useRef(null)
  // The cursor goes behind a picked name before the next key arrives: a frame later would scramble quick typing.
  const place = useRef(-1)
  useBeforePaint(() => {
    const el = box.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, MAX_ROWS * 20) + 'px'
    if (place.current >= 0) { el.focus(); el.setSelectionRange(place.current, place.current); place.current = -1 }
  }, [text])
  const menu = active ? mentions(text, caret, v) : null
  const chosen = menu ? Math.min(pick, menu.items.length - 1) : 0
  const insert = (item) => {
    const at = menu.from + item.label.length + 1
    setText(text.slice(0, menu.from) + item.label + ' ' + text.slice(caret)); setPick(0); setCaret(at)
    place.current = at
  }
  const send = () => { if (text.trim() && active) { store.sendText(text); setText(''); setCaret(0) } }
  const upload = async (files) => {
    for (const f of files) {
      setNote(`Sending ${f.name}`)
      try {
        const form = new FormData()
        form.append('file', f, f.name)
        const saved = await api.request('/api/upload/file', { method: 'POST', body: form })
        const path = saved && saved.paths && saved.paths[0]
        if (!path) throw new Error('The upload did not return a file')
        store.attach('file', f.name, path, f.type.startsWith('image/') ? URL.createObjectURL(f) : '')
        setNote('')
      } catch (e) { setNote(`${f.name} was not sent: ${errText(e)}`) }
    }
  }
  const onKey = (e) => {
    if (menu) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setPick((chosen + (e.key === 'ArrowDown' ? 1 : menu.items.length - 1)) % menu.items.length); return }
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); insert(menu.items[chosen]); return }
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
  }
  const track = (e) => setCaret(e.target.selectionStart)
  return h('div', { className: 'kv-write', onDragOver: (e) => { if (active) e.preventDefault() },
    onDrop: (e) => { if (active && e.dataTransfer.files.length) { e.preventDefault(); upload([...e.dataTransfer.files]) } } },
    menu && h('ul', { className: 'kv-mention', id: 'kv-mention', role: 'listbox', 'aria-label': 'Mention' }, menu.items.map((x, i) =>
      h('li', { key: x.key, id: `kv-mention-${i}`, role: 'option', 'aria-selected': i === chosen, onMouseDown: (e) => { e.preventDefault(); insert(x) } }, h('span', null, x.label), h('small', null, x.hint)))),
    h('div', { className: 'kv-field big' },
      h('input', { ref: file, type: 'file', multiple: true, hidden: true, onChange: (e) => { upload([...e.target.files]); e.target.value = '' } }),
      h('button', { type: 'button', className: 'kv-go', disabled: !active, 'aria-label': 'Add file', title: 'Add file', onClick: () => file.current.click() }, h(Icon, { name: 'add' })),
      h('textarea', { ref: box, rows: 1, value: text, disabled: !active, 'aria-label': 'Message', 'aria-controls': menu ? 'kv-mention' : undefined, 'aria-activedescendant': menu ? `kv-mention-${chosen}` : undefined,
        placeholder: !active ? 'Connecting' : v.direct ? `Type to ${v.direct}` : 'Type, paste or @ a session',
        onChange: (e) => { setText(e.target.value); track(e); setPick(0) }, onKeyUp: track, onClick: track, onKeyDown: onKey,
        onPaste: (e) => { const files = [...e.clipboardData.files]; if (files.length) { e.preventDefault(); upload(files) } } }),
      h('button', { type: 'button', className: 'kv-go', disabled: !active || !text.trim(), 'aria-label': 'Send', title: 'Send', onClick: send }, h(Icon, { name: 'send' }))),
    !listed && v.attached.length > 0 && h('small', null, 'Sent along: ' + v.attached.map((a) => a.name).join(', ')),
    note && h('small', { role: 'status' }, note))
}

// The conversation goes on from call to call: what was said before, then this call.
const before = (v) => v.past.lines.map(([role, text]) => (role === 'break' ? { role, text: 'New call' } : { role: role === 'owner' ? 'user' : 'assistant', text }))
export function talk(v, active) {
  const live = v.lines.filter((l) => l.role === 'did' || l.role === 'file' || (l.text || '').trim())
  if (v.sessionKey) return active ? live : before(v)
  const past = before(v)
  return active && past.length ? [...past, { role: 'break', text: 'This call' }, ...live] : [...past, ...live]
}

const FEW = 5
function Who({ v, go }) {
  if (v.sessionKey) return h(TalkingTo, { name: nameOf(v, v.sessionKey) || 'one session' })
  const item = (key, label) => ({ label, checked: v.directKey === key, onPick: () => { if (v.directKey !== key) go(key) } })
  const bots = v.bots.filter((b) => b.thread)
  const known = [...bots.map((b) => b.id), ...v.sessions.slice(0, FEW).map((s) => s.key)]
  return h(Menu, { label: 'Talk to', className: 'kv-who', items: [item('', 'Kiro Voice'), ...(v.directKey && !known.includes(v.directKey) ? [item(v.directKey, v.direct)] : []),
    ...(bots.length ? [{ title: 'Bots' }, ...bots.map((b) => item(b.id, b.name))] : []), ...(v.sessions.length ? [{ title: 'Sessions' }, ...v.sessions.slice(0, FEW).map((s) => item(s.key, s.title))] : [])] },
  h(TalkingTo, { name: v.direct || 'Kiro Voice' }), h(Icon, { name: 'down' }))
}

const FIRST_ASKS = ['What can you do?', 'What are my sessions doing?']
const ASKS = ['What needs me?', 'What changed since my last call?', 'What is still running?']
const minutes = (s) => { const m = Math.round(s / 60); return m < 1 ? 'less than a minute' : m === 1 ? 'a minute' : `${m} minutes` }

export function StartButtons({ label, disabled, onStart }) {
  return h('div', { className: 'kv-start' },
    h('button', { type: 'button', className: 'kv-b main', disabled, onClick: () => onStart({}) }, h(Icon, { name: 'mic' }), label),
    h('button', { type: 'button', className: 'kv-b', disabled, onClick: () => onStart({ mic: false }) }, 'Type instead'))
}

// How a call starts, from any surface.
export const startOptions = (api, settings) => ({ api, provider: settings.config.provider, stay: true, speakers: heardAloud(settings.config.audioOutput), audio: { deviceId: read(LS_MIC, ''), echoCancellation: true } })

function useWidth() {
  const ref = useRef(null)
  const [width, setWidth] = useState(0)
  useBeforePaint(() => {
    if (!ref.current || typeof ResizeObserver === 'undefined') return undefined
    setWidth(ref.current.clientWidth)
    const seen = new ResizeObserver(() => { if (ref.current) setWidth(ref.current.clientWidth) })
    seen.observe(ref.current)
    return () => seen.disconnect()
  }, [])
  return [ref, width]
}

// The words stay this wide whether or not something stands beside them, so opening the side breaks no line anew.
const wordsOf = (width) => Math.min(760, Math.round((width - 48) * 0.55) - 44)
const PHONE = 760
function useLow() {
  const [low, setLow] = useState(false)
  useBeforePaint(() => {
    if (!globalThis.matchMedia) return undefined
    const q = matchMedia('(max-height:760px)')
    const look = () => setLow(q.matches)
    look()
    q.addEventListener('change', look)
    return () => q.removeEventListener('change', look)
  }, [])
  return low
}

// `live`: the log of this call, while it is open.
export function Call({ api, settings, navigate, openSettings, live: logging = null }) {
  const v = useSyncExternalStore(store.subscribe, store.getState, store.getState)
  const [box, width] = useWidth()
  const low = useLow()
  const [captions, toggleCaptions] = useCaptions()
  const [all, setAll] = useState(false) // in a low window: the whole list, over what is on the screen
  const [look, setLook] = useState('') // the approval that is open
  const active = inCall(v)
  const phone = width > 0 && width < PHONE
  const refresh = () => api.get(`${apiBase}/tasks`).then(store.setTasks).catch(() => { /* the next poll tries again */ })
  useEffect(() => {
    if (active && !v.sessionKey) return undefined // the call brings its own news
    refresh()
    const t = setInterval(refresh, POLL_MS)
    return () => clearInterval(t)
  }, [active, v.sessionKey, api])
  const start = (more = {}) => store.start({ ...startOptions(api, settings), ...more })
  // Who the call talks to. A call goes on; without one, it starts with them on the line.
  const go = (key) => { if (active && !v.sessionKey) store.connect(key); else { if (active) store.stop('ended'); start({ to: key }) } }
  const talkTo = (key) => { const on = active && v.directKey === key; return { on, off: !settings.ready || v.starting, go: () => go(on ? '' : key) } }
  const away = useDismiss(api, refresh)
  const items = waiting(v).filter((x) => !away.gone.some((y) => y.fold === x.fold))
  const here = active ? isHere(v) : () => true
  const side = useSide(v, items, away.gone, here)
  const shown = active ? v : { ...v, about: '' }
  const about = active && v.about ? items.find((x) => x.task === v.about && !x.chose && here(x)) : null
  const keys = items.filter((x) => x.kind === 'approval')
  const showKey = (id) => { setLook(id); if (phone) closeSide() }
  const waits = items.filter((x) => !x.chose).length
  const lines = talk(v, active)
  const open = side.open || (!!logging && !phone)
  const asksHere = !side.open && about && about.choices.length > 0 // the side is shut: the answers stand in the conversation
  const log = (live) => (captions || !live ? lines.length > 0 && h(Transcript, { lines, live, planned: live ? v.planned : '' }) : h('div', { className: 'kv-gap' }, h('small', null, 'Captions are hidden.')))
  const inner = () => {
    const left = v.meter && v.meter.capMinutes > 0 && v.meter.minutesToday >= v.meter.capMinutes * LOW ? Math.max(0, Math.round(v.meter.capMinutes - v.meter.minutesToday)) : -1
    return h('div', { className: 'kv-in' },
      (phone && logging) || log(true) || h('div', { className: 'kv-gap' }),
      v.error && h('div', { className: 'kv-between kv-err', role: 'alert' }, v.error),
      (v.awake === 'refused' || v.awake === 'unsupported') && h('div', { className: 'kv-between' }, h('small', null, 'This phone does not let the page keep the screen on. If it locks, the call may stop until you unlock it.')),
      left >= 0 && h('div', { className: 'kv-between' }, h('small', null, left === 1 ? '1 minute left today' : `${left} minutes left today`)),
      v.direct && h('div', { className: 'kv-between' }, h(Back, { v })),
      v.pending && h(ConfirmCard, { pending: v.pending }),
      asksHere && h('div', { className: 'kv-about' }, h('strong', null, about.title), h(Answer, { item: about, api, small: true, onSent: refresh })))
  }
  const wrong = trouble(v, settings.config)
  const goingOn = v.past.lines.length > 0 && Date.now() / 1000 - v.past.at < DAY
  const clear = () => api.del(`${apiBase}/talk`).then(store.forgetTalk).catch(() => store.showError('The conversation could not be cleared. Try again.'))

  const cards = cardsOf(v, side)
  const full = side.by.includes('owner') // on a phone what opened by itself shows only itself
  const over = side.by.length > 0 && side.by.every((x) => away.gone.some((y) => y.fold === x)) // what opened it was just dismissed: only its Undo is left
  const stage = !(phone && over) && (!logging || phone || side.sel || cards.length > 0) && h(Stage, { v: shown, items, sel: side.sel, api, navigate, onSent: refresh, away, since: phone ? null : h(Since, { v, active }) })
  const working = h(WorkLine, { v, navigate, talk: talkTo })
  const find = h(Side, { v, api, navigate, talk: talkTo })
  const needs = h(Needs, { v: shown, items, away, sel: side.sel, look, onPick: (id) => { setAll(false); if (keys.some((x) => x.id === id)) showKey(id); else pick(id) } })
  const beside = () => {
    const slim = low || !!logging
    const work = workOf(v)
    return h('div', { className: 'kv-right' }, stage, logging, slim && !all && h(Undo, { away }),
      slim && h('div', { className: 'kv-slim' }, h('button', { type: 'button', className: 'kv-b', 'aria-expanded': all, onClick: () => setAll(!all) }, h('b', null, `Needs you ${waits}`), h('span', null, [...items.map((x) => x.title), ...(work.length ? [`Working ${work.length}`] : [])].join(', ')), h(Chevron))),
      (!slim || all) && h('div', { className: 'kv-under' + (slim ? ' over' : ''), onKeyDown: (e) => { if (e.key === 'Escape') setAll(false) } }, needs, h(cards.length ? WorkLine : Working, { v, navigate, talk: talkTo })))
  }
  const sheet = () => h('div', { className: 'kv-sheet' + (full ? ' full' : ''), role: 'region', 'aria-label': 'Beside the call' }, stage, !full && h(Undo, { away }), full && [h(React.Fragment, { key: 'n' }, needs), h(React.Fragment, { key: 'w' }, working), h(React.Fragment, { key: 's' }, find)])
    const bar = () => h('button', { type: 'button', className: 'kv-pull' + (items.some((x) => !x.isNew && !x.chose) ? ' waits' : ''), 'aria-expanded': side.open, onClick: () => (side.open ? closeSide() : openSide()) },
    h('b', null, `Needs you ${waits}`), h('span', null, cards.length ? cards[0].title : workOf(v).length ? `Working ${workOf(v).length}` : ''), h('em', null, side.open ? 'Hide' : 'Show'))

  const reading = !(phone && side.open) && keys.some((x) => x.id === look)
  const asked = () => h(Approvals, { items: keys.filter((x) => here(x) || x.id === look), open: keys.some((x) => x.id === look) ? look : '', onOpen: setLook, api, navigate, away, onSent: refresh })
  const instead = phone && side.open && full // opened by the owner on a phone, it takes the place of the conversation
  const typing = !v.sessionKey && !(phone && side.open)
  const pane = active ? h('section', { className: 'kv-pane', 'aria-label': 'Call' }, h(CallBand, { v, who: h(Who, { v, go }) }), h(TopicLine, { v, onNeeds: () => (v.flow && v.flow.approval && keys.some(here) ? showKey(keys.find(here).id) : openSide()) }),
    !instead && inner(), phone && side.open && sheet(), !instead && asked(), phone && !reading && bar(), h(FilterNote, { v }), h(MoveOn, { v }),
    h('div', { className: 'kv-foot' }, typing && h(TextBox, { api, v, listed: captions && !(phone && logging) }), h(Keys, { v, captions, onCaptions: toggleCaptions })))
    : h('section', { className: 'kv-pane', 'aria-label': 'Call' },
      h(Band, { name: 'idle', tone: wrong ? wrong.tone : undefined }, h('h2', { className: 'kv-state' + (wrong ? ' small' : ''), role: 'status' }, wrong ? wrong.title : 'Ready when you are'), h('span'),
        h('div', { className: 'kv-sub' }, wrong ? '' : v.past.seconds > 0 ? `Last call: ${minutes(v.past.seconds)}.` : v.past.at > 0 ? '' : 'Ask for something, or let it go through what needs you.')),
      !instead && h('div', { className: 'kv-in' }, wrong && h(Trouble, { what: wrong, config: settings.config, onAgain: () => start(), onType: () => start({ mic: false }), onSettings: openSettings }), log(false) || h('div', { className: 'kv-gap' })),
      phone && side.open && sheet(), !instead && asked(), phone && !reading && bar(),
      h('div', { className: 'kv-foot' },
        !wrong && !instead && h('div', { className: 'kv-acts', role: 'group', 'aria-label': 'Start with a question' }, (v.past.at > 0 ? ASKS : FIRST_ASKS).map((q) => h('button', { key: q, type: 'button', className: 'kv-b', disabled: !settings.ready, onClick: () => start({ first: q }) }, q))),
        h(StartButtons, { label: goingOn ? 'Continue call' : 'Start call', disabled: !settings.ready, onStart: start }),
        !instead && v.past.lines.length > 0 && h('button', { type: 'button', className: 'kv-b text kv-clear', onClick: clear }, 'Clear conversation')))
  if (phone) return h('div', { ref: box, className: 'kv-body phone' + (reading ? ' asks' : '') }, pane)
  const words = width ? wordsOf(width) : 0
  const split = open || side.drawer
  return h('div', { ref: box, className: `kv-body ${split ? 'open' : 'shut'}${low ? ' low' : ''}${reading ? ' asks' : ''}`,
    style: words ? { '--pad': (split ? 21 : Math.round((width - 50 - words) / 2)) + 'px', gridTemplateColumns: split ? `${words + 44}px minmax(0,1fr)` : undefined } : undefined },
  pane, split && h('div', { className: 'kv-beside' }, open && beside(), side.drawer && h(Drawer, null, find)))
}

export const CSS = BESIDE + APPROVAL + FILTER + `
.kv-body{--pad:20px;flex:1;min-height:0;display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr);gap:20px;padding:0 24px 24px}
.kv-body.phone{padding:0 12px 12px}
.kv-body .kv-pane>.kv-band{height:104px}
.kv-body:not(.phone) .kv-band-in{padding:14px var(--pad) 0 calc(var(--pad) + 72px)}
.kv-body:not(.phone) .kv-band .face{transform:translateX(calc(var(--pad) - 14px))}
.kv-body:not(.phone) .kv-pane>.kv-topic{margin-left:calc(var(--pad) - 10px);margin-right:calc(var(--pad) - 10px)}
.kv-body:not(.phone) :is(.kv-log,.kv-gap,.kv-trouble){padding-left:var(--pad);padding-right:var(--pad)}
.kv-body:not(.phone) .kv-foot,.kv-body:not(.phone) .kv-between{padding-left:calc(var(--pad) - 6px);padding-right:calc(var(--pad) - 6px)}
.kv-body:not(.phone) :is(.kv-moveon,.kv-about,.kv-apprs,.kv-filter,.kv-in>:is(.kv-confirm,.kv-note)){margin-left:calc(var(--pad) - 6px);margin-right:calc(var(--pad) - 6px)}
.kv-body:not(.phone) .kv-keys{width:100%;max-width:460px;margin:0 auto}
.kv-body.phone .kv-pane>.kv-band{height:92px}
.kv-body.phone .kv-band-in{padding-top:10px}
.kv-body.phone .kv-topic{margin-top:18px}
.kv-in{flex:1;min-height:0;display:flex;flex-direction:column;overflow-y:auto}
.kv-in>*{flex:none}
.kv-in>.kv-log-box{flex:1 1 0}
.kv-gap{flex:1 1 0;min-height:36px;padding:28px 20px 0}
.kv-between{padding:0 16px 10px}
.kv-about{margin:0 12px 8px;padding:12px;display:grid;gap:10px;border-radius:12px;background:var(--accent-subtle,transparent)}
.kv-write{position:relative;display:grid;gap:6px}
.kv-field.big{min-height:48px;padding:0 6px;border-radius:24px}
.kv-field.big textarea{line-height:20px}
.kv-field.big .kv-go{width:36px;height:36px;border-radius:50%}
.kv-mention{position:absolute;z-index:20;left:0;right:0;bottom:calc(100% + 6px);padding:6px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,#888);border-radius:12px;box-shadow:var(--shadow-lg,0 12px 28px rgba(0,0,0,.35))}
.kv-mention li{display:flex;align-items:center;gap:12px;padding:7px 10px;border-radius:8px;font-size:13px;cursor:pointer}
.kv-mention li span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv-mention [aria-selected=true],.kv-mention li:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-start{display:flex;flex-wrap:wrap;gap:8px}
.kv .kv-start .kv-b{min-height:48px;padding:0 20px;border-radius:24px;font-size:15px}
.kv-start .main{flex:1 0 auto}
.kv .kv-clear{align-self:center;margin:-6px 0;min-height:28px}
/* A low window: the keys of the call stand beside the text box. */
.kv-body.low{padding-bottom:12px}
.kv-body.low .kv-pane>.kv-band{height:86px}
.kv-body.low:not(.phone) .kv-band-in{padding-top:6px}
.kv-body.low .kv-state{font-size:20px;line-height:26px}
.kv-body.low .kv-pane>.kv-topic{min-height:44px;margin-top:16px;padding-top:4px;padding-bottom:4px}
.kv-body.low .kv-write+.kv-keys{display:grid;grid-template-columns:repeat(4,42px);gap:4px;width:auto;margin:0}
.kv-body.low .kv-foot:has(>.kv-write){display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:10px;padding-top:6px;padding-bottom:10px}
.kv-body.low .kv-write{grid-template-columns:minmax(0,1fr);min-width:0}
.kv .low .kv-write+.kv-keys .kv-key{width:42px;min-width:0;font-size:0;line-height:0;gap:0}
.low .kv-write+.kv-keys .kv-disc{width:42px;height:42px}
`
