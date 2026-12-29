// Talking to one session: the panel beside it, and the card that asks before anything is sent.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.14'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.14'
import { Band, CallBand, Ghost, Icon, Keys, TalkingTo, Transcript, errText, inCall, nameOf, useCaptions } from './parts.mjs?v=0.1.0+dev.20261229.14'
import { startOptions } from './call.mjs?v=0.1.0+dev.20261229.14'
import { Trouble, trouble } from './trouble.mjs?v=0.1.0+dev.20261229.14'

const h = React.createElement
export const PAGE = '/apps/kiro-voice'
const READ_MS = 1500 // nobody sends with a click that was meant for what was here before
const EDITABLE = 'input,textarea,select,[contenteditable=""],[contenteditable=true]'
const CONTROL = EDITABLE + ',button,a[href],summary,[role^=menuitem]'

export const sameSession = (a, b) => { const bare = (k) => String(k || '').replace(/^dashboard:/, ''); return bare(a) === bare(b) }

export const ConfirmCard = ({ pending }) => (pending ? h(Card, { key: pending.pendingId, pending }) : null)

function Card({ pending: p }) {
  const [open, setOpen] = useState(false)
  const [sending, setSending] = useState(false)
  const box = useRef(null)
  useEffect(() => { // time counts only while the page can be seen; after a click it starts again
    let t = 0
    const wait = () => {
      clearTimeout(t)
      setOpen(false)
      if (document.visibilityState !== 'hidden') t = setTimeout(() => { setOpen(true); setSending(false) }, READ_MS)
    }
    wait()
    document.addEventListener('visibilitychange', wait)
    return () => { clearTimeout(t); document.removeEventListener('visibilitychange', wait) }
  }, [sending])
  useEffect(() => { // never away from a text the owner is writing
    const at = document.activeElement
    if (box.current && !(at && at.matches && at.matches(EDITABLE))) box.current.focus()
  }, [])
  const send = (e) => { if (open && store.confirm(e.nativeEvent) !== false) { setOpen(false); setSending(true) } }
  return h('div', { ref: box, className: 'kv-confirm', role: 'alertdialog', 'aria-labelledby': 'kv-confirm-title', 'aria-describedby': 'kv-confirm-about', tabIndex: -1 },
    h('h3', { id: 'kv-confirm-title' }, `Send this to ${p.title || 'the session'}?`, p.keyTail && h('small', null, ` …${p.keyTail}`)),
    h('p', { id: 'kv-confirm-about', className: 'kv-confirm-about' }, p.relay ? 'These are your own words.' : 'The voice wrote this from what you said. Read it before you send it.'),
    h('div', { className: 'kv-confirm-text', tabIndex: 0, role: 'region', 'aria-label': 'Message' }, p.text),
    p.targetPendingApproval && h('p', { className: 'kv-confirm-warn' }, 'This session is waiting for your approval. Look there first.'),
    h('div', { className: 'kv-acts' },
      h('button', { type: 'button', className: 'kv-b main', disabled: !open, onClick: send }, h(Icon, { name: 'send' }), 'Send'),
      h('button', { type: 'button', className: 'kv-b', onClick: () => store.reject() }, 'Cancel'),
      h('small', { role: 'status' }, sending ? 'Sending' : '')))
}

// Hold Space to talk. Where Space already does something, it keeps doing that.
export function usePushToTalk(on) {
  useEffect(() => {
    if (!on) return undefined
    let down = false
    const up = () => { if (down) { down = false; store.ptt(false) } }
    const press = (e) => {
      if (e.code !== 'Space' || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return
      if (!down && e.target && e.target.closest && e.target.closest(CONTROL)) return
      e.preventDefault()
      if (!down && !e.repeat) { down = true; store.ptt(true) }
    }
    const release = (e) => { if (e.code === 'Space' && down) { e.preventDefault(); up() } }
    window.addEventListener('keydown', press)
    window.addEventListener('keyup', release)
    window.addEventListener('blur', up)
    return () => { up(); window.removeEventListener('keydown', press); window.removeEventListener('keyup', release); window.removeEventListener('blur', up) }
  }, [on])
}

const Notice = ({ title, text, alert, children }) => h('div', { className: 'kv-panel-say', role: alert ? 'alert' : undefined }, h(Ghost, { asleep: true }), h('h2', { className: 'big' }, title), text && h('p', null, text), h('div', { className: 'kv-acts' }, children))

export function VoiceControls({ api, sessionKey, navigate }) {
  const v = useSyncExternalStore(store.subscribe, store.getState, store.getState)
  const [captions, toggleCaptions] = useCaptions()
  const [settings, setSettings] = useState(null)
  const [err, setErr] = useState('')
  const turn = useRef(0)
  const load = async () => {
    const mine = ++turn.current
    setErr('')
    setSettings(null)
    try { const s = await store.loadSettings(api, true); if (mine === turn.current) setSettings(s) } catch (e) { if (mine === turn.current) setErr(errText(e) || 'It gave no reason.') }
  }
  useEffect(() => {
    const now = store.getState()
    if (!(inCall(now) && now.stay)) store.ensureSession(sessionKey)
    load()
    api.get(`${apiBase}/tasks`).then(store.setTasks).catch(() => { /* only names come from it */ })
    return () => { turn.current += 1 }
  }, [api, sessionKey])
  const active = inCall(v)
  const mine = sameSession(v.sessionKey, sessionKey)
  usePushToTalk(active && mine && !v.starting && v.status !== 'reconnecting')
  const name = nameOf(v, sessionKey) || 'this session'
  // Without `stay`: a call with one session ends when the owner leaves it, because no other page would show it.
  const start = (more = {}) => store.start({ ...startOptions(api, settings), stay: false, sessionKey, ...more })
  const button = (label, onClick, tone = 'main') => h('button', { type: 'button', className: 'kv-b ' + tone, onClick }, label)

  if (active && mine) {
    return h('section', { className: 'kv-pane kv-panel', 'aria-label': 'Call' }, h(CallBand, { v, who: h(TalkingTo, { name }) }),
      h('div', { className: 'kv-in' }, captions ? h(Transcript, { lines: v.lines.filter((l) => l.role === 'did' || (l.text || '').trim()), live: true, planned: v.planned }) : h('div', { className: 'kv-gap' }, h('small', null, 'Captions are hidden.')),
        v.error && h('div', { className: 'kv-between kv-err', role: 'alert' }, v.error),
        v.notice && h('div', { className: 'kv-between', role: 'status' }, h('small', null, v.notice)),
        h(ConfirmCard, { pending: v.pending })),
      h('div', { className: 'kv-foot' }, h(Keys, { v, captions, onCaptions: toggleCaptions }), h('small', { className: 'kv-panel-hint' }, 'Hold Space to talk.')))
  }
  if (err) return h(Notice, { title: 'Kiro Voice does not answer', text: err, alert: true }, button('Try again', load))
  if (!settings) return h('p', { className: 'kv-panel-say', role: 'status' }, 'Loading')
  const ready = store.isReady(settings)
  if (active) {
    const other = v.sessionKey ? nameOf(v, v.sessionKey) || 'another session' : 'Kiro Voice'
    return h(Notice, { title: `You are talking to ${other}`, text: ready ? 'Talking to this session ends that call.' : '' },
      ready && button('Talk to this session', () => { store.stop('ended'); start() }), !v.sessionKey && button('Open the call', () => navigate(PAGE), ''))
  }
  if (!ready) return h(Notice, { title: 'Kiro Voice is not set up yet', text: 'Choose who runs the voice and who pays for calls. It takes a minute.' }, button('Set it up', () => navigate(PAGE)))
  const wrong = mine ? trouble(v, settings.config) : null
  const last = mine ? v.lines.filter((l) => l.role === 'did' || (l.text || '').trim()) : []
  return h('section', { className: 'kv-pane kv-panel', 'aria-label': 'Talk' },
    h(Band, { name: 'idle', tone: wrong ? wrong.tone : undefined }, h('h2', { className: 'kv-state small', role: 'status' }, wrong ? wrong.title : `Talk to ${name}`), h('span'),
      h('div', { className: 'kv-sub' }, wrong ? '' : 'What you say goes to this session.')),
    wrong && h(Trouble, { what: wrong, config: settings.config, onAgain: () => start(), onSettings: (at) => navigate(`${PAGE}?tab=settings&at=${at}`) }),
    last.length > 0 ? h(Transcript, { lines: last, live: false }) : h('div', { className: 'kv-gap' }),
    !wrong && h('div', { className: 'kv-foot' }, h('div', { className: 'kv-start' }, h('button', { type: 'button', className: 'kv-b main', onClick: () => start() }, h(Icon, { name: 'mic' }), 'Start talking'))))
}

export const CSS = `
.kv-confirm{flex:none;display:grid;grid-template-columns:minmax(0,1fr);gap:8px;margin:0 16px 12px;padding:12px 14px 14px;border:1.5px solid var(--accent-ink,#8238f7);border-radius:12px;background:var(--bg-elevated,transparent);overflow-wrap:anywhere}
.kv-confirm h3{font-size:15px;line-height:21px;font-weight:600;color:var(--text-strong,inherit)}
.kv-confirm h3 small{font-weight:400}
.kv .kv-confirm-about{font-size:13px;line-height:18px;color:var(--muted,inherit)}
.kv-confirm-text{max-height:min(220px,35vh);padding:8px 12px;overflow-y:auto;border-radius:8px;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text,inherit);white-space:pre-wrap}
.kv .kv-confirm-warn{padding:8px 12px;border:1px solid var(--warn,#a80);border-radius:8px;background:var(--warn-subtle,transparent);font-size:13px;line-height:18px}
.kv-panel{flex:1}
.kv .kv-panel-say{display:grid;gap:12px;justify-items:start;padding:24px 20px;overflow-wrap:anywhere}
.kv-panel-say .kv-ghost{width:64px;height:64px}
.kv-panel-hint{text-align:center}
`
