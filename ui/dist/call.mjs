// The call page: one voice on the left, what needs the owner next to it, and every session and Bot one search away.
// State lives in store.mjs, so leaving this page does not end the call.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.10'
import { ConfirmCard } from './session-panel.mjs?v=0.1.0+dev.20261229.10'
import { heardAloud } from './gate.mjs?v=0.1.0+dev.20261229.10'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.10'
import { Band, CallBand, MoveOn, TalkingTo, TopicLine, Icon, Keys, LS_MIC, Menu, Transcript, errText, inCall, nameOf, read, useBeforePaint, useCaptions } from './parts.mjs?v=0.1.0+dev.20261229.10'
import { Answer, Needs, Side, Tabs, Working, waiting } from './board.mjs?v=0.1.0+dev.20261229.10'
import { Trouble, trouble } from './trouble.mjs?v=0.1.0+dev.20261229.10'

const h = React.createElement
const POLL_MS = 5000
const DAY = 86400
const LOW = 0.8 // of the daily limit: from here on the page says how much is left

// What the voice put on the screen. The newest is open; the others stay one press away.
function Shown({ cards }) {
  const [id, setId] = useState('')
  const [gone, setGone] = useState('')
  const [note, setNote] = useState('')
  const newest = cards[0].id
  useEffect(() => { setId(''); setNote('') }, [newest])
  const card = cards.find((c) => c.id === id) || cards[0]
  if (gone === newest && !id) return h('div', { className: 'kv-between' }, h('button', { type: 'button', className: 'kv-b', onClick: () => setGone('') }, `Show ${cards[0].title}`))
  const copy = async () => { try { await navigator.clipboard.writeText(card.text); setNote('Copied') } catch (_) { setNote('Copying is blocked here. Select the text instead.') } }
  return h('section', { className: 'kv-shown', 'aria-label': 'On your screen' },
    h('div', { className: 'kv-shown-top' }, h('h3', null, card.title), h('small', { role: 'status' }, note),
      h('button', { type: 'button', className: 'kv-b text', onClick: copy }, 'Copy'),
      h('button', { type: 'button', className: 'kv-b text', onClick: () => { setGone(newest); setId('') } }, 'Hide')),
    card.kind === 'link' ? h('a', { href: card.text, target: '_blank', rel: 'noopener noreferrer' }, card.text)
      : h(card.kind === 'code' ? 'pre' : 'div', { className: 'kv-shown-text', tabIndex: 0, role: 'region', 'aria-label': card.title }, card.kind === 'code' ? card.text : pieces(card.text).map((x, i) => h(Piece, { key: i, ...x }))),
    cards.length > 1 && h('div', { className: 'kv-acts' }, cards.map((c) => h('button', { key: c.id, type: 'button', className: 'kv-b text', 'aria-pressed': c === card, onClick: () => { setId(c.id); setNote('') } }, c.title))))
}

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

// `live`: the log of this call, while it is open.
export function Call({ api, settings, navigate, openSettings, live: logging = null }) {
  const v = useSyncExternalStore(store.subscribe, store.getState, store.getState)
  const [box, width] = useWidth()
  const [captions, toggleCaptions] = useCaptions()
  const [tab, setTab] = useState('call')
  const active = inCall(v)
  useEffect(() => { if (logging) setTab('call') }, [!!logging])
  const layout = width >= 1360 ? 'wide' : width >= 760 || !width ? 'two' : 'phone'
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
  const items = waiting(v)
  const waits = items.filter((x) => !x.chose).length
  const about = active && v.about ? items.find((x) => x.task === v.about && !x.chose) : null
  const lines = talk(v, active)
  const needs = h(Needs, { v: active ? v : { ...v, about: '' }, items, api, navigate, onSent: refresh })
  const working = h(Working, { v, navigate, talk: talkTo })
  const side = h(Side, { v, api, navigate, talk: talkTo })
  const log = (live) => (captions || !live ? lines.length > 0 && h(Transcript, { lines, live, planned: live ? v.planned : '' }) : h('div', { className: 'kv-gap' }, h('small', null, 'Captions are hidden.')))
  const inner = () => {
    const left = v.meter && v.meter.capMinutes > 0 && v.meter.minutesToday >= v.meter.capMinutes * LOW ? Math.max(0, Math.round(v.meter.capMinutes - v.meter.minutesToday)) : -1
    return h('div', { className: 'kv-in' },
      (layout === 'phone' && logging) || log(true) || h('div', { className: 'kv-gap' }),
      v.error && h('div', { className: 'kv-between kv-err', role: 'alert' }, v.error),
      (v.awake === 'refused' || v.awake === 'unsupported') && h('div', { className: 'kv-between' }, h('small', null, 'This phone does not let the page keep the screen on. If it locks, the call may stop until you unlock it.')),
      left >= 0 && h('div', { className: 'kv-between' }, h('small', null, left === 1 ? '1 minute left today' : `${left} minutes left today`)),
      v.direct && h('div', { className: 'kv-between' }, h('button', { type: 'button', className: 'kv-b', onClick: () => store.connect('') }, 'Back to Kiro Voice')),
      v.cards.length > 0 && h(Shown, { cards: v.cards }),
      v.pending && h(ConfirmCard, { pending: v.pending }),
      layout === 'phone' && about && about.choices.length > 0 && h('div', { className: 'kv-about' }, h('strong', null, about.title), h(Answer, { item: about, api, small: true, onSent: refresh })))
  }
  const foot = (typing) => h('div', { className: 'kv-foot' }, typing && !v.sessionKey && h(TextBox, { api, v, listed: captions && !(layout === 'phone' && logging) }), h(Keys, { v, captions, onCaptions: toggleCaptions }))
  const band = h(CallBand, { v, who: h(Who, { v, go }) })

  if (active && layout === 'phone') {
    const panel = { id: 'kv-phone-panel', className: 'kv-phone-in', role: 'tabpanel', 'aria-labelledby': `kv-phone-panel-${tab}` }
    return h('div', { ref: box, className: 'kv-body phone live' }, h('section', { className: 'kv-pane', 'aria-label': 'Call' }, band,
      h(TopicLine, { v, onNeeds: tab === 'call' ? () => setTab('needs') : undefined }),
      h(Tabs, { label: 'Call', className: 'kv-seg wide', list: [['call', 'Call'], ['needs', `Needs you ${waits}`]], value: tab, onChange: setTab, panel: 'kv-phone-panel' }),
      tab === 'call' ? h('div', panel, inner()) : h('div', { ...panel, className: 'kv-work' }, needs, working, side),
      h(MoveOn, { v }), foot(tab === 'call')))
  }
  const wrong = trouble(v, settings.config)
  const goingOn = v.past.lines.length > 0 && Date.now() / 1000 - v.past.at < DAY
  const clear = () => api.del(`${apiBase}/talk`).then(store.forgetTalk).catch(() => store.showError('The conversation could not be cleared. Try again.'))
  const pane = active ? h('section', { className: 'kv-pane', 'aria-label': 'Call' }, band, h(TopicLine, { v }), inner(), h(MoveOn, { v }), foot(true))
    : h('section', { className: 'kv-pane', 'aria-label': 'Call' },
      h(Band, { name: 'idle', tone: wrong ? wrong.tone : undefined }, h('h2', { className: 'kv-state' + (wrong ? ' small' : ''), role: 'status' }, wrong ? wrong.title : 'Ready when you are'), h('span'),
        h('div', { className: 'kv-sub' }, wrong ? '' : v.past.seconds > 0 ? `Last call: ${minutes(v.past.seconds)}.` : v.past.at > 0 ? '' : 'Ask for something, or let it go through what needs you.')),
      wrong && h(Trouble, { what: wrong, config: settings.config, onAgain: () => start(), onType: () => start({ mic: false }), onSettings: openSettings }),
      log(false) || h('div', { className: 'kv-gap' }),
      v.cards.length > 0 && h(Shown, { cards: v.cards }),
      h('div', { className: 'kv-foot' },
        !wrong && h('div', { className: 'kv-acts', role: 'group', 'aria-label': 'Start with a question' }, (v.past.at > 0 ? ASKS : FIRST_ASKS).map((q) => h('button', { key: q, type: 'button', className: 'kv-b', disabled: !settings.ready, onClick: () => start({ first: q }) }, q))),
        h(StartButtons, { label: goingOn ? 'Continue call' : 'Start call', disabled: !settings.ready, onStart: start }),
        v.past.lines.length > 0 && h('button', { type: 'button', className: 'kv-b text kv-clear', onClick: clear }, 'Clear conversation')))
  return h('div', { ref: box, className: `kv-body ${layout}${logging ? ' logging' : ''}` }, pane,
    h('div', { className: 'kv-work' }, needs, working, layout !== 'wide' && side), layout === 'wide' && side, logging)
}

export const CSS = `
.kv-body{flex:1;min-height:0;display:grid;gap:28px;padding:0 24px 24px}
.kv-body.two{grid-template-columns:clamp(340px,36%,420px) minmax(0,1fr)}
.kv-body.wide{grid-template-columns:clamp(400px,28%,480px) minmax(0,1fr) 330px;gap:32px}
.kv-body.phone{display:flex;flex-direction:column;gap:20px;padding:0 12px 12px;overflow-y:auto}
.kv-body.phone>*{flex:none}
.kv-body.phone .kv-log{max-height:240px}
.kv-body.live{overflow:hidden;padding-top:12px}
.kv-body.live>.kv-pane{flex:1;min-height:0}
.kv-body.live .kv-log{max-height:none}
.kv-work{display:flex;flex-direction:column;gap:28px;min-height:0;min-width:0;overflow-y:auto;padding:3px;margin:-3px;scrollbar-width:thin}
.kv-work>*{flex:none}
.kv-work>.kv-needs{flex:0 1 auto}
.phone .kv-work{overflow:visible}
.kv-body.live .kv-work{flex:1;margin:0;padding:8px 12px 12px;overflow-y:auto}
.kv-phone-in{flex:1;min-height:0;display:flex;flex-direction:column}
.kv-seg.wide{display:grid;grid-template-columns:1fr 1fr;flex:none;margin:26px 12px 4px}
.kv-seg.wide button{min-height:36px}
.kv-in{flex:1;min-height:0;display:flex;flex-direction:column;overflow-y:auto}
.kv-in>*{flex:none}
.kv-in>.kv-log-box{flex:1 1 0}
.kv-gap{flex:1 1 0;min-height:36px;padding:28px 20px 0}
.kv-between{padding:0 16px 10px}
.kv-shown{flex:none;margin:0 16px 10px;padding:8px 14px 10px;border:1px solid var(--border-strong,var(--border,#888));border-radius:12px;background:var(--bg-elevated,transparent);overflow-wrap:anywhere}
.kv-shown-top{display:flex;align-items:center;gap:4px}
.kv-shown h3{flex:1;min-width:0;font-size:14px;font-weight:600;color:var(--text-strong,inherit)}
.kv-shown a{color:var(--accent-ink,inherit)}
.kv-shown-text{max-height:220px;margin:4px 0 2px;overflow-y:auto;white-space:pre-wrap}
.kv-widget{display:grid;gap:2px;margin:8px 0;padding:8px 12px;border:1px solid var(--border-strong,var(--border,#888));border-radius:8px}
.kv-widget summary{cursor:pointer}
.kv-widget pre{max-width:100%;margin:4px 0 0;white-space:pre-wrap}
.kv-shown pre{font:13px/20px ui-monospace,monospace}
.kv .kv-shown .kv-b[aria-pressed=true]{background:var(--bg-hover,rgba(128,128,128,.2))}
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
`
