// When something goes wrong or a call ends by itself: what happened, in words the owner can use, and what to do next.
import React, { useState } from 'react'
import * as store from './store.mjs?v=0.1.0+dev.20261229.28'

const h = React.createElement
const KEEP = 'Your tasks keep running.'
const word = (s) => (/^[\w.@+-]+$/.test(s) ? s : `'${s.replace(/'/g, `'\\''`)}'`)
export const signIn = (profile) => 'aws sso login' + (profile ? ' --profile ' + word(profile) : '')

// [title, text, actions, tone]. The first action is the main one.
const CASES = {
  mic_blocked: () => ['The microphone is blocked', 'Allow it for this page in your browser, then try again.', ['again', 'type']],
  no_mic: () => ['No microphone found', 'Connect one and try again, or type instead.', ['again', 'type']],
  mic_busy: () => ['The microphone did not start', 'Another program may be using it. Close that program and try again.', ['again', 'type']],
  no_https: () => ['The microphone needs a secure page', 'Browsers allow it on HTTPS or localhost only. Open Kiro Crew at its HTTPS address, or type instead.', ['type']],
  aws_signin: () => ['Your AWS sign-in expired', 'Sign in again on the computer that runs Kiro Crew.', ['copy', 'again'], 'warn'],
  no_nova: () => ['This account cannot use Nova', 'Ask for access to Nova 2.5 Sonic in Amazon Bedrock, or choose another account.', ['service', 'again'], 'warn', 'Change account'],
  aws_setup: () => ['AWS is not set up yet', 'Choose the AWS profile that pays for calls.', ['service', 'again'], 'warn', 'Choose a profile'],
  aws_account: () => ['The AWS account changed', 'This profile now belongs to another account. Confirm who pays before the next call.', ['service'], 'warn', 'Change account'],
  no_key: () => ['The API key is missing', 'Add the key of your voice service.', ['service'], 'warn', 'Add the key'],
  offline: () => ['No connection to the voice service', 'Check the internet connection of the computer that runs Kiro Crew.', ['again'], 'warn'],
  daily_cap: (c) => [`You used your ${c.dailyCapMinutes || ''} minutes today`.replace('  ', ' '), KEEP + ' You can raise the limit.', ['limits']],
  dropped: () => ['The call dropped', KEEP, ['again'], '', 'Call again'],
  moved: () => ['The call moved to another window', 'It runs in the window you opened last.', ['again'], '', 'Bring it here'],
  idle: (c) => [`The call ended: ${c.idleMinutes || 'a few'} quiet minutes`, KEEP, ['again'], '', 'Continue call'],
  reload: () => ['Your settings changed', '"Answer only my voice" was turned on somewhere else. Try again, or reload this page.', ['again']],
  connect: () => ['The call did not start', 'Try again. If it keeps failing, check for problems in Settings.', ['again', 'check'], 'warn'],
}
const ENDED = { idle: 'idle', daily_cap: 'daily_cap', provider_closed: 'dropped' }
CASES.provider_closed = CASES.dropped

// What went wrong, or null. While a call runs only its message counts.
export function trouble(v, config = {}) {
  if (store.isActive(v) || v.status === 'reconnecting') return null
  const code = v.code || (v.error ? 'connect' : ENDED[v.stopReason] || '')
  if (!code) return null
  const [title, text, actions, tone = '', main = ''] = (CASES[code] || CASES.connect)(config)
  return { code, title, text, actions, tone: tone || 'grey', main, detail: v.error && code !== 'idle' && code !== 'moved' && code !== 'daily_cap' ? v.error : '' }
}

const NAMES = { again: 'Try again', type: 'Type instead', copy: 'Copy the command', service: 'Open settings', limits: 'Change the limit', check: 'Check for problems' }
export function Trouble({ what, config = {}, onAgain, onType, onSettings }) {
  const [note, setNote] = useState('')
  const command = signIn(config.awsProfile)
  const copy = async () => { try { await navigator.clipboard.writeText(command); setNote('Copied') } catch (_) { setNote('Copying is blocked here. Select the command instead.') } }
  const act = { again: onAgain, type: onType, copy, service: () => onSettings('service'), limits: () => onSettings('limits'), check: () => onSettings('help') }
  return h('div', { className: 'kv-trouble', role: 'alert' },
    h('p', null, what.text), what.code === 'aws_signin' && h('code', null, command),
    h('div', { className: 'kv-acts' }, what.actions.filter((a) => act[a]).map((a, i) => h('button', { key: a, type: 'button', className: 'kv-b ' + (i ? 'text' : 'main'), onClick: act[a] }, (!i && what.main) || NAMES[a])),
      note && h('small', { role: 'status' }, note)),
    what.detail && h('details', null, h('summary', null, 'Details'), h('p', null, what.detail)))
}

export const CSS = `
.kv-trouble{display:grid;gap:12px;justify-items:start;padding:28px 20px 12px;overflow-wrap:anywhere}
.kv-trouble code{padding:6px 10px;border-radius:8px;background:var(--bg-hover,rgba(128,128,128,.2));font:13px/20px ui-monospace,monospace;user-select:all}
.kv-trouble summary{cursor:pointer;font-size:12px;line-height:16px;color:var(--muted,inherit)}
.kv-trouble details p{margin-top:4px;font-size:12px;line-height:18px}
`
