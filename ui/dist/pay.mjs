// Who pays for calls. Nova signs with an AWS profile from the machine that runs Kiro Crew; the page only ever sees profile
// names and an account number, and nothing is saved until the owner has seen which account pays.
import React, { useEffect, useRef, useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261228.41'
import { errCode, errText } from './parts.mjs?v=0.1.0+dev.20261228.41'
import { signIn } from './trouble.mjs?v=0.1.0+dev.20261228.41'

const h = React.createElement
export const shortAccount = (a) => `ending ${String(a).slice(-4)}`
const WHY = { aws_signin: 'Your AWS sign-in expired. Sign in again on the computer that runs Kiro Crew:', no_nova: 'This account cannot use Nova 2.5 Sonic yet. Ask for access in Amazon Bedrock, or choose another profile.',
  offline: 'The computer that runs Kiro Crew has no connection to AWS.' }

// `onDone(ok)`: the account is confirmed; ok says whether Nova answered.
export function AwsPay({ api, c, id, onDone }) {
  const [list, setList] = useState(null)
  const [profile, setProfile] = useState(c.awsProfile || '')
  const [region, setRegion] = useState(c.awsRegion || 'us-east-1')
  const [found, setFound] = useState('')
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState(null) // { code, text }
  const [saved, setSaved] = useState(false)
  const turn = useRef(0)
  const fail = (e) => setErr({ code: errCode(e), text: errText(e) })
  const load = () => { setErr(null); api.get(`${apiBase}/aws/profiles`).then(setList).catch(fail) }
  useEffect(load, [api])
  const look = async (p, r) => {
    const mine = ++turn.current
    setFound(''); setErr(null); setSaved(false)
    if (!p) return
    setBusy('look')
    try { const x = await api.post(`${apiBase}/aws/account`, { profile: p, region: r }); if (mine === turn.current) setFound(x.account) } catch (e) { if (mine === turn.current) fail(e) }
    if (mine === turn.current) setBusy('')
  }
  const confirm = async () => {
    setErr(null)
    let ok = saved
    try {
      if (!ok) { setBusy('save'); await api.post(`${apiBase}/aws/confirm`, { profile, region, account: found }); ok = true; setSaved(true) }
      setBusy('nova')
      await api.post(`${apiBase}/aws/check`)
      setBusy('')
      onDone(true)
    } catch (e) { setBusy(''); fail(e) }
  }
  const names = list ? list.profiles : []
  if (list && !names.length) {
    return h('div', { className: 'kv-note' }, h('p', null, 'No AWS profiles found. On the computer that runs Kiro Crew, run:'), h('code', null, 'aws configure'), h('button', { type: 'button', className: 'kv-b', onClick: load }, 'Look again'))
  }
  return h('div', { className: 'kv-pay' },
    h('div', { className: 'kv-fields' },
      h('label', { htmlFor: id('awsProfile') }, 'AWS profile', h('select', { id: id('awsProfile'), className: 'kv-select', value: profile, onChange: (e) => { setProfile(e.target.value); look(e.target.value, region) } },
        h('option', { value: '' }, 'Choose a profile'), profile && !names.includes(profile) && h('option', { value: profile }, profile + (list ? ' (not found)' : '')), names.map((n) => h('option', { key: n, value: n }, n)))),
      h('label', { htmlFor: id('awsRegion') }, 'Region', h('select', { id: id('awsRegion'), className: 'kv-select', value: region, onChange: (e) => { setRegion(e.target.value); look(profile, e.target.value) } },
        (list ? list.regions : [region]).map((r) => h('option', { key: r, value: r }, r))))),
    busy && h('p', { role: 'status' }, busy === 'look' ? 'Looking up the account' : 'Asking Nova if this account may use it'),
    found && !busy && !saved && h('div', { className: 'kv-note' }, h('p', null, 'Account ', h('strong', null, shortAccount(found)), ' will pay for calls. The cost shows on your AWS bill.'),
      h('details', null, h('summary', null, 'Whole number'), found), h('button', { type: 'button', className: 'kv-b main', onClick: confirm }, 'Use this account')),
    err && h('div', { className: 'kv-note warn', role: 'alert' }, h('p', null, WHY[err.code] || err.text), err.code === 'aws_signin' && h('code', null, signIn(profile)),
      h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', onClick: () => (saved ? confirm() : profile ? look(profile, region) : load()) }, 'Check again'),
        saved && h('button', { type: 'button', className: 'kv-b text', onClick: () => onDone(false) }, 'Go on anyway')),
      WHY[err.code] && h('details', null, h('summary', null, 'Details'), err.text)))
}

export const CSS = `
.kv-pay,.kv-fields label{display:grid;gap:12px}
.kv-fields{display:flex;flex-wrap:wrap;gap:12px}
.kv-fields label{flex:1 1 180px;gap:4px;min-width:0;font-size:13px}
.kv-note code{padding:4px 8px;border-radius:6px;background:var(--bg-hover,rgba(128,128,128,.2));font:13px/20px ui-monospace,monospace;user-select:all}
.kv-note summary{cursor:pointer;font-size:12px;line-height:16px;color:var(--muted,inherit)}
.kv-note.warn summary{color:inherit}
.kv-note details{font-size:13px}
`
