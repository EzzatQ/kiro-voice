// The page of Kiro Voice: the call, the first set-up, and Settings.
import React, { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261228.5'
import { clientLog, setApi } from './report.mjs?v=0.1.0+dev.20261228.5'
import { useClientOrError, useHost } from './host.mjs?v=0.1.0+dev.20261228.5'
import { CSS as PARTS, errText, inCall, showFocused } from './parts.mjs?v=0.1.0+dev.20261228.5'
import { CSS as BOARD } from './board.mjs?v=0.1.0+dev.20261228.5'
import { CSS as CALL, Call } from './call.mjs?v=0.1.0+dev.20261228.5'
import { CSS as PANEL, PAGE } from './session-panel.mjs?v=0.1.0+dev.20261228.5'
import { CSS as TROUBLE } from './trouble.mjs?v=0.1.0+dev.20261228.5'
import { CSS as PAY } from './pay.mjs?v=0.1.0+dev.20261228.5'
import { CSS as SOUND } from './sound.mjs?v=0.1.0+dev.20261228.5'
import { CSS as SETTINGS, Settings } from './settings.mjs?v=0.1.0+dev.20261228.5'
import { CSS as SETUP, Setup } from './setup.mjs?v=0.1.0+dev.20261228.5'
import { CSS as DEBUG, Debug } from './debug.mjs?v=0.1.0+dev.20261228.5'
import { setHome } from './float.mjs?v=0.1.0+dev.20261228.5'

const h = React.createElement
const TABS = { settings: 'Settings', debug: 'Debug logs' }
export const initialTab = (search) => { const tab = new URLSearchParams(search).get('tab'); return Object.hasOwn(TABS, tab) ? tab : 'call' }
export const sectionOf = (search) => new URLSearchParams(search).get('at') || ''
const addressOf = (tab, at) => PAGE + (TABS[tab] ? `?tab=${tab}` + (at ? `&at=${encodeURIComponent(at)}` : '') : '')

// Which view, kept in the address so that back and forward work, whoever changed it.
function useRoute(navigate) {
  const [search, setSearch] = useState(window.location.search)
  const seen = useRef(window.location.search)
  const look = () => { if (window.location.search !== seen.current) { seen.current = window.location.search; setSearch(seen.current) } }
  useEffect(look) // the dashboard may show this page again with another address
  useEffect(() => { window.addEventListener('popstate', look); return () => window.removeEventListener('popstate', look) }, [])
  const go = (tab, at = '') => { const url = addressOf(tab, at); setSearch(url.slice(PAGE.length)); navigate(url) }
  return [initialTab(search), sectionOf(search), go]
}

export default function Page() {
  const { api, navigate } = useHost()
  const [client, error] = useClientOrError()
  const v = useSyncExternalStore(store.subscribe, store.getState, store.getState)
  const [tab, at, go] = useRoute(navigate)
  const [settings, setSettings] = useState(null)
  const [err, setErr] = useState('')
  const [first, setFirst] = useState(null) // the first set-up: decided once, over with the first call
  const latest = useRef(null)
  const turn = useRef(0)
  latest.current = { go, navigate }
  const active = inCall(v)

  const reload = async () => {
    const mine = ++turn.current
    const s = await store.loadSettings(api, true)
    if (mine === turn.current) { setSettings(s); setErr(''); setFirst((f) => (f === null ? !store.isReady(s) : f)) }
  }
  const load = () => { setErr(''); reload().catch((e) => setErr(errText(e) || 'It gave no reason.')) }
  useEffect(() => { setApi(api); clientLog({ module: 'index', event: 'load', storeBuild: store.BUILD }) }, [api])
  useEffect(() => { store.setQueryClient(client, error) }, [client])
  useEffect(() => { load() }, [api, tab])
  useEffect(() => { if (active) setFirst(false) }, [active])

  const atHome = tab === 'call' && !(err && !settings) // while it loads, too: the small control would only flash
  useEffect(() => { setHome(atHome, () => latest.current.go('call'), api) }, [atHome, api])
  useEffect(() => () => setHome(false), [])

  const debugging = !!(settings && settings.config.debugMode)

  const view = () => {
    if (!settings) {
      return err ? h('div', { className: 'kv-page-say', role: 'alert' }, h('h2', { className: 'big' }, 'Kiro Voice does not answer'), h('p', null, err), h('button', { type: 'button', className: 'kv-b main', onClick: load }, 'Try again'))
        : h('p', { className: 'kv-page-say', role: 'status' }, 'Loading')
    }
    if (tab === 'settings') return h(Settings, { api, settings, reload, at, openDebug: () => go('debug') })
    if (tab === 'debug') return h(Debug, { api, id: at, go })
    if (first && !active) return h(Setup, { api, settings, reload })
    return h(Call, { api, settings, navigate, openSettings: (section) => go('settings', section) })
  }
  return h('div', { className: 'kv kv-page', onFocus: showFocused }, h('style', null, STYLE),
    h('header', { className: 'kv-head' + (atHome && active ? ' live' : '') }, h('h1', null, TABS[tab] || 'Kiro Voice'),
      h('div', { className: 'kv-acts' }, tab !== 'debug' && debugging && h('button', { type: 'button', className: 'kv-b', onClick: () => go('debug') }, h('span', { className: 'kv-rec' }, 'Debug logs')),
        h('button', { type: 'button', className: 'kv-b', onClick: () => go(tab === 'call' ? 'settings' : 'call') }, tab === 'call' ? 'Settings' : active ? 'Back to the call' : 'Back'))),
    atHome && active && debugging && h('div', { className: 'kv-debugging' }, h('span', { className: 'kv-rec' }, 'Debug mode is on'), h('button', { type: 'button', className: 'kv-b text', onClick: () => go('debug') }, 'Open logs')), // on a phone the head is away during a call
    settings && err && h('p', { className: 'kv-page-say kv-err', role: 'alert' }, `Kiro Voice does not answer. ${err}`, ' ', h('button', { type: 'button', className: 'kv-b', onClick: load }, 'Try again')),
    view())
}

const STYLE = PARTS + BOARD + CALL + PANEL + TROUBLE + PAY + SOUND + SETTINGS + SETUP + DEBUG + `
.kv-page{display:flex;flex-direction:column;height:100%;min-height:0;max-height:100dvh;overflow:hidden}
.kv-head{flex:none;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:16px 24px 14px}
.kv .kv-page-say{display:grid;gap:12px;justify-items:start;padding:8px 24px;overflow-wrap:anywhere}
.kv-debugging{display:none}
@container kv (max-width:759.98px){.kv-debugging{flex:none;display:flex;align-items:center;justify-content:space-between;padding:2px 12px;font-size:13px}.kv-head{padding:10px 12px}.kv-head.live{display:none}.kv .kv-page-say{padding:8px 12px}}
`
