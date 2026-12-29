// The controls of Settings: one row each, with a real label and one line of help tied to the control.
import React, { useRef, useState } from 'react'

const h = React.createElement

// `group`: the control is made of several, so the text names the group instead of one input.
export function Row({ id, label, help, group = false, stack = false, children }) {
  return h('div', { className: 'kv-frow' + (stack ? ' stack' : '') },
    h('div', { className: 'kv-frow-text' }, h(group ? 'span' : 'label', group ? { id: `${id}-label`, className: 'kv-frow-label' } : { htmlFor: id, className: 'kv-frow-label' }, label),
      help && h('p', { id: `${id}-help`, className: 'kv-help' }, help)),
    h('div', { className: 'kv-frow-control' }, children))
}
const helped = (id, help) => (help ? { 'aria-describedby': `${id}-help` } : {})

// `options`: [[value, text]]
export function Select({ id, label, help, value, options, disabled, onChange, children }) {
  return h(Row, { id, label, help },
    h('select', { id, className: 'kv-select', value, disabled, ...helped(id, help), onChange: (e) => onChange(e.target.value) }, options.map(([v, text]) => h('option', { key: v, value: v }, text))), children)
}

export function Switch({ id, label, help, on, onChange }) {
  return h(Row, { id, label, help },
    h('button', { type: 'button', id, className: 'kv-switch', role: 'switch', 'aria-checked': !!on, ...helped(id, help), onClick: () => onChange(!on) }, h('i', { 'aria-hidden': 'true' })))
}

// Real radio inputs lie over the segments, so the browser brings the arrow keys.
export function Choice({ id, label, help, value, options, onChange }) {
  return h(Row, { id, label, help, group: true },
    h('div', { className: 'kv-choice', role: 'radiogroup', 'aria-labelledby': `${id}-label`, ...helped(id, help) }, options.map(([v, text]) =>
      h('label', { key: v }, h('input', { type: 'radio', name: id, value: v, checked: v === value, onChange: () => onChange(v), onKeyDown: (e) => { if (e.key === 'Enter') onChange(v) } }), h('span', null, text)))))
}

const KEPT = 'It is kept on the computer that runs Kiro Crew and is never shown again.'
export function KeyField({ id, label, provider, info, note, onSave, onRemove }) {
  const [key, setKey] = useState('')
  const [shown, setShown] = useState(false)
  const [busy, setBusy] = useState(false)
  const box = useRef(null)
  const set = !!(info && info.set)
  const act = async (fn) => { setBusy(true); try { return await fn() } finally { setBusy(false) } }
  const save = async () => {
    const value = key.trim()
    if (!value || busy) return
    if (await act(() => onSave(provider, value))) { setKey(''); setShown(false) }
  }
  const remove = async () => { await act(() => onRemove(provider)); if (box.current) box.current.focus() }
  return h('div', { className: 'kv-frow stack' },
    h('div', { className: 'kv-key-top' }, h('label', { htmlFor: id, className: 'kv-frow-label' }, label), h('small', { role: 'status' }, set ? `Saved …${info.last4 || ''}` : 'Not set')),
    h('p', { id: `${id}-help`, className: 'kv-help' }, note ? `${note} ${KEPT}` : KEPT),
    h('div', { className: 'kv-key-line' },
      h('div', { className: 'kv-field' },
        h('input', { ref: box, id, type: shown ? 'text' : 'password', value: key, autoComplete: 'off', autoCapitalize: 'off', spellCheck: false, 'data-1p-ignore': '', 'data-lpignore': 'true',
          placeholder: set ? 'Paste a new key to replace it' : 'Paste the key', 'aria-describedby': `${id}-help`, onChange: (e) => setKey(e.target.value),
          onKeyDown: (e) => { if (e.key === 'Enter') { e.preventDefault(); save() } } }),
        h('button', { type: 'button', className: 'kv-b text', 'aria-label': `${shown ? 'Hide' : 'Show'} ${label}`, onClick: () => setShown(!shown) }, shown ? 'Hide' : 'Show')),
      h('button', { type: 'button', className: 'kv-b main', disabled: busy || !key.trim(), 'aria-label': `Save ${label}`, onClick: save }, 'Save'),
      set && h('button', { type: 'button', className: 'kv-b text', disabled: busy, 'aria-label': `Remove ${label}`, onClick: remove }, 'Remove')))
}

export const CSS = `
.kv-card{border:1px solid var(--border,#8886);border-radius:14px;background:var(--card,transparent)}
.kv .kv-card>*{padding:14px 16px}
.kv-card>*+*{border-top:1px solid var(--border,#8886)}
.kv p.kv-note{padding:10px 14px}
.kv .kv-card>.kv-note{border-radius:0;border-width:0;padding:14px 16px}
.kv .kv-card>.kv-note:not(:first-child){border-top-width:1px}
.kv .kv-card>.kv-note:last-child{border-radius:0 0 13px 13px}
.kv-frow{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,280px);gap:8px 24px;align-items:center}
.kv-frow.stack{grid-template-columns:minmax(0,1fr);gap:8px}
.kv-frow-text{min-width:0}
.kv-linevoices{display:grid;gap:12px}
.kv-frow-label{font-size:14px;line-height:20px;font-weight:500;color:var(--text-strong,inherit)}
.kv-help{font-size:13px;line-height:18px;color:var(--muted,inherit);overflow-wrap:anywhere}
.kv-frow-control{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:flex-end;min-width:0}
.kv-frow.stack .kv-frow-control{justify-content:flex-start}
.kv-frow.stack .kv-frow-control>*{max-width:100%}
.kv-select{width:100%;min-width:0;min-height:36px;padding:6px 10px;border:1px solid var(--muted,#888);border-radius:8px;background:var(--bg-elevated,Canvas);color:var(--text,CanvasText);font:inherit;font-size:14px;text-overflow:ellipsis}
.kv-select option,.kv-select optgroup{background:var(--bg-elevated,Canvas);color:var(--text,CanvasText)}
.kv-select:disabled{color:var(--muted,inherit);opacity:1}
.kv .kv-switch{position:relative;flex:none;width:44px;height:26px;padding:0;border:0;border-radius:999px;background:var(--bg-hover,rgba(128,128,128,.2));box-shadow:inset 0 0 0 1.5px var(--muted,#888)}
.kv-switch i{position:absolute;left:5px;top:5px;width:16px;height:16px;border-radius:50%;background:var(--muted,#888);transition:transform .16s}
.kv .kv-switch[aria-checked=true]{background:var(--accent,#8238f7);box-shadow:none}
.kv-switch[aria-checked=true] i{background:var(--accent-fg,#fff);transform:translateX(18px)}
.kv-choice{display:flex;width:100%;padding:3px;border:1px solid var(--muted,#888);border-radius:10px;background:var(--bg-elevated,transparent)}
.kv-choice label{position:relative;flex:1 1 auto;display:flex;min-width:0}
.kv-choice input{position:absolute;inset:0;z-index:1;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
.kv-choice span{flex:1;display:grid;place-items:center;min-height:28px;padding:4px 10px;border-radius:7px;font-size:13px;line-height:18px;text-align:center}
.kv-choice input:hover+span{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv-choice input:checked+span{background:var(--bg-hover,rgba(128,128,128,.2));box-shadow:inset 0 0 0 1.5px var(--text-strong,currentColor);color:var(--text-strong,inherit);font-weight:600}
.kv-choice input:focus-visible+span{outline:2px solid var(--accent-ink,currentColor);outline-offset:2px}
.kv-key-top{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:2px 12px}
.kv-key-line{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.kv-key-line .kv-field{flex:1 1 220px;min-width:0}
.kv-err{color:var(--danger-text,color-mix(in srgb,var(--danger,#c33) 55%,var(--text,#000)));font-size:13px;overflow-wrap:anywhere}
@container kv (max-width:560px){
.kv-frow{grid-template-columns:minmax(0,1fr)}
.kv-frow-control{justify-content:flex-start}
.kv-select,.kv-key-line .kv-field input{min-height:44px;font-size:16px}
.kv-choice span{min-height:36px}
}
@media (forced-colors:active){.kv-switch{border:1px solid ButtonText!important}.kv-switch i{background:ButtonText}.kv-switch[aria-checked=true] i{background:Highlight}.kv-choice input:checked+span{outline:2px solid Highlight}}
`
