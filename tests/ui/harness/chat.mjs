// A chat of the dashboard: Talk under the message box, and a side panel. It has the marks that Kiro Crew 0.17 to 0.19 have and that
// ui/dist/voice-tab.mjs looks for. `window.__bare`: a dashboard without them.
import React, { useEffect, useState } from 'react'

const h = React.createElement
const TAB = 'app:kiro-voice:voice'
const { default: Talk } = await import('/apps/kiro-voice/ui/dist/session-control.mjs?v=dev')
const { default: Voice } = await import('/apps/kiro-voice/ui/dist/panel.mjs?v=dev')

function Side({ onClose }) {
  const [tabs, setTabs] = useState(['files'])
  const [at, setAt] = useState('files')
  const [menu, setMenu] = useState(false)
  const add = () => { setTabs((t) => (t.includes(TAB) ? t : [...t, TAB])); setAt(TAB); setMenu(false); document.querySelector('.add').focus() }
  return h('div', { 'data-testid': 'side-panel-root', style: { width: innerWidth < 500 ? '100%' : 340, height: '100%', display: 'flex', flexDirection: 'column' } },
    h('div', { role: 'tablist' }, tabs.map((t) => h('div', { key: t, role: 'tab', tabIndex: 0, 'data-tab-chip-id': t, 'aria-selected': t === at, onClick: () => setAt(t), style: { display: 'inline-block', padding: 8 } }, t === TAB ? 'Voice' : 'Files'))),
    h('div', null, h('button', { className: 'add', 'aria-label': 'Open side panel tab', ...(window.__bare ? {} : { 'data-ui-location': 'chat.side-panel.add' }), onKeyDown: (e) => { if (e.key === 'ArrowDown') setMenu(true) } }, '+'),
      h('button', { onClick: onClose }, 'Close panel'),
      menu && h('div', { role: 'menu', onKeyDown: (e) => { if (e.key === 'Escape') setMenu(false) } }, h('div', { role: 'menuitem', tabIndex: -1 }, 'Browser'), h('div', { role: 'menuitem', tabIndex: -1, onClick: add }, 'Kiro Voice'))),
    tabs.includes(TAB) && h('div', { style: { flex: 1, minHeight: 0, display: at === TAB ? 'block' : 'none' } }, h(Voice)))
}

export default function Chat({ session }) {
  const [open, setOpen] = useState(false)
  const [talk, setTalk] = useState(false)
  useEffect(() => { const flip = () => setOpen((o) => !o); window.addEventListener('toggle-activity-panel', flip); return () => window.removeEventListener('toggle-activity-panel', flip) }, [])
  return h('div', { style: { position: 'relative', display: 'flex', height: '100%' } },
    h('div', { style: { flex: 1, minWidth: 0, padding: 16 } }, h('p', null, 'The chat of this session'), h('button', { onClick: () => setTalk(true) }, 'Talk')),
    talk && h(Talk, { session, onClose: () => setTalk(false) }),
    open && h('aside', { style: innerWidth < 500 ? { position: 'absolute', inset: 0, background: 'var(--bg)' } : { borderLeft: '1px solid var(--border)' } }, h(Side, { onClose: () => setOpen(false) })))
}
