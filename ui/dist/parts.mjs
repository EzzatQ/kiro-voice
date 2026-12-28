// What the call page, the session panel and the small control share: the ghost band, the keys, menus and icons.
// Colours are the host's tokens only, so dark, light and custom themes all work.
import React, { useEffect, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261228.13'
import { listOutputs } from './devices.mjs?v=0.1.0+dev.20261228.13'

const h = React.createElement
export const useBeforePaint = React.useLayoutEffect || useEffect
export const LS_MIC = 'kiro-voice.micDeviceId'
export const CAPTIONS_KEY = 'kiro-voice.captions'
export const read = (key, fallback) => { try { return localStorage.getItem(key) ?? fallback } catch (_) { return fallback } }
export const write = (key, value) => { try { localStorage.setItem(key, value) } catch (_) { /* private window: the choice lasts for this page */ } }
export const errText = (e) => { try { const b = JSON.parse(e.body); if (b && b.error) return String(b.error) } catch (_) { /* not JSON */ } return String((e && e.message) || e) }
export const errCode = (e) => { try { return String(JSON.parse(e.body).code || '') } catch (_) { return '' } }
export const stillMotion = () => !!(globalThis.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)
// For onFocus of a page. A browser leaves a control that is half out of a scrolling box where it is when Tab reaches it.
// Two frames later once more: the scrolling can change what stands around the control, such as "3 more below".
export function showFocused({ target }) {
  const show = () => { if (target.matches('button,a,input,select,textarea,summary') && target.matches(':focus-visible')) target.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }
  show()
  requestAnimationFrame(() => requestAnimationFrame(show))
}

const ICONS = {
  mic: 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
  micOff: 'M9 9v2a3 3 0 0 0 4.6 2.5M15 10V6a3 3 0 0 0-5.7-1.3M5.5 11a6.5 6.5 0 0 0 10 5.5M18.5 11a6.5 6.5 0 0 1-.7 2.9M12 17.5V21M4 3l16 17',
  pause: 'M9 5.5v13M15 5.5v13', resume: 'M8 5.5v13l10.500-6.500z', more: 'M6 12h.01M12 12h.01M18 12h.01',
  end: 'M3.5 14.5c-1-1-.8-3 .5-4 4.5-3.3 11.5-3.3 16 0 1.3 1 1.5 3 .5 4l-.7.7c-.5.5-1.2.6-1.8.3l-2.3-1.1c-.6-.3-.9-.9-.8-1.5l.2-1.4c-2-.7-4.2-.7-6.2 0l.2 1.4c.1.6-.2 1.2-.8 1.5L6 15.5c-.6.3-1.3.2-1.8-.3z',
  add: 'M12 5v14M5 12h14', send: 'M12 19V5M6 11l6-6 6 6', open: 'M13.5 4.5h6v6M19.5 4.5L11 13M10 5.5H5.5v13h13V14',
  talk: 'M5 5h14v10h-8l-4 4v-4H5z', key: 'M15.5 4.5a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12.5 11.5L5 19M7.5 16.5l2.5 2.5',
  check: 'M5 12.5l4.5 4.5L19 7.5', cross: 'M6 6l12 12M18 6L6 18', search: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15.5 15.5L20 20', down: 'M7 10l5 5 5-5',
  move: 'M12 3v18M3 12h18M9.5 5.5L12 3l2.5 2.5M9.5 18.5L12 21l2.5-2.5M5.5 9.5L3 12l2.5 2.5M18.5 9.5L21 12l-2.5 2.5',
}
export const Icon = ({ name }) => h('svg', { className: 'kv-ic', viewBox: '0 0 24 24', 'aria-hidden': 'true' }, h('path', { d: ICONS[name] }))
export const Chevron = () => h('svg', { className: 'kv-chev', viewBox: '0 0 12 12', 'aria-hidden': 'true' }, h('path', { d: 'M4 2l4 4-4 4' }))

// -- what the call is doing ---------------------------------------------------------------------------------------
const TOOL = { start_task: 'Starting the task', send_to_task: 'Sending it', search_memory: 'Looking in memory', show_card: 'Putting it on screen', put_through: 'Connecting you', stop_task: 'Stopping the task' }
const NO_ANSWER_MS = 10000
const GIVE_UP_MS = 45000 // then it is simply listening again: a sigh or a "thanks" needs no answer
export const inCall = (v) => store.isActive(v) || v.status === 'reconnecting'
// name (drives the ghost), what to call it, and a line under it
export function phase(v, now = Date.now()) {
  if (v.starting) return ['connecting', 'Connecting', '']
  if (v.status === 'reconnecting') return ['reconnecting', 'Reconnecting', 'Wait a moment before you speak.']
  if (!store.isActive(v)) return ['idle', 'Ready when you are', '']
  if (v.paused) return ['paused', 'Paused', 'News waits until you resume.']
  if (v.chip === 'speaking') return ['speaking', 'Speaking', '']
  if (v.tool) {
    const s = Math.floor((now - v.toolAt) / 1000)
    return ['checking', TOOL[v.tool] || 'Checking your sessions', s >= 2 ? `${s} seconds` : '']
  }
  if (v.chip === 'hearing') return ['hearing', 'Hearing you', '']
  const waited = v.waitAt && !v.sessionKey ? now - v.waitAt : GIVE_UP_MS
  if (waited < NO_ANSWER_MS) return ['thinking', 'Thinking', '']
  if (waited < GIVE_UP_MS) return ['noanswer', 'No answer yet', 'Say it again, or type.']
  return ['listening', 'Listening', '']
}
// A key names a Bot or a session, with or without the host's prefix.
export const nameOf = (v, key) => { const b = v.bots.find((x) => x.id === key || 'dashboard:' + x.thread === key); const s = v.sessions.find((x) => x.key === key || 'dashboard:' + x.key === key); return b ? b.name : s ? s.title : '' }

// Seconds matter only while something is being waited for.
export function usePhase(v) {
  const [, tick] = useState(0)
  const waiting = inCall(v) && !!(v.tool || v.waitAt)
  useEffect(() => {
    if (!waiting) return undefined
    const t = setInterval(() => tick((n) => n + 1), 1000)
    return () => clearInterval(t)
  }, [waiting])
  return phase(v)
}

export const clock = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); const m = Math.floor(s / 60); const two = (n) => String(n).padStart(2, '0'); return m < 60 ? `${m}:${two(s % 60)}` : `${Math.floor(m / 60)}:${two(m % 60)}:${two(s % 60)}` }
export function Timer({ since }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  return h('span', { className: 'kv-time', role: 'timer', 'aria-label': 'Length of this call' }, clock(now - since))
}

// -- the ghost ----------------------------------------------------------------------------------------------------
// The band is the ghost: its hem hangs over what comes below and is the sound wave. Levels are read once a frame and
// drawn straight into the paths, so sound never causes a React render.
const SHUT = new Set(['idle', 'connecting', 'reconnecting', 'paused'])
const TONE = { idle: 'grey', connecting: 'grey', reconnecting: 'grey', paused: 'grey', noanswer: 'warn' }
const loud = (name) => (name === 'speaking' ? store.levels.out : name === 'hearing' || name === 'listening' ? store.levels.in : 0)
const REST = { thinking: 0.12, checking: 0.12, connecting: 0.1, reconnecting: 0.1, listening: 0.05, noanswer: 0.05, speaking: 0.15, hearing: 0.1 }

export function hemPath(W, H, level, t, mini) {
  const amp = (mini ? 2.5 : 4) + (mini ? 5 : 11) * level
  const y0 = H - (mini ? -1 : 2)
  const waves = Math.max(3, Math.round(W / (mini ? 44 : 64)))
  let d = ''
  for (let i = 0; i <= 90; i++) {
    const u = i / 90
    const y = y0 + amp * Math.sin(u * Math.PI * 2 * waves + t) * (0.65 + 0.35 * Math.sin(u * 5 + t * 0.4))
    d += `${i ? 'L' : 'M'}${(W * (1 - u)).toFixed(1)} ${y.toFixed(1)}`
  }
  return d
}

export function Band({ name, tone = TONE[name] || '', mini = false, className = '', children, ...rest }) {
  const box = useRef(null)
  const shut = SHUT.has(name)
  useBeforePaint(() => {
    const el = box.current
    if (!el || !el.clientWidth) return undefined
    const [body, hem, face] = ['.body', '.hem', '.face'].map((s) => el.querySelector(s))
    let W = 0
    let level = 0
    let t = 0
    let frame = 0
    let last = 0
    const eyes = () => {
      const narrow = W < 400
      const x = mini ? 22 : narrow ? 22 : 34
      const gap = mini ? 16 : narrow ? 23 : 26
      const y = mini ? 20 : el.clientHeight * 0.36 - (name === 'thinking' ? 4 : 0)
      const [rx, ry] = mini ? [3.6, 5.6] : [6.5, 10.5]
      const round = (cx, r) => `M${cx - rx} ${y}a${rx} ${r} 0 1 0 ${rx * 2} 0a${rx} ${r} 0 1 0 ${-rx * 2} 0z`
      const blink = Math.sin(t * 0.37) > 0.998 ? 1.5 : ry
      face.setAttribute('d', [x, x + gap].map((cx) => (shut ? `M${cx - rx} ${y}q${rx} ${rx} ${rx * 2} 0` : round(cx, blink))).join(''))
    }
    const draw = () => {
      const d = hemPath(W, el.clientHeight, level, t, mini)
      body.setAttribute('d', d + `L0 0H${W}Z`)
      hem.setAttribute('d', d)
      eyes()
    }
    const fit = () => { W = el.clientWidth; if (W) draw() }
    level = REST[name] || 0
    fit()
    const seen = new ResizeObserver(fit)
    seen.observe(el)
    const step = (now) => {
      frame = requestAnimationFrame(step)
      if (now - last < 30) return
      last = now
      const target = Math.max(REST[name] || 0, Math.min(1, loud(name)))
      if (name !== 'speaking') store.levels.out = 0
      level += (target - level) * 0.3
      t += 0.05 + level * 0.12
      draw()
    }
    // Asleep or paused, and for people who asked for less motion, it stands still.
    if (name !== 'idle' && name !== 'paused' && !stillMotion()) frame = requestAnimationFrame(step)
    return () => { cancelAnimationFrame(frame); seen.disconnect() }
  }, [name, mini, shut])
  return h('div', { ref: box, className: `kv-band ${name} ${tone} ${mini ? 'mini' : ''} ${className}`, ...rest },
    h('svg', { className: 'kv-wave', 'aria-hidden': 'true' }, h('path', { className: 'body' }), h('path', { className: 'hem' }), h('path', { className: 'face' + (shut ? ' shut' : '') })),
    h('div', { className: 'kv-band-in' }, children))
}

// The whole ghost, standing still: beside a card, or asleep before the first call.
const BODY = 'M40 154V90a60 60 0 0 1 120 0V154q-10 14-20 0t-20 0-20 0-20 0-20 0-20 0z'
export const Ghost = ({ asleep = false, className = '' }) => h('svg', { className: 'kv-ghost ' + className, viewBox: '30 24 140 146', 'aria-hidden': 'true' }, h('path', { className: 'body', d: BODY }),
  h('path', asleep ? { className: 'lids', d: 'M72 98q8 7 16 0M112 98q8 7 16 0' } : { className: 'eyes', d: 'M72 94a8 12 0 1 0 16 0a8 12 0 1 0-16 0zM112 94a8 12 0 1 0 16 0a8 12 0 1 0-16 0z' }))

// The band of a call: what it does, how long it runs, who is on the line and whether the microphone is open.
export function CallBand({ v, who, label, sub, tone }) {
  const [name, says, under] = usePhase(v)
  const live = inCall(v)
  const off = v.muted || (v.status === 'reconnecting' && !v.mic) // a call that broke off has let go of the microphone
  return h(Band, { name, tone },
    h('div', { className: 'kv-state', role: 'status' }, label || says),
    live && v.since > 0 ? h(Timer, { since: v.since }) : h('span'),
    h('div', { className: 'kv-sub' }, sub || under || who),
    live && !v.starting && (v.noMic ? h('button', { type: 'button', className: 'kv-who', onClick: () => store.micOn() }, h(Icon, { name: 'micOff' }), 'Turn on microphone')
      : h('div', { className: 'kv-mic' + (off ? ' off' : '') }, h(Icon, { name: off ? 'micOff' : 'mic' }), v.muted ? 'You are muted' : off ? 'Mic off' : v.paused ? 'Mic paused' : 'Mic on')))
}

// -- menus --------------------------------------------------------------------------------------------------------
// A button with a list. `items`: { label, hint, checked, onPick } or { title }.
export function Menu({ label, className, up = false, items, children }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  const button = useRef(null)
  const close = (back) => { setOpen(false); if (back && button.current) button.current.focus() }
  useEffect(() => {
    if (!open) return undefined
    const away = (e) => { if (!box.current.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', away)
    const first = box.current.querySelector('[aria-checked=true]') || box.current.querySelector('[role^=menuitem]')
    if (first) first.focus()
    return () => document.removeEventListener('pointerdown', away)
  }, [open])
  const keys = (e) => {
    if (e.key === 'Escape') { e.stopPropagation(); close(true); return }
    if (e.key === 'Tab') { setOpen(false); return }
    const step = { ArrowDown: 1, ArrowUp: -1, Home: 0, End: 0 }[e.key]
    if (step === undefined) return
    e.preventDefault()
    const all = [...box.current.querySelectorAll('[role^=menuitem]')]
    const at = all.indexOf(document.activeElement)
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : (at + step + all.length) % all.length
    if (all[next]) all[next].focus()
  }
  return h('div', { ref: box, className: 'kv-menu-box' },
    h('button', { ref: button, type: 'button', className, 'aria-haspopup': 'menu', 'aria-expanded': open, onClick: () => setOpen(!open) }, children),
    open && h('div', { className: 'kv-menu' + (up ? ' up' : ''), role: 'menu', 'aria-label': label, onKeyDown: keys },
      items.map((x, i) => (x.title ? h('div', { key: i, className: 'kv-menu-title', role: 'presentation' }, x.title)
        : h('button', { key: i, type: 'button', tabIndex: -1, role: x.checked === undefined ? 'menuitem' : 'menuitemradio', 'aria-checked': x.checked,
          onClick: () => { close(true); x.onPick() } }, h('span', null, x.label), x.hint && h('small', null, x.hint), x.checked && h(Icon, { name: 'check' }))))))
}

// -- the keys under a call ----------------------------------------------------------------------------------------
export const Key = ({ icon, tone = '', children, ...rest }) => h('button', { type: 'button', className: 'kv-key ' + tone, ...rest }, h('span', { className: 'kv-disc' }, h(Icon, { name: icon })), children)

export function Keys({ v, captions, onCaptions }) {
  const [devices, setDevices] = useState([])
  const [speaker, setSpeaker] = useState('')
  useEffect(() => { listOutputs().then((s) => setDevices(s.devices)) }, [])
  const speakers = devices.length ? [{ title: 'Speaker' }, ...[{ id: '', label: 'System default' }, ...devices].map((d) => ({ label: d.label, checked: d.id === speaker, onPick: () => { setSpeaker(d.id); store.setOutput(d.id) } })), { title: 'This call' }] : []
  const items = [...speakers, { label: captions ? 'Hide captions' : 'Show captions', onPick: onCaptions },
    { title: 'Keys that work on every page' },
    ...store.SHORTCUTS.map(([label, key]) => ({ label, hint: `Alt+Shift+${key}`, onPick: () => (key === 'M' ? store.setMuted(!v.muted) : key === 'P' ? store.setPaused(!v.paused) : store.stop('ended')) }))]
  return h('div', { className: 'kv-keys' },
    h(Key, { icon: v.muted ? 'micOff' : 'mic', tone: v.muted ? 'on' : '', disabled: v.noMic, onClick: () => store.setMuted(!v.muted) }, v.muted ? 'Unmute' : 'Mute'),
    h(Key, { icon: v.paused ? 'resume' : 'pause', tone: v.paused ? 'on' : '', disabled: v.starting, onClick: () => store.setPaused(!v.paused) }, v.paused ? 'Resume' : 'Pause'),
    h(Menu, { label: 'More', className: 'kv-key', up: true, items }, h('span', { className: 'kv-disc' }, h(Icon, { name: 'more' })), 'More'),
    h(Key, { icon: 'end', tone: 'end', onClick: () => store.stop('ended') }, 'End call'))
}

export function useCaptions() {
  const [on, setOn] = useState(read(CAPTIONS_KEY, '1') === '1')
  return [on, () => { write(CAPTIONS_KEY, on ? '0' : '1'); setOn(!on) }]
}

// Short answers sit side by side; as soon as one is a sentence, each gets its own line.
export const Choices = ({ list, about, busy, onPick }) => h('div', { className: 'kv-acts' + (list.some((c) => c.length > 24) ? ' long' : ''), role: 'group', 'aria-label': `Answers for ${about}` },
  list.map((c) => h('button', { key: c, type: 'button', className: 'kv-b ans', disabled: busy, onClick: () => onPick(c) }, c)))

// Everything said. It follows the newest line unless the person scrolled up to read.
const DID = { list_open: () => 'Checked your sessions', read_session: (x) => (x ? `Read ${x}` : 'Read a session'), read_result: (x) => (x ? `Read the result of ${x}` : 'Read a result'),
  start_task: (x) => (x ? `Asked ${x}` : 'Started a task'), send_to_task: (x) => (x ? `Sent to ${x}` : 'Sent'), search_memory: () => 'Looked in memory', stop_task: (x) => (x ? `Stopped ${x}` : 'Stopped a task') }
export function Transcript({ lines, live }) {
  const ref = useRef(null)
  const [reading, setReading] = useState(false)
  const last = lines[lines.length - 1]
  const newest = () => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight }
  useBeforePaint(() => { if (!reading) newest() }, [lines.length, last && last.text])
  useEffect(() => { // the pane changes its size when a card appears or the window does
    if (!ref.current || typeof ResizeObserver === 'undefined') return undefined
    const seen = new ResizeObserver(() => { if (!reading) newest() })
    seen.observe(ref.current)
    return () => seen.disconnect()
  }, [reading])
  const spoken = lines.filter((l) => l.role === 'user' || l.role === 'assistant')
  const now = live && spoken[spoken.length - 1]
  return h('div', { className: 'kv-log-box' },
    h('div', { ref, className: 'kv-log', role: 'log', 'aria-label': 'Conversation', 'aria-live': 'off', tabIndex: 0,
      onScroll: (e) => { const el = e.currentTarget; setReading(el.scrollHeight - el.scrollTop - el.clientHeight >= 40) } },
    lines.map((l, i) => {
      if (l.role === 'break') return h('div', { key: i, className: 'kv-cut' }, l.text)
      if (l.role === 'did') return DID[l.name] ? h('div', { key: i, className: 'kv-did' }, h(Icon, { name: 'check' }), DID[l.name](l.text)) : null
      if (l.role === 'sent') return h('div', { key: i, className: 'kv-did' }, h(Icon, { name: 'check' }), h('span', null, h('b', null, l.queued ? 'Sent, waits its turn: ' : 'Sent: '), l.text))
      const who = l.role === 'user' ? 'me' : 'it'
      return h('p', { key: i, className: who + (l === now ? ' now' : '') }, h('b', { className: who === 'me' ? 'kv-sr' : '' }, who === 'me' ? 'You: ' : 'Kiro'), l.text.trim())
    })),
    reading && h('button', { type: 'button', className: 'kv-b kv-newest', onClick: () => { setReading(false); newest() } }, 'Newest line'))
}

export const CSS = `
.kv,.kv *{box-sizing:border-box}
.kv{color:var(--text,CanvasText);font-size:14px;line-height:20px;container:kv / inline-size}
.kv h1,.kv h2,.kv h3,.kv p,.kv ul,.kv ol{margin:0;padding:0;list-style:none}
.kv h1{font-size:24px;line-height:32px;font-weight:700;letter-spacing:-.01em;color:var(--text-strong,inherit)}
.kv h2{font-size:14px;line-height:20px;font-weight:600;color:var(--text-strong,inherit)}
.kv h2.big{font-size:20px;line-height:26px}
.kv h2 i{margin-left:6px;font-style:normal;font-weight:400;color:var(--muted,inherit)}
.kv button{font:inherit;color:inherit;cursor:pointer}
.kv button:disabled{cursor:default}
.kv :focus-visible{outline:2px solid var(--accent,currentColor);outline-offset:2px;scroll-margin:12px}
.kv small{font-size:12px;line-height:16px;color:var(--muted,inherit)}
.kv-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.kv .kv-b{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:32px;padding:5px 12px;border:0;border-radius:8px;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text,inherit);font-size:13px;text-decoration:none;white-space:nowrap}
.kv .kv-b:hover:not(:disabled){box-shadow:inset 0 0 0 1px var(--muted,#888)}
.kv .kv-b.main{background:var(--accent,#4a7dff);color:var(--accent-fg,#fff);font-weight:600}
.kv .kv-b:disabled{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text,inherit);font-weight:400}
.kv .kv-b.text{background:none;padding:5px 8px}
.kv .kv-b.ans{min-height:34px;padding:6px 14px;border-radius:999px;background:none;box-shadow:inset 0 0 0 1px var(--muted,#888);text-align:left;white-space:normal;overflow-wrap:anywhere}
.kv .kv-b.ans:hover:not(:disabled){background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-acts{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.kv-acts.long{flex-direction:column;align-items:stretch}
.kv .kv-acts.long .ans{border-radius:10px;justify-content:flex-start}
.kv-ic{width:20px;height:20px;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.kv-chev{width:12px;height:12px;flex:none;fill:none;stroke:currentColor;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round;transition:transform .16s}
[aria-expanded=true]>.kv-chev{transform:rotate(90deg)}
.kv-field{display:flex;align-items:center;gap:6px;min-height:36px;padding:0 4px 0 12px;border:1px solid var(--muted,#888);border-radius:8px;background:var(--bg-elevated,transparent)}
.kv-field:focus-within{outline:2px solid var(--accent,currentColor);outline-offset:1px}
.kv-field input,.kv-field textarea{flex:1;min-width:0;padding:0;border:0;outline:0!important;background:none;color:var(--text,inherit);font:inherit;resize:none}
.kv-field ::placeholder{color:var(--muted,inherit);opacity:1}
.kv-field .kv-ic{color:var(--muted,inherit)}
.kv-go{display:grid;place-items:center;width:28px;height:28px;flex:none;padding:0;border:0;border-radius:6px;background:none}
.kv-go .kv-ic{color:var(--text,inherit)!important}
.kv-go:disabled .kv-ic{color:var(--muted,inherit)!important}
.kv-go:hover:not(:disabled){background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-note{padding:10px 14px;border-radius:12px;background:var(--bg-elevated,transparent);border:1px solid var(--border-strong,var(--border,#888));display:grid;gap:10px;justify-items:start;overflow-wrap:anywhere}
.kv-note.warn{background:var(--warn-subtle,transparent)}

.kv-pane{display:flex;flex-direction:column;min-width:0;min-height:0;background:var(--card,transparent);border:1px solid var(--border,#8886);border-radius:16px}
.kv-band{position:relative;z-index:1;flex:none;height:128px;color:var(--text-strong,inherit)}
.kv-pane>.kv-band .kv-wave{border-radius:15px 15px 0 0;clip-path:inset(0 0 -20px 0 round 15px 15px 0 0)}
.kv-wave{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible}
.kv-band .body{fill:var(--accent-subtle,#4a7dff33);transition:fill .2s}
.kv-band .hem{fill:none;stroke:var(--accent,#4a7dff);stroke-width:2.5;stroke-linecap:round}
.kv-band .face{fill:var(--accent,#4a7dff)}
.kv-band .face.shut{fill:none;stroke:var(--muted,#888);stroke-width:3.5;stroke-linecap:round}
.kv-band.speaking{color:var(--accent-fg,#fff)}
.kv-band.speaking .body{fill:var(--accent,#4a7dff)}
.kv-band.speaking .hem{stroke:none}
.kv-band.speaking .face{fill:var(--accent-fg,#fff)}
.kv-band.grey .body{fill:var(--bg-hover,#8883)}
.kv-band.grey .hem{stroke:var(--muted,#888)}
.kv-band.warn .body{fill:var(--warn-subtle,#cc33)}
.kv-band.warn .hem{stroke:var(--warn,#a80)}
.kv-band.warn .face{fill:var(--warn,#a80)}
.kv-band.warn .face.shut{fill:none;stroke:var(--warn,#a80)}
.kv-band-in{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;padding:22px 20px 0 92px}
.kv .kv-state{font-size:26px;line-height:32px;font-weight:600;text-wrap:balance}
.kv h2.kv-state{font-size:22px;line-height:28px}
.kv .kv-state.small{font-size:18px;line-height:23px}
.kv-sub{min-width:0;font-size:13px;line-height:18px;color:inherit;overflow-wrap:anywhere}
.kv-time{font-size:15px;line-height:32px;font-variant-numeric:tabular-nums}
.kv .kv-who{display:inline-flex;align-items:center;gap:4px;max-width:100%;margin:2px 0 0 -6px;padding:2px 6px;border:0;border-radius:6px;background:none;font-size:13px;line-height:18px;text-align:left}
.kv .kv-who:hover{background:color-mix(in srgb,currentColor 14%,transparent)}
.kv-band :focus-visible{outline-color:currentColor}
.kv-band .kv-menu-box{display:flex}
.kv-who .kv-ic,.kv-mic .kv-ic{width:16px;height:16px}
.kv-mic{display:inline-flex;align-items:center;justify-self:end;align-self:start;gap:4px;margin-top:2px;padding:2px 0;font-size:13px;line-height:18px;white-space:nowrap}
.kv-mic.off{padding:2px 8px;border-radius:999px;background:var(--text-strong,CanvasText);color:var(--card,Canvas);font-weight:600}
.kv-ghost .body{fill:var(--accent,#4a7dff)}
.kv-ghost .eyes{fill:var(--card,Canvas)}
.kv-ghost .lids{fill:none;stroke:var(--card,Canvas);stroke-width:4;stroke-linecap:round}
.kv-ghost.asleep .body{fill:color-mix(in srgb,var(--muted,#888) 70%,var(--card,Canvas))}

.kv-log-box{position:relative;flex:1 1 0;min-height:90px;display:flex}
.kv-log{flex:1;min-width:0;overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding:28px 20px 12px;scrollbar-width:thin}
.kv-log:focus-visible{outline-offset:-3px!important}
.kv-log>:first-child{margin-top:auto}
.kv-log p{max-width:90%;font-size:15px;line-height:23px;overflow-wrap:anywhere}
.kv-log p b{display:block;font-size:12px;line-height:16px;font-weight:400;color:var(--muted,inherit)}
.kv-log .me{align-self:flex-end;padding:7px 14px 9px;border-radius:16px 16px 4px 16px;background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-log .now{font-size:18px;line-height:27px;color:var(--text-strong,inherit)}
.kv-did{display:flex;align-items:flex-start;gap:6px;font-size:12px;line-height:16px;color:var(--muted,inherit);overflow-wrap:anywhere}
.kv-did b{font-weight:600}
.kv-did .kv-ic{width:14px;height:14px;margin-top:1px}
.kv-cut{display:flex;align-items:center;gap:12px;font-size:12px;line-height:16px;color:var(--muted,inherit);text-align:center}
.kv-cut::before,.kv-cut::after{content:'';flex:1 0 12px;border-top:1px solid var(--border,#8886)}
.kv .kv-newest{position:absolute;left:50%;bottom:8px;transform:translateX(-50%);border-radius:999px;background:var(--bg-elevated,Canvas);box-shadow:inset 0 0 0 1px var(--border-strong,#888)}
.kv-foot{flex:none;display:flex;flex-direction:column;gap:14px;padding:6px 16px 16px}
.kv-keys{display:grid;grid-template-columns:repeat(4,1fr);justify-items:center}
.kv .kv-key{display:flex;flex-direction:column;align-items:center;gap:4px;min-width:60px;padding:0;border:0;background:none;font-size:12px;line-height:16px}
.kv-disc{display:grid;place-items:center;width:48px;height:48px;border-radius:50%;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit)}
.kv-key:hover:not(:disabled) .kv-disc{box-shadow:inset 0 0 0 1px var(--muted,#888)}
.kv-key:disabled .kv-disc{color:var(--muted,inherit)}
.kv-key.on .kv-disc{background:var(--text-strong,CanvasText);color:var(--card,Canvas)}
.kv-key.end .kv-disc{background:var(--danger,#c33);color:var(--danger-fg,#fff)}
.kv-key.end .kv-ic{width:24px;height:24px;fill:currentColor;stroke:none}
.kv-key:focus-visible{outline:0!important}
.kv-key:focus-visible .kv-disc{outline:2px solid var(--accent,currentColor);outline-offset:2px}
.kv-menu-box{position:relative;display:inline-flex;max-width:100%;min-width:0}
.kv-menu{position:absolute;z-index:20;left:0;top:calc(100% + 6px);display:flex;flex-direction:column;width:max-content;min-width:220px;max-width:min(320px,80vw);max-height:min(420px,60vh);overflow-y:auto;padding:6px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,#888);border-radius:12px;box-shadow:var(--shadow-lg,0 12px 28px rgba(0,0,0,.35));color:var(--text,CanvasText)}
.kv-menu.up{top:auto;bottom:calc(100% + 8px);left:auto;right:-60px}
.kv .kv-menu button{display:flex;align-items:center;gap:12px;padding:7px 10px;border:0;border-radius:8px;background:none;font-size:13px;text-align:left}
.kv-menu button span{flex:1;min-width:0;overflow-wrap:anywhere}
.kv-menu button .kv-ic{width:16px;height:16px}
.kv-menu button:hover,.kv-menu button:focus-visible{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-menu :focus-visible{outline-color:var(--accent,currentColor);outline-offset:-2px}
.kv-menu-title{padding:8px 10px 4px;font-size:12px;line-height:16px;color:var(--muted,inherit)}
@container kv (max-width:520px){
.kv-band:not(.mini){height:104px}.kv-band:not(.mini) .kv-band-in{padding:16px 14px 0 74px}.kv .kv-state{font-size:22px;line-height:28px}.kv-time{line-height:28px}
.kv .kv-b{min-height:40px}.kv .kv-b.ans{min-height:44px}.kv-go{width:36px;height:36px}
}
@media (prefers-reduced-motion:reduce){.kv *,.kv-chev{transition:none!important}}
`
