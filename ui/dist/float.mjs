// The call away from its page: a small control on every other dashboard page. The call itself lives in store.mjs, so
// the page may close; this draws its own React root on the document body, which no route change removes.
import React, { useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261228.13'
import { Band, CAPTIONS_KEY, CSS as PARTS, Icon, Timer, inCall, read, showFocused, useBeforePaint, usePhase, write } from './parts.mjs?v=0.1.0+dev.20261228.13'
import { Answer, CSS as BOARD, waiting } from './board.mjs?v=0.1.0+dev.20261228.13'
import { trouble } from './trouble.mjs?v=0.1.0+dev.20261228.13'

const h = React.createElement
const LS_AT = 'kiro-voice.floatAt'
const EDGE = 8
const STEP = 24
const TAIL = 110

let root = null
let onOpen = () => {}
let api = null
let atHome = false // the call page is on screen and has its own controls
const listeners = new Set()
const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }

// The Kiro Voice page calls this when it shows or leaves the call.
export function setHome(home, open, client) {
  atHome = home
  if (client) api = client
  if (open) onOpen = open
  listeners.forEach((fn) => fn())
  if (!home && !root) mount()
}

async function mount() {
  root = document.createElement('div')
  root.dataset.kiroVoiceFloat = ''
  document.body.appendChild(root)
  const { createRoot } = await import('react-dom/client')
  createRoot(root).render(h(Float))
}

const inside = (at, box) => ({ x: Math.max(EDGE, Math.min(at.x, window.innerWidth - box.width - EDGE)), y: Math.max(EDGE, Math.min(at.y, window.innerHeight - box.height - EDGE)) })
const savedAt = () => { try { const a = JSON.parse(read(LS_AT, '')); return Number.isFinite(a.x) && Number.isFinite(a.y) ? a : null } catch (_) { return null } }
// The newest words matter: a long line loses its start.
export const tail = (text) => { const t = text.trim(); return t.length > TAIL ? '… ' + t.slice(-TAIL).replace(/^\S*\s/, '') : t }

const Act = ({ icon, label, tone = '', ...rest }) => h('button', { type: 'button', className: 'kvf-act ' + tone, 'aria-label': label, title: label, ...rest }, h(Icon, { name: icon }))

function Float() {
  const v = useSyncExternalStore(store.subscribe, store.getState)
  const home = useSyncExternalStore(subscribe, () => atHome)
  const [, again] = useState(0)
  const away = useRef(false) // a call ran while its page was closed: if it breaks off, say so here
  const live = v.stay && inCall(v)
  if (home) away.current = false
  else if (live) away.current = true
  if (home) return null
  if (live) return h(Panel, { v })
  const wrong = away.current && v.stay ? trouble(v) : null
  return wrong && h(Frame, null, h(Band, { name: 'idle', tone: wrong.tone, mini: true }, h('span', { className: 'kvf-state', role: 'alert' }, wrong.title)),
    h('p', { className: 'kvf-text' }, wrong.text),
    h('div', { className: 'kv-acts kvf-end' }, h('button', { type: 'button', className: 'kv-b main', onClick: () => onOpen() }, 'Open Kiro Voice'),
      h('button', { type: 'button', className: 'kv-b text', onClick: () => { away.current = false; again((n) => n + 1) } }, 'Dismiss')))
}

// The box that can be moved: by hand anywhere but on its buttons, or with the arrow keys.
function Frame({ children }) {
  const box = useRef(null)
  const grab = useRef(null)
  const [at, setAt] = useState(savedAt) // null = the corner it starts in
  const place = (next) => { const a = inside(next, box.current.getBoundingClientRect()); setAt(a); return a }
  const here = () => { const r = box.current.getBoundingClientRect(); return { x: r.left, y: r.top } }
  // A smaller window, or a line more of text, must not push it off the screen.
  useBeforePaint(() => {
    const fit = () => setAt((a) => { if (!a) return a; const b = inside(a, box.current.getBoundingClientRect()); return b.x === a.x && b.y === a.y ? a : b })
    fit()
    const size = new ResizeObserver(fit)
    size.observe(box.current)
    window.addEventListener('resize', fit)
    return () => { size.disconnect(); window.removeEventListener('resize', fit) }
  }, [])
  const down = (e) => {
    if (e.button !== 0 || e.target.closest('button:not(.kvf-grip)')) return
    const p = here()
    grab.current = { x: e.clientX - p.x, y: e.clientY - p.y }
    box.current.setPointerCapture(e.pointerId)
  }
  const move = (e) => { if (grab.current) place({ x: e.clientX - grab.current.x, y: e.clientY - grab.current.y }) }
  const up = () => { if (grab.current) { grab.current = null; write(LS_AT, JSON.stringify(here())) } }
  const arrows = (e) => {
    const d = { ArrowLeft: [-STEP, 0], ArrowRight: [STEP, 0], ArrowUp: [0, -STEP], ArrowDown: [0, STEP] }[e.key]
    if (!d) return
    e.preventDefault()
    const p = here()
    write(LS_AT, JSON.stringify(place({ x: p.x + d[0], y: p.y + d[1] })))
  }
  return h('section', { ref: box, className: 'kv kvf', onFocus: showFocused, 'aria-label': 'Kiro Voice call', style: at ? { left: at.x, top: at.y, right: 'auto', bottom: 'auto' } : undefined,
    onPointerDown: down, onPointerMove: move, onPointerUp: up, onPointerCancel: up }, h('style', null, PARTS + BOARD + CSS), children,
  h('button', { type: 'button', className: 'kvf-grip', 'aria-label': 'Move with the arrow keys', onKeyDown: arrows }, h(Icon, { name: 'move' })))
}

function Panel({ v }) {
  const [name, says] = usePhase(v)
  const label = v.muted && !v.paused ? `${says}, you are muted` : v.direct && name === 'listening' ? `Talking to ${v.direct}` : says
  const lines = read(CAPTIONS_KEY, '1') === '1' ? v.lines.filter((l) => (l.role === 'user' || l.role === 'assistant') && l.text.trim()).slice(-2) : []
  const items = waiting(v).filter((x) => !x.chose)
  const about = v.about && items.find((x) => x.task === v.about && x.choices.length > 0)
  const link = (text, onClick) => h('button', { type: 'button', className: 'kvf-link', onClick }, text)
  return h(Frame, null,
    h(Band, { name, mini: true }, h('span', { className: 'kvf-state', role: 'status' }, label), v.since > 0 && h(Timer, { since: v.since })),
    h('div', { className: 'kvf-text' },
      v.error ? h('p', { className: 'kv-err', role: 'alert' }, v.error) : v.pending && h('p', { role: 'alert' }, 'A message waits for your OK. Open the call to send it.'),
      lines.map((l, i) => h('p', { key: i, className: l.role === 'user' ? 'me' : 'it' }, h('b', null, l.role === 'user' ? 'You' : 'Kiro'), ' ', tail(l.text))),
      v.direct ? link('Back to Kiro Voice', () => store.connect('')) : !about && items.length > 0 && link(items.length === 1 ? '1 thing needs you' : `${items.length} things need you`, () => onOpen())),
    about && api && h('div', { className: 'kvf-ask', role: 'group', 'aria-label': about.title }, h('strong', null, about.title), h(Answer, { key: about.fold, item: about, api, small: true })),
    h('div', { className: 'kvf-acts' },
      h(Act, { icon: v.muted ? 'micOff' : 'mic', label: v.muted ? 'Unmute' : 'Mute', tone: v.muted ? 'on' : '', disabled: v.noMic, onClick: () => store.setMuted(!v.muted) }),
      h(Act, { icon: v.paused ? 'resume' : 'pause', label: v.paused ? 'Resume' : 'Pause', tone: v.paused ? 'on' : '', disabled: v.starting, onClick: () => store.setPaused(!v.paused) }),
      h(Act, { icon: 'open', label: 'Open the call', onClick: () => onOpen() }),
      h(Act, { icon: 'end', label: 'End call', tone: 'end', onClick: () => store.stop('ended') })))
}

const CSS = `
.kvf{position:fixed;z-index:45;right:20px;bottom:20px;width:min(320px,calc(100vw - 16px));font-family:var(--font-sans,system-ui,sans-serif);font-size:13px;line-height:19px;background:var(--bg-elevated,Canvas);border:1px solid var(--border-strong,var(--border,#888));border-radius:16px;box-shadow:var(--shadow-lg,0 8px 28px rgba(0,0,0,.3));cursor:grab;touch-action:none;user-select:none}
.kvf:active{cursor:grabbing}
.kvf .kv-band{height:46px}
.kvf .kv-wave{border-radius:15px 15px 0 0;clip-path:inset(0 0 -12px 0 round 15px 15px 0 0)}
.kvf .kv-band-in{display:flex;align-items:center;gap:8px;padding:11px 14px 0 62px}
.kvf-state{flex:1;min-width:0;overflow:hidden;font-size:15px;line-height:22px;font-weight:600;text-overflow:ellipsis;white-space:nowrap}
.kvf .kv-time{font-size:13px;line-height:22px}
.kvf-text,.kv .kvf-text{display:grid;gap:4px;justify-items:start;padding:22px 14px 0;overflow-wrap:anywhere}
.kvf-text b{font-weight:400;color:var(--muted,inherit)}
.kv .kvf-link{margin-top:2px;padding:2px 0;border:0;background:none;text-decoration:underline;text-align:left}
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
`
