// Shows the page of the app, its panel beside a chat, or a chat with Talk, the way the dashboard does.
import React from 'react'
import { createRoot } from 'react-dom/client'

const query = new URLSearchParams(location.search)
const panel = query.get('panel')
const chat = query.get('chat')
const box = document.getElementById('app')
if (panel) box.parentElement.classList.add('beside')

const text = (e) => String((e && e.stack) || e)
class Catch extends React.Component {
  state = { broken: false }
  static getDerivedStateFromError() { return { broken: true } }
  componentDidCatch(e) { window.__mountError = text(e) }
  render() { return this.state.broken ? null : this.props.children }
}

try {
  const { default: View } = await import(chat ? './chat.mjs' : `/apps/kiro-voice/ui/dist/${panel ? 'panel' : 'index'}.mjs?v=dev`)
  const member = query.get('member')
  const props = chat ? { session: { sessionKey: chat, ...(member ? { member: { name: member } } : {}) } } : null
  let root = null
  window.__leave = () => { if (root) root.unmount(); root = null }
  window.__show = () => {
    if (!root) root = createRoot(box)
    root.render(React.createElement(Catch, null, React.createElement(View, props)))
  }
  window.__show()
  window.__mounted = true
} catch (e) { window.__mountError = text(e) }
