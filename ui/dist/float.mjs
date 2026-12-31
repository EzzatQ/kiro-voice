// The call away from its page: a small control on every other dashboard page, and beside a chat whose Voice tab is closed. The call itself lives in store.mjs, so
// the page may close; this draws its own React root on the document body, which no route change removes.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.2.0+dev.20261231.6'
import { ahead, awaySays, Back, Band, CAPTIONS_KEY, CSS as PARTS, Ghost, Icon, MoveOn, RunsOut, Timer, TopicLine, canMove, inCall, isHere, read, showFocused, useBeforePaint, usePhase, Whose, whose, write } from './parts.mjs?v=0.2.0+dev.20261231.6'
import { Answer, CSS as BOARD, waiting } from './board.mjs?v=0.2.0+dev.20261231.6'
import { openVoiceTab, shown, subscribe as onTab } from './voice-tab.mjs?v=0.2.0+dev.20261231.6'
import { trouble } from './trouble.mjs?v=0.2.0+dev.20261231.6'

const h = React.createElement
const LS_AT = 'kiro-voice.floatAt'
const LS_SMALL = 'kiro-voice.floatSmall'
const EDGE = 8
const STEP = 24
const TAIL = 110
const BACK_MS = 1200 // after the answer, before the opened control is a button again
const DRAG = 5 // a press that moves less is a click
const GAP = 14 // between the minimized control and what pops up out of it

let root = null
let forAnswer = false // opened from the minimized button while something was asked: it goes back by itself
let onOpen = () => {}
let goTo = null
let tellUser = null
let api = null
let atHome = false // the call page is on screen and has its own controls
const listeners = new Set()
const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }

// The Kiro Voice page calls this when it shows or leaves the call.
export function setHome(home, open, client, navigate) {
  atHome = home
  if (client) api = client
  if (open) onOpen = open
  if (navigate) goTo = navigate
  listeners.forEach((fn) => fn())
  if (!home && !root) mount()
}

// Talk on a session or Bot calls this, and its Voice tab.
export function setSession({ api: client, navigate, notify }) {
  api = client
  goTo = navigate
  tellUser = notify
  if (!root) mount()
}

// Where the whole call shows: its page, or for one session the Voice tab beside the chat.
function openCall() {
  const v = store.getState()
  if (!v.sessionKey) { onOpen(); return }
  if (!inCall(v)) { goTo('/apps/kiro-voice'); return } // the chat may be gone from the screen
  openVoiceTab(v.sessionKey).then((ok) => { if (!ok) tellUser('The side panel did not open. Open it yourself and choose Kiro Voice there.', { type: 'info' }) })
}
// A call with one session is about that one: what waits elsewhere is for Kiro Voice.
const needs = (v) => (v.sessionKey ? [] : waiting(v).filter((x) => !x.chose))

async function mount() {
  root = document.createElement('div')
  root.dataset.kiroVoiceFloat = ''
  document.body.appendChild(root)
  const { createRoot } = await import('react-dom/client')
  createRoot(root).render(h(Float))
}

const between = (n, room) => Math.max(EDGE, Math.min(n, room - EDGE))
const inside = (at, box) => ({ x: between(at.x, window.innerWidth - box.width), y: between(at.y, window.innerHeight - box.height) })
// A place is kept from the nearer edge, `y` from the top or `b` from the bottom. So the control grows away from that
// edge when something is asked, and goes back when that is over.
const placeOf = ({ x, y }, box) => (y + box.height / 2 > window.innerHeight / 2 ? { x, b: window.innerHeight - y - box.height } : { x, y })
const shownAt = (at, box) => ({ x: between(at.x, window.innerWidth - box.width), ...('b' in at ? { b: between(at.b, window.innerHeight - box.height) } : { y: between(at.y, window.innerHeight - box.height) }) })
const savedAt = () => { try { const a = JSON.parse(read(LS_AT, '')); return Number.isFinite(a.x) && (Number.isFinite(a.y) || Number.isFinite(a.b)) ? a : null } catch (_) { return null } }
// The newest words matter: a long line loses its start.
export const tail = (text) => { const t = text.trim(); return t.length > TAIL ? '… ' + t.slice(-TAIL).replace(/^\S*\s/, '') : t }

const Act = ({ icon, label, tone = '', ...rest }) => h('button', { type: 'button', className: 'kvf-act ' + tone, 'aria-label': label, title: label, ...rest }, h(Icon, { name: icon }))

function Float() {
  const v = useSyncExternalStore(store.subscribe, store.getState)
  const home = useSyncExternalStore(subscribe, () => atHome)
  const [, again] = useState(0)
  const [small, setSmall] = useState(() => read(LS_SMALL, '0') === '1')
  const resize = (on, box, byItself = false) => { forAnswer = false; turned = { ...turn(on, box.getBoundingClientRect()), focus: !byItself || box.contains(document.activeElement) }; write(LS_SMALL, on ? '1' : '0'); setSmall(on) }
  const away = useRef(false) // a call ran while its page was closed: if it breaks off, say so here
  const beside = useSyncExternalStore(onTab, () => !!v.sessionKey && shown(v.sessionKey)) // its Voice tab shows it
  const live = !beside && inCall(v)
  if (home || beside) away.current = false
  else if (live && (v.stay || v.since > 0)) away.current = true // Talk tells by itself why a call did not start
  if (home) return null
  if (live) return h(small ? Mini : Panel, { v, resize })
  const wrong = away.current && !beside ? trouble(v) : null
  if (!wrong) return null
  const dismiss = () => { away.current = false; again((n) => n + 1) }
  const acts = h('div', { className: 'kv-acts kvf-end' }, h('button', { type: 'button', className: 'kv-b main', onClick: openCall }, 'Open Kiro Voice'),
    h('button', { type: 'button', className: 'kv-b text', onClick: dismiss }, 'Dismiss'))
  if (small) return h(Frame, { small }, h(Pop, { title: wrong.title, text: wrong.text, alert: true }, acts), h(Face, { asleep: true, says: wrong.title, onClick: openCall, label: 'Open Kiro Voice' }))
  return h(Frame, null, h(Band, { name: 'idle', tone: wrong.tone, mini: true }, h('span', { className: 'kvf-state', role: 'alert' }, wrong.title)),
    h('p', { className: 'kvf-text' }, wrong.text), acts)
}

// Where the control goes when it changes its size: it keeps its lower right corner. Opened and minimized again
// without being moved, it returns to where it was, also when there was no room for that corner.
let turned = null
let before = null
function turn(small, r) {
  const back = small && before
  before = small ? null : { x: r.left, y: r.top }
  return { at: savedAt() && (back || { right: r.right, bottom: r.bottom }) }
}

// The box that can be moved: by hand anywhere but on its buttons, or with the arrow keys. Minimized, the button is all
// there is, so it can be dragged too.
function Frame({ children, small = false }) {
  const box = useRef(null)
  const grab = useRef(null)
  const [at, setAt] = useState(savedAt) // null = the corner it starts in
  const wish = useRef(at) // where it was put; it can be shown elsewhere while there is no room
  const dragged = useRef(false)
  const place = (next) => { const r = box.current.getBoundingClientRect(); wish.current = placeOf(inside(next, r), r); setAt(wish.current); return wish.current }
  const here = () => { const r = box.current.getBoundingClientRect(); return { x: r.left, y: r.top } }
  // A smaller window, or a line more of text, must not push it off the screen.
  useBeforePaint(() => {
    if (turned) {
      const { at: to, focus } = turned
      turned = null
      if (to) { const r = box.current.getBoundingClientRect(); write(LS_AT, JSON.stringify(place('right' in to ? { x: to.right - r.width, y: to.bottom - r.height } : to))) }
      if (focus) box.current.querySelector('.kvf-turn').focus({ preventScroll: true })
    }
    const fit = () => setAt((a) => { if (!wish.current) return a; const n = shownAt(wish.current, box.current.getBoundingClientRect()); return a && n.x === a.x && n.y === a.y && n.b === a.b ? a : n })
    fit()
    const resized = () => { fit(); popUp(box.current) }
    const size = new ResizeObserver(resized)
    size.observe(box.current)
    window.addEventListener('resize', resized)
    return () => { size.disconnect(); window.removeEventListener('resize', resized) }
  }, [])
  useBeforePaint(() => popUp(box.current))
  const down = (e) => {
    dragged.current = false
    if (e.button !== 0 || e.target.closest('button:not(.kvf-grip,.kvf-face),.kvf-pop')) return
    const p = here()
    const face = e.target.closest('.kvf-face')
    grab.current = { x: e.clientX - p.x, y: e.clientY - p.y, from: face && { x: e.clientX, y: e.clientY } }
    const holder = face || box.current // the button keeps its own click
    holder.setPointerCapture(e.pointerId)
  }
  const move = (e) => {
    const g = grab.current
    if (!g) return
    if (g.from) {
      if (Math.hypot(e.clientX - g.from.x, e.clientY - g.from.y) < DRAG) return
      g.from = null
      dragged.current = true
    }
    place({ x: e.clientX - g.x, y: e.clientY - g.y })
  }
  const up = () => {
    if (grab.current && !grab.current.from) { before = null; write(LS_AT, JSON.stringify(wish.current || here())) }
    grab.current = null
  }
  // The end of a drag is no press.
  const click = (e) => { if (dragged.current) { dragged.current = false; e.stopPropagation(); e.preventDefault() } }
  const arrows = (e) => {
    const d = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] }[e.key]
    if (!d) return
    e.preventDefault()
    before = null
    const p = here()
    write(LS_AT, JSON.stringify(place({ x: p.x + d[0], y: p.y + d[1] })))
  }
  return h('section', { ref: box, className: 'kv kvf' + (small ? ' small' : ''), onFocus: showFocused, 'aria-label': 'Kiro Voice call', style: at ? { left: at.x, right: 'auto', top: 'b' in at ? 'auto' : at.y, bottom: 'b' in at ? at.b : 'auto' } : undefined,
    onPointerDown: down, onPointerMove: move, onPointerUp: up, onPointerCancel: up, onClickCapture: click }, h('style', null, PARTS + BOARD + CSS), children,
  h('button', { type: 'button', className: 'kvf-grip', 'aria-label': 'Move with the arrow keys', onKeyDown: arrows }, h(Icon, { name: 'move' })))
}

// What is said about the call in a few words, for the open control and the minimized one.
function useSays(v) {
  const [name, says] = usePhase(v)
  return [name, v.muted && !v.paused ? 'You are muted' : says]
}
// Something waits for an answer right now, and shows here.
const asks = (v, items) => !!(v.error || v.pending || asked(v, items) || canMove(v))
const asked = (v, items) => v.about && items.find((x) => x.task === v.about && x.choices.length > 0 && isHere(v)(x))
const HOLD = 'A message waits for your OK. Open the call to send it.'

function Panel({ v, resize }) {
  const [name, label] = useSays(v)
  const captions = read(CAPTIONS_KEY, '1') === '1'
  const lines = captions ? v.lines.filter((l) => (l.role === 'user' || l.role === 'assistant') && l.text.trim()).slice(-2) : []
  const plan = captions && v.planned && h('span', { className: 'plan' }, ahead(v.planned, TAIL))
  const latest = lines[lines.length - 1]
  const goesOn = plan && latest && latest.role === 'assistant' && !latest.done
  if (plan && !goesOn && lines.length > 1) lines.shift()
  const items = needs(v)
  const about = asked(v, items)
  const waits = asks(v, items) || items.some((x) => x.kind === 'approval' && !closed.has(x.fold) && isHere(v)(x))
  const own = useRef(null)
  useEffect(() => {
    if (waits || !forAnswer) return undefined
    const t = setTimeout(() => { const box = own.current && own.current.closest('.kvf'); if (box && forAnswer) resize(true, box, true) }, BACK_MS)
    return () => clearTimeout(t)
  }, [waits])
  const link = (text, onClick) => h('button', { type: 'button', className: 'kvf-link', onClick }, text)
  return h(Frame, null,
    h(Band, { name, mini: true }, h('span', { className: 'kvf-state', role: 'status' }, label), v.since > 0 && h(Timer, { since: v.since }),
      h('button', { type: 'button', className: 'kvf-min kvf-turn', 'aria-label': 'Minimize', title: 'Minimize', onClick: (e) => resize(true, e.currentTarget.closest('.kvf')) }, h(Icon, { name: 'less' }))),
    h(Whose, { v, className: 'kvf-whose' }),
    h(TopicLine, { v, mini: true, onNeeds: openCall }),
    h('div', { ref: own, className: 'kvf-text' },
      v.error ? h('p', { className: 'kv-err', role: 'alert' }, v.error) : v.pending && h('p', { role: 'alert' }, HOLD),
      lines.map((l, i) => h('p', { key: i, className: l.role === 'user' ? 'me' : 'it' }, h('b', null, l.role === 'user' ? 'You' : 'Kiro'), ' ', tail(l.text), goesOn && l === latest && [' ', h(React.Fragment, { key: 'p' }, plan)])),
      plan && !goesOn && h('p', { className: 'it' }, h('b', null, 'Kiro'), ' ', plan),
      v.direct ? h(Back, { v, className: 'kvf-link' }) : !about && !v.flow && items.length > 0 && link(items.length === 1 ? '1 thing needs you' : `${items.length} things need you`, openCall)),
    about && api && h('div', { className: 'kvf-ask', role: 'group', 'aria-label': about.title }, h('strong', null, about.title), h(Answer, { key: about.fold, item: about, api, small: true })),
    h(MoveOn, { v, mini: true }),
    h('div', { className: 'kvf-acts', onClick: () => { forAnswer = false } }, // who uses it wants it open
      h(Act, { icon: v.muted ? 'micOff' : 'mic', label: v.muted ? 'Unmute' : 'Mute', tone: v.muted ? 'on' : '', disabled: v.noMic, onClick: () => store.setMuted(!v.muted) }),
      h(Act, { icon: v.paused ? 'resume' : 'pause', label: v.paused ? 'Resume' : 'Pause', tone: v.paused ? 'on' : '', disabled: v.starting, onClick: () => store.setPaused(!v.paused) }),
      h(Act, { icon: 'open', label: 'Open the call', onClick: openCall }),
      h(Act, { icon: 'end', label: 'End call', tone: 'end', onClick: () => store.stop('ended') })))
}

// -- minimized ----------------------------------------------------------------------------------------------------
// Only the logo is left. What needs the person pops up out of it, and leaves when it is answered or closed.
const closed = new Set() // what was closed by hand stays closed, also after the control was open
const Face = ({ asleep, speaking, label, says, onClick }) => h('button', { type: 'button', className: 'kvf-face kvf-turn' + (speaking ? ' speaking' : ''), 'aria-label': `${label}. ${says}`, title: says, onClick }, h(Ghost, { asleep }))

function Pop({ title, text, tone = '', alert = false, onClose, children }) {
  return h('div', { className: 'kvf-pop ' + tone, role: 'group', 'aria-label': title, onKeyDown: (e) => { if (e.key === 'Escape' && onClose) { e.stopPropagation(); onClose() } } },
    h('div', { className: 'kvf-pop-in' },
      h('div', { className: 'kvf-pop-t', role: alert ? 'alert' : undefined }, h('strong', null, title), text && h('p', null, text)), children),
    onClose && h('button', { type: 'button', className: 'kvf-x', 'aria-label': `Close: ${title}`, title: 'Close', onClick: onClose }, h(Icon, { name: 'cross' })))
}

// Over the control if there is room, or else under it, and never past the sides. Its tip points at the control.
function popUp(box) {
  const who = box && box.querySelector('.kvf-who')
  if (who) { // the name under the button, never past the sides either
    const { left, width } = box.getBoundingClientRect()
    const x = left + (width - who.offsetWidth) / 2
    who.style.left = Math.max(EDGE, Math.min(x, window.innerWidth - who.offsetWidth - EDGE)) - left + 'px'
  }
  const pop = box && box.querySelector('.kvf-pop')
  if (!pop) return
  const r = box.getBoundingClientRect()
  const [over, under] = [r.top - GAP - EDGE, window.innerHeight - r.bottom - GAP - EDGE]
  pop.style.maxHeight = Math.max(over, under) + 'px'
  const below = pop.offsetHeight > over && under > over
  const x = Math.max(EDGE, Math.min(r.right - pop.offsetWidth, window.innerWidth - pop.offsetWidth - EDGE))
  pop.classList.toggle('below', below)
  pop.style.left = x - r.left + 'px'
  pop.style.setProperty('--tip', r.left + r.width / 2 - x + 'px')
}

function Mini({ v, resize }) {
  const [name, label] = useSays(v)
  const [, again] = useState(0)
  const items = needs(v)
  const about = asked(v, items)
  const keys = items.filter((x) => x.kind === 'approval' && isHere(v)(x))
  const there = awaySays(v)
  const f = v.flow
  const resting = canMove(v)
  const fresh = keys.filter((x) => !closed.has(x.fold))
  const close = (list) => () => { list.forEach((x) => closed.add(x.fold)); again((n) => n + 1) }
  const call = h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b main', onClick: openCall }, 'Open the call'))
  const to = fresh.length === 1 && goTo && fresh[0].open
  const pop = v.error ? h(Pop, { key: 'error', title: 'Something went wrong', text: v.error, alert: true }, call)
    : v.pending ? h(Pop, { key: 'hold', title: 'Your message waits', text: HOLD, alert: true }, call)
      : about && api && !closed.has(about.fold) ? h(Pop, { key: about.fold, title: about.title, text: about.text, onClose: close([about]) }, h(Answer, { item: about, api, small: true }))
        : resting ? h(Pop, { key: 'rest', title: `Next: ${f.next.title}`, text: f.phase === 'asked' ? 'Your answer is still open' : 'Good moment to move on' }, h(MoveOn, { v, mini: true }), h('div', { className: 'kvf-runs' }, h(RunsOut, { key: f.until, flow: f })))
        : fresh.length > 0 && h(Pop, { key: 'keys', tone: 'key', title: fresh.length === 1 ? 'Approval waits' : `${fresh.length} approvals wait`, text: fresh.map((x) => x.title).join(', '), alert: true, onClose: close(fresh) },
          h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b main', onClick: () => (to ? goTo(to) : openCall()) }, to ? 'Open to approve' : 'Open the call')))
  const n = f ? f.fresh : items.length
  const { kind, name: who } = whose(v)
  const off = v.muted || v.noMic
  const says = [label, kind && `call with ${who}`, v.noMic && 'microphone off', keys.length > 0 && (keys.length === 1 ? 'an approval waits' : `${keys.length} approvals wait`),
    there || items.length > 0 && (items.length === 1 ? '1 thing needs you' : `${items.length} things need you`)].filter(Boolean).join(', ')
  return h(Frame, { small: true }, pop,
    h(Face, { asleep: v.paused || v.starting || v.status === 'reconnecting', speaking: name === 'speaking', label: 'Open the call control', says, onClick: (e) => { const back = asks(v, items) || fresh.length > 0; resize(false, e.currentTarget.closest('.kvf')); forAnswer = back } }),
    h('span', { className: 'kv-sr', role: 'status' }, label),
    kind && h('span', { className: 'kvf-who', 'aria-hidden': 'true' }, who),
    off && h('span', { className: 'kvf-dot off', 'aria-hidden': 'true' }, h(Icon, { name: 'micOff' })),
    (n > 0 || keys.length > 0) && h('span', { className: 'kvf-dot' + (keys.length ? ' key' : ''), 'aria-hidden': 'true' }, keys.length ? h(Icon, { name: 'key' }) : n > 99 ? '99+' : n))
}

const CSS = `
.kvf{position:fixed;z-index:45;right:20px;bottom:20px;width:min(320px,calc(100vw - 16px));font-family:var(--font-sans,system-ui,sans-serif);font-size:13px;line-height:19px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,var(--border,#888));border-radius:16px;box-shadow:var(--shadow-lg,0 8px 28px rgba(0,0,0,.3));cursor:grab;touch-action:none;user-select:none}
.kvf:active{cursor:grabbing}
.kvf .kv-band{height:46px}
.kvf .kv-wave{border-radius:15px 15px 0 0;clip-path:inset(0 0 -12px 0 round 15px 15px 0 0)}
.kvf .kv-band-in{display:flex;align-items:center;gap:8px;padding:11px 14px 0 62px}
.kvf-state{flex:1;min-width:0;overflow:hidden;font-size:15px;line-height:22px;font-weight:600;text-overflow:ellipsis;white-space:nowrap}
.kv .kvf-whose{padding:22px 14px 0}
.kvf-whose+.kvf-text,.kv .kvf-whose+.kvf-text{padding-top:6px}
.kv.kvf .kvf-whose+.kv-topic{margin-top:8px}
.kvf .kv-time{font-size:13px;line-height:22px}
.kvf-text,.kv .kvf-text{display:grid;gap:4px;justify-items:start;padding:22px 14px 0;overflow-wrap:anywhere}
.kvf-text b{font-weight:400;color:var(--muted,inherit)}
.kv .kvf-link{margin-top:2px;padding:2px 0;border:0;background:none;text-decoration:underline;text-align:left}
.kvf-link .kv-back-n{display:inline-block;text-decoration:none}
.kvf-ask{display:grid;gap:8px;margin:10px 14px 0;padding:10px 12px;border-radius:10px;background:var(--accent-subtle,transparent)}
.kvf-ask strong{font-weight:600;color:var(--text-strong,inherit)}
.kv.kvf .kv-b{min-height:34px}
.kvf-end{padding:12px 14px 14px}
.kvf-acts{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;padding:12px 14px 14px}
.kv .kvf-act{display:grid;place-items:center;height:38px;padding:0;border:0;border-radius:10px;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit)}
.kvf-act:hover:not(:disabled){box-shadow:inset 0 0 0 1px var(--muted,#888)}
.kvf-act:disabled{opacity:.5}
.kv .kvf-act.on{background:var(--text-strong,CanvasText);color:var(--bg-elevated,Canvas)}
.kv .kvf-act.end{background:var(--danger,#c33);color:var(--danger-fg,#fff)}
.kvf-act.end .kv-ic{width:22px;height:22px;fill:currentColor;stroke:none}
.kv .kvf-grip{position:absolute;z-index:2;right:-10px;top:-10px;display:grid;place-items:center;width:28px;height:28px;padding:0;border:0;border-radius:50%;background:var(--text-strong,CanvasText);color:var(--bg-elevated,Canvas);opacity:0;pointer-events:none}
.kv .kvf-grip:focus-visible{opacity:1}
.kvf-grip .kv-ic{width:16px;height:16px}
.kv .kvf-min{flex:none;display:grid;place-items:center;width:32px;height:32px;margin:-5px -8px -5px -4px;padding:0;border:0;border-radius:8px;background:none;color:inherit}
.kv .kvf-min:hover{background:color-mix(in srgb,currentColor 14%,transparent)}
.kv.kvf.small{width:58px;height:58px;border:0;border-radius:50%;background:none}
.kv .kvf-face{display:block;width:58px;height:58px;padding:0;border:0;border-radius:50%;background:none;cursor:pointer;touch-action:none}
.kvf-face .kv-ghost{display:block;width:58px;height:58px}
.kvf-face:hover .kv-ghost{filter:brightness(1.1)}
.kv .kvf-face.speaking{box-shadow:0 0 0 3px var(--bg,Canvas),0 0 0 6px var(--accent-ink,#a360ff)}
.kvf-face .kv-ghost.asleep{--from:#6b6474;--to:#554e5e;--back:#443e4c;--front:#2f2a36}
.kvf-who{position:absolute;bottom:-8px;max-width:104px;padding:1px 8px;overflow:hidden;border-radius:999px;background:var(--bg-elevated,Canvas);box-shadow:0 0 0 1px var(--border-strong,var(--border,#888));color:var(--text-strong,CanvasText);font-size:12px;line-height:17px;font-weight:600;text-overflow:ellipsis;white-space:nowrap;pointer-events:none}
.kvf-dot{position:absolute;right:-5px;top:-5px;display:grid;place-items:center;box-sizing:border-box;min-width:24px;height:24px;padding:0 6px;border-radius:12px;background:var(--text-strong,CanvasText);color:var(--bg-elevated,Canvas);font-size:13px;line-height:24px;font-weight:700;box-shadow:0 0 0 2px var(--bg,Canvas);pointer-events:none}
.kvf-dot.key{padding:0;background:var(--warn,#a80);color:var(--warn-fg,#000)}
.kvf-dot.off{right:auto;left:-5px;top:auto;bottom:-5px;padding:0}
.kvf-dot .kv-ic{width:15px;height:15px}
.kvf-pop{position:absolute;bottom:calc(100% + ${GAP}px);left:0;display:flex;box-sizing:border-box;width:min(300px,calc(100vw - 16px));border-radius:14px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,var(--border,#888));box-shadow:var(--shadow-lg,0 8px 28px rgba(0,0,0,.3));cursor:default;transform-origin:var(--tip) calc(100% + ${GAP}px);animation:kvf-pop .16s ease-out}
.kvf-pop.below{bottom:auto;top:calc(100% + ${GAP}px);transform-origin:var(--tip) -${GAP}px}
.kvf-pop::after{content:'';position:absolute;left:calc(var(--tip) - 6px);bottom:-7px;width:12px;height:12px;box-sizing:border-box;background:inherit;border:solid var(--border-strong,var(--border,#888));border-width:0 1px 1px 0;transform:rotate(45deg)}
.kvf-pop.below::after{bottom:auto;top:-7px;border-width:1px 0 0 1px}
.kvf-pop.key,.kvf-pop.key::after{border-color:var(--warn,#a80)}
.kvf-pop-in{flex:1;min-width:0;display:grid;gap:10px;align-content:start;padding:12px;overflow-y:auto;scrollbar-width:thin}
.kvf-pop-t{display:grid;gap:2px;padding-right:34px;overflow-wrap:anywhere}
.kvf-pop-t strong{font-size:14px;line-height:20px;font-weight:600;color:var(--text-strong,inherit)}
.kvf-pop-t p{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;overflow:hidden}
.kvf-pop .kvf-end{padding:0}
.kvf-pop .kv-moveon.mini{margin:0}
.kvf-runs{position:relative;height:4px}
.kvf-runs .kv-topic-r{border-radius:2px}
.kv.kvf .kvf-pop .kv-b{min-height:40px}
.kv .kvf-x{position:absolute;right:4px;top:4px;display:grid;place-items:center;width:36px;height:36px;padding:0;border:0;border-radius:10px;background:none;color:var(--muted,inherit)}
.kv .kvf-x:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kvf-x .kv-ic{width:16px;height:16px}
@keyframes kvf-pop{from{opacity:0;transform:scale(.6)}}
@media (prefers-reduced-motion:reduce){.kvf-pop{animation:none}}
`
