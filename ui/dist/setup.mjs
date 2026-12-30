// The first run: who runs the voice, who pays, a sound check, and the first call. Each finished step becomes one line.
import React, { useId, useState } from 'react'
import * as store from './store.mjs?v=0.2.0+dev.20261230.4'
import { apiBase } from './link.mjs?v=0.2.0+dev.20261230.4'
import { Ghost, Icon, errText } from './parts.mjs?v=0.2.0+dev.20261230.4'
import { StartButtons, startOptions } from './call.mjs?v=0.2.0+dev.20261230.4'
import { FREE_TIER, KeyField, KEYS, PROVIDER_LABEL, SERVICES } from './settings.mjs?v=0.2.0+dev.20261230.4'
import { AwsPay, shortAccount } from './pay.mjs?v=0.2.0+dev.20261230.4'
import { SoundCheck } from './sound.mjs?v=0.2.0+dev.20261230.4'
import { Teach, CSS as TEACH } from './teach.mjs?v=0.2.0+dev.20261230.4'
import { CSS as TRY, TryVoice } from './try-voice.mjs?v=0.2.0+dev.20261230.4'
import { BriefingOffer } from './briefing.mjs?v=0.2.0+dev.20261230.4'

const h = React.createElement
const COST = { nova: 'Uses your AWS account.', gemini: 'Uses a Google API key.', grok: 'Uses an xAI API key.', openai: 'Uses an OpenAI API key. Not tried live yet.' }

function Step({ n, done, title, onChange, children }) {
  return h('li', { className: 'kv-step' + (done ? ' ok' : '') }, h('i', { 'aria-hidden': 'true' }, done ? h(Icon, { name: 'check' }) : n), h('h3', null, title),
    onChange ? h('button', { type: 'button', className: 'kv-b text', 'aria-label': `Change: ${title}`, onClick: onChange }, 'Change') : h('span'), children && h('div', { className: 'kv-step-in' }, children))
}

const Say = () => h('section', { 'aria-label': 'What you can say' }, h('h2', { className: 'big' }, 'What you can say'),
  h('ul', { className: 'kv-says' }, [['"Find out why the login test fails."', 'It starts a session and tells you the result.'], ['"What needs me?"', 'It goes through questions from all your sessions.'],
    ['"Put me through to Research."', 'You talk to one Bot, then say "back".']].map(([a, b]) => h('li', { key: a }, h('p', null, a), h('small', null, b)))),
  h('p', { className: 'kv-says-end' }, 'The voice can never approve anything. When a session wants to run a tool, you decide in that session.'))

export function Setup({ api, settings, reload }) {
  const uid = useId().replace(/:/g, '')
  const id = (n) => `kv-${uid}-${n}`
  const [at, setAt] = useState('') // a step the owner opened again
  const [paid, setPaid] = useState(settings.ready)
  const [heard, setHeard] = useState(false)
  const [asked, setAsked] = useState(false)      // who may talk to it
  const [teach, setTeach] = useState('')         // yes: it learns the owner's voice (learn), then they try it (try)
  const [err, setErr] = useState('')
  const c = settings.config
  const nova = c.provider === 'nova'
  const save = async (fn) => { setErr(''); try { await fn(); await reload(); return true } catch (e) { setErr(errText(e)); return false } }
  const pick = async (provider) => { if (provider === c.provider) { setAt(''); return } if (await save(() => api.put(`${apiBase}/settings`, { provider }))) { setPaid(false); setAt('') } }
  const key = KEYS[c.provider]
  const payDone = paid && settings.ready && at !== 'pay'
  const step = at || (!payDone ? 'pay' : !heard ? 'sound' : !asked ? 'who' : 'ready')
  const ready = step === 'ready'
  return h('div', { className: 'kv-setup' }, h('div', { className: 'kv-setup-in' },
    h('div', null, h(Ghost, { asleep: !ready }), h('h2', { className: 'kv-setup-h' }, ready ? 'Ready when you are' : 'Set up your first call'),
      err && h('p', { role: 'alert', className: 'kv-err' }, err),
      h('ol', { className: 'kv-steps' },
        step === 'service' ? h(Step, { n: 1, title: 'Who runs the voice' }, h('p', null, 'What you say, and parts of your sessions, go to this company during a call.'),
          h('div', { className: 'kv-options' }, SERVICES.map(([p, name]) => h('button', { key: p, type: 'button', className: 'kv-option', 'aria-pressed': p === c.provider, onClick: () => pick(p) }, h('strong', null, name), h('small', null, COST[p])))))
          : h(Step, { n: 1, done: true, title: `${PROVIDER_LABEL[c.provider]} runs the voice`, onChange: () => setAt('service') }),
        payDone ? h(Step, { n: 2, done: true, title: nova ? `Account ${shortAccount(c.awsAccount)} pays for calls` : `Your ${key.brand} key pays for calls`, onChange: () => { setAt('pay') } })
          : h(Step, { n: 2, title: 'Who pays for calls' }, step === 'pay' && (nova
            ? h(React.Fragment, null, h('p', null, 'Pick an AWS profile on the computer that runs Kiro Crew.'), h(AwsPay, { api, c, id, onDone: async () => { await reload(); setPaid(true); setAt('') } }))
            : h(React.Fragment, null, c.provider === 'gemini' && c.geminiTier === 'free' && h('p', { className: 'kv-note warn' }, FREE_TIER),
              h('div', { className: 'kv-card' }, h(KeyField, { id: id('key'), label: key.label, provider: c.provider, info: settings.keys[c.provider], onRemove: (p) => save(() => api.del(`${apiBase}/settings/keys/${p}`)),
                onSave: async (p, k) => { const ok = await save(() => api.put(`${apiBase}/settings/keys`, { provider: p, key: k })); if (ok) { setPaid(true); setAt('') } return ok } })),
              settings.ready && h('button', { type: 'button', className: 'kv-b', onClick: () => { setPaid(true); setAt('') } }, 'Use the saved key')))),
        ready || step === 'who' ? h(Step, { n: 3, done: true, title: 'Sound checked', onChange: () => { setHeard(false) } })
          : h(Step, { n: 3, title: 'Sound check' }, step === 'sound' && h(React.Fragment, null, h('p', null, 'Your browser asks for the microphone. Choose Allow, then say something.'),
            h(SoundCheck, { main: true, speaker: c.outputDeviceId }), h('button', { type: 'button', className: 'kv-b', onClick: () => setHeard(true) }, 'Next'))),
        ready ? h(Step, { n: 4, done: true, title: c.onlyMyVoice ? 'It answers only your voice' : 'It answers everybody', onChange: () => setAsked(false) })
          : h(Step, { n: 4, title: 'Should it answer only your voice?' }, step === 'who' && (teach === 'try'
            ? h(React.Fragment, null, h('p', { role: 'status' }, 'It knows your voice now. Test it, and set how strict it is.'),
              h(TryVoice, { api, config: c, start: true, onLimits: (patch) => save(() => api.put(`${apiBase}/settings`, patch)) }),
              h('div', { className: 'kv-yesno' }, h('button', { type: 'button', className: 'kv-b main', onClick: () => { setTeach(''); setAsked(true) } }, 'Next'), h('button', { type: 'button', className: 'kv-b', onClick: () => setTeach('learn') }, 'Teach it again')))
            : teach ? h(Teach, { api, begin: true, onDone: async () => { await reload(); setTeach('try') }, onCancel: () => setTeach('') })
            : h(React.Fragment, null, h('p', null, 'In a room with others, anybody near the microphone could start work. It can learn your voice and answer only you. You can change this later in Settings.'),
              h('div', { className: 'kv-yesno' }, h('button', { type: 'button', className: 'kv-b main', onClick: () => setTeach('learn') }, 'Yes, learn my voice'),
                h('button', { type: 'button', className: 'kv-b', onClick: async () => { if (!c.onlyMyVoice || await save(() => api.put(`${apiBase}/settings`, { onlyMyVoice: false }))) setAsked(true) } }, 'No, answer everybody'),
                c.onlyMyVoice && h('button', { type: 'button', className: 'kv-b', onClick: () => setTeach('try') }, 'Test the voice it knows'),
                c.onlyMyVoice && h('button', { type: 'button', className: 'kv-b text', onClick: () => setAsked(true) }, 'Keep the voice it knows')))))),
      ready && h('div', { className: 'kv-ready' }, h(StartButtons, { label: 'Start call', onStart: (more) => store.start({ ...startOptions(api, settings), ...more }) }), h(BriefingOffer, { api }))),
    h(Say)))
}

export const CSS = TEACH + TRY + `
.kv-setup{flex:1;min-height:0;overflow-y:auto;padding:0 24px 24px}
.kv-setup-in{display:grid;grid-template-columns:minmax(0,1fr);gap:40px;align-items:start;max-width:1060px;margin:0 auto}
@container kv (min-width:900px){.kv-setup-in{grid-template-columns:minmax(0,560px) minmax(0,1fr);gap:64px;padding-top:24px}}
.kv-setup .kv-ghost{display:block;width:88px;height:88px;margin-bottom:12px}
.kv .kv-setup-h{font-size:28px;line-height:34px;letter-spacing:-.01em}
.kv .kv-steps{margin-top:20px}
.kv-step{display:grid;grid-template-columns:28px minmax(0,1fr) auto;gap:0 12px;padding:16px 0}
.kv-step+.kv-step{border-top:1px solid var(--border,#8886)}
.kv-step>i{display:grid;place-items:center;width:26px;height:26px;border-radius:50%;background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit);font-size:13px;font-weight:600;font-style:normal}
.kv-step.ok>i{background:var(--accent-subtle,transparent);color:var(--accent-ink,inherit)}
.kv-step>i .kv-ic{width:15px;height:15px;stroke-width:2.4}
.kv-step h3{font-size:15px;line-height:26px;font-weight:600;color:var(--text-strong,inherit)}
.kv-step-in{grid-column:2/-1;display:grid;gap:12px;justify-items:start;margin-top:4px}
.kv-step-in>*{max-width:100%}
.kv-step-in .kv-pay,.kv-step-in .kv-card{width:100%}
.kv-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:8px;width:100%}
.kv .kv-option{display:grid;gap:2px;padding:12px 14px;border:0;border-radius:12px;background:none;box-shadow:inset 0 0 0 1px var(--muted,#888);text-align:left}
.kv .kv-option:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv .kv-option[aria-pressed=true]{box-shadow:inset 0 0 0 2px var(--accent-ink,#8238f7)}
.kv-yesno{display:flex;flex-wrap:wrap;gap:8px}
.kv-ready{display:grid;gap:20px;margin-top:12px}
.kv .kv-says{display:grid;gap:18px;margin-top:16px}
.kv-says p{font-size:18px;line-height:26px;color:var(--text-strong,inherit)}
.kv-says small{font-size:13px;line-height:18px}
.kv .kv-says-end{margin-top:24px;max-width:44ch;font-size:13px;color:var(--muted,inherit)}
@container kv (max-width:520px){.kv-setup{padding:0 16px 16px}.kv .kv-setup-h{font-size:24px;line-height:30px}}
`
