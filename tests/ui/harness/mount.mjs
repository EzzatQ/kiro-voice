// Shows the page of the app, or its panel beside a chat, the way the dashboard does.
import React from 'react'
import { createRoot } from 'react-dom/client'

const panel = new URLSearchParams(location.search).get('panel')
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
  const { default: View } = await import(`/apps/kiro-voice/ui/dist/${panel ? 'panel' : 'index'}.mjs?v=dev`)
  let root = null
  window.__leave = () => { if (root) root.unmount(); root = null }
  window.__show = () => {
    if (!root) root = createRoot(box)
    root.render(React.createElement(Catch, null, React.createElement(View)))
  }
  window.__show()
  window.__mounted = true
} catch (e) { window.__mountError = text(e) }
