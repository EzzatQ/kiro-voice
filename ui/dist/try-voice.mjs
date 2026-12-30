// Tries the voice filter without a call: two lanes show what a call would hear and what stays out, each thing said gets a yes
// or a no, and the owner moves the limits until it fits them. The same filter as in a call; nothing leaves this page.
import React, { useEffect, useId, useRef, useState } from 'react'
import { Mic } from './call-audio.mjs?v=0.2.0+dev.20261230.4'
import { Icon, LS_MIC, errText, read } from './parts.mjs?v=0.2.0+dev.20261230.4'
import { LIMITS, VoiceFilter, limitsOf } from './voice-filter.mjs?v=0.2.0+dev.20261230.4'
import { decide } from './only-me.mjs?v=0.2.0+dev.20261230.4'
import { fromInt16 } from './voiceprint.mjs?v=0.2.0+dev.20261230.4'

const h = React.createElement
const SHOWN = 90           // frames in the lanes: 9 s
const ROWS = 12
const SAVE_MS = 500        // after the last move of a limit
const LOW = 20, HIGH = 70  // as in backend/settings.py
const of100 = (x) => Math.max(0, Math.round(x * 100))
const loudness = (buffer) => { const f = fromInt16(buffer); let s = 0; for (const x of f) s += x * x; return Math.sqrt(s / (f.length || 1)) }

// A short word never needs more than a sentence, so one limit takes the other along.
export function moved(limits, name, value) {
  const next = { ...limits, [name]: value }
  if (name === 'match') next.short = Math.min(next.short, value); else next.match = Math.max(next.match, value)
  return next
}

const RULE = { sentence: 'a sentence', short: 'a short word on its own', after: 'a short word soon after you' }
// `truth`: what the owner said it should have been. It stays when a limit moves, so a better limit makes a wrong one right.
const isWrong = (row, limits) => row.truth !== null && row.truth !== decide(row, limits)
function Said({ row, limits, onTruth }) {
  const yes = decide(row, limits)
  const wrong = isWrong(row, limits)
  const need = row.rule === 'after' ? Math.min(limits.short, limits.match) : limits.match
  return h('li', { className: yes ? 'yes' : 'no' }, h(Icon, { name: yes ? 'check' : 'cross' }),
    h('span', null, h('strong', null, yes ? 'Yes, you' : 'No, held back'), h('small', null, `${row.seconds.toFixed(1)} s, ${RULE[row.rule]}. ${of100(row.score)} of 100 alike, needs ${of100(need)}${row.rule === 'sentence' ? ' twice in a row' : ''}.`)),
    h('button', { type: 'button', className: 'kv-b text', 'aria-pressed': wrong, onClick: () => onTruth(wrong ? null : !yes) }, wrong ? 'Marked wrong' : 'Wrong'))
}

function Limit({ id, label, help, value, onChange }) {
  return h('div', { className: 'kv-limit' }, h('div', null, h('label', { htmlFor: id }, label), h('output', { htmlFor: id }, `${of100(value)} of 100`)),
    h('input', { id, type: 'range', min: LOW, max: HIGH, step: 1, value: of100(value), 'aria-describedby': `${id}-help`, 'aria-valuetext': `${of100(value)} of 100`, onChange: (e) => onChange(Number(e.target.value) / 100) }),
    h('div', { className: 'kv-limit-ends', 'aria-hidden': 'true' }, h('small', null, 'Lets more through'), h('small', null, 'Refuses more')),
    h('p', { id: `${id}-help`, className: 'kv-help' }, help))
}

// `onLimits(patch)` saves. `start`: the owner has just taught it, so it goes on by itself.
export function TryVoice({ api, config, onLimits, start = false, busy = false }) {
  const uid = useId().replace(/:/g, '')
  const [at, setAt] = useState('')             // '', open, on
  const [limits, setLimits] = useState(() => limitsOf(config))
  const [now, setNow] = useState('Say something')
  const [rows, setRows] = useState([])
  const [strip, setStrip] = useState([])       // { level, state }: '', wait, you, other
  const [err, setErr] = useState('')
  const run = useRef(null)
  const saving = useRef(null)
  const box = useRef(null)
  const save = useRef(onLimits)
  save.current = onLimits
  const flush = () => { const s = saving.current; saving.current = null; if (s) { clearTimeout(s.timer); save.current(s.patch) } }
  const stop = () => { const r = run.current; run.current = null; if (r && r.mic) r.mic.close() }
  const listen = async () => {
    stop()
    const r = run.current = { mic: null, strip: [], last: '' }
    const mine = () => run.current === r
    const fail = (text) => { if (!mine()) return; stop(); setAt(''); setErr(text) }
    setErr(''); setStrip([]); setNow('Say something'); setAt('open')
    const mark = (from, to) => { r.strip = r.strip.map((s) => (from(s) ? { ...s, state: to, buffer: null } : s)); setStrip(r.strip) }
    const filter = r.filter = new VoiceFilter({ api, limits: limitsNow.current, tell: (e) => {
      if (!mine()) return
      if (e.t === 'filter' && e.state === 'on') r.ready()
      if (e.t === 'filter' && e.state === 'failed') fail(e.why)
      if (e.t === 'near' && e.on) setNow('Who is that?')
      if (e.t === 'judged') {
        mark((s) => s.state === 'wait', 'other')
        setNow({ you: 'Yes, that is you', part: 'You, then somebody else' }[e.verdict] || 'No, held back')
        setRows((list) => [{ ...e, id: `${Date.now()}-${list.length}`, truth: null }, ...list].slice(0, ROWS))
      }
    } })
    filter.onto((list) => { if (mine()) { mark((s) => s.buffer && list.includes(s.buffer), 'you'); setNow('Yes, that is you') } })
    try {
      await new Promise((go) => { r.ready = go; if (filter.state === 'on') go() })
      if (!mine()) return
      const mic = r.mic = new Mic((buffer) => {
        if (!mine()) return
        const level = loudness(buffer)
        const out = filter.hear(buffer, false)
        r.strip = [...r.strip, { level, state: out === buffer ? 'you' : 'wait', buffer }].slice(-300)
        setStrip(r.strip)
      })
      await mic.open({ deviceId: read(LS_MIC, '') })
      if (!mine()) { mic.close(); return }
      setAt('on')
    } catch (e) { fail(errText(e)) }
  }
  const limitsNow = useRef(limits)
  limitsNow.current = limits
  useEffect(() => { if (start) listen(); return () => { stop(); flush() } }, [])
  useEffect(() => { if (at === 'on' && box.current && box.current.scrollIntoView) box.current.scrollIntoView({ block: 'start' }) }, [at])     // what it hears is worth more than what stands above
  const change = (next) => {
    setLimits(next)
    if (run.current && run.current.filter) run.current.filter.limits(next)
    if (saving.current) clearTimeout(saving.current.timer)
    saving.current = { patch: { voiceMatch: of100(next.match), voiceShort: of100(next.short) }, timer: setTimeout(flush, SAVE_MS) }
  }
  const usual = limits.match === LIMITS.match && limits.short === LIMITS.short
  const said = rows.filter((x) => decide(x, limits)).length
  const wrong = rows.filter((x) => isWrong(x, limits)).length
  const shown = strip.slice(-SHOWN)
  return h('div', { ref: box, className: 'kv-try' },
    h('p', null, 'Talk as you would in a call, then let somebody else talk, or play a video. Each time, it shows whether a call would hear it.'),
    h('div', { className: 'kv-try-go' }, at === 'on' ? h('button', { type: 'button', className: 'kv-b', onClick: () => { stop(); setAt('') } }, 'Stop listening')
      : h('button', { type: 'button', className: 'kv-b' + (rows.length ? '' : ' main'), disabled: busy || at === 'open', onClick: listen }, h(Icon, { name: 'mic' }), at === 'open' ? 'One moment' : rows.length ? 'Listen again' : 'Test it')),
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    at === 'on' && h('p', { className: 'kv-try-now', role: 'status' }, now),
    (at === 'on' || rows.length > 0) && h('div', { className: 'kv-lanes', role: 'img', 'aria-label': 'Upper lane: what a call would hear. Lower lane: what is held back.' },
      h('small', null, 'A call hears'), h('div', null, shown.map((s, i) => h('i', { key: i, className: s.state, style: { height: `${Math.round(Math.min(46, Math.max(2, s.level * 300)))}%` } }))), h('small', null, 'Held back')),
    rows.length > 0 && h('div', { className: 'kv-saids' }, h('p', null, `${said} yes, ${rows.length - said} no${wrong ? `, ${wrong} marked wrong` : ''}. Move the limits below, and these change with them.`),
      h('ul', { 'aria-label': 'What it decided' }, rows.map((row) => h(Said, { key: row.id, row, limits, onTruth: (truth) => setRows((list) => list.map((x) => (x.id === row.id ? { ...x, truth } : x))) })))),
    h(Limit, { id: `kv-${uid}-match`, label: 'How alike a sentence must be', help: 'Raise it when others get through. Lower it when it misses you.', value: limits.match, onChange: (x) => change(moved(limits, 'match', x)) }),
    h(Limit, { id: `kv-${uid}-short`, label: 'How alike a short word must be', help: 'For "yes" or "stop" in the 8 seconds after a sentence of yours. At other times a short word needs as much as a sentence.', value: limits.short, onChange: (x) => change(moved(limits, 'short', x)) }),
    !usual && h('button', { type: 'button', className: 'kv-b text', onClick: () => change({ ...LIMITS }) }, 'Back to the usual limits'))
}

export const CSS = `
.kv-try{display:grid;gap:12px;min-width:0;width:100%}
.kv-try-go{display:flex;flex-wrap:wrap;gap:8px}
.kv .kv-try-now{font-size:22px;line-height:28px;font-weight:600;color:var(--text-strong,inherit)}
.kv-lanes{display:grid;gap:2px;padding:8px 12px;border:1px solid var(--border,#8886);border-radius:12px;background:var(--bg-elevated,transparent);overflow:hidden}
.kv-lanes>div{position:relative;display:flex;gap:2px;justify-content:flex-end;height:96px;overflow:hidden;background:linear-gradient(var(--border,#8886),var(--border,#8886)) center/100% 1px no-repeat}
.kv-lanes i{flex:1 1 0;max-width:6px;min-width:1px;border-radius:2px;align-self:flex-end;background:var(--muted,#888)}
.kv-lanes i.you{align-self:flex-start;background:var(--accent-ink,#8238f7)}
.kv-lanes i.wait{align-self:center;opacity:.5}
.kv-saids{display:grid;gap:4px}
.kv .kv-saids ul{display:grid;max-height:264px;overflow-y:auto;scrollbar-width:thin}
.kv-saids li{display:grid;grid-template-columns:20px minmax(0,1fr) auto;gap:10px;align-items:center;padding:8px 0;border-top:1px solid var(--border,#8886)}
.kv-saids li.yes strong,.kv-saids li.yes .kv-ic{color:var(--accent-ink,inherit)}
.kv-saids li span{display:grid;min-width:0}
.kv-limit{display:grid;gap:2px;max-width:420px}
.kv-limit>div{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 12px}
.kv-limit label{font-size:14px;line-height:20px;font-weight:500;color:var(--text-strong,inherit)}
.kv-limit output{font-size:13px;line-height:20px;font-variant-numeric:tabular-nums}
.kv-limit input{width:100%;height:32px;margin:0;accent-color:var(--accent,#8238f7)}
@container kv (max-width:560px){.kv-limit input{height:44px}}
`
