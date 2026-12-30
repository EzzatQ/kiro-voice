// Settings: every choice is saved the moment it is made. What the backend did not accept goes back to what it was.
import React, { useEffect, useId, useRef, useState } from 'react'
import * as store from './store.mjs?v=0.2.0+dev.20261230.4'
import { apiBase } from './link.mjs?v=0.2.0+dev.20261230.4'
import { isPresent, listInputs, listOutputs, revealLabels } from './devices.mjs?v=0.2.0+dev.20261230.4'
import { BUILD, VERSION } from './build.mjs?v=0.2.0+dev.20261230.4'
import { LS_MIC, errText, read, stillMotion, useBeforePaint, write } from './parts.mjs?v=0.2.0+dev.20261230.4'
import { MAX_OTHER_LANGUAGES, LANGUAGES, languageName, languageOptions, matchLanguage, toggleOther, voiceOptions } from './languages.mjs?v=0.2.0+dev.20261230.4'
import { CSS as FIELDS, Choice, KeyField, Row, Select, Switch } from './settings-fields.mjs?v=0.2.0+dev.20261230.4'
import { AwsPay, shortAccount } from './pay.mjs?v=0.2.0+dev.20261230.4'
import { CSS as TEACH, Teach } from './teach.mjs?v=0.2.0+dev.20261230.4'
import { CSS as TRY, TryVoice } from './try-voice.mjs?v=0.2.0+dev.20261230.4'
import { kind, taught } from './voice-filter.mjs?v=0.2.0+dev.20261230.4'
import { SoundCheck } from './sound.mjs?v=0.2.0+dev.20261230.4'
import { useBriefing } from './briefing.mjs?v=0.2.0+dev.20261230.4'
import { ago } from './board.mjs?v=0.2.0+dev.20261230.4'
import { CSS as USAGE, Usage } from './usage.mjs?v=0.2.0+dev.20261230.4'
import { CSS as CHECKS, Checks, Report } from './checks.mjs?v=0.2.0+dev.20261230.4'

export { KeyField }
const h = React.createElement
const SAVED_MS = 2500

export const PROVIDER_LABEL = { nova: 'Amazon Nova 2.5 Sonic', gemini: 'Gemini 4 Live', grok: 'Grok Voice 3.0', openai: 'OpenAI Realtime', test: 'Test tone' }
export const SERVICES = Object.entries(PROVIDER_LABEL).filter(([id]) => id !== 'test')
export const KEYS = { gemini: { label: 'Google API key', brand: 'Google' }, grok: { label: 'xAI API key', brand: 'xAI' }, openai: { label: 'OpenAI API key', brand: 'OpenAI' } }
export const FREE_TIER = 'With a free key, Google may use what you say to improve its products. Use a paid key before you talk about real work.'
export const SECTIONS = [['service', 'Voice service'], ['sound', 'Sound'], ['who', 'Who it listens to'], ['language', 'Language'], ['knows', 'What the voice knows'], ['limits', 'Limits and cost'], ['session', 'Talking in a session'], ['saved', 'Saved data'], ['help', 'Help and credits']]

// -- saving -------------------------------------------------------------------------------------------------------
// A choice shows at once and is dropped again when it was refused. Saves go one after another, so the last choice wins.
function useSaver(api, reload) {
  const [draft, setDraft] = useState({})
  const [say, setSay] = useState('')
  const [err, setErr] = useState('')
  const queue = useRef(Promise.resolve())
  const timer = useRef(0)
  useEffect(() => () => clearTimeout(timer.current), [])
  const saved = () => { clearTimeout(timer.current); setErr(''); setSay('Saved'); timer.current = setTimeout(() => setSay(''), SAVED_MS) }
  const run = (fn, patch = {}) => {
    setDraft((d) => ({ ...d, ...patch }))
    const job = queue.current.then(async () => {
      try { await fn(); await reload(); saved(); return true } catch (e) { setSay(''); setErr(errText(e)); return false } finally {
        setDraft((d) => Object.fromEntries(Object.entries(d).filter(([k, x]) => !(k in patch) || patch[k] !== x)))
      }
    })
    queue.current = job
    return job
  }
  return { draft, say, err, saved, run, clear: () => setErr(''), set: (patch) => run(() => api.put(`${apiBase}/settings`, patch), patch) }
}

// -- the sections -------------------------------------------------------------------------------------------------
function Service({ api, settings, c, id, saver, reload }) {
  const p = c.provider
  const [paying, setPaying] = useState(p === 'nova' && !settings.ready)
  useEffect(() => { setPaying(p === 'nova' && !settings.ready) }, [p, settings.ready])
  const onSave = (provider, key) => saver.run(() => api.put(`${apiBase}/settings/keys`, { provider, key }))
  const onRemove = (provider) => saver.run(() => api.del(`${apiBase}/settings/keys/${provider}`))
  const list = p === 'test' ? [...SERVICES, ['test', PROVIDER_LABEL.test]] : SERVICES
  const keys = settings.keys || {}
  const field = (provider, label, note) => h(KeyField, { key: provider, id: id(`key-${provider}`), label, provider, info: keys[provider], note, onSave, onRemove })
  return h(React.Fragment, null,
    h(Select, { id: id('provider'), label: 'Service', help: 'What you say, and parts of your sessions, go to this company during a call.', value: p, options: list, onChange: (provider) => saver.set({ provider }) }),
    p === 'nova' && h(Row, { id: id('pays'), group: true, label: 'Who pays', help: c.awsAccount ? `Account ${shortAccount(c.awsAccount)}, profile ${c.awsProfile || 'not chosen'}, region ${c.awsRegion || 'not chosen'}` : 'No account chosen yet.' },
      h('button', { type: 'button', className: 'kv-b', 'aria-expanded': paying, 'aria-controls': id('pay'), onClick: () => setPaying(!paying) }, paying ? 'Close' : c.awsAccount ? 'Change' : 'Choose')),
    p === 'nova' && paying && h('div', { id: id('pay') }, h(AwsPay, { api, c, id, onDone: async () => { try { await reload(); saver.saved(); setPaying(false) } catch (_) { /* the account is saved; the next load shows it */ } } })),
    KEYS[p] && field(p, KEYS[p].label, p === 'openai' ? 'Calls use the model gpt-realtime-2.1, which is not tested in a live call yet.' : ''),
    p === 'gemini' && h(Choice, { id: id('tier'), label: 'Kind of key', help: 'This only changes the cost estimate.', value: c.geminiTier, options: [['free', 'Free'], ['paid', 'Paid']], onChange: (geminiTier) => saver.set({ geminiTier }) }),
    p === 'gemini' && c.geminiTier === 'free' && h('p', { className: 'kv-note warn' }, FREE_TIER),
    p === 'openai' && field('anthropic', 'Anthropic API key', 'Only for "Improve my prompts": your words go to Anthropic (claude-haiku-5-5). Not tested live yet.'),
    p === 'openai' && c.improvePrompts !== false && !(keys.anthropic && keys.anthropic.set) && h('p', { role: 'status', className: 'kv-note warn' }, '"Improve my prompts" is on, but there is no Anthropic key. Your words are sent as you spoke them.'),
    p === 'nova' && h(Choice, { id: id('patience'), label: 'Wait before answering', help: 'How long a pause may be before the voice answers.', value: c.patience, options: [['patient', 'Long'], ['balanced', 'Medium'], ['quick', 'Short']], onChange: (patience) => saver.set({ patience }) }))
}

const deviceOptions = (list, saved, known, kind) => [['', 'System default'], ...(saved && !isPresent(saved, list) ? [[saved, `Saved ${kind}${known ? ' (not connected)' : ''}`]] : []), ...list.map((d) => [d.id, d.label])]
// Who speaks with which voice. Nothing is chosen at first: the app gives each its own.
function LineVoices({ api, c, id, saver }) {
  const [who, setWho] = useState(null)
  const [err, setErr] = useState('')
  const [added, setAdded] = useState([])
  const p = c.provider
  useEffect(() => {
    let gone = false
    setAdded([])
    api.get(`${apiBase}/voices`).then((x) => { if (!gone) { setWho(x); setErr('') } }, (e) => { if (!gone) setErr(errText(e)) })
    return () => { gone = true }
  }, [p, c.language, (c.transcriptionLanguages || []).join(), (c.voiceName || {})[p]])
  if (err) return h('p', { role: 'alert', className: 'kv-err' }, err)
  if (!who) return h('p', { role: 'status', className: 'kv-help' }, 'Loading')
  const voices = voiceOptions(p)
  const chosen = (c.lineVoices || {})[p] || {}
  const known = [...who.bots, ...who.sessions]
  const gone = Object.keys(chosen).filter((key) => !known.some((x) => x.key === key)).map((key) => ({ key, name: 'A Bot or session that is not listed now', voice: '' }))
  const has = (x) => !!chosen[x.key] || added.includes(x.key)
  const set = (key, voice) => {
    const { [key]: _was, ...rest } = chosen
    if (!added.includes(key)) setAdded([...added, key])     // it stays in the list when it goes back to automatic
    saver.set({ lineVoices: { ...c.lineVoices, [p]: voice ? { ...rest, [key]: voice } : rest } })
  }
  const named = (voice) => (voices.find((v) => v.id === voice) || { label: 'the voice above' }).label
  const row = (x, i) => h(Select, { key: x.key, id: id(`line-voice-${i}`), label: x.name, value: chosen[x.key] || '',
    options: [['', x.voice ? `Automatic: ${named(x.voice)}` : 'Automatic'], ...voices.map((v) => [v.id, v.label])], onChange: (voice) => set(x.key, voice) })
  const rest = who.sessions.filter((x) => !has(x))
  const few = p === 'nova' && new Set([c.language, ...(c.transcriptionLanguages || [])].map((x) => (x || '').split('-')[0])).size > 1
  return h('div', { className: 'kv-linevoices' },
    few && h('p', { className: 'kv-help' }, 'Amazon has only two voices that speak every language, Tiffany and Matthew. With more than one language, automatic voices repeat. You can still choose another one for each.'),
    [...who.bots, ...who.sessions.filter(has), ...gone].map(row),
    !who.bots.length && !who.sessions.length && h('p', { className: 'kv-help' }, 'There are no Bots or sessions yet.'),
    rest.length > 0 && h(Select, { id: id('line-voice-add'), label: 'Another session', help: 'Choose one to give it a voice of your choice.', value: '', options: [['', 'Choose a session'], ...rest.map((x) => [x.key, x.name])], onChange: (key) => key && setAdded([...added, key]) }))
}

function Sound({ api, c, id, saver }) {
  const [out, setOut] = useState({ supported: true, labelled: true, devices: [] })
  const [mics, setMics] = useState([])
  const [mic, setMic] = useState(read(LS_MIC, ''))
  const [asked, setAsked] = useState(false)
  const alive = useRef(true)
  const look = async (outputs) => {
    const [o, i] = [await outputs(), await listInputs()]
    if (alive.current) { setOut(o); setMics(i) }
  }
  useEffect(() => {
    alive.current = true
    const fresh = () => look(listOutputs)
    fresh()
    const md = globalThis.navigator && navigator.mediaDevices
    if (md && md.addEventListener) md.addEventListener('devicechange', fresh)
    return () => { alive.current = false; if (md && md.removeEventListener) md.removeEventListener('devicechange', fresh) }
  }, [])
  const known = out.labelled || mics.length > 0 || out.devices.length > 0
  const p = c.provider
  const voices = voiceOptions(p)
  const voice = (c.voiceName || {})[p] || ''
  const [listing, setListing] = useState(false)
  return h(React.Fragment, null,
    h(Select, { id: id('mic'), label: 'Microphone', help: 'For this browser only.', value: mic, options: deviceOptions(mics, mic, known, 'microphone'), onChange: (x) => { write(LS_MIC, x); setMic(x); saver.saved() } }),
    h(Select, { id: id('speaker'), label: 'Speaker', help: out.supported ? 'Where you hear the voice.' : 'This browser cannot list speakers. The voice uses the one your system uses.', value: c.outputDeviceId || '', disabled: !out.supported,
      options: deviceOptions(out.devices, c.outputDeviceId, known, 'speaker'), onChange: (outputDeviceId) => { if (store.isActive()) store.setOutput(outputDeviceId); saver.set({ outputDeviceId }) } },
    out.supported && !out.labelled && h('button', { type: 'button', className: 'kv-b', onClick: async () => { await look(revealLabels); if (alive.current) setAsked(true) } }, 'Show device names'),
    asked && !out.labelled && h('small', { role: 'status' }, 'The browser did not allow it. Allow the microphone for this page, then try again.')),
    h(Choice, { id: id('hear'), label: 'I listen with', help: 'Talk over the voice to stop it. With speakers, the app has to tell you from the voice.', value: c.audioOutput === 'headset' ? 'headset' : 'speakers', options: [['headset', 'Headset'], ['speakers', 'Speakers']], onChange: (audioOutput) => saver.set({ audioOutput }) }),
    c.audioOutput !== 'headset' && h(Switch, { id: id('over'), label: 'Stop when I talk', help: 'Turn this off if the voice stops by itself. The microphone is then off while it talks.', on: c.audioOutput === 'speakers', onChange: (on) => saver.set({ audioOutput: on ? 'speakers' : 'speakers-only' }) }),
    h(Row, { id: id('check'), group: true, stack: true, label: 'Sound check', help: 'See if the microphone hears you, and play a sound.' }, h(SoundCheck, { speaker: c.outputDeviceId, onHeard: () => look(listOutputs) })),
    voices.length > 0 && h(Select, { id: id('voice'), label: 'Voice', help: `For ${PROVIDER_LABEL[p]}.`, value: voice,
      options: [['', 'Default voice'], ...(voice && !voices.some((v) => v.id === voice) ? [[voice, `${voice} (not listed)`]] : []), ...voices.map((v) => [v.id, v.label])], onChange: (x) => saver.set({ voiceName: { ...c.voiceName, [p]: x } }) }),
    voices.length > 0 && h(Switch, { id: id('own-voices'), label: 'A voice for each Bot and session', help: 'When you are put through to one, it speaks with its own voice. When this is off, all speak with the voice above.', on: c.ownVoices !== false, onChange: (ownVoices) => saver.set({ ownVoices }) }),
    voices.length > 0 && c.ownVoices !== false && h(Row, { id: id('line-voices'), group: true, label: 'Who has which voice', help: 'The app picks them. You can choose others.' },
      h('button', { type: 'button', className: 'kv-b', 'aria-expanded': listing, 'aria-controls': id('line-voice-list'), 'aria-label': listing ? 'Close the list of voices' : 'Change who has which voice', onClick: () => setListing(!listing) }, listing ? 'Close' : 'Change')),
    voices.length > 0 && c.ownVoices !== false && listing && h('div', { id: id('line-voice-list') }, h(LineVoices, { api, c, id, saver })),
    h(Switch, { id: id('cues'), label: 'Call sounds', help: 'A short tone when a call starts and ends, and when an approval waits.', on: c.soundCues !== false, onChange: (soundCues) => saver.set({ soundCues }) }),
    c.soundCues !== false && h(Switch, { id: id('held'), label: 'Tick for updates', help: 'A soft tick when something new waits until your topic is done.', on: c.heldTick !== false, onChange: (heldTick) => saver.set({ heldTick }) }),
    h(Switch, { id: id('greeting'), label: 'Spoken greeting', help: 'The voice says hello when a call starts.', on: c.greeting !== false, onChange: (greeting) => saver.set({ greeting }) }))
}

// Two independent ways to keep others from starting work.
const DAY_OF = (at) => new Date(at * 1000).toLocaleDateString([], { dateStyle: 'medium' })
function Who({ api, settings, c, id, saver, reload }) {
  const v = settings.voice || {}
  const known = taught(settings)
  const [open, setOpen] = useState(false)
  const [trying, setTrying] = useState('')      // '', open, start: right after teaching it goes on by itself
  const mine = v[kind()]
  const here = kind() === 'phone' ? 'phones' : 'computers'
  const inCall = store.isActive()
  const done = async () => { await reload(); saver.saved(); setOpen(false); setTrying('start') }
  return h(React.Fragment, null,
    h(Switch, { id: id('only-me'), label: 'Answer only my voice', help: 'What others say near the microphone is not sent to the voice service. It counts from the next call. This is a filter, not a lock: a recording of you can pass, and sometimes it may miss you, mostly in a noisy room or with a single word.',
      on: !!c.onlyMyVoice, onChange: (onlyMyVoice) => { if (onlyMyVoice && !known) setOpen(true); else saver.set({ onlyMyVoice }) } }),
    h(Row, { id: id('voice-print'), group: true, stack: true, label: 'Your voice', help: (mine ? `Taught for ${here} on ${DAY_OF(mine)}.` : known ? `Taught on another kind of device. Teach it here too, because ${here} hear you differently.` : 'It does not know your voice yet.')
      + ' It takes about half a minute. The recording is thrown away. Only numbers that describe your voice are kept, on the computer that runs Kiro Crew.' },
    open || known ? h(Teach, { key: known ? 'again' : 'first', api, begin: !known, again: !!mine, busy: inCall, onDone: done, onCancel: () => setOpen(false) }) : h('button', { type: 'button', className: 'kv-b', disabled: inCall, onClick: () => setOpen(true) }, 'Teach it my voice'),
    inCall && h('small', null, 'End the call first.'),
    known && h('button', { type: 'button', className: 'kv-b text', onClick: () => { setTrying(''); saver.run(() => api.del(`${apiBase}/voice`)) } }, 'Delete my voice')),
    known && h(Row, { id: id('voice-try'), group: true, stack: true, label: 'Test your voice', help: 'See what gets through and what is held back, and set how strict it is. No call is made. A change counts from the next call.' },
      h('button', { type: 'button', className: 'kv-b', disabled: inCall, 'aria-expanded': !!trying, onClick: () => setTrying(trying ? '' : 'open') }, trying ? 'Close the test' : 'Open the test'),
      trying && !inCall && h(TryVoice, { key: `${mine}`, api, config: c, start: trying === 'start', onLimits: saver.set })),
    h(Switch, { id: id('confirm'), label: 'Confirm before sending', help: 'Nothing goes to a session or Bot before you press Send on the screen, in every call. Asking, reading aloud and stopping work need no press.', on: c.confirmBeforeSending, onChange: (confirmBeforeSending) => saver.set({ confirmBeforeSending }) }))
}

function Language({ c, id, saver }) {
  const [filter, setFilter] = useState('')
  const p = LANGUAGES[c.provider] ? c.provider : 'gemini' // the test tone speaks none: show the longest list
  const all = languageOptions(p)
  const listed = (code) => matchLanguage(code, p) || code || ''
  const text = (code) => languageName(code) + (matchLanguage(code, p) ? '' : ' (not listed)')
  const main = listed(c.language)
  const others = c.transcriptionLanguages || []
  const chosen = [...new Set(others.map(listed))].filter((x) => x !== main)
  const full = chosen.length >= MAX_OTHER_LANGUAGES
  const drop = (code) => others.filter((x) => listed(x) !== code)
  const flip = (code, on) => saver.set({ transcriptionLanguages: toggleOther(drop(code), code, on, main) })
  const change = (language) => saver.set({ language, ...(others.some((x) => listed(x) === language) ? { transcriptionLanguages: drop(language) } : {}) })
  const q = filter.trim().toLowerCase()
  const found = all.filter((l) => l.code !== main && (l.name.toLowerCase().includes(q) || l.code.toLowerCase().startsWith(q)))
  const few = all.length <= 10 ? ` ${PROVIDER_LABEL[p]} is made for ${all.map((l) => l.name).join(', ')}.` : ''
  return h(React.Fragment, null,
    h(Select, { id: id('language'), label: 'Default language', help: 'The language you speak most.' + few, value: main, options: [...(main && matchLanguage(main, p) ? [] : [[main, main ? text(main) : 'Not chosen']]), ...all.map((l) => [l.code, l.name])], onChange: change }),
    h('div', { className: 'kv-frow stack', role: 'group', 'aria-labelledby': id('others-label'), 'aria-describedby': id('others-help') },
      h('div', null, h('span', { id: id('others-label'), className: 'kv-frow-label' }, 'Other languages I speak'), h('p', { id: id('others-help'), className: 'kv-help' }, `Up to ${MAX_OTHER_LANGUAGES}. This way a short phrase is not taken for another language.`)),
      chosen.length > 0 && h('div', { className: 'kv-acts' }, chosen.map((code) => h('button', { key: code, type: 'button', className: 'kv-b', 'aria-label': `Remove ${languageName(code)}`, onClick: () => flip(code, false) }, text(code), h('span', { 'aria-hidden': 'true' }, '×')))),
      h('div', { className: 'kv-field' }, h('input', { type: 'text', value: filter, 'aria-label': 'Find a language', placeholder: 'Find a language', autoComplete: 'off', onChange: (e) => setFilter(e.target.value) })),
      h('div', { className: 'kv-langs', role: 'group', 'aria-label': 'Languages' }, found.map((l) => {
        const on = chosen.includes(l.code)
        return h('label', { key: l.code }, h('input', { type: 'checkbox', checked: on, disabled: full && !on, onChange: () => flip(l.code, !on) }), l.name)
      }), !found.length && h('p', { className: 'kv-help' }, 'No language with this name.')),
      full && h('small', { role: 'status' }, 'That is the most. Remove one to add another.')),
    h(Choice, { id: id('answers'), label: 'The voice answers in', value: c.followSpokenLanguage ? 'follow' : 'default', options: [['follow', 'The language I speak'], ['default', main ? `Always ${languageName(main)}` : 'Always the default']], onChange: (x) => saver.set({ followSpokenLanguage: x === 'follow' }) }))
}

const written = (at) => { const t = ago(at); return !t ? 'Written' : t === 'now' ? 'Written just now' : t === 'Yesterday' ? 'Written yesterday' : `Written ${t} ago` }
function Knows({ api, id }) {
  const { b, busy, err, open, forget, cannot, asked } = useBriefing(api)
  const [reading, setReading] = useState(false)
  const has = !!(b && b.at)
  const text = has ? b.text || '' : ''
  return h(React.Fragment, null, h('div', { className: 'kv-frow stack' },
    h('div', null, h('strong', { className: 'kv-frow-label' }, 'Your earlier work'),
      h('p', { className: 'kv-help' }, 'A chat can read your earlier sessions and write a short briefing for the voice. Kiro Crew opens that chat with the request filled in, and you press Send.')),
    h('p', { role: 'status' }, !b ? 'Loading' : has ? `${written(b.at)}.` : asked ? 'Waiting for the briefing.' : 'There is no briefing yet.'),
    b && h('div', { className: 'kv-acts' },
      text && h('button', { type: 'button', className: 'kv-b', 'aria-expanded': reading, 'aria-controls': id('briefing'), onClick: () => setReading(!reading) }, reading ? 'Close' : 'Read it'),
      !cannot && h('button', { type: 'button', className: 'kv-b', disabled: busy, onClick: open }, has ? 'Renew' : 'Open the chat'),
      has && h('button', { type: 'button', className: 'kv-b text', disabled: busy, onClick: () => { setReading(false); forget() } }, 'Forget')),
    reading && text && h('div', { id: id('briefing'), className: 'kv-briefing', tabIndex: 0, role: 'region', 'aria-label': 'Briefing' }, text),
    b && cannot && h('p', { className: 'kv-help' }, cannot), err && h('p', { role: 'alert', className: 'kv-err' }, err)))
}

const span = (m) => (m >= 120 ? `${Number((m / 60).toFixed(1))} hours` : m === 1 ? '1 minute' : `${m} minutes`)
const times = (list, now) => (list.includes(now) || !(now > 0) ? list : [...list, now].sort((a, b) => a - b)).map((m) => [String(m), span(m)])
function Limits({ api, settings, c, id, saver }) {
  return h(React.Fragment, null,
    h(Select, { id: id('idle'), label: 'End a quiet call after', help: 'When nobody has said anything for this long.', value: String(c.idleMinutes), options: times([1, 3, 5, 10, 15, 30], c.idleMinutes), onChange: (x) => saver.set({ idleMinutes: Number(x) }) }),
    h(Select, { id: id('cap'), label: 'Daily limit', help: `Used today: ${span(Math.round(settings.minutesToday || 0))}.`, value: String(c.dailyCapMinutes), options: times([15, 30, 60, 120, 240, 480, 600], c.dailyCapMinutes), onChange: (x) => saver.set({ dailyCapMinutes: Number(x) }) }),
    h(Usage, { api }))
}

function Session({ c, id, saver }) {
  return h(React.Fragment, null,
    h(Switch, { id: id('reach'), label: 'Allow other sessions', help: 'When this is off, Talk reaches only the session you started it in.', on: c.allowOtherSessions, onChange: (allowOtherSessions) => saver.set({ allowOtherSessions }) }),
    h(Switch, { id: id('improve'), label: 'Improve my prompts', help: 'A text model turns your spoken words into a clear request. It sees only what you said. When this is off, your words are sent as you spoke them.', on: c.improvePrompts !== false, onChange: (improvePrompts) => saver.set({ improvePrompts }) }))
}

const DAY = 86400
const age = (days) => (days === 1 ? '1 day' : days === 365 ? '1 year' : `${days} days`)
const ages = (now) => [['0', 'Never'], ...[...new Set([1, 7, 30, 90, 365, ...(now > 0 ? [now] : [])])].sort((a, b) => a - b).map((d) => [String(d), `After ${age(d)}`])]
// A shorter time may delete at once what is there. Then it is saved only after a yes.
function Saved({ api, c, id, saver }) {
  const [ask, setAsk] = useState(null) // { days, old }; old < 0: not known
  const turn = useRef(0)
  const save = (debugDays) => { setAsk(null); saver.set({ debugDays }) }
  const choose = async (days) => {
    const mine = ++turn.current
    if (!days) { save(0); return }
    setAsk({ days, old: 0 })
    let old = -1
    try { const { logs } = await api.get(`${apiBase}/debug`); old = logs.filter((x) => !x.live && Date.now() / 1000 - x.at - x.seconds > days * DAY).length } catch (_) { /* then the question names no number */ }
    if (mine !== turn.current) return
    if (old) setAsk({ days, old }); else save(days)
  }
  const what = ask && (ask.old < 0 ? 'Logs' : ask.old === 1 ? '1 log' : `${ask.old} logs`)
  return h(React.Fragment, null,
    h(Select, { id: id('debug-days'), label: 'Delete debug logs', help: 'Counted from the end of the call. Until then, logs stay on the computer that runs Kiro Crew. You can always delete them yourself.', value: String(ask ? ask.days : c.debugDays || 0), options: ages(ask ? ask.days : c.debugDays), onChange: (x) => choose(Number(x)) }),
    ask && ask.old !== 0 && h('div', { className: 'kv-acts', role: 'alert' }, h('span', null, `${what} older than ${age(ask.days)} will be deleted now.`),
      h('button', { type: 'button', className: 'kv-b', onClick: () => save(ask.days) }, 'Delete and save'), h('button', { type: 'button', className: 'kv-b text', onClick: () => { turn.current++; setAsk(null) } }, 'Cancel')))
}

const Help = ({ api, settings, c, id, saver, openDebug }) => h(React.Fragment, null, h(Checks, { api, settings }), h(Report, { api }),
  h(Switch, { id: id('debug'), label: 'Debug mode', help: 'Keeps a log of each call: what the voice was sent, what it did, and what was said. It starts with the next call. The logs are kept on the computer that runs Kiro Crew.', on: !!c.debugMode, onChange: (debugMode) => saver.set({ debugMode }) }),
  h('div', { className: 'kv-acts' }, h('button', { type: 'button', className: 'kv-b', onClick: openDebug }, 'Open debug logs')),
  h('p', { className: 'kv-help' }, `Kiro Voice ${VERSION} (${BUILD}). The voices come from Amazon, Google, xAI and OpenAI.`))

const BODY = { service: Service, sound: Sound, who: Who, language: Language, knows: Knows, limits: Limits, session: Session, saved: Saved, help: Help }

// -- the page -----------------------------------------------------------------------------------------------------
// The section whose heading was passed last. At the very end it is the last one, however short.
export function sectionAt(tops, scrolled, end) {
  if (end && scrolled > 0) return tops.length - 1
  let at = 0
  tops.forEach((top, i) => { if (top <= 40) at = i })
  return at
}

// The menu follows the column, except after a click: the last short sections cannot reach the top, so the chosen one
// stays marked until the person scrolls by hand.
function useSections(at) {
  const col = useRef(null)
  const nav = useRef(null)
  const held = useRef(false)
  const known = SECTIONS.some(([id]) => id === at)
  const [current, setCurrent] = useState(known ? at : SECTIONS[0][0])
  const part = (id) => col.current && col.current.querySelector(`[data-section="${id}"]`)
  const go = (id, smooth) => {
    const el = part(id)
    if (!el) return
    held.current = true
    setCurrent(id)
    el.querySelector('h2').focus({ preventScroll: true })
    const top = col.current.scrollTop + el.getBoundingClientRect().top - col.current.getBoundingClientRect().top
    col.current.scrollTo({ top, behavior: smooth && !stillMotion() ? 'smooth' : 'auto' })
  }
  useBeforePaint(() => { if (known) go(at, false) }, [at])
  useEffect(() => { // the narrow menu is one row: keep the marked one in it
    const row = nav.current
    const mark = row && row.querySelector('[aria-current]')
    if (!mark || row.scrollWidth <= row.clientWidth || row.querySelector(':focus-visible')) return // not away from under the keyboard
    const [a, b] = [mark.getBoundingClientRect(), row.getBoundingClientRect()]
    if (a.left < b.left || a.right > b.right) row.scrollTo({ left: row.scrollLeft + a.left - b.left - 16, behavior: stillMotion() ? 'auto' : 'smooth' })
  }, [current])
  const release = () => { held.current = false }
  const onScroll = () => {
    const el = col.current
    if (held.current || !el) return
    const top = el.getBoundingClientRect().top
    setCurrent(SECTIONS[sectionAt(SECTIONS.map(([id]) => part(id).getBoundingClientRect().top - top), el.scrollTop, el.scrollTop + el.clientHeight >= el.scrollHeight - 2)][0])
  }
  // A pointer on the column itself is on its scroll bar.
  return { nav, current, go, column: { ref: col, onScroll, onWheel: release, onTouchMove: release, onKeyDown: release, onPointerDown: (e) => { if (e.target === e.currentTarget) release() } } }
}

export function Settings({ api, settings, reload, at, openDebug }) {
  const uid = useId().replace(/:/g, '')
  const id = (n) => `kv-${uid}-${n}`
  const saver = useSaver(api, reload)
  const { nav, current, go, column } = useSections(at)
  const c = { ...settings.config, ...saver.draft, voiceName: { ...settings.config.voiceName, ...saver.draft.voiceName } }
  return h('div', { className: 'kv-set' },
    h('nav', { ref: nav, className: 'kv-set-menu', 'aria-label': 'Settings' }, SECTIONS.map(([s, title]) =>
      h('button', { key: s, type: 'button', 'aria-current': s === current ? 'true' : undefined, onClick: () => go(s, true) }, title))),
    h('div', { className: 'kv-set-col', ...column }, h('div', { className: 'kv-set-in' }, SECTIONS.map(([s, title]) =>
      h('section', { key: s, 'data-section': s, 'aria-labelledby': id(`h-${s}`) }, h('h2', { id: id(`h-${s}`), className: 'big', tabIndex: -1 }, title),
        h('div', { className: 'kv-card' }, h(BODY[s], { api, settings, c, id, saver, reload, openDebug })))))),
    h('div', { className: 'kv-say' }, h('div', { role: 'status', className: saver.say ? 'on' : '' }, saver.say),
      saver.err && h('div', { role: 'alert', className: 'on kv-err' }, h('span', null, `Not saved. ${saver.err}`), h('button', { type: 'button', className: 'kv-b text', onClick: saver.clear }, 'Close'))))
}

export const CSS = FIELDS + USAGE + CHECKS + TEACH + TRY + `
.kv-set{position:relative;flex:1;min-height:0;display:grid;grid-template-columns:200px minmax(0,1fr);gap:28px;padding:0 24px}
.kv-set-menu{display:flex;flex-direction:column;gap:2px;min-height:0;overflow-y:auto;padding:4px}
.kv .kv-set-menu button{flex:none;padding:7px 12px;border:0;border-radius:8px;background:none;font-size:14px;line-height:20px;text-align:left}
.kv .kv-set-menu button:hover{background:var(--bg-hover,rgba(128,128,128,.2))}
.kv .kv-set-menu [aria-current]{background:var(--bg-hover,rgba(128,128,128,.2));color:var(--text-strong,inherit);font-weight:600}
.kv-set-col{position:relative;min-height:0;overflow-y:auto;padding:4px 8px 0 4px;scrollbar-width:thin}
.kv-set-in{display:grid;grid-template-columns:minmax(0,1fr);gap:28px;max-width:720px;padding-bottom:72px}
.kv-set-in>section{min-width:0}
.kv-set-in h2{margin-bottom:10px}
.kv-langs{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:0 12px;max-height:200px;overflow-y:auto;padding:4px;scrollbar-width:thin}
.kv-langs label{display:flex;align-items:center;gap:8px;min-height:30px;font-size:13px;line-height:18px;overflow-wrap:anywhere}
.kv-langs label:has(:disabled){color:var(--muted,inherit)}
.kv-langs input{flex:none;width:16px;height:16px;margin:0;accent-color:var(--accent,#8238f7)}
.kv-briefing{max-height:280px;padding:10px 14px;overflow-y:auto;border:1px solid var(--border,#8886);border-radius:10px;background:var(--bg-elevated,transparent);white-space:pre-wrap;overflow-wrap:anywhere}
.kv-say{position:absolute;z-index:10;left:16px;right:16px;bottom:16px;display:grid;gap:8px;justify-items:center;pointer-events:none}
.kv-say .on{max-width:100%;padding:8px 16px;border:1px solid var(--border-strong,#888);border-radius:12px;background:var(--bg-elevated,Canvas);box-shadow:var(--shadow-lg,0 8px 28px rgba(0,0,0,.3));color:var(--text-strong,CanvasText);pointer-events:auto}
.kv-say .on.kv-err{display:flex;align-items:center;gap:8px;color:var(--danger-text,color-mix(in srgb,var(--danger,#c33) 55%,var(--text,#000)))}
.kv-say .on.kv-err>span{min-width:0}
@container kv (max-width:759.98px){
.kv-set{display:flex;flex-direction:column;gap:12px;padding:0 12px}
.kv-set-menu{flex:none;flex-direction:row;overflow-x:auto;overflow-y:hidden;scrollbar-width:none}
.kv .kv-set-menu button{min-height:40px;white-space:nowrap}
.kv-set-col{flex:1}
.kv-langs label{min-height:40px}
}
`
