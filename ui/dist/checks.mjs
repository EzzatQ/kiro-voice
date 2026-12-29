// Does everything answer? One plain line for each part, and a report the owner can read before giving it to anybody.
import React, { useState } from 'react'
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.24'
import { Icon, errCode, errText } from './parts.mjs?v=0.1.0+dev.20261229.24'
import { signIn, trouble } from './trouble.mjs?v=0.1.0+dev.20261229.24'

const h = React.createElement
const FILE = 'kiro-voice-diagnostics.txt'
const FORM = 'https://github.com/EzzatQ/kiro-voice/issues/new/choose'
const VENDOR = { gemini: 'Google', grok: 'xAI', openai: 'OpenAI' }
const raw = (e) => ({ status: e && e.status, error: errText(e), code: errCode(e) || undefined })

// `diag` and `aws` are { ok: answer } or { bad: error }; aws is null when Nova was not asked. -> [{ ok, text, todo, command }]
export function findings(settings, diag, aws) {
  const c = settings.config
  const lines = []
  if (diag.bad) lines.push({ ok: false, text: 'Kiro Voice does not answer', todo: 'Restart the app in Kiro Crew, then check again.' })
  else {
    const reached = !!(diag.ok.tokenExchange && diag.ok.tokenExchange.ok)
    lines.push({ ok: true, text: 'Kiro Voice answers' }, reached ? { ok: true, text: 'It reaches Kiro Crew' } : { ok: false, text: 'It cannot reach Kiro Crew', todo: 'Restart Kiro Crew, then check again.' })
  }
  if (!settings.ready) lines.push({ ok: false, text: 'The voice service is not set up', todo: c.provider === 'nova' ? 'Choose who pays under Voice service.' : 'Add the key under Voice service.' })
  if (aws && aws.ok) lines.push({ ok: true, text: 'Your AWS account can use Nova' })
  if (aws && aws.bad) {
    const code = errCode(aws.bad)
    const what = code && trouble({ status: 'idle', starting: false, code, error: '' }, c)
    lines.push({ ok: false, text: what ? what.title : 'Nova did not answer', todo: what ? what.text : errText(aws.bad), command: code === 'aws_signin' ? signIn(c.awsProfile) : '' })
  }
  const brand = VENDOR[c.provider]
  const tls = !diag.bad && brand && diag.ok.tls && (Array.isArray(diag.ok.tls) ? diag.ok.tls.find((x) => x.provider === c.provider) : diag.ok.tls[c.provider])
  if (tls) {
    const ok = tls === true || tls.ok === true
    lines.push({ ok, text: ok ? `${brand} can be reached` : `${brand} cannot be reached`, todo: ok ? '' : 'Check the internet connection of the computer that runs Kiro Crew.' })
  }
  return lines
}

export function Checks({ api, settings }) {
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const run = async () => {
    setBusy(true)
    const ask = (p) => p.then((ok) => ({ ok: ok || {} }), (bad) => ({ bad }))
    const [diag, aws] = await Promise.all([ask(api.get(`${apiBase}/diag`)), settings.ready && settings.config.provider === 'nova' ? ask(api.post(`${apiBase}/aws/check`)) : null])
    const answers = { diag: diag.ok || raw(diag.bad), ...(aws ? { awsCheck: aws.ok || raw(aws.bad) } : {}) }
    setDone({ lines: findings(settings, diag, aws), answers: JSON.stringify(answers, null, 2) })
    setBusy(false)
  }
  return h('div', { className: 'kv-checks' },
    h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', disabled: busy, onClick: run }, 'Check for problems')),
    h('div', { role: 'status' }, busy ? 'Checking' : done && h('ul', null, done.lines.map((l) => h('li', { key: l.text, className: l.ok ? 'ok' : 'bad' }, h(Icon, { name: l.ok ? 'check' : 'cross' }),
      h('div', null, h('span', { className: 'kv-sr' }, l.ok ? 'Works: ' : 'Problem: '), l.text, l.todo && h('p', { className: 'kv-help' }, l.todo), l.command && h('code', null, l.command)))))),
    done && !busy && h('details', null, h('summary', null, 'Technical details'), h('pre', { tabIndex: 0, role: 'region', 'aria-label': 'Technical details' }, done.answers)))
}

export function Report({ api }) {
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState('')
  const [err, setErr] = useState('')
  const make = async () => { setBusy(true); setErr(''); setNote(''); try { setR(await api.get(`${apiBase}/diagnostics`)) } catch (e) { setErr(errText(e)) } finally { setBusy(false) } }
  const copy = async () => { try { await navigator.clipboard.writeText(r.text); setNote('Copied') } catch (_) { setNote('Copying is blocked here. Select the text instead.') } }
  const download = () => {
    const url = URL.createObjectURL(new Blob([r.text], { type: 'text/plain' }))
    const a = document.createElement('a')
    a.href = url
    a.download = FILE
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return h('div', { className: 'kv-checks' },
    h('div', null, h('strong', null, 'Send feedback or report a problem'), h('p', { className: 'kv-help' }, 'The report leaves out your keys, conversations, session titles and your name. Read it before you share it.'),
      h('p', { className: 'kv-help' }, h('a', { href: FORM, target: '_blank', rel: 'noopener noreferrer' }, 'Open the form on GitHub'), '. Everybody can read what you post there.')),
    h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', disabled: busy, onClick: make }, r ? 'Make a new report' : 'Make a report'),
      r && h('button', { type: 'button', className: 'kv-b', onClick: copy }, 'Copy'), r && h('button', { type: 'button', className: 'kv-b', onClick: download }, 'Download'), h('small', { role: 'status' }, busy ? 'Collecting' : note)),
    err && h('p', { role: 'alert', className: 'kv-err' }, err),
    r && h('pre', { tabIndex: 0, role: 'region', 'aria-label': 'Report' }, r.text),
    r && r.logPath && h('p', { className: 'kv-help' }, 'The log file on the computer that runs Kiro Crew: ', h('code', null, r.logPath)))
}

export const CSS = `
.kv-checks{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}
.kv .kv-checks ul{display:grid;gap:10px}
.kv-checks li{display:flex;gap:10px;align-items:flex-start;overflow-wrap:anywhere}
.kv-checks li>div{min-width:0}
.kv-checks li .kv-ic{margin-top:1px;width:18px;height:18px;stroke-width:2.4}
.kv-checks .ok .kv-ic{color:var(--accent-ink,inherit)}
.kv-checks .bad .kv-ic{color:var(--danger-text,color-mix(in srgb,var(--danger,#c33) 55%,var(--text,#000)))}
.kv-checks strong{font-weight:500;color:var(--text-strong,inherit)}
.kv-checks a{color:inherit;text-decoration:underline}
.kv-checks summary{font-size:13px;color:var(--muted,inherit);cursor:pointer}
.kv-checks code{padding:2px 6px;border-radius:6px;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text,inherit);font:12px/18px ui-monospace,monospace;overflow-wrap:anywhere;user-select:all}
.kv-checks pre{max-height:260px;margin:8px 0 0;padding:10px 12px;overflow:auto;border:1px solid var(--border,#8886);border-radius:8px;background:var(--bg-elevated,transparent);font:12px/18px ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere}
`
