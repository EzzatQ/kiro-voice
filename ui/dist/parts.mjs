// What the call page, the session panel and the small control share: the ghost band, the keys, menus and icons.
// Colours are the host's tokens only, so dark, light and custom themes all work.
import React, { useEffect, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.2.0+dev.20261231.6'
import { listOutputs } from './devices.mjs?v=0.2.0+dev.20261231.6'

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
  page: 'M6 3.500h8l4 4v13H6zM9 12h6M9 16h6',
  mic: 'M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
  micOff: 'M9 9v2a3 3 0 0 0 4.6 2.5M15 10V6a3 3 0 0 0-5.7-1.3M5.5 11a6.5 6.5 0 0 0 10 5.5M18.5 11a6.5 6.5 0 0 1-.7 2.9M12 17.5V21M4 3l16 17',
  pause: 'M9 5.5v13M15 5.5v13', resume: 'M8 5.5v13l10.500-6.500z', more: 'M6 12h.01M12 12h.01M18 12h.01',
  end: 'M3.5 14.5c-1-1-.8-3 .5-4 4.5-3.3 11.5-3.3 16 0 1.3 1 1.5 3 .5 4l-.7.7c-.5.5-1.2.6-1.8.3l-2.3-1.1c-.6-.3-.9-.9-.8-1.5l.2-1.4c-2-.7-4.2-.7-6.2 0l.2 1.4c.1.6-.2 1.2-.8 1.5L6 15.5c-.6.3-1.3.2-1.8-.3z',
  add: 'M12 5v14M5 12h14', less: 'M6 12h12', send: 'M12 19V5M6 11l6-6 6 6', open: 'M13.5 4.5h6v6M19.5 4.5L11 13M10 5.5H5.5v13h13V14',
  talk: 'M5 5h14v10h-8l-4 4v-4H5z', key: 'M15.5 4.5a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM12.5 11.5L5 19M7.5 16.5l2.5 2.5',
  check: 'M5 12.5l4.5 4.5L19 7.5', cross: 'M6 6l12 12M18 6L6 18', search: 'M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15.5 15.5L20 20', down: 'M7 10l5 5 5-5',
  move: 'M12 3v18M3 12h18M9.5 5.5L12 3l2.5 2.5M9.5 18.5L12 21l2.5-2.5M5.5 9.5L3 12l2.5 2.5M18.5 9.5L21 12l-2.5 2.5',
}
export const Icon = ({ name }) => h('svg', { className: 'kv-ic', viewBox: '0 0 24 24', 'aria-hidden': 'true' }, h('path', { d: ICONS[name] }))
export const Chevron = () => h('svg', { className: 'kv-chev', viewBox: '0 0 12 12', 'aria-hidden': 'true' }, h('path', { d: 'M4 2l4 4-4 4' }))

// Nobody presses with a click that was meant for what was here before. Time counts only while the page can be seen, and starts again when `again` changes.
const READ_MS = 1500
export function useSteady(again, onSteady) {
  const [steady, setSteady] = useState(false)
  useEffect(() => {
    let t = 0
    const wait = () => {
      clearTimeout(t)
      setSteady(false)
      if (document.visibilityState !== 'hidden') t = setTimeout(() => { setSteady(true); if (onSteady) onSteady() }, READ_MS)
    }
    wait()
    document.addEventListener('visibilitychange', wait)
    return () => { clearTimeout(t); document.removeEventListener('visibilitychange', wait) }
  }, [again])
  return steady
}

// -- what the call is doing ---------------------------------------------------------------------------------------
const TOOL = { start_task: 'Starting the task', send_to_task: 'Sending it', search_memory: 'Looking in memory', show_card: 'Putting it on screen', put_through: 'Connecting you', stop_task: 'Stopping the task', list_queued: 'Looking at what waits', cancel_queued: 'Taking it back', merge_queued: 'Merging the messages' }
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
// Whose call this is: one session, one Bot, or Kiro Voice for everything.
export function whose(v) {
  const key = v.sessionKey || v.directKey
  if (!key && !v.direct) return { kind: '', name: 'Kiro Voice' }
  const member = v.sessionKey ? v.member : ''
  const [, what = '', called = v.direct] = /^the (Bot|session|task) (.*)$/s.exec(v.direct) || []
  const isBot = !!member || what === 'Bot' || /^(dashboard:)?member-/.test(key) || v.bots.some((b) => b.id === key || 'dashboard:' + b.thread === key)
  return { kind: isBot ? 'Bot' : 'Session', name: called || nameOf(v, key) || member || (isBot ? 'This Bot' : 'This session') }
}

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

// -- the logo -----------------------------------------------------------------------------------------------------
// The band is the logo at full width: its eyes, and waves that are the sound. The lowest edge hangs over what comes
// below. Levels are read once a frame and drawn straight into the paths, so sound never causes a React render.
const SHUT = new Set(['idle', 'connecting', 'reconnecting', 'paused'])
const TONE = { connecting: 'grey', reconnecting: 'grey', paused: 'grey', noanswer: 'warn' }
const loud = (name) => (name === 'speaking' ? store.levels.out : name === 'hearing' || name === 'listening' ? store.levels.in : 0)
const REST = { thinking: 0.12, checking: 0.12, connecting: 0.1, reconnecting: 0.1, listening: 0.05, noanswer: 0.05, speaking: 0.15, hearing: 0.1 }

// One wavy edge across the band, as points from left to right. `long`: how wide a wave is, in pixels. `gap`: pixels from
// point to point, the same in every window, so a wide one has more points and not longer pieces.
function edge(W, y0, amp, long, t, gap) {
  const waves = Math.max(2, Math.round(W / long))
  const steps = Math.max(4, Math.ceil(W / gap))
  return Array.from({ length: steps + 1 }, (_, i) => {
    const u = i / steps
    return [W * u, y0 + amp * Math.sin(u * Math.PI * 2 * waves - t) * (0.65 + 0.35 * Math.sin(u * 5 - t * 0.4))]
  })
}
const at = ([x, y]) => `${x.toFixed(1)} ${y.toFixed(2)}`
// A curve along the points, without corners. It is the same from either end, and a line of lower points never crosses it.
const curve = (list) => at(list[0]) + list.slice(1, -1).map((p, i) => { const q = list[i + 2]; return `Q${at(p)} ${at(i + 3 === list.length ? q : [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2])}` }).join('')
// The body, and the two darker waves in it. All end at the same lowest edge.
export function bandPaths(W, H, level, t, mini) {
  const amp = (mini ? 2.5 : 4) + (mini ? 5 : 11) * level
  const gap = mini ? 4 : 6
  const hem = edge(W, H - (mini ? -1 : 2), amp, mini ? 44 : 64, t, gap)
  const under = curve([...hem].reverse())
  const wave = (up, long, turn) => `M${curve(edge(W, H - up, amp * 0.8 + (mini ? 0.5 : 2), long, turn, gap).map(([x, y], i) => [x, Math.min(y, hem[i][1])]))}L${under}Z`
  return [`M0 0H${W}L${under}Z`, wave(mini ? 9 : 25, mini ? 90 : 150, t * 0.7 + 2), wave(mini ? 4 : 12, mini ? 70 : 115, t * 0.85)]
}

let fills = 0 // a gradient is found by its id, and one page shows several
const useFill = () => useState(() => `kv-fill-${++fills}`)[0]
const Fill = ({ id }) => h('defs', null, h('linearGradient', { id, x1: 0, y1: 0, x2: 0, y2: 1 }, h('stop', { className: 'from', offset: 0 }), h('stop', { className: 'to', offset: 0.8 })))

export function Band({ name, tone = TONE[name] || '', mini = false, className = '', children, ...rest }) {
  const box = useRef(null)
  const fill = useFill()
  const shut = SHUT.has(name)
  useBeforePaint(() => {
    const el = box.current
    if (!el || !el.clientWidth) return undefined
    const [body, back, front, face] = ['.body', '.back', '.front', '.face'].map((s) => el.querySelector(s))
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
      const paths = bandPaths(W, el.clientHeight, level, t, mini)
      for (const [i, path] of [body, back, front].entries()) path.setAttribute('d', paths[i])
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
    h('svg', { className: 'kv-wave', 'aria-hidden': 'true' }, h(Fill, { id: fill }), h('path', { className: 'body', fill: `url(#${fill})` }), h('path', { className: 'back' }), h('path', { className: 'front' }),
      h('path', { className: 'face' + (shut ? ' shut' : '') })),
    h('div', { className: 'kv-band-in' }, children))
}

// The logo in a circle, standing still: beside a card, or asleep before the first call. The shapes are those of assets/icon.svg.
export function Ghost({ asleep = false, className = '' }) {
  const fill = useFill()
  return h('svg', { className: `kv-ghost ${asleep ? 'asleep' : ''} ${className}`, viewBox: '0 0 512 512', 'aria-hidden': 'true' }, h(Fill, { id: fill }),
    h('path', { className: 'body', fill: `url(#${fill})`, d: 'M0 0H512V512H0z' }),
    h('path', { className: 'back', d: 'M-106 350C-59 350 -25 398 22 398S103 350 150 350S231 398 278 398S359 350 406 350S487 398 534 398V512H-106z' }),
    h('path', { className: 'front', d: 'M-84 456C-37 456 -3 414 44 414S125 456 172 456S253 414 300 414S381 456 428 456S509 414 556 414V512H-84z' }),
    h('path', asleep ? { className: 'lids', d: 'M123 212q47 44 94 0M295 212q47 44 94 0' } : { className: 'eyes', d: 'M123 212a47 75 0 1 0 94 0a47 75 0 1 0-94 0zM295 212a47 75 0 1 0 94 0a47 75 0 1 0-94 0z' }))
}

// The band of a call: what it does, how long it runs, who is on the line and whether the microphone is open.
// Who hears you, on one line. In a narrow band only the name stays in sight.
export const TalkingTo = ({ name }) => h('span', { className: 'kv-whom' }, h('span', { className: 'kv-pre' }, 'Talking to '), name)

// The line that says whose call this is.
export function Whose({ v, className = '' }) {
  const { kind, name } = whose(v)
  return h('div', { className: 'kv-whose ' + className, title: name }, h('span', { className: 'kv-sr' }, 'Call with '), kind && h('span', { className: 'kv-tag' }, kind), ' ', h('strong', null, name))
}

export function CallBand({ v, who, label, sub, tone }) {
  const [name, says, under] = usePhase(v)
  const live = inCall(v)
  const off = v.muted || (v.status === 'reconnecting' && !v.mic) // a call that broke off has let go of the microphone
  return h(Band, { name, tone, className: v.noMic ? 'typed' : '' },
    h('div', { className: 'kv-state', role: 'status' }, label || says),
    live && v.since > 0 ? h(Timer, { since: v.since }) : h('span'),
    h('div', { className: 'kv-sub' }, sub || under || who),
    live && !v.starting && (v.noMic ? h('button', { type: 'button', className: 'kv-who on', onClick: () => store.micOn() }, h(Icon, { name: 'micOff' }), 'Turn on mic')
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

// -- the topic ----------------------------------------------------------------------------------------------------
const NOW = { busy: 'Talking about', asked: 'Waits for your answer', stay: 'Staying here' }
// Put through to somebody, only that one's own things come forward. The rest waits in Kiro Voice.
export const isHere = (v) => (x) => !v.direct || !v.flow || !v.flow.line || [v.flow.line, v.directKey].includes(x.session)
const updates = (n) => (n === 1 ? '1 update' : `${n} updates`)
export const awaySays = (v) => (v.direct && v.flow && v.flow.fresh > 0 ? `${updates(v.flow.fresh)} in Kiro Voice` : '')
// The way back, with the only sign that something waits there.
export const Back = ({ v, className = 'kv-b' }) => {
  const n = awaySays(v) ? v.flow.fresh : 0
  return h('button', { type: 'button', className: className + ' kv-back', onClick: () => store.connect('') }, 'Back to Kiro Voice', n > 0 && ' ', n > 0 && h('span', { className: 'kv-back-n' }, `${n} new`))
}
// Quiet, and something waits. After a question it is just as quiet, only for longer.
export const canMove = (v) => !!v.flow && ['rest', 'asked'].includes(v.flow.phase) && !!v.flow.next && !v.paused
// How long until the next update is told. It runs from what is left, also when it is drawn again.
export function RunsOut({ flow }) {
  const [drawn] = useState(Date.now)
  return flow.until > 0 && h('i', { className: 'kv-topic-r', 'aria-hidden': 'true', style: { animationDuration: flow.left + 's', animationDelay: Math.min(0, flow.until - flow.left * 1000 - drawn) + 'ms' } })
}
// One line: what the call is about, what waits elsewhere, and whether this is a good moment to move on.
export function TopicLine({ v, mini = false, onNeeds }) {
  const f = v.flow
  if (!f || (!f.title && !f.next && !f.approval)) return null
  const quiet = canMove(v)
  const phase = v.direct && f.phase === 'stay' ? 'busy' : f.phase // put through, nobody asked to stay
  const rest = quiet && f.phase === 'rest'
  const pill = f.approval ? { className: 'kv-topic-n key', says: f.approval.count > 1 ? `${f.approval.count} approvals` : 'Approval waits' } : f.fresh > 0 && !rest && !f.line ? { className: 'kv-topic-n', says: `${f.fresh} new` } : null
  const inPill = pill && [f.approval && h(Icon, { key: 'i', name: 'key' }), pill.says]
  return h('div', { className: `kv-topic ${rest ? 'rest' : phase} ${mini ? 'mini' : ''}` },
    h('div', { className: 'kv-topic-t', role: 'status' }, (rest || f.title) && h('small', null, rest ? 'Good moment to move on' : NOW[phase] || NOW.busy), h('strong', null, rest ? `Next: ${f.next.title}` : f.title || 'Updates wait')),
    pill && (onNeeds ? h('button', { type: 'button', className: pill.className, 'aria-label': `${pill.says}. Show what needs you`, onClick: onNeeds }, inPill) : h('span', { className: pill.className }, inPill)),
    !quiet && f.next && h('button', { type: 'button', className: 'kv-b', title: `Next: ${f.next.title}`, onClick: store.next }, 'Next'),
    quiet && h(RunsOut, { key: f.until, flow: f }))
}
// Only when it is quiet and something waits.
export const MoveOn = ({ v, mini = false }) => canMove(v) && h('div', { className: 'kv-moveon' + (mini ? ' mini' : ''), role: 'group', 'aria-label': 'Stay or move on' },
  h('button', { type: 'button', className: 'kv-b', onClick: store.stayOn }, 'Stay on this'), h('button', { type: 'button', className: 'kv-b main', onClick: store.next }, 'Next'))

export function useCaptions() {
  const [on, setOn] = useState(read(CAPTIONS_KEY, '1') === '1')
  return [on, () => { write(CAPTIONS_KEY, on ? '0' : '1'); setOn(!on) }]
}

// Short answers sit side by side; as soon as one is a sentence, each gets its own line.
export const Choices = ({ list, about, busy, onPick }) => h('div', { className: 'kv-acts' + (list.some((c) => c.length > 24) ? ' long' : ''), role: 'group', 'aria-label': `Answers for ${about}` },
  list.map((c) => h('button', { key: c, type: 'button', className: 'kv-b ans', disabled: busy, onClick: () => onPick(c) }, c)))

// Everything said. It follows the newest line unless the person scrolled up to read.
const DID = { list_open: () => 'Checked your sessions', read_session: (x) => (x ? `Read ${x}` : 'Read a session'), read_result: (x) => (x ? `Read the result of ${x}` : 'Read a result'),
  start_task: (x) => (x ? `Asked ${x}` : 'Started a task'), send_to_task: (x) => (x ? `Sent to ${x}` : 'Sent'), search_memory: () => 'Looked in memory', stop_task: (x) => (x ? `Stopped ${x}` : 'Stopped a task'), hide_card: () => 'Took it off your screen',
  list_queued: () => 'Checked what waits', cancel_queued: (x) => (x ? `Cancelled a waiting message to ${x}` : 'Cancelled a waiting message'), merge_queued: (x) => (x ? `Merged the waiting messages to ${x}` : 'Merged the waiting messages') }

// What was sent along. A picture shows itself; if the browser cannot, its name stays.
function Sent({ line, onSize }) {
  const [bad, setBad] = useState(false)
  return h('p', { className: 'me' }, h('b', { className: 'kv-sr' }, 'You sent: '), line.url && !bad ? h('img', { src: line.url, alt: line.text, onLoad: onSize, onError: () => setBad(true) }) : [h(Icon, { key: 'i', name: 'add' }), line.text])
}
// The start of what comes next: more would push the words that are being said out of view.
export const ahead = (text, most = 240) => (text.length > most ? text.slice(0, most).replace(/\s\S*$/, '') + ' …' : text)
export function Transcript({ lines, live, planned = '' }) {
  const ref = useRef(null)
  const [reading, setReading] = useState(false)
  const last = lines[lines.length - 1]
  const newest = () => { if (ref.current) ref.current.scrollTop = ref.current.scrollHeight }
  useBeforePaint(() => { if (!reading) newest() }, [lines.length, last && last.text, planned])
  useEffect(() => { // the pane changes its size when a card appears or the window does
    if (!ref.current || typeof ResizeObserver === 'undefined') return undefined
    const seen = new ResizeObserver(() => { if (!reading) newest() })
    seen.observe(ref.current)
    return () => seen.disconnect()
  }, [reading])
  const spoken = lines.filter((l) => l.role === 'user' || l.role === 'assistant')
  const open = planned && spoken[spoken.length - 1]
  const goesOn = open && open.role === 'assistant' && !open.done
  const now = live && (!planned || goesOn) && spoken[spoken.length - 1]
  const plan = planned && h('span', { className: 'plan' }, ahead(planned))
  return h('div', { className: 'kv-log-box' },
    h('div', { ref, className: 'kv-log', role: 'log', 'aria-label': 'Conversation', 'aria-live': 'off', tabIndex: 0,
      onScroll: (e) => { const el = e.currentTarget; setReading(el.scrollHeight - el.scrollTop - el.clientHeight >= 40) } },
    lines.map((l, i) => {
      if (l.role === 'break') return h('div', { key: i, className: 'kv-cut' }, l.text)
      if (l.role === 'did') return DID[l.name] ? h('div', { key: i, className: 'kv-did' }, h(Icon, { name: 'check' }), DID[l.name](l.text)) : null
      if (l.role === 'sent') return h('div', { key: i, className: 'kv-did' }, h(Icon, { name: 'check' }), h('span', null, h('b', null, l.queued ? 'Sent, waits its turn: ' : 'Sent: '), l.text))
      if (l.role === 'file') return h(Sent, { key: i, line: l, onSize: () => { if (!reading) newest() } })
      const who = l.role === 'user' ? 'me' : 'it'
      return h('p', { key: i, className: who + (l === now ? ' now' : '') }, h('b', { className: who === 'me' ? 'kv-sr' : '' }, who === 'me' ? 'You: ' : 'Kiro'), l.text.trim(), goesOn && l === open && [' ', h(React.Fragment, { key: 'p' }, plan)])
    }), planned && !goesOn && h('p', { key: 'planned', className: 'it now' }, h('b', null, 'Kiro'), plan)),
    reading && h('button', { type: 'button', className: 'kv-b kv-newest', onClick: () => { setReading(false); newest() } }, 'Newest line'))
}

export const CSS = `
.kv,.kv *{box-sizing:border-box}
/* One purple, the logo's, in place of the accent of the dashboard. --accent fills; --accent-ink is for lines and words. */
.kv{--accent:#8238f7;--accent-fg:#fff;--accent-hover:#6f28e0;--accent-subtle:#8238f733;--accent-ink:#8238f7}
@supports (color:light-dark(#000,#fff)){.kv{--accent-subtle:light-dark(#8238f721,#8238f738);--accent-ink:light-dark(#8238f7,#a360ff)}}
.kv{color:var(--text,CanvasText);font-size:14px;line-height:20px;container:kv / inline-size}
.kv h1,.kv h2,.kv h3,.kv p,.kv ul,.kv ol{margin:0;padding:0;list-style:none}
.kv h1{font-size:24px;line-height:32px;font-weight:700;letter-spacing:-.01em;color:var(--text-strong,inherit)}
.kv h2{font-size:14px;line-height:20px;font-weight:600;color:var(--text-strong,inherit)}
.kv h2.big{font-size:20px;line-height:26px}
.kv h2 i{margin-left:6px;font-style:normal;font-weight:400;color:var(--muted,inherit)}
.kv button{font:inherit;color:inherit;cursor:pointer}
.kv button:disabled{cursor:default}
.kv :focus-visible{outline:2px solid var(--accent-ink,currentColor);outline-offset:2px;scroll-margin:12px}
.kv small{font-size:12px;line-height:16px;color:var(--muted,inherit)}
.kv-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.kv .kv-b{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-height:32px;padding:5px 12px;border:0;border-radius:8px;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text,inherit);font-size:13px;text-decoration:none;white-space:nowrap}
.kv .kv-b:hover:not(:disabled){box-shadow:inset 0 0 0 1px var(--muted,#888)}
.kv .kv-b.main{background:var(--accent,#8238f7);color:var(--accent-fg,#fff);font-weight:600}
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
.kv-field:focus-within{outline:2px solid var(--accent-ink,currentColor);outline-offset:1px}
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
.kv-pane>.kv-band{container:band/inline-size}
@container band (max-width:400px){.kv-pane>.kv-band .kv-band-in{padding-left:74px;padding-right:14px}.typed .kv-pre{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}}
.kv-pane>.kv-band .kv-wave{border-radius:15px 15px 0 0;clip-path:inset(0 0 -20px 0 round 15px 15px 0 0)}
.kv-wave{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible}
/* The purples of the logo, whatever the accent of the dashboard is. While it speaks, the band is the logo itself;
   its top is a little darker than in the icon, for the white words on it. Quiet, it is a tint of the same colours. */
.kv-band,.kv-ghost{--from:#a360ff;--to:#8238f7;--back:#6322cb;--front:#3c1186;--eyes:#fff}
.kv-band{--page:var(--card,Canvas);--ink:#8238f7;--from:color-mix(in srgb,var(--ink) 20%,var(--page));--to:color-mix(in srgb,var(--ink) 30%,var(--page));--back:color-mix(in srgb,var(--ink) 48%,var(--page));--front:color-mix(in srgb,var(--ink) 72%,var(--page));--eyes:color-mix(in srgb,var(--ink) 45%,var(--text-strong,CanvasText))}
.kv-band.speaking{--from:#8e48ff;--to:#7a30f0;--back:#6322cb;--front:#3c1186;--eyes:#fff;color:#fff}
.kv-band.grey{--ink:var(--muted,#888)}
.kv-band.warn{--ink:var(--warn,#a80)}
.kv-ghost.asleep{--from:#8d7aa8;--to:#77639a;--back:#5d4a80;--front:#3f3060}
:is(.kv-band,.kv-ghost) .from{stop-color:var(--from)}
:is(.kv-band,.kv-ghost) .to{stop-color:var(--to)}
:is(.kv-band,.kv-ghost) .back{fill:var(--back)}
:is(.kv-band,.kv-ghost) .front{fill:var(--front)}
.kv-band .face,.kv-ghost .eyes{fill:var(--eyes)}
.kv-band .face.shut,.kv-ghost .lids{fill:none;stroke:var(--eyes);stroke-linecap:round}
.kv-band .face.shut{stroke-width:3.5}
.kv-ghost .lids{stroke-width:26}
.kv-ghost{border-radius:50%}
.kv-band-in{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:2px 12px;padding:22px 20px 0 92px}
/* The words above and the time share one row, who hears you and the microphone the next: a wide one takes nothing from the other row. */
.kv-band-in>.kv-state{grid-column:1/3}
.kv-band-in>.kv-sub:nth-child(3){grid-column:1}
.kv-band-in>:nth-child(4){grid-column:2/4;justify-self:end}
.kv-whom{display:block;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv .kv-who.on{max-width:none;margin-right:-6px;white-space:nowrap}
.kv .kv-state{font-size:26px;line-height:32px;font-weight:600;text-wrap:balance}
.kv h2.kv-state{color:inherit;font-size:22px;line-height:28px}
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

.kv-topic{position:relative;flex:none;display:flex;align-items:center;gap:10px;min-height:56px;margin:26px 12px 0;padding:8px 8px 8px 14px;border-radius:12px;background:var(--bg-elevated,Canvas);box-shadow:inset 0 0 0 1px var(--border-strong);overflow:hidden}
.kv-topic-t{flex:1;min-width:0;display:grid}
.kv-topic strong{font-size:15px;line-height:20px;font-weight:600;color:var(--text-strong);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kv .kv-topic.rest{background:var(--accent-subtle);box-shadow:inset 0 0 0 1.5px var(--accent-ink)}
.kv .kv-topic.rest small{color:var(--text-strong)}
.kv-topic-r{animation:kv-run linear both;position:absolute;left:0;bottom:0;height:4px;background:var(--accent)}
.kv-topic-n{display:inline-flex;align-items:center;gap:4px;font-size:13px;font-weight:600;white-space:nowrap;color:var(--text)}
.kv-topic-n.key{padding:4px 9px 4px 6px;border-radius:999px;background:var(--warn);color:var(--warn-fg)}
.kv-topic-n .kv-ic{width:16px;height:16px}
.kv-whose{flex:none;display:flex;align-items:center;gap:8px;min-width:0}
.kv-whose strong{min-width:0;overflow:hidden;font-size:15px;line-height:20px;font-weight:600;color:var(--text-strong,inherit);text-overflow:ellipsis;white-space:nowrap}
.kv-moveon{flex:none;display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:0 12px 10px;padding:10px;border-radius:14px;background:var(--bg-elevated,Canvas);box-shadow:inset 0 0 0 1px var(--border-strong),0 8px 24px rgba(0,0,0,.3)}
.kv .kv-moveon .kv-b{min-height:44px;font-size:15px;font-weight:600;border-radius:10px}
.kv-moveon.mini{margin:10px 14px 0;padding:0;background:none;box-shadow:none}
.kv.kvf .kv-moveon .kv-b{min-height:38px;font-size:14px}
.kv-topic-b{display:flex;gap:6px}
.kv-back-n{margin-left:8px;padding-left:8px;border-left:1px solid var(--border-strong,var(--border,#888));font-weight:400;font-variant-numeric:tabular-nums}
.kv-topic-b:empty{display:none}
.kv-topic+.kv-seg.wide{margin-top:10px}
.kv-pane>.kv-topic+.kv-in .kv-log{margin-top:8px;padding-top:14px}
.kv-topic.mini{margin:22px 10px 0;padding:6px 6px 6px 12px;min-height:50px}
.kv-topic.mini+.kvf-text{padding-top:10px}
.kv-topic.mini strong{font-size:14px}
@media(max-height:640px){.kv-moveon:not(.mini){padding:0;margin-bottom:6px;background:none;box-shadow:none}.kv .kv-moveon:not(.mini) .kv-b{min-height:34px;font-size:14px}.kv-pane>.kv-band{height:96px}.kv-pane>.kv-band .kv-band-in{padding-top:12px}.kv-pane>.kv-topic{margin-top:18px;min-height:44px;padding-top:4px;padding-bottom:6px}.kv-pane>.kv-topic small{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}}
.kv .kv-tag{flex:none;padding:1px 8px;border-radius:999px;font-size:12px;line-height:18px;font-weight:600;color:var(--accent-ink);box-shadow:inset 0 0 0 1px var(--accent-ink)}
@keyframes kv-run{from{width:100%}to{width:0}}
.kv button.kv-topic-n{font-weight:600;min-height:40px;padding:0 8px;margin:0 -4px;border:0;border-radius:8px;background:none}
.kv button.kv-topic-n:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv button.kv-topic-n.key{min-height:30px;margin:0;padding:0 9px 0 6px;border-radius:999px;background:var(--warn,#a80)}

.kv-log-box{position:relative;flex:1 1 0;min-height:90px;display:flex}
.kv-log{position:relative;flex:1;min-width:0;overflow-y:auto;display:flex;flex-direction:column;gap:12px;padding:28px 20px 12px;scrollbar-width:thin}
.kv-log{-webkit-mask-image:linear-gradient(transparent,#000 20px);mask-image:linear-gradient(transparent,#000 20px)}
.kv-log:focus-visible{-webkit-mask-image:none;mask-image:none;outline-offset:-3px!important}
.kv-log>:first-child{margin-top:auto}
.kv-log p{max-width:90%;font-size:15px;line-height:23px;overflow-wrap:anywhere}
.kv-log p b{display:block;font-size:12px;line-height:16px;font-weight:400;color:var(--muted,inherit)}
.kv-log .me{align-self:flex-end;padding:7px 14px 9px;border-radius:16px 16px 4px 16px;background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-log p img{display:block;max-width:100%;max-height:160px;border-radius:8px}
.kv-log p .kv-ic{width:16px;height:16px;margin-right:6px;vertical-align:-3px}
.kv-log .plan,.kvf-text .plan{color:var(--muted,inherit)}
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
.kv-key:focus-visible .kv-disc{outline:2px solid var(--accent-ink,currentColor);outline-offset:2px}
.kv-menu-box{position:relative;display:inline-flex;max-width:100%;min-width:0}
.kv-menu{position:absolute;z-index:20;left:0;top:calc(100% + 6px);display:flex;flex-direction:column;width:max-content;min-width:220px;max-width:min(320px,80vw);max-height:min(420px,60vh);overflow-y:auto;padding:6px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,#888);border-radius:12px;box-shadow:var(--shadow-lg,0 12px 28px rgba(0,0,0,.35));color:var(--text,CanvasText)}
.kv-menu.up{top:auto;bottom:calc(100% + 8px);left:auto;right:-60px}
.kv .kv-menu button{display:flex;align-items:center;gap:12px;padding:7px 10px;border:0;border-radius:8px;background:none;font-size:13px;text-align:left}
.kv-menu button span{flex:1;min-width:0;overflow-wrap:anywhere}
.kv-menu button .kv-ic{width:16px;height:16px}
.kv-menu button:hover,.kv-menu button:focus-visible{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-menu :focus-visible{outline-color:var(--accent-ink,currentColor);outline-offset:-2px}
.kv-menu-title{padding:8px 10px 4px;font-size:12px;line-height:16px;color:var(--muted,inherit)}
@container kv (max-width:520px){
.kv-band:not(.mini){height:104px}.kv-band:not(.mini) .kv-band-in{padding:16px 14px 0 74px}.kv .kv-state{font-size:22px;line-height:28px}.kv-time{line-height:28px}
.kv .kv-b{min-height:40px}.kv .kv-b.ans{min-height:44px}.kv-go{width:36px;height:36px}
}
@media (prefers-reduced-motion:reduce){.kv *,.kv-chev{transition:none!important}}
`
