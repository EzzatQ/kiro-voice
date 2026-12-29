// The page of Kiro Voice: the call, the first set-up, and Settings.
import React, { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.16'
import { clientLog, setApi } from './report.mjs?v=0.1.0+dev.20261229.16'
import { useClientOrError, useHost } from './host.mjs?v=0.1.0+dev.20261229.16'
import { CSS as PARTS, Icon, errText, inCall, read, showFocused, write } from './parts.mjs?v=0.1.0+dev.20261229.16'
import { CSS as BOARD, waiting } from './board.mjs?v=0.1.0+dev.20261229.16'
import { CSS as CALL, Call } from './call.mjs?v=0.1.0+dev.20261229.16'
import { closeSide, openSide, setDrawer, useSideState } from './side.mjs?v=0.1.0+dev.20261229.16'
import { CSS as PANEL, PAGE } from './session-panel.mjs?v=0.1.0+dev.20261229.16'
import { CSS as TROUBLE } from './trouble.mjs?v=0.1.0+dev.20261229.16'
import { CSS as PAY } from './pay.mjs?v=0.1.0+dev.20261229.16'
import { CSS as SOUND } from './sound.mjs?v=0.1.0+dev.20261229.16'
import { CSS as SETTINGS, Settings } from './settings.mjs?v=0.1.0+dev.20261229.16'
import { CSS as SETUP, Setup } from './setup.mjs?v=0.1.0+dev.20261229.16'
import { CSS as DEBUG, Debug, Live } from './debug.mjs?v=0.1.0+dev.20261229.16'
import { setHome } from './float.mjs?v=0.1.0+dev.20261229.16'

const h = React.createElement
const LS_LIVE = 'kiro-voice.liveLog'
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

// Opens and shuts what stands beside the conversation. On a phone the page has its own bar for that.
function SideKeys({ v, live, onLive }) {
  const side = useSideState()
  const items = waiting(v).filter((x) => !x.chose)
  const open = side.open || live
  return [h('button', { key: 's', type: 'button', className: 'kv-b kv-side-key', 'aria-expanded': open, onClick: () => { if (!open) return openSide(); closeSide(); if (live) onLive(false) } },
    !open && items.some((x) => !x.isNew) && h('i', { className: 'dot' }), open ? 'Hide side' : items.length ? `Needs you ${items.length}` : 'Show side'),
  h('button', { key: 'd', type: 'button', className: 'kv-b kv-drawer-key', 'aria-expanded': side.drawer, onClick: () => setDrawer(!side.drawer) }, h(Icon, { name: 'search' }), 'Sessions')]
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
  useEffect(() => { setHome(atHome, () => latest.current.go('call'), api, (to) => latest.current.navigate(to)) }, [atHome, api])
  useEffect(() => () => setHome(false), [])

  const debugging = !!(settings && settings.config.debugMode)
  const logged = atHome && active ? v.debugLog : '' // debug mode counts from the next call: this one may have no log
  const [liveOpen, setLiveOpen] = useState(read(LS_LIVE, '') === '1')
  const showLive = useCallback((on) => {
    write(LS_LIVE, on ? '1' : '0')
    setLiveOpen(on)
    if (!on) requestAnimationFrame(() => { // the button that had the focus may be gone with the log
      const key = [...document.querySelectorAll('.kv-live-key')].find((el) => el.offsetParent); if (key) key.focus()
    })
  }, [])
  const closeLive = useCallback(() => showLive(false), [])
  const fullLog = useCallback(() => latest.current.go('debug', latest.current.logged), [])
  latest.current.logged = logged
  const liveKey = (tone) => h('button', { type: 'button', className: `kv-b kv-live-key ${tone}`, 'aria-expanded': liveOpen, onClick: () => showLive(!liveOpen) }, liveOpen ? 'Hide live log' : 'Show live log')

  const view = () => {
    if (!settings) {
      return err ? h('div', { className: 'kv-page-say', role: 'alert' }, h('h2', { className: 'big' }, 'Kiro Voice does not answer'), h('p', null, err), h('button', { type: 'button', className: 'kv-b main', onClick: load }, 'Try again'))
        : h('p', { className: 'kv-page-say', role: 'status' }, 'Loading')
    }
    if (tab === 'settings') return h(Settings, { api, settings, reload, at, openDebug: () => go('debug') })
    if (tab === 'debug') return h(Debug, { api, id: at, go })
    if (first && !active) return h(Setup, { api, settings, reload })
    return h(Call, { api, settings, navigate, openSettings: (section) => go('settings', section),
      live: logged && liveOpen ? h(Live, { key: logged, api, id: logged, onFull: fullLog, onClose: closeLive }) : null })
  }
  return h('div', { className: 'kv kv-page', onFocus: showFocused }, h('style', null, STYLE),
    h('header', { className: 'kv-head' + (atHome && active ? ' live' : '') }, h('h1', null, TABS[tab] || 'Kiro Voice'),
      h('div', { className: 'kv-acts' }, tab === 'call' && settings && (!first || active) && h(SideKeys, { v, live: !!logged && liveOpen, onLive: showLive }), logged && liveKey(''), tab !== 'debug' && debugging && h('button', { type: 'button', className: 'kv-b', onClick: () => go('debug') }, h('span', { className: 'kv-rec' }, 'Debug logs')),
        h('button', { type: 'button', className: 'kv-b', onClick: () => go(tab === 'call' ? 'settings' : 'call') }, tab === 'call' ? 'Settings' : active ? 'Back to the call' : 'Back'))),
    atHome && active && (debugging || logged) && h('div', { className: 'kv-debugging' }, h('span', { className: 'kv-rec' }, logged ? 'This call is logged' : 'Debug mode starts with the next call'), logged ? h('span', { className: 'kv-acts' }, liveOpen && h('button', { type: 'button', className: 'kv-b text', onClick: fullLog }, 'Full page'), liveKey('text')) : h('button', { type: 'button', className: 'kv-b text', onClick: () => go('debug') }, 'Open logs')), // on a phone the head is away during a call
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
