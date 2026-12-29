// The tab beside a session. It never starts a call by itself.
import React, { useEffect } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.16'
import { clientLog, setApi } from './report.mjs?v=0.1.0+dev.20261229.16'
import { useClientOrError, useHost } from './host.mjs?v=0.1.0+dev.20261229.16'
import { CSS as PARTS, showFocused } from './parts.mjs?v=0.1.0+dev.20261229.16'
import { CSS as BOARD } from './board.mjs?v=0.1.0+dev.20261229.16'
import { CSS as CALL } from './call.mjs?v=0.1.0+dev.20261229.16'
import { CSS as TROUBLE } from './trouble.mjs?v=0.1.0+dev.20261229.16'
import { CSS as PANEL, VoiceControls } from './session-panel.mjs?v=0.1.0+dev.20261229.16'

const h = React.createElement
const STYLE = PARTS + BOARD + CALL + TROUBLE + PANEL + `
.kv-tab{display:flex;flex-direction:column;height:100%;min-height:0;max-height:100dvh;overflow-y:auto}
.kv-tab>.kv-pane{border:0;border-radius:0;min-height:340px}
.kv-tab>.kv-pane>.kv-band .kv-wave{border-radius:0;clip-path:inset(0 0 -20px 0)}
`

export default function Panel() {
  const { api, navigate, info } = useHost()
  const [client, error] = useClientOrError()
  const sessionKey = (info.session && info.session.sessionKey) || ''
  useEffect(() => { setApi(api); clientLog({ module: 'panel', event: 'load', storeBuild: store.BUILD }) }, [api])
  useEffect(() => { store.setQueryClient(client, error) }, [client])
  return h('div', { className: 'kv kv-tab', onFocus: showFocused }, h('style', null, STYLE),
    sessionKey ? h(VoiceControls, { key: sessionKey, api, sessionKey, navigate }) : h('p', { className: 'kv-panel-say' }, 'Open a session to talk to it.'))
}
