// The Talk chip. The dashboard mounts this in a popover on every click, so mounting is the click: close the popover,
// then start or stop. The dashboard keeps this file until a reload, so the store may be of another release: only
// what starts and stops a call is needed from it, and everything else may be missing.
import { useEffect } from 'react'
import * as store from './store.mjs?v=0.2.0+dev.20261231.5'
import * as report from './report.mjs?v=0.2.0+dev.20261231.5'
import * as build from './build.mjs?v=0.2.0+dev.20261231.5'
import * as float from './float.mjs?v=0.2.0+dev.20261231.5'
import * as tab from './voice-tab.mjs?v=0.2.0+dev.20261231.5'
import { apiBase } from './link.mjs?v=0.2.0+dev.20261231.5'
import { useClientOrError, useHost } from './host.mjs?v=0.2.0+dev.20261231.5'

const ONE_CLICK_MS = 400
let last = -Infinity
let loaded = false

const log = (event, more = {}) => { try { report.clientLog({ module: 'session-control', event, storeBuild: store.BUILD, keys: Object.keys(store), msg: `chip ${build.BUILD}`, ...more }) } catch (_) { /* Talk works without a log */ } }
function helper(module, name, ...args) {
  try {
    if (typeof module[name] !== 'function') throw new Error(`${name} is missing`)
    return module[name](...args)
  } catch (error) { log('helper', { error }); return undefined }
}
const named = (e) => new Error(`Talk did not work (chip ${build.BUILD}, store ${store.BUILD || 'unknown'}): ${(e && e.message) || e}`, { cause: e })
const bare = (key) => String(key || '').replace(/^dashboard:/, '')

// The call shows beside the chat, and its names come from the backend.
function show({ api, sessionKey, navigate, notify }) {
  helper(float, 'setSession', { api, navigate, notify })
  helper(tab, 'openVoiceTab', sessionKey)
  api.get(`${apiBase}/tasks`).then((view) => helper(store, 'setTasks', view)).catch(() => { /* only names come from it */ })
}

function toggle({ api, sessionKey, member, navigate, notify }) {
  const now = store.getState()
  const active = now.starting || now.status === 'listening' || now.status === 'connecting' || now.status === 'reconnecting'
  if (active && bare(now.sessionKey) === bare(sessionKey)) { log('stop'); store.stop('stopped'); return }
  log('start')
  helper(store, 'ensureSession', sessionKey)
  Promise.resolve(store.startFromChip({ api, sessionKey, member, navigate, notify, onStart: () => show({ api, sessionKey, navigate, notify }) })).catch((e) => {
    const error = named(e)
    log('error', { error })
    notify(error.message, { type: 'error' })
  })
}

export default function SessionControl({ session, onClose }) {
  const { api, navigate, notify } = useHost()
  const [client, error] = useClientOrError()
  useEffect(() => {
    const click = Date.now() - last >= ONE_CLICK_MS
    if (click) last = Date.now()
    helper(report, 'setApi', api)
    helper(store, 'setHostRefresh', onClose)
    helper(store, 'setQueryClient', client, error)
    if (!loaded) { loaded = true; log('load') }
    if (onClose) onClose()
    if (!click) return
    try { toggle({ api, sessionKey: session && session.sessionKey, member: (session && session.member && session.member.name) || '', navigate, notify }) } catch (e) { const wrong = named(e); log('error', { error: wrong }); throw wrong }
  }, [])
  return null
}
