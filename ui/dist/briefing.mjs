// The voice cannot read sessions it did not start. A chat of the owner's can, so this opens one with the request filled
// in; the owner sends it, and the backend keeps the briefing that comes back.
import React, { useEffect, useState } from 'react'
import * as sdk from '@kirocrew/app-sdk'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.19'
import { errText } from './parts.mjs?v=0.1.0+dev.20261229.19'

const h = React.createElement
const POLL_MS = 10000
const noLauncher = () => ({})

export function useBriefing(api) {
  const { createChat, openChat } = (sdk.useChatLauncher || noLauncher)()
  const [b, setB] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [asked, setAsked] = useState(false)
  useEffect(() => {
    const load = () => api.get(`${apiBase}/briefing`).then(setB).catch(() => { /* the next poll tries again */ })
    load()
    const t = setInterval(load, POLL_MS)
    return () => clearInterval(t)
  }, [api])
  const act = (fn) => async () => { setBusy(true); setErr(''); try { await fn() } catch (e) { setErr(errText(e)) } finally { setBusy(false) } }
  const open = act(async () => {
    const { title, ...chat } = b.chat
    const slotKey = await createChat(b.at ? chat : { ...chat, title }) // a title sent again would undo the owner's own name
    openChat({ slotKey, message: b.prompt, autoSend: false })
    setAsked(true)
  })
  const forget = act(async () => { setB(await api.del(`${apiBase}/briefing`)) })
  const cannot = !createChat ? 'This version of Kiro Crew cannot open that chat.' : b && !b.receiving ? 'Kiro Voice is not receiving replies right now, so a new briefing would not arrive.' : ''
  return { b, busy, err, open, forget, cannot, asked: asked && !(b && b.at) }
}

// The offer after set-up. It goes away once there is a briefing.
export function BriefingOffer({ api }) {
  const { b, busy, err, open, cannot, asked } = useBriefing(api)
  if (!b || b.at || cannot) return null
  return h('div', { className: 'kv-note' }, h('p', null, h('strong', null, 'Tell the voice about your earlier work.'), ' Optional. This opens a chat with a request already written. You press Send there.'),
    h('button', { type: 'button', className: 'kv-b', disabled: busy, onClick: open }, 'Open the chat'), asked && h('small', { role: 'status' }, 'Waiting for the briefing.'), err && h('p', { role: 'alert' }, err))
}
