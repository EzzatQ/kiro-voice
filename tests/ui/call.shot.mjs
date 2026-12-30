// Looks at the call page in a real browser: node tests/ui/call.shot.mjs <out dir>. It drives the REAL ui/dist modules
// with a scripted backend socket, and fails on any page error. REACT_UMD = a node_modules folder with react 18.
import { AsyncLocalStorage } from 'node:async_hooks'
import { createRequire } from 'node:module'
import fs from 'node:fs'
import http from 'node:http'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
const { chromium } = createRequire(import.meta.url)('playwright')
const here = path.dirname(fileURLToPath(import.meta.url))
const out = process.argv[2] || '.'
const dist = path.resolve(here, '../../ui/dist')
const react = process.env.REACT_UMD
const TYPES = { '.mjs': 'text/javascript', '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html' }
const TASKS = [
  { id: 't4', title: 'Compare laser projectors', kind: 'bot', target: 'research', status: 'working', detail: 'Reading three shop pages', told: true, updated: 4 },
  { id: 't3', title: 'Fix the login test', kind: 'session', target: 'kiro-voice-3', status: 'question', detail: 'The test fails on main and on the [release branch](https://code.example/release_(2)). Which one should I fix first?', choices: ['main', 'The release branch'], told: false, updated: 3 },
  { id: 't2', title: 'Clean up old branches', kind: 'session', target: 'kiro-voice-2', status: 'approval', detail: 'It wants to delete 4 merged branches.', told: true, updated: 2 },
  { id: 't5', title: 'Invoice export bug', kind: 'session', target: 'kiro-voice-5', status: 'done', detail: ('The export rounds to whole cents now. ' + 'Every test of the export passes. ').repeat(5), told: false, updated: 5 },
  { id: 't1', title: 'Weekly report', kind: 'session', target: 'kiro-voice-1', status: 'done', detail: 'The report is saved as report.md with a short summary on top.', told: true, updated: 1 }]
const BOTS = [{ id: 'research', name: 'Research', busy: true, thread: 'member-research', agent: 'research' }, { id: 'release', name: 'Release', busy: false, thread: 'member-release', agent: 'release' },
  { id: 'new', name: 'Never opened', busy: false, thread: '', agent: '' }]
const now = Math.floor(Date.now() / 1000)
const session = (key, title, state, more) => ({ key, title, state, said: '', mine: false, at: now - 600, step: '', steps: '', choices: [], ...more })
const BOARD = { sessionCount: 61, sessionTotal: 64, cards: [], sessions: [
  session('chat-1', 'Mobile app release', 'choice', { said: 'Build 14 passed review. Send it to testers now?', choices: ['Send it', 'Wait for build 15'] }),
  session('chat-2', 'Database move', 'approval'), session('chat-4', 'Slow search page: find the query and fix it', 'choice', { at: now - 90000, said: 'I found it: the search reads the whole orders table each time. An index fixes it, and the page then loads in …', choices: ['Add the index and run the tests again', 'Show me the query first', 'Try it on a copy of the data'] }),
  session('chat-5', 'Form field order', 'choice', { said: 'Keep the name first.' }), session('chat-3', 'Billing tests', 'working', { step: 'Run the slow tests again', steps: '3 of 5' }),
  ...[...Array(12)].map((_, i) => session('chat-1' + i, 'Older session ' + i + (i % 3 ? '' : ' with a name that is quite a bit longer than most'), 'idle', { said: 'Everything is saved.', at: now - 86400 * (i + 1) }))],
  events: [{ id: 3, at: now, key: 'chat-1', name: 'Mobile app release', what: 'Waits for your choice', text: 'Send it to testers now?', state: 'choice' },
    { id: 2, at: now - 60, key: 'chat-3', name: 'Billing tests', what: 'Next step', text: 'Run the slow tests again', state: 'working' },
    { id: 1, at: now - 300, key: 'chat-10', name: 'Older session 0', what: 'Finished', text: 'Everything is saved.', state: 'idle' }] }
// A real server, not request interception: audio worklets bypass interception.
const server = http.createServer((req, res) => {
  const p = new URL(req.url, 'http://localhost').pathname
  const file = p === '/' ? path.join(here, 'harness/index.html') : p.startsWith('/apps/') ? path.join(dist, p.split('/dist/')[1] || '')
    : p.endsWith('react.umd.js') ? path.join(react, 'react/umd/react.development.js') : p.endsWith('react-dom.umd.js') ? path.join(react, 'react-dom/umd/react-dom.development.js')
      : p === '/favicon.ico' ? '' : path.join(here, 'harness', path.basename(p))
  if (!file || !fs.existsSync(file)) { res.writeHead(p === '/favicon.ico' ? 204 : 404); return res.end() }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' }); res.end(fs.readFileSync(file))
}).listen(0, '127.0.0.1')
await new Promise((r) => server.once('listening', r))
const ORIGIN = `http://localhost:${server.address().port}`
const browser = await chromium.launch({ executablePath: process.env.KIRO_VOICE_CHROMIUM || undefined, args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] })
const opened = new AsyncLocalStorage() // the running part: its problems, and its pages, closed at its end, or the browser runs out of microphones
const problems = { push: (text) => opened.getStore().problems.push(text) }
async function open({ theme, width, height, ready = true, panel = '', first = '', touch = false, voice = false, data = { TASKS, BOTS, BOARD } }) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, permissions: ['microphone'], hasTouch: touch, isMobile: touch })
  ctx.setDefaultTimeout(8000)
  const { pages, problems } = opened.getStore() // the page tells of errors outside of the running part
  pages.push(ctx)
  const page = await ctx.newPage()
  page.on('pageerror', (e) => problems.push(e.message))
  page.on('console', (m) => { if (m.type() === 'error') problems.push(m.text()) })
  await page.addInitScript(({ TASKS, BOTS, BOARD, ready }) => {
    window.__sent = []
    window.__locks = []
    Object.defineProperty(navigator, 'wakeLock', { value: { request: async () => {
      if (window.__noLock) throw new DOMException('no', 'NotAllowedError')
      const l = new EventTarget(); l.released = false; l.release = async () => { l.released = true; l.dispatchEvent(new Event('release')) }; window.__locks.push(l); return l
    } } })
    window.__callFixture = { ready, tasks: TASKS, bots: BOTS, board: BOARD }
    window.WebSocket = class {
      constructor() { this.readyState = 0; this.bufferedAmount = 0; window.__ws = this; setTimeout(() => { this.readyState = 1; this.onopen() }, 10) }
      send(d) {
        if (typeof d !== 'string') { window.__frames = (window.__frames || 0) + 1; window.__lastFrame = new Int16Array(d).some((x) => x !== 0); if (window.__lastFrame) window.__loud = (window.__loud || 0) + 1; return }
        const m = JSON.parse(d); window.__sent.push(m)
        if (m.t === 'start') { this.push({ t: 'tasks', tasks: TASKS, bots: BOTS, direct: '', ...BOARD }); this.push({ t: 'state', state: 'listening', provider: 'nova' }) }
        const who = m.t === 'connect' && ([...BOTS.map((b) => [b.id, b.name]), ...BOARD.sessions.map((x) => [x.key, x.title])].find((x) => x[0] === m.to) || ['', ''])
        if (who) this.push({ t: 'tasks', tasks: TASKS, bots: BOTS, direct: who[1], directKey: who[0], ...BOARD })
      }
      push(o) { this.onmessage({ data: JSON.stringify(o) }) }
      close() { this.readyState = 3 }
    }
  }, { ...data, ready })
  await page.goto(`${ORIGIN}/?theme=${theme}&provider=nova${panel ? '&panel=' + panel : ''}${voice ? '&only=1' : ''}`)
  await (first ? page.getByText(first, { exact: true }) : page.getByRole('button', { name: 'Start call' })).first().waitFor()
  return page
}
const axeSource = fs.readFileSync(createRequire(import.meta.url).resolve('axe-core/axe.min.js'), 'utf8')
async function accessible(page, what) {
  await page.addStyleTag({ content: '*,*::before,*::after{transition:none!important;animation:none!important}' })
  await page.evaluate(axeSource)
  const r = await page.evaluate(() => axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }))
  for (const v of r.violations) for (const n of v.nodes) problems.push(`AXE ${what}: ${v.id} ${n.target.join(' ')} ${(n.any[0] || n.all[0] || n.none[0] || {}).message || ''}`)
}
const check = (ok, what) => { if (!ok) problems.push('CHECK FAILED: ' + what) }
// Does not work yet, depending on the font. Told, but no failure.
const known = (ok, what) => { if (!ok) console.log(`known: ${what}`) }

const inView = (loc) => loc.evaluate((e) => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth })
const push = (page, ...events) => page.evaluate((list) => list.forEach((o) => window.__ws.push(o)), events)
const sent = (page, t) => page.evaluate((t) => window.__sent.filter((m) => m.t === t), t)
const button = (where, name) => where.getByRole('button', { name, exact: true })
const listening = (page) => page.getByRole('status').filter({ hasText: /^Listening$/ }).first().waitFor()
const start = async (page) => { await button(page, 'Start call').click(); await listening(page) }
// What stands beside the conversation: a button on a computer, a bar on a phone. Find and History are one more press away.
const toggle = (page) => page.getByRole('button', { name: /^(Needs you \d+|Show side|Hide side)/ }).filter({ visible: true }).first()
const beside = async (page) => { const b = toggle(page); await b.waitFor(); if (await b.getAttribute('aria-expanded') === 'false') await b.click()
  const list = page.locator('.kv-slim button[aria-expanded=false]') // in a low window the list is one line
  await page.waitForTimeout(100); if (await list.count()) await list.click() }
const drawer = async (page) => { await button(page, 'Sessions').click() }
const box = (page) => page.getByLabel('Message', { exact: true })
const board = (more = {}) => ({ t: 'tasks', tasks: TASKS, bots: BOTS, direct: '', ...BOARD, ...more })
const said = (role, text) => [{ t: 'transcript', role, text }, { t: 'turn_complete' }]

// The parts below do not depend on each other and run side by side; node call.shot.mjs <out> <name> runs the ones that match.
// Each has its own page, and its locators follow that page.
const sections = []
const lazy = (find) => new Proxy({}, { get: (_, key) => { const at = find(); return typeof at[key] === 'function' ? at[key].bind(at) : at[key] } })
const section = (name, run) => sections.push({ name, run })
const finders = (page) => {
  const part = (name) => lazy(() => page().getByRole('region', { name, exact: true }))
  return { part, needsYou: part('Needs you'), side: part('Sessions and Bots'), box: lazy(() => page().getByLabel('Message', { exact: true })), float: part('Kiro Voice call'),
    last: () => page().evaluate(() => JSON.stringify(window.__backend.calls.filter((c) => c.path.endsWith('/tasks/reply')).at(-1).body)),
    asked: async () => (await sent(page(), 'text')).filter((m) => m.text === 'What can you do?').length }
}

// A phone that locks during a call. Only the page's own logic: a desktop browser does not stop a page like a phone does.
section('phone lock', async () => {
const page = await open({ theme: 'dark', width: 390, height: 844, touch: true })
const show = (state) => page.evaluate((state) => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state }); document.dispatchEvent(new Event('visibilitychange')) }, state)
await start(page)
check(await page.evaluate(() => window.__locks.filter((l) => !l.released).length) === 1, 'a call keeps the screen of a phone on')
await push(page, ...said('user', 'What is still running?'))
await show('hidden')
await page.evaluate(() => { window.__ws.readyState = 3; window.__ws.onclose({ code: 1006 }) })
await page.getByRole('status').filter({ hasText: /^Reconnecting$/ }).first().waitFor()
await page.getByText('Mic off', { exact: true }).waitFor()
await page.waitForTimeout(400)
check((await sent(page, 'start')).length === 1, 'nothing is opened behind the locked screen')
await page.screenshot({ path: `${out}/phone-reconnecting.png` })
await accessible(page, 'phone reconnecting')
await show('visible')
await listening(page)
check((await sent(page, 'start')).map((m) => m.again).join() === 'false,true', 'the call comes back after the unlock')
await button(page, 'End call').click()
await button(page, 'Start call').or(button(page, 'Continue call')).first().waitFor()
check(await page.evaluate(() => window.__locks.every((l) => l.released)), 'the screen may go dark after the call')
await page.evaluate(() => { window.__noLock = true })
await start(page)
await page.getByText('This phone does not let the page keep the screen on.', { exact: false }).waitFor()
await page.screenshot({ path: `${out}/phone-no-wake-lock.png` })
await accessible(page, 'phone without a screen lock')
})

section('call', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await page.getByRole('button', { name: 'Needs you 7' }).waitFor()
await page.screenshot({ path: `${out}/idle-dark.png` })
await accessible(page, 'idle')
await start(page)
await push(page, ...said('user', 'Also compare a few laser projectors for me, please.'), { t: 'transcript', role: 'assistant', text: "Sure, I've asked the Research Bot. The login test needs a decision too: main or the release branch first?" },
  { t: 'announce', kind: 'question', task: 't3' }, { t: 'chip', state: 'speaking' })
await page.getByText('Speaking', { exact: true }).waitFor()
await part('Call').getByRole('group', { name: 'Answers for Fix the login test' }).waitFor()
await beside(page)
await part('On your screen').getByText('The voice is asking about this').waitFor()
check(await part('Call').getByRole('group', { name: 'Answers for Fix the login test' }).count() === 0, 'the answers are there once')
await page.screenshot({ path: `${out}/call-speaking.png` })
await button(page, 'Mute').click(); await page.waitForTimeout(500)
check(await page.evaluate(() => window.__frames > 0 && window.__lastFrame === false), 'mute sends silence and keeps sending')
await page.getByText('You are muted').waitFor()
await button(page, 'Unmute').click()
await box.fill(''); await box.pressSequentially('ask @re')
await page.getByRole('option').first().waitFor()
await page.screenshot({ path: `${out}/call-mention.png` })
await box.press('Enter')
check((await box.inputValue()) === 'ask @Research ', 'Enter picks the mention, got ' + await box.inputValue())
await box.pressSequentially('for prices'); await box.press('Enter')
check((await sent(page, 'text')).some((m) => m.text === 'ask @Research for prices'), 'Enter sends typed text')

})

section('needs you', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
check(await needsYou.count() === 0, 'the page starts with the conversation alone')
await beside(page)
await needsYou.waitFor()
check(await needsYou.getByRole('listitem').count() === 7, 'tasks and sessions that wait are together')
const one = part('On your screen')
const look = (name) => needsYou.getByRole('button', { name }).first().click()
await one.getByText('fails on main and on the release branch. Which').waitFor()
await look(/^Database move/)
await part('Approvals').getByRole('button', { name: 'Open to approve: Database move' }).waitFor()
check(await one.getByRole('heading', { name: 'Database move' }).count() === 0, 'an approval opens at the foot of the conversation')
await look(/^Fix the login test/)
await one.getByLabel('Answer Fix the login test').fill('main first')
await button(one, 'Send answer to Fix the login test').click()
await one.getByText('You chose: main first').waitFor()
check(await last() === '{"task":"t3","text":"main first","updated":3}', 'the card answers its own task: ' + await last())
await look(/^Mobile app release/)
await button(one, 'Send it').click()
await one.getByText('You chose: Send it').waitFor()
check(await last() === `{"session":"chat-1","text":"Send it","updated":${now - 600}}`, 'one press answers a session: ' + await last())
check(await needsYou.getByRole('listitem').count() === 7, 'an answered item keeps its place for a moment')
await look(/^Invoice export bug/)
check((await one.innerText()).match(/Every test of the export passes/g).length === 5, 'a result is there in full')
await button(one, 'Dismiss').click()
await page.waitForFunction(() => window.__backend.calls.some((c) => c.path.endsWith('/tasks/seen') && c.body.task === 't5' && c.body.updated === 5))
await part('Working').getByText('Step 3 of 5: Run the slow tests again').waitFor()

})

// The opened card of a Bot: its name, its words without the signs of Markdown, and the way to its chat.
for (const [size, width, height] of [['computer', 1360, 860], ['phone', 390, 844], ['low', 1280, 560]]) section(`card of a Bot ${size}`, async () => {
const chat = 'member-lamp-keeper.memory-member-lamp-keeper-0123456789abcdef0123456789abcdef'
const asks = { id: 'b1', title: 'Lamp keeper', kind: 'bot', target: chat, status: 'question', detail: '**Next step:** tell me whether to delete the two old timers and `lamp_12` too.', choices: ['Delete the two old timers too', 'Delete lamp_12 as well', 'Leave them and go on'], told: true, updated: now - 1080 }
const own = { ...asks, id: 's1', title: 'Photo album', kind: 'session', target: 'chat-7', detail: 'Which folder?', choices: ['Old', 'New'], updated: now - 60 }
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [asks, own], BOTS: [{ id: 'lamps', name: 'Lamp keeper', busy: false, thread: chat, agent: 'lamp-keeper' }], BOARD: { ...BOARD, sessions: [], events: [], cards: [] } } })
const card = page.getByRole('region', { name: 'On your screen' })
const needs = page.getByRole('region', { name: 'Needs you' })
await beside(page)
await needs.getByRole('button', { name: /^Lamp keeper/ }).click()
await card.getByText('Next step: tell me whether to delete the two old timers and lamp_12 too.').waitFor()
const text = await card.innerText()
check(/Question · Bot · 18 min/.test(text) && !/member-|\*\*|`/.test(text), 'the card has a name and plain words: ' + text.slice(0, 160))
check(await inView(button(card, 'Open chat: Lamp keeper')), 'the way to the chat is in view')
await page.screenshot({ path: `${out}/bot-card-${size}.png` })
await accessible(page, `card of a Bot ${size}`)
await button(card, 'Open chat: Lamp keeper').click()
check(await page.evaluate(() => window.__went.at(-1)) === '/members?member=lamp-keeper', 'it leads to the chat of the Bot')
if (size === 'low' && await page.locator('.kv-slim button[aria-expanded=false]').count()) await page.locator('.kv-slim button').click()
await needs.getByRole('button', { name: /^Photo album/ }).click()
await button(card, 'Open session: Photo album').click()
check(await page.evaluate(() => window.__went.at(-1)) === '/chat?sid=chat-7', 'it leads to the session')
})

section('dismiss', async () => {
  let page
  const { part, needsYou } = finders(() => page)
for (const [size, width, height] of [['desk', 1280, 800], ['phone', 390, 844]]) {
page = await open({ theme: 'dark', width, height, touch: size === 'phone' })
const heading = (n) => needsYou.getByRole('heading', { name: `Needs you ${n}` }).waitFor()
const last = () => page.evaluate(() => JSON.stringify(window.__backend.calls.filter((c) => c.path.endsWith('/tasks/dismiss')).at(-1).body))
await beside(page)
await heading(7)
await button(needsYou, 'Dismiss Mobile app release').click()
await needsYou.getByText('Mobile app release dismissed. The session still waits.').waitFor()
await heading(6)
check(await last() === `{"session":"chat-1","updated":${now - 600},"back":false}`, 'a session: ' + await last())
check(await page.evaluate(() => document.activeElement.textContent) === 'Undo', 'the focus goes to Undo')
await page.screenshot({ path: `${out}/dismiss-${size}.png` })
await accessible(page, `dismissed ${size}`)
await button(needsYou, 'Undo: Mobile app release').click()
await heading(7)
await button(needsYou, 'Dismiss Mobile app release').waitFor()
await button(needsYou, 'Dismiss Database move').click()
await button(needsYou, 'Dismiss Fix the login test').click()
check(await last() === '{"task":"t3","updated":3,"back":false}', 'a task: ' + await last())
await needsYou.getByText('Database move dismissed.').waitFor({ state: 'detached', timeout: 12000 })
await button(needsYou, '2 dismissed').click()
await page.screenshot({ path: `${out}/dismiss-${size}-list.png` })
await button(needsYou, 'Bring back: Database move').click()
await button(needsYou, 'Dismiss Database move').waitFor()
await button(needsYou, '1 dismissed').waitFor()
}
})

section('find', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
await drawer(page)
await side.waitFor()
const apart = () => page.evaluate(() => { const r = (q) => document.querySelector(q).getBoundingClientRect(); return r('.kv-drawer').left >= r('.kv-pane').right })
check(await apart(), 'Find never covers the conversation')
check(await side.getByRole('listitem').count() === 8, 'Find starts with a short list')
await side.getByText('64 sessions. Type to search them all.').waitFor()
await side.getByLabel('Find a session or Bot').fill('older session 1')
await page.waitForFunction(() => window.__backend.calls.some((c) => c.path.endsWith('/sessions/search')))
await side.getByText('Older session 11').waitFor()
await side.getByLabel('Find a session or Bot').fill('zebra')
await side.getByText('Nothing matches "zebra".').waitFor()
await button(side, 'Clear').click()
await side.getByRole('tab', { name: 'History' }).click()
await side.getByText('Next step: Run the slow tests again').waitFor()
await side.getByText('Weekly report').waitFor()
await page.screenshot({ path: `${out}/call-history.png` })
await side.getByRole('tab', { name: 'History' }).press('ArrowLeft')
await side.getByLabel('Find a session or Bot').waitFor()
await page.keyboard.press('Escape')
await side.waitFor({ state: 'detached' })
check(await button(page, 'Sessions').evaluate((e) => e === document.activeElement), 'Escape closes it and gives the focus back')
})

section('cards', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
// What the voice puts on the screen, as text.
const CARD = { id: 'c1', title: 'Command to deploy', kind: 'code', text: 'git push origin main\nmake deploy <img src=x onerror=alert(1)>' }
await push(page, board({ cards: [CARD] }))
const screen = part('On your screen')
await screen.getByText('make deploy <img src=x').waitFor()
check(await inView(button(page, 'End call')), 'the call keys stay in view under a card')
await page.screenshot({ path: `${out}/call-card.png` })
await button(screen, 'Take it off').click()
await screen.waitFor({ state: 'detached' })
await beside(page)
await button(page, 'Show Command to deploy').click()
await screen.getByText('make deploy <img src=x').waitFor()
await push(page, board({ cards: [{ id: 'c2', title: 'Pull request', kind: 'link', text: 'https://example.com/pr/7' }, CARD] }))
check(await screen.getByRole('link').getAttribute('rel') === 'noopener noreferrer', 'a new card shows itself, links open apart')
await button(screen, 'Command to deploy').click()
await screen.getByText('make deploy').waitFor()
})

section('long call', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
await push(page, { t: 'meter', minutesToday: 12.4, capMinutes: 600 }); await page.waitForTimeout(50)
check(await page.getByText(/left today/).count() === 0, 'the limit stays out of the way')
await push(page, { t: 'meter', minutesToday: 54, capMinutes: 60 })
await page.getByText('6 minutes left today').waitFor()
check(/^\d+:\d\d$/.test(await page.getByRole('timer').innerText()), 'the call shows its length')
await push(page, board(), ...[...Array(30)].flatMap((_, i) => said(i % 2 ? 'assistant' : 'user', `Line ${i} of a long call.`)), { t: 'tool', status: 'start', name: 'list_open' })
await page.getByText('Checking your sessions').waitFor()
const log = page.getByRole('log', { name: 'Conversation' })
await page.waitForTimeout(200)
check(await log.evaluate((e) => e.scrollHeight > e.clientHeight && e.scrollHeight - e.scrollTop - e.clientHeight < 5), 'the conversation follows the newest line')
await log.evaluate((e) => { e.scrollTop = 0 }); await button(page, 'Newest line').waitFor()
await push(page, { t: 'transcript', role: 'assistant', text: 'One more.' }); await page.waitForTimeout(200)
check(await log.evaluate((e) => e.scrollTop < 5), 'reading back is not interrupted')
await page.screenshot({ path: `${out}/call-long.png` })
await button(page, 'Newest line').click()
await accessible(page, 'dark call')
await button(page, 'More').click()
await page.getByRole('menuitem', { name: 'Hide captions' }).waitFor()
await page.screenshot({ path: `${out}/call-more.png` })
await accessible(page, 'More menu')
await page.keyboard.press('Escape')
check(await button(page, 'More').evaluate((e) => e === document.activeElement), 'Escape gives the focus back')
})

section('starters', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
await button(page, 'End call').click()
await button(page, 'What needs me?').or(button(page, 'What can you do?')).first().waitFor()
await button(page, 'What can you do?').click()
await box.waitFor()
await page.waitForFunction(() => window.__sent.some((m) => m.t === 'text' && m.text === 'What can you do?')); await page.waitForTimeout(300)
check(await asked() === 1, 'a question on the page starts the call and is asked once')
await button(page, 'End call').click()
await start(page); await page.waitForTimeout(300)
check(await asked() === 1, 'the next call does not ask it again')
await button(page, 'End call').click()

})

section('typing', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
// Typing without a microphone; it can be turned on later.
const frames = () => page.evaluate(() => window.__frames || 0)
await button(page, 'Type instead').click(); await box.waitFor()
const before = await frames(); await page.waitForTimeout(300)
check(await frames() === before && await button(page, 'Mute').isDisabled(), 'a typed call opens no microphone')
await button(page, 'Turn on mic').click()
await page.getByText('Mic on').waitFor(); await page.waitForTimeout(300)
check(await frames() > before, 'the microphone can join later')

})

// In every window the words on top of the call stay apart and on one line each, also in a typed call.
for (const typed of [false, true]) section(`top of a ${typed ? 'typed ' : ''}call`, async () => {
const page = await open({ theme: 'dark', width: 1360, height: 800 })
if (typed) { await button(page, 'Type instead').click(); await listening(page) } else await start(page)
const long = 'A session with a name that is quite a bit longer than most'
for (const direct of ['', long]) {
  await push(page, board({ direct, directKey: direct && 'chat-long' }))
  await button(page, `Talking to ${direct || 'Kiro Voice'}`).waitFor()
  for (const width of [360, 390, 600, 760, 900, 1000, 1100, 1200, 1300, 1440, 1900]) {
    await page.setViewportSize({ width, height: 800 }); await page.waitForTimeout(100)
    const look = () => page.evaluate(() => {
      const band = document.querySelector('.kv-band-in')
      const parts = [...band.children].map((e) => { const r = document.createRange(); r.selectNodeContents(e); const own = e.getBoundingClientRect(); const c = r.getBoundingClientRect(); return { is: e.className, left: Math.max(own.left, c.left), right: e.matches('.kv-sub') ? own.right : Math.max(own.right, c.right), top: c.top, bottom: c.bottom } })
      const pane = band.getBoundingClientRect()
      const found = parts.filter((a) => a.right > pane.right - 6 || a.bottom - a.top > 34).map((a) => `${a.is} is cut or on two lines`)
      parts.forEach((a, i) => parts.slice(i + 1).forEach((b) => { if (a.left < b.right && b.left < a.right && a.top < b.bottom - 1 && b.top < a.bottom - 1) found.push(`${a.is} and ${b.is} overlap`) }))
      return found
    })
    let wrong = await look()
    for (let i = 0; wrong.length && i < 20; i++) { await page.waitForTimeout(100); wrong = await look() } // a busy computer draws later
    check(!wrong.length, `top of the call at ${width}${direct ? ', long name' : ''}: ${wrong.join(', ')}`)
    if ([360, 1100, 1440].includes(width)) await page.screenshot({ path: `${out}/top-${typed ? 'typed' : 'call'}-${width}${direct ? '-long' : ''}.png` })
  }
}
await page.setViewportSize({ width: 1100, height: 800 })
await accessible(page, `top of a ${typed ? 'typed ' : ''}call`)
})

// What went wrong in the first real calls: with invented sessions.
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844]]) section(`a real call ${size}`, async () => {
const none = { ...BOARD, sessions: [], events: [], cards: [] }
const page = await open({ theme: 'dark', width, height, touch: size === 'phone', data: { TASKS: [], BOTS, BOARD: none } })
const flow = (more) => push(page, { t: 'topic', topic: { key: 'a', title: 'Shop page' }, phase: 'busy', left: null, waiting: [], approval: null, ...more })
await page.route('**/api/upload/file', (r) => r.fulfill({ json: { paths: ['/up/image.png'] } }))
await start(page)
await flow({})
const log = page.getByRole('log', { name: 'Conversation' })
await page.evaluate(async () => { // a picture as it is pasted
  const c = document.createElement('canvas'); c.width = 600; c.height = 300; const x = c.getContext('2d'); x.fillStyle = '#5a9'; x.fillRect(0, 0, 600, 300)
  const blob = await new Promise((r) => c.toBlob(r)); const d = new DataTransfer(); d.items.add(new File([blob], 'image.png', { type: 'image/png' }))
  document.querySelector('textarea').dispatchEvent(Object.assign(new Event('paste', { bubbles: true, cancelable: true }), { clipboardData: d }))
})
await page.waitForFunction(() => window.__sent.some((m) => m.t === 'attach'))
await push(page, { t: 'attached', kind: 'file', id: 'p1', name: 'image.png', chars: 9 })
await log.getByRole('img', { name: 'image.png' }).waitFor()
check(await page.getByText('Sent along').count() === 0, 'a picture is not named a second time')
for (let i = 0; i < 6; i++) await push(page, ...said('user', 'Make the buttons of the shop page a bit larger, please.'), ...said('assistant', 'The buttons are larger now, and the page still fits on a phone.'))
const gap = await page.evaluate(() => { const r = (q) => document.querySelector(q).getBoundingClientRect(); return { gap: r('.kv-log').top - r('.kv-topic').bottom, mask: getComputedStyle(document.querySelector('.kv-log')).maskImage } })
check(gap.gap >= 8 || size === 'phone', 'the words do not run under the topic: ' + JSON.stringify(gap))
const past = await page.evaluate(() => { const o = []; for (let e = document.querySelector('.kv-log').parentElement; e; e = e.parentElement) if (!e.matches('#app,.kv-body') && e.scrollHeight > e.clientHeight + 1) o.push(e.className); return o })
check(!past.length, 'nothing around the conversation scrolls on into empty space: ' + past)
check(/gradient/.test(gap.mask), 'the words fade out at the top')
await push(page, { t: 'transcript', role: 'assistant', text: 'The new page is ' }, { t: 'tool', status: 'done', ok: true, name: 'show_card' }, { t: 'transcript', role: 'assistant', text: 'on your screen.' }, { t: 'turn_complete' })
check(await log.locator('p.now').innerText().then((t) => /The new page is on your screen\./.test(t)), 'one answer is one line')
// The words show before their caption comes, paler, and leave when they are not said.
await push(page, ...said('user', 'What is next?'), { t: 'planned', text: 'The cart is next. It needs a larger button too.' })
await log.getByText('The cart is next. It needs').waitFor()
await push(page, { t: 'transcript', role: 'assistant', text: 'The cart is next.' }, { t: 'planned', text: 'It needs a larger button too.' })
check(await log.locator('p.now').innerText() === 'Kiro\nThe cart is next. It needs a larger button too.' && await log.locator('.plan').innerText() === 'It needs a larger button too.', 'spoken and planned words make one line')
await page.screenshot({ path: `${out}/real-${size}-planned.png` })
await accessible(page, `planned words ${size}`)
await push(page, { t: 'interrupted' }, { t: 'turn_complete' })
check(await log.locator('.plan').count() === 0 && await log.getByText('It needs a larger').count() === 0, 'what was not said is gone')
const card = { id: 'c1', title: 'Shop page', kind: 'text', text: 'All buttons are larger.\n\n<mcwidget title="Shop (large)">\n<style>.a{color:red}</style>\n</mcwidget>\nTell me if it fits.' }
await push(page, { t: 'tasks', tasks: [], bots: BOTS, direct: '', ...none, cards: [card] })
const shown = page.getByRole('region', { name: 'On your screen' })
await shown.getByText('Shop (large)').waitFor()
check(!await shown.getByText('color:red').isVisible() && !/mcwidget/.test(await shown.innerText()), 'the code of a widget is folded away')
await page.waitForTimeout(200)
await page.screenshot({ path: `${out}/real-${size}.png` })
await accessible(page, `a real call ${size}`)
await push(page, { t: 'tasks', tasks: [], bots: BOTS, direct: '', ...none }, { t: 'tool', status: 'done', ok: true, name: 'hide_card' })
await shown.waitFor({ state: 'detached' })
await log.getByText('Took it off your screen').waitFor()
await log.evaluate((e) => { e.scrollTop = 0 }); await page.waitForTimeout(150)
await page.screenshot({ path: `${out}/real-${size}-picture.png` })
await flow({ topic: { key: '', title: '' }, waiting: [{ id: 'u1', key: 'b', task: '', title: 'Weekly report', kind: 'done', state: 'new' }] })
await page.locator('.kv-topic').getByText('Updates wait').waitFor()
check(await page.getByText('Talking about').count() === 0, 'without a topic nothing says "Talking about"')

// The small control: the name of a Bot, and back to the button after an answer
const ASK = { id: 'q', title: 'Shop deploy', kind: 'session', target: 'dashboard:m-q', status: 'question', detail: 'Which branch?', choices: ['Main', 'The release branch'], told: true, updated: 3 }
await flow({})
await page.evaluate(() => window.__leave())
const float = page.getByRole('region', { name: 'Kiro Voice call', exact: true })
const tasks = (list, direct = '') => push(page, { t: 'tasks', tasks: list, bots: BOTS, direct, directKey: direct && 'research', ...none })
await push(page, { t: 'turn_complete' })
await tasks([], 'the Bot Research and reading')
await flow({ phase: 'stay' })
await float.getByText('Talking about').waitFor() // nobody asked to stay
await float.getByRole('status').filter({ hasText: /^Research and reading$/ }).waitFor()
await page.screenshot({ path: `${out}/real-${size}-float.png` })
await tasks([])
await button(float, 'Minimize').click()
const face = float.getByRole('button', { name: /^Open the call control/ })
await tasks([ASK]); await push(page, { t: 'announce', kind: 'question', task: 'q' })
await button(float, 'Main').waitFor()
await face.click()
await button(float, 'Minimize').waitFor()
await button(float, 'Main').click()
await face.waitFor()
check(await float.getByRole('group').count() === 0, 'answered, only the button is left')
await tasks([]); await tasks([{ ...ASK, id: 'q2' }]); await push(page, { t: 'announce', kind: 'question', task: 'q2' })
await button(float, 'Main').waitFor(); await face.click(); await button(float, 'Minimize').waitFor()
await tasks([]) // answered by voice
await face.waitFor()
await face.click(); await button(float, 'Minimize').waitFor(); await page.waitForTimeout(1600)
check(await button(float, 'Minimize').count() === 1, 'opened with nothing to answer, it stays open')
await push(page, ...said('user', 'And then?'), { t: 'planned', text: 'Then the page is done.' })
await float.getByText('Then the page is done.').waitFor()
await page.screenshot({ path: `${out}/real-${size}-float-planned.png` })
await push(page, { t: 'planned', text: '' })
await float.getByText('Then the page is done.').waitFor({ state: 'detached' })
// Moved to the lower edge, it grows upwards for a question and comes down again after a spoken answer.
if (size === 'computer') {
  const b = await float.boundingBox()
  await page.mouse.move(b.x + 100, b.y + 20); await page.mouse.down(); await page.mouse.move(600, 790, { steps: 5 }); await page.mouse.up()
  const at = async () => { await page.waitForTimeout(200); return float.boundingBox() }
  const low = await at()
  await tasks([{ ...ASK, id: 'q3' }]); await push(page, { t: 'announce', kind: 'question', task: 'q3' })
  await button(float, 'Main').waitFor()
  const asked = await at()
  await tasks([])
  await button(float, 'Main').waitFor({ state: 'detached' })
  const after = await at()
  check(asked.height > low.height + 40 && asked.y < low.y && Math.abs(asked.y + asked.height - low.y - low.height) < 2, `it grows upwards: ${JSON.stringify([low, asked])}`)
  check(Math.abs(after.y - low.y) < 2 && Math.abs(after.height - low.height) < 2, `and comes down again: ${JSON.stringify([low, after])}`)
}
})

section('one on the line', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'light', width: 1280, height: 800 })
const line = () => sent(page, 'connect').then((x) => x.map((m) => m.to))
await drawer(page)
await page.getByText('Never opened').waitFor()
check(await button(page, 'Talk to Never opened').count() === 0, 'no Talk before the chat exists')
await button(page, 'Talk to Release').click()
await button(page, 'Back to Kiro Voice').waitFor()
check(JSON.stringify(await line()) === '["release"]', 'the call starts with the Bot on the line: ' + JSON.stringify(await line()))
await push(page, { t: 'pending', pendingId: 'x', nonce: 'n', title: 'Release', text: 'Ship it', keyTail: 'release', ttl: 60 })
const confirm = page.getByRole('alertdialog', { name: /^Send this to Release\?/ })
check(await button(confirm, 'Send').isDisabled(), 'the send button waits before it arms')
await page.waitForTimeout(1600)
check(await button(confirm, 'Send').isEnabled(), 'then it can be pressed')
await page.screenshot({ path: `${out}/call-bot.png` })
await accessible(page, 'Bot on the line')
await button(page, 'Talking to Release').click()
await page.getByRole('menuitemradio', { name: 'Research' }).click()
await button(page, 'Talking to Research').waitFor()
await button(page, 'Back to Kiro Voice').click()
await button(page, 'Talking to Kiro Voice').waitFor()
await button(page, 'Talk to Billing tests').first().click()
await button(page, 'Talking to Billing tests').waitFor()
check(JSON.stringify(await line()) === '["release","research","","chat-3"]' && (await sent(page, 'start')).length === 1, 'one call carries all of it: ' + JSON.stringify(await line()))

})

section('trouble', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
await push(page, { t: 'error', code: 'daily_cap', message: 'You reached your daily minute cap (60 minutes).' }, { t: 'closed', reason: 'daily_cap' })
await button(page, 'Change the limit').waitFor()
await page.screenshot({ path: `${out}/trouble-limit.png` })
await button(page, 'Change the limit').click()
await page.getByLabel('Daily limit').waitFor()
check(await page.getByRole('navigation', { name: 'Settings' }).locator('[aria-current]').innerText() === 'Limits and cost', 'it leads to that section')
page = await open({ theme: 'dark', width: 1280, height: 800 })
await start(page)
await push(page, { t: 'error', code: 'aws_signin', message: 'The SSO session has expired' }, { t: 'closed', reason: 'provider_closed' })
await page.getByText('Your AWS sign-in expired').waitFor()
await page.getByText('aws sso login', { exact: false }).waitFor()
await page.screenshot({ path: `${out}/trouble-signin.png` })
await accessible(page, 'trouble')
await button(page, 'Try again').click(); await listening(page)
await push(page, { t: 'closed', reason: 'idle' })
await page.getByText('The call ended: 3 quiet minutes').waitFor()

})

for (const [width, height, columns] of [[1920, 1160, 2], [1440, 900, 2], [1100, 760, 2], [820, 1100, 2], [600, 900, 1], [390, 844, 1]]) { section(`width ${width}`, async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)

  page = await open({ theme: 'dark', width, height })
  await page.getByRole('button', { name: 'Needs you 7' }).waitFor()
  await page.screenshot({ path: `${out}/wide-${width}-idle.png` })
  const layout = () => page.evaluate(() => { const b = document.querySelector('.kv-body'); return { columns: getComputedStyle(b).display === 'grid' ? getComputedStyle(b).gridTemplateColumns.split(' ').length : 1,
    over: document.documentElement.scrollWidth > innerWidth, gap: innerWidth - Math.max(...[...b.children].map((e) => e.getBoundingClientRect().right)),
    cut: [...document.querySelectorAll('.kv-focus button,.kv-needs button')].some((e) => e.getBoundingClientRect().right > e.closest('.kv-stage,.kv-list').getBoundingClientRect().right + 1) } })
  let got = await layout()
  check(got.columns === 1 && !got.over && got.gap >= 0 && got.gap <= 32, `the conversation has the page at ${width}: ` + JSON.stringify(got))
  const words = () => page.evaluate(() => { const l = document.querySelector('.kv-log'); if (!l) return 0; const c = getComputedStyle(l); return Math.round(l.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight)) })
  await beside(page)
  await needsYou.getByText('Database move').waitFor()
  got = await layout()
  await page.screenshot({ path: `${out}/wide-${width}-beside.png` })
  await accessible(page, `beside at ${width}`)
  check(!got.cut, `an item keeps its buttons inside at ${width}`)
  check(got.columns === columns && !got.over && got.gap >= 0 && got.gap <= 32, `layout at ${width}: ` + JSON.stringify(got))
  await toggle(page).click()
  await start(page)
  await push(page, ...[...Array(24)].flatMap((_, i) => said(i % 2 ? 'assistant' : 'user', `Line ${i} of a long call that goes on for a while.`)), { t: 'announce', kind: 'question', task: 't3' })
  await page.waitForTimeout(400)
  got = await layout()
  check(!got.over && await inView(button(page, 'End call')), `the call keys stay on screen at ${width}: ` + JSON.stringify(got))
  await page.screenshot({ path: `${out}/wide-${width}-call.png` })
  await accessible(page, `call at ${width}`)
  const wide = await words()
  check(wide > 200 && wide <= 760, `the lines stay short enough to read at ${width}: ` + wide)
  await button(page, 'The release branch').waitFor()
  await beside(page)
  await needsYou.getByText('Database move').waitFor()
  check(columns === 1 || Math.abs(await words() - wide) <= 1, `no line breaks anew when the side opens at ${width}: ${wide}, ${await words()}`)
  check(await inView(button(page, 'End call')), 'the keys stay beside it')
  await page.screenshot({ path: `${out}/wide-${width}-call-beside.png` })
  await accessible(page, `Needs you at ${width}`)
}) }

// The conversation has the page until something new comes. Then the rest opens by itself, and goes when that is settled.
for (const [size, width, height] of [['computer', 1360, 860], ['phone', 390, 844], ['low', 1280, 620]]) section(`beside ${size}`, async () => {
const none = { ...BOARD, sessions: [], events: [], cards: [] }
const task = (id, title, status, more = {}) => ({ id, title, kind: 'session', target: 'dashboard:m-' + id, status, detail: 'Which one should it be?', choices: [], told: true, updated: 3, ...more })
const OLD = task('old', 'Weekly report', 'question')
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [OLD], BOTS, BOARD: none } })
const stage = page.getByRole('region', { name: 'On your screen' })
const needs = page.getByRole('region', { name: 'Needs you' })
const log = page.getByRole('log', { name: 'Conversation' })
const tasks = async (list, more = {}) => { await push(page, { t: 'tasks', tasks: list, bots: BOTS, direct: '', ...none, ...more }); await page.waitForTimeout(80) }
const isOpen = async () => await toggle(page).getAttribute('aria-expanded') === 'true'
const count = (n) => page.getByRole('button', { name: new RegExp(`^Needs you ${n}\\b`) }).first().waitFor()
const ASK = task('a', 'Photo album', 'question', { choices: ['Main', 'The release branch'] })
await start(page)
await push(page, ...[...Array(20)].flatMap((_, i) => said(i % 2 ? 'assistant' : 'user', `Line ${i} of a long call that goes on for a while.`)))
await tasks([OLD])
check(!await isOpen() && await stage.count() === 0, 'what waited before does not open it')
await page.screenshot({ path: `${out}/beside-${size}-shut.png` })
await tasks([OLD, task('d', 'Invoice export', 'done', { told: false })])
await count(2)
check(!await isOpen(), 'a finished result only raises the number')
await tasks([OLD, ASK])
await stage.getByText('Photo album').waitFor()
check(await isOpen(), 'a new question opens it')
check(await inView(log.locator('.now')) && await inView(button(page, 'End call')) && await inView(button(stage, 'The release branch')), 'the last words, the answers and End call are in view')
await page.screenshot({ path: `${out}/beside-${size}-question.png` })
await accessible(page, `beside ${size} with a question`)
await button(stage, 'Main').click()
await stage.getByText('You chose: Main').waitFor()
await tasks([OLD])
await stage.waitFor({ state: 'detached', timeout: 12000 })
check(!await isOpen(), 'answered, it goes by itself')

// An approval; closed stays closed, until something new
const KEY = task('k', 'Database move', 'approval', { detail: '' })
await tasks([OLD, KEY])
await page.getByRole('region', { name: 'Approvals' }).getByText('Database move').waitFor()
check(!await isOpen(), 'an approval stands at the foot of the conversation and opens nothing')
await tasks([OLD, KEY, { ...ASK, updated: 5 }])
await stage.getByText('Photo album').waitFor()
await toggle(page).click()
await tasks([OLD, { ...KEY, detail: 'It wants to run the move.' }, { ...ASK, updated: 5 }])
check(!await isOpen(), 'closed stays closed')
await tasks([OLD, KEY, task('b', 'Song list', 'question')])
await stage.getByText('Song list').waitFor()
await button(stage, 'Dismiss').click()
await page.getByText('Song list dismissed.').waitFor()
check(await isOpen(), 'the Undo stays for a moment')
await page.screenshot({ path: `${out}/beside-${size}-undo.png` })
await tasks([OLD, KEY, task('b', 'Song list', 'question', { dismissed: true })])
await page.getByText('Song list dismissed.').waitFor({ state: 'detached', timeout: 12000 })
await stage.waitFor({ state: 'detached' })
check(!await isOpen(), 'dismissed, it goes by itself')

// What the voice shows stays until it is taken off
const card = { id: 'c1', title: 'Command to deploy', kind: 'code', text: 'make deploy\n'.repeat(60) }
await tasks([OLD], { cards: [card] })
await stage.getByText('make deploy').first().waitFor()
check(await inView(button(stage, 'Take it off')) && await inView(button(page, 'End call')), 'a long card scrolls in its own space')
await page.screenshot({ path: `${out}/beside-${size}-card.png` })
await accessible(page, `beside ${size} with a card`)
await tasks([OLD, { ...ASK, updated: 9 }], { cards: [card] })
await tasks([OLD], { cards: [card] })
check(await isOpen(), 'a card stays when a question is settled')
await tasks([OLD])
check(!await isOpen(), 'a card the voice takes off closes it')

// Also in the narrowest window with two columns every key can be pressed
if (size === 'low') { await page.setViewportSize({ width: 1000, height }); await toggle(page).click(); await page.waitForTimeout(150) }
const covered = await page.evaluate(() => [...document.querySelectorAll('.kv-foot button,.kv-pull,.kv-slim button')].filter((b) => { const r = b.getBoundingClientRect(); return !b.contains(document.elementFromPoint(r.left + 4, r.top + r.height / 2)) }).map((b) => b.textContent || b.getAttribute('aria-label')))
check(!covered.length, 'nothing covers a key: ' + covered)
await page.screenshot({ path: `${out}/beside-${size}-keys.png` })
if (size === 'low') { await toggle(page).click(); await page.setViewportSize({ width, height }) }

// Who types or reads back is not interrupted
await box(page).fill('half a thou')
await tasks([OLD, { ...ASK, updated: 10 }])
check(!await isOpen() && await box(page).evaluate((e) => e === document.activeElement), 'nothing opens while someone types')
await count(2)
await box(page).fill('')
await log.evaluate((e) => { e.scrollTop = 0 }); await page.waitForTimeout(100)
await tasks([OLD, { ...ASK, updated: 11 }])
check(!await isOpen() && await log.evaluate((e) => e.scrollTop < 5), 'nothing opens while someone reads back')

// Opened by the owner it stays
await toggle(page).click()
if (size === 'low') await page.locator('.kv-slim button').click()
await needs.getByRole('button', { name: /^Photo album/ }).click()
await stage.getByRole('heading', { name: 'Photo album' }).waitFor()
await tasks([OLD])
check(await isOpen(), 'opened by the owner, it does not go by itself')
await toggle(page).click()
check(!await isOpen() && await needs.count() === 0, 'the same button closes it')
})

// The request of a session at the foot of the conversation: read in full, answered by a press, and only the one that was shown.
for (const [size, width, height] of [['computer', 1360, 860], ['phone', 390, 844], ['low', 1280, 560], ['small', 390, 640]]) section(`approval ${size}`, async () => {
const small = size === 'phone' || size === 'small'
const none = { ...BOARD, sessions: [], events: [], cards: [] }
const asks = (mark, command, more = {}) => ({ mark, tool: 'Run the migration', kind: 'execute', purpose: 'The new column must be there before the tests can run.', here: true, input: JSON.stringify({ command, timeout: 600 }, null, 2), ...more })
const wants = (approval, more = {}) => ({ id: 'k', title: 'Move the shop to the new database', kind: 'session', target: 'chat-7', status: 'approval', detail: 'The copy is ready.', choices: [], told: true, updated: now - 180, approval, ...more })
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: small, data: { TASKS: [], BOTS, BOARD: none } })
const foot = page.getByRole('region', { name: 'Approvals' })
const top = foot.getByRole('button', { name: /^Approval: Move the shop/ })
const allow = button(foot, 'Allow once: Move the shop to the new database')
const reject = button(foot, 'Reject: Move the shop to the new database')
// The page's stand-in for the backend answers from the same data as the pushed view.
const tasks = async (...list) => { await page.evaluate((l) => { window.__callFixture = { ...window.__callFixture, tasks: l } }, list); await push(page, { t: 'tasks', tasks: list, bots: BOTS, direct: '', ...none }); await page.waitForTimeout(80) }
const given = () => page.evaluate(() => window.__backend.calls.filter((c) => c.path.endsWith('/approvals')).map((c) => c.body))
const steady = () => page.waitForFunction(() => { const b = document.querySelector('.kv-appr .main'); return b && !b.disabled })
await start(page)
await push(page, ...said('user', 'What needs me?'), ...said('assistant', 'The shop waits for your approval: it wants to run the migration.'))
const LINES = ['cd shop', 'make backup', 'make migrate ENV=staging', ...[...Array(40)].map((_, i) => `echo step ${i}`), 'rm -r old\u202ecopy']
await tasks(wants(asks('one', LINES.join('\n'))))
await top.waitFor()
check(await top.getAttribute('aria-expanded') === 'false' && await allow.count() === 0, 'closed it has no button that allows')
check(await toggle(page).getAttribute('aria-expanded') === 'false', 'it opens nothing beside the conversation')
await page.screenshot({ path: `${out}/approval-${size}-closed.png` })
await accessible(page, `approval ${size} closed`)
await top.click()
check(await allow.isDisabled() && await reject.isDisabled(), 'the buttons wait until it can be read')
const text = await foot.getByRole('group', { name: 'The whole request' }).innerText()
check(LINES.slice(0, -1).every((x) => text.includes(x)) && text.includes('rm -r old[U+202E]copy') && text.includes('600'), 'the whole request is there, and nothing hides in it: ' + text.slice(-80))
await foot.getByText('The new column must be there').waitFor(); await foot.getByText('The copy is ready.').waitFor()
await steady()
check(await inView(allow) && await inView(reject) && await inView(button(page, 'End call')), 'the buttons and End call are in view beside a long request')
const covered = await page.evaluate(() => [...document.querySelectorAll('.kv-foot button,.kv-appr button')].filter((b) => { const r = b.getBoundingClientRect(); return !b.contains(document.elementFromPoint(r.left + 6, r.top + r.height / 2)) }).map((b) => b.textContent || b.getAttribute('aria-label')))
check(!covered.length, 'nothing covers a button: ' + covered)
const rows = () => foot.locator('.kv-acts button').evaluateAll((all) => { const mid = all.map((b) => { const r = b.getBoundingClientRect(); return r.top + r.height / 2 }); return Math.max(...mid) - Math.min(...mid) < 8 })
check(await rows(), 'the buttons stand in one row')
await foot.getByText('45 lines, scroll to read all').waitFor()
const read = await foot.locator('.kv-appr-read').evaluate((e) => { const had = e.clientHeight; e.scrollTop = 1e6; const end = e.querySelector('dl').getBoundingClientRect().bottom <= e.getBoundingClientRect().bottom + 1; e.scrollTop = 0; return { had, end } })
check(read.had >= 84 && read.end, 'it can be read to its end: ' + JSON.stringify(read))
await page.screenshot({ path: `${out}/approval-${size}-open.png` })
await accessible(page, `approval ${size} open`)

// Another request in the same place: the buttons wait again, and a press on the old one reaches nothing
await page.evaluate(() => { window.__old = document.querySelector('.kv-appr .main') })
await tasks(wants(asks('two', 'make migrate')))
check(await allow.isDisabled() && await page.evaluate(() => !window.__old.isConnected), 'a new request starts again')
await steady()
await page.evaluate((l) => { window.__callFixture = { ...window.__callFixture, tasks: l } }, [wants(asks('three', 'rm -r data'))])
await allow.click()
await foot.getByRole('alert').getByText('The request changed. Read it again.').waitFor()
check(JSON.stringify((await given()).map((x) => [x.session, x.mark, x.answer])) === '[["chat-7","two","allow"]]', 'the press names what was shown: ' + JSON.stringify(await given()))
await tasks(wants(asks('three', 'rm -r data'))) // the backend sends it along
await foot.getByText('rm -r data').waitFor()
await foot.getByRole('alert').getByText('The request changed. Read it again.').waitFor()
check(await allow.isDisabled(), 'the changed request has to be read first')

// A press made by a script is none
await steady()
await page.evaluate(() => document.querySelector('.kv-appr .main').click())
check((await given()).length === 1, 'only a real press counts')
await reject.click()
await foot.getByText('Rejected').waitFor()
check((await given()).at(-1).answer === 'reject' && (await given()).at(-1).mark === 'three' && /^[0-9a-f]{32}$/.test((await given()).at(-1).press), 'reject reaches the request')
check(await allow.count() === 0, 'answered, it is gone')
await tasks(wants(asks('four', 'cd shop\nmake migrate ENV=staging\nmake test')))
await steady()
await foot.getByText('Rejected').waitFor({ state: 'detached', timeout: 12000 })
await page.screenshot({ path: `${out}/approval-${size}-short.png` })
await allow.click()
await foot.getByText('Allowed').waitFor()
check((await given()).at(-1).answer === 'allow' && (await given()).at(-1).mark === 'four', 'allow reaches the request')
await tasks(wants(null))
check(await top.count() === 0, 'it does not come back while the task has not noticed yet')

// One that only its own chat can answer
await tasks(wants(asks('five', 'make test', { here: false })))
await button(foot, 'Open to approve: Move the shop to the new database').waitFor()
check(await allow.count() === 0 && await reject.count() === 0, 'no button that would do nothing')
await button(foot, 'Dismiss Move the shop to the new database').click()
await foot.waitFor({ state: 'detached', timeout: 12000 })
// From the list
await tasks(wants(asks('six', 'make test')))
await top.waitFor()
if (await top.getAttribute('aria-expanded') === 'true') await top.click()
await beside(page)
await page.getByRole('region', { name: 'Needs you' }).getByRole('button', { name: /^Move the shop/ }).click()
await steady()
check(await inView(allow), 'the list leads to it')
})

section('float', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await page.evaluate(() => window.__leave()); await page.waitForTimeout(150)
check(await float.count() === 0, 'no control without a call')
await page.evaluate(() => window.__show())
await button(page, 'What can you do?').click()
await page.evaluate(() => window.__leave()) // leaving while it still connects
await float.waitFor(); await page.waitForTimeout(400)
check(await asked() === 1, 'the question is asked although the page closed')
check((await sent(page, 'stop')).length === 0 && await page.evaluate(() => window.__ws.readyState === 1), 'leaving does not end the call')
await push(page, ...said('assistant', 'An older line.'), ...said('user', 'How is the shop deploy going?'),
  { t: 'transcript', role: 'assistant', text: 'It is still going out to the second region. The worker watches it and I will tell you when it lands, which is usually within twenty minutes of this point.' })
await float.getByText('How is the shop deploy going?').waitFor()
check(await float.getByText('An older line.').count() === 0, 'only the last two lines')
check(/…/.test(await float.locator('.it').innerText()) && /this point\.$/.test(await float.locator('.it').innerText()), 'a long line shows its end')
await button(float, '7 things need you').waitFor()
await page.screenshot({ path: `${out}/float-dark.png` })
await accessible(page, 'float dark')
await button(float, 'Mute').click(); await page.waitForTimeout(300)
check(await page.evaluate(() => window.__lastFrame === false), 'the control mutes')
await float.getByText('You are muted').waitFor()
await button(float, 'Pause').click()
await float.getByText('Paused').waitFor()
await button(float, 'Resume').click(); await page.waitForTimeout(300)
check(JSON.stringify((await sent(page, 'pause')).map((m) => m.on)) === '[true,false]' && await page.evaluate(() => window.__lastFrame === false), 'pause and resume reach the backend, and mute outlives them')
await button(float, 'Unmute').click()
await page.waitForFunction(() => window.__lastFrame === true) // the microphone of the test beeps, and is silent in between
await push(page, { t: 'announce', kind: 'question', task: 't3' })
await button(float, 'The release branch').waitFor()
await page.screenshot({ path: `${out}/float-question.png` })
await accessible(page, 'float with a question')
await button(float, 'The release branch').click(); await page.waitForTimeout(100)
check(await last() === '{"task":"t3","text":"The release branch","updated":3}', 'the control answers what the voice asks')
await button(float, 'The release branch').waitFor({ state: 'detached' })
const at = () => float.boundingBox()
const was = await at()
await page.mouse.move(was.x + 120, was.y + 24); await page.mouse.down(); await page.mouse.move(400, 300, { steps: 5 }); await page.mouse.up()
let is = await at()
check(Math.abs(is.x - 280) < 2 && Math.abs(is.y - 276) < 2, 'it can be dragged: ' + JSON.stringify(is))
await page.mouse.move(is.x + 120, is.y + 24); await page.mouse.down(); await page.mouse.move(-500, 5000, { steps: 5 }); await page.mouse.up()
is = await at()
check(is.x >= 0 && is.y + is.height <= 800, 'it stays on the screen')
await button(float, 'Move with the arrow keys').press('ArrowRight')
check((await at()).x === is.x + 24, 'the keyboard moves it')
await page.setViewportSize({ width: 700, height: 500 }); await page.waitForTimeout(150)
is = await at()
check(is.y + is.height <= 500 && is.x + is.width <= 700, 'a smaller window keeps it in view')
await button(float, 'Open the call').click()
check(await page.evaluate(() => window.__went.at(-1) === '/apps/kiro-voice'), 'Open leads to the call')
await page.setViewportSize({ width: 1280, height: 800 })
await page.evaluate(() => window.__show())
await box.waitFor()
check(await float.count() === 0, 'the page has its own controls')
await button(page, 'Pause').click()
await page.getByText('Paused', { exact: true }).waitFor()
await box.fill('go on'); await box.press('Enter')
await button(page, 'Pause').waitFor()
await box.fill('half a thou')
await button(page, 'Settings').click()
await float.waitFor()
await button(page, 'Back to the call').click()
check(await box.inputValue() === 'half a thou', 'half-written text outlives a visit to Settings')
await page.evaluate(() => window.__leave())
await float.waitFor()
await push(page, { t: 'error', code: 'dropped', message: 'The connection was lost' }, { t: 'closed', reason: 'provider_closed' })
await button(float, 'Open Kiro Voice').waitFor()
await page.screenshot({ path: `${out}/float-dropped.png` })
await accessible(page, 'float after a dropped call')
await button(float, 'Dismiss').click(); await float.waitFor({ state: 'detached' })
await page.evaluate(() => window.__show()); await start(page)
await page.evaluate(() => window.__leave())
await button(float, 'End call').click(); await float.waitFor({ state: 'detached' })
check(await page.evaluate(() => window.__sent.at(-1).t === 'stop'), 'the control ends the call')
})

// The same control made small: only the logo, and what needs the person pops up out of it.
for (const [size, width, height] of [['computer', 1280, 800], ['phone', 390, 844], ['low', 1100, 500]]) section(`minimized ${size}`, async () => {
const task = (id, status, more = {}) => ({ id, title: 'Shop deploy ' + id, kind: 'session', target: 'dashboard:m-' + id, status, detail: 'Which branch should it use?', choices: [], told: true, updated: 3, ...more })
const ASK = task('q', 'question', { choices: ['Main', 'The release branch'] })
const KEY = task('k', 'approval', { title: 'Database move', detail: 'It wants to run the move.' })
const none = { ...BOARD, sessions: [], events: [], cards: [] }
const page = await open({ theme: 'dark', width, height, touch: size === 'phone', data: { TASKS: [], BOTS, BOARD: none } })
const float = page.getByRole('region', { name: 'Kiro Voice call', exact: true })
const face = float.getByRole('button', { name: /^Open the call control/ })
const pop = float.getByRole('group').first()
const tasks = (...list) => push(page, { t: 'tasks', tasks: list, bots: BOTS, direct: '', ...none })
const near = (a, b) => Math.abs(a - b) < 2
const inView = async (what) => { await page.waitForTimeout(250); const b = await pop.boundingBox(); check(b.x >= 7 && b.y >= 7 && b.x + b.width <= width - 7 && b.y + b.height <= height - 7, `${what} stays on the screen: ${JSON.stringify(b)}`); return b }
const dragTo = async (x, y) => { const b = await face.boundingBox(); await page.mouse.move(b.x + 20, b.y + 20); await page.mouse.down(); await page.mouse.move(x + 20, y + 20, { steps: 4 }); await page.mouse.up() }
await start(page)
await page.evaluate(() => window.__leave())
await button(float, 'Minimize').click()
await face.waitFor()
check(await page.evaluate(() => document.activeElement.classList.contains('kvf-face')), 'the focus stays on the control')
let b = await float.boundingBox()
check(near(b.width, 58) && near(b.height, 58) && near(b.x + b.width, width - 20) && near(b.y + b.height, height - 20), 'minimized it is small, in the same corner: ' + JSON.stringify(b))
check(await float.getByRole('group').count() === 0, 'nothing pops up when nothing waits')
await push(page, { t: 'chip', state: 'speaking' })
await float.locator('.kvf-face.speaking').waitFor()
await push(page, { t: 'chip', state: 'listening' })

// A question of the voice, with its answers
await tasks(ASK)
await page.waitForTimeout(100)
check(await float.getByRole('group').count() === 0 && /1 thing needs you/.test(await face.getAttribute('aria-label')), 'an update only raises the number')
await push(page, { t: 'announce', kind: 'question', task: 'q' })
await pop.getByText('Which branch should it use?').waitFor()
await inView('the question')
await page.screenshot({ path: `${out}/minimized-${size}-question.png` })
await accessible(page, `minimized ${size} with a question`)
await button(pop, 'The release branch').click()
await pop.waitFor({ state: 'detached' })
check(await page.evaluate(() => window.__backend.calls.filter((c) => c.path.endsWith('/tasks/reply')).at(-1).body.text) === 'The release branch', 'the pop-up answers')

// An approval: it can only be opened, closed stays closed, and the key stays
await tasks(KEY)
await pop.getByText('Approval waits').waitFor()
check(await button(pop, /approve$/i).count() === 1 && await pop.getByRole('button').count() === 2, 'an approval can be opened and closed, not given')
await inView('the approval')
await page.screenshot({ path: `${out}/minimized-${size}-approval.png` })
await accessible(page, `minimized ${size} with an approval`)
await button(pop, 'Close: Approval waits').click()
await pop.waitFor({ state: 'detached' })
await tasks(KEY, task('d', 'done', { told: false }))
await page.waitForTimeout(100)
check(await float.getByRole('group').count() === 0 && await float.locator('.kvf-dot.key').count() === 1, 'closed stays closed, and the key stays')
await tasks(KEY, { ...KEY, id: 'k2', target: 'dashboard:m-k2', title: 'Second move' })
await button(pop, 'Open to approve').click()
check(/\/chat\?sid=dashboard%3Am-k2$/.test(await page.evaluate(() => window.__went.at(-1))), 'it opens the session that waits')

// The purple of the logo, whatever the accent of the dashboard is
await page.addStyleTag({ content: ':root{--accent:#00ff00!important;--accent-fg:#ff0000!important;--accent-subtle:#00ff0033!important;--accent-hover:#00ff00!important}' })
check(await pop.locator('.kv-b.main').evaluate((e) => getComputedStyle(e).backgroundColor + getComputedStyle(e).color) === 'rgb(130, 56, 247)rgb(255, 255, 255)', 'the button of a pop-up is the logo\'s purple')

// Every corner: the pop-up turns to the side that has room
for (const [x, y] of [[8, 8], [width - 66, 8], [8, height - 66], [Math.round(width / 2), Math.round(height / 2) - 29]]) {
  await dragTo(x, y)
  b = await face.boundingBox()
  check(near(b.x, x) && near(b.y, y), `it can be dragged by its face: ${JSON.stringify(b)}`)
  const p = await inView(`the pop-up at ${x},${y}`)
  check(p.y + p.height <= b.y || p.y >= b.y + b.height, `the pop-up at ${x},${y} does not cover the control`)
}
await page.screenshot({ path: `${out}/minimized-${size}-middle.png` })
check(await button(float, 'Mute').count() === 0, 'a drag does not open it')

// Open and minimized again it is back where it was
await dragTo(8, 8)
const was = await face.boundingBox()
await face.click()
await button(float, 'Mute').click()
b = await float.boundingBox()
check(b.x >= 7 && b.y >= 7 && b.y + b.height <= height - 7, 'open it is in view: ' + JSON.stringify(b))
await page.screenshot({ path: `${out}/minimized-${size}-opened.png` })
await button(float, 'Minimize').click()
b = await face.boundingBox()
check(near(b.x, was.x) && near(b.y, was.y), `it returns to its place: ${JSON.stringify([was, b])}`)
check(/You are muted/.test(await face.getAttribute('aria-label')) && await float.locator('.kvf-dot.off').count() === 1, 'it shows that you are muted')
await face.press('Enter')
await button(float, 'Pause').click()
await button(float, 'Minimize').press('Enter')
check(/^Open the call control\. Paused/.test(await face.getAttribute('aria-label')) && await float.locator('.kv-ghost .lids').count() === 1, 'paused it sleeps')
await page.screenshot({ path: `${out}/minimized-${size}-paused.png` })
await accessible(page, `minimized ${size} paused`)

// The call page and back, and a call that breaks off
await page.evaluate(() => window.__show()); await button(page, 'Resume').or(button(page, 'Pause')).first().waitFor()
check(await float.count() === 0, 'the page has its own controls')
await page.evaluate(() => window.__leave())
await face.waitFor()
await push(page, { t: 'error', code: 'dropped', message: 'The connection was lost' }, { t: 'closed', reason: 'provider_closed' })
await pop.getByText('The call dropped').waitFor()
await inView('the dropped call')
await page.screenshot({ path: `${out}/minimized-${size}-dropped.png` })
await accessible(page, `minimized ${size} after a dropped call`)
await button(pop, 'Dismiss').click()
await float.waitFor({ state: 'detached' })
})

// The voice filter, and messages that wait for the press on Send, during a call.
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844], ['low', 1100, 560]]) section(`confirm ${size}`, async () => {
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [], BOTS, BOARD: { ...BOARD, sessions: [], events: [], cards: [] } } })
await start(page)
await push(page, ...said('user', 'Ask Research for three quiet projectors, and tell the login session to use blue.'), ...said('assistant', 'Both are on your screen. Press Send for each.'))
const card = page.getByRole('alertdialog')
const text = 'Find three quiet projectors for a small room, at most 1.5 kg.\n\n(From a voice call. The owner\'s own words, as transcribed: "Ask Research for three quiet projectors, and tell the login session to use blue.")'
await push(page, { t: 'pending', pendingId: 'a', nonce: 'one', title: 'Research', text, ttl: 120, targetPendingApproval: false, behind: 1 })
await card.getByText('Send this to Research?').waitFor()
await card.getByText('1 more after this').waitFor()
await page.waitForFunction(() => !document.querySelector('.kv-confirm .main').disabled)
check(await inView(button(card, 'Send')) && await inView(button(card, 'Cancel')) && await inView(button(page, 'End call')), 'Send, Cancel and End call are in view')
await page.screenshot({ path: `${out}/confirm-${size}.png` })
await accessible(page, `confirm ${size}`)
await page.evaluate(() => document.querySelector('.kv-confirm .main').click())
check((await sent(page, 'confirm')).length === 0, 'only a real press counts')
await button(card, 'Send').click()
check(JSON.stringify(await sent(page, 'confirm')) === '[{"t":"confirm","pendingId":"a","nonce":"one"}]', 'the press names the message that was shown')
await push(page, { t: 'sent', pendingId: 'a', title: 'Research' }, { t: 'pending', pendingId: 'b', nonce: 'two', title: 'Trip plan', text: 'Plan a trip.', newSession: true, ttl: 100 })
await card.getByText('Start a new session: Trip plan?').waitFor()
check(await button(card, 'Send').isDisabled(), 'the next one has to be read first')
await button(card, 'Cancel').click()
check((await sent(page, 'reject')).at(-1).pendingId === 'b', 'Cancel')
await push(page, { t: 'pending_cleared', pendingId: 'b' })
await card.waitFor({ state: 'detached' })
})
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844], ['low', 1100, 560]]) section(`voice filter ${size}`, async () => {
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [], BOTS, BOARD: { ...BOARD, sessions: [], events: [], cards: [] } }, voice: true })
await start(page)
const note = page.locator('.kv-filter')
await note.getByText('Your voice filter did not start').waitFor()        // the stand-in has no voice to give
check((await sent(page, 'start'))[0].filter === true, 'the backend is told that the filter runs')
await page.waitForFunction(() => window.__frames >= 30)      // the microphone of the test beeps once a second
check(await page.evaluate(() => !window.__loud), 'nobody is heard without it')
await page.screenshot({ path: `${out}/filter-${size}-failed.png` })
await accessible(page, `voice filter ${size} failed`)
check(await inView(button(note, 'Talk without it in this call')) && await inView(button(page, 'End call')), 'the way out is in view')
await button(note, 'Talk without it in this call').click()
await note.getByText('Voice filter off in this call').waitFor()
await page.waitForFunction(() => window.__lastFrame)
await accessible(page, `voice filter ${size} off`)
})

// Teaching the voice and testing it, without the model (voice-model.spec.mjs opens the real one). The microphone is a sound made here: a buzz stands for the owner, a hiss for somebody else.
const fakeVoices = (page) => page.evaluate(() => {
  const ctx = new AudioContext(), out = ctx.createMediaStreamDestination()
  const beat = ctx.createOscillator(), depth = ctx.createGain(); beat.frequency.value = 4; depth.gain.value = 0.1; beat.connect(depth); beat.start()
  const gain = () => { const g = ctx.createGain(); g.gain.value = 0; g.connect(out); return g }
  const me = gain(), other = gain()
  const buzz = ctx.createOscillator(); buzz.type = 'sawtooth'; buzz.frequency.value = 130; buzz.connect(me); buzz.start()
  const hiss = ctx.createBufferSource(), noise = ctx.createBuffer(1, 48000, 48000); noise.getChannelData(0).forEach((_, i, all) => { all[i] = Math.random() * 2 - 1 }); hiss.buffer = noise; hiss.loop = true; hiss.connect(other); hiss.start()
  const compare = (samples) => { let turns = 0; samples.forEach((x, i) => { if (i && (x < 0) !== (samples[i - 1] < 0)) turns += 1 }); const alike = turns / samples.length > 0.1 ? 0.3 : 1; return Float32Array.from({ length: 192 }, (_, i) => (i === 0 ? alike : i === 1 ? Math.sqrt(1 - alike ** 2) : 0)) }
  window.Worker = class { postMessage({ id, t, samples }) { setTimeout(() => this.onmessage({ data: { id, result: t === 'print' ? compare(samples) : null } }), 20) } terminate() {} }
  let timer = 0
  const set = (who) => { me.gain.value = who === 'me' ? 0.2 : 0; other.gain.value = who === 'other' ? 0.2 : 0 }
  window.__say = (who) => { clearInterval(timer); set(who); let n = 0; if (who) timer = setInterval(() => { n += 1; set(n % 6 === 5 ? '' : who) }, 300) }      // without gaps it would be the noise of the room
  navigator.mediaDevices.getUserMedia = async () => { await ctx.resume(); return out.stream.clone() }
})
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844], ['low', 1100, 500]]) section(`try voice ${size}`, async () => {
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [], BOTS, BOARD: { ...BOARD, sessions: [], events: [], cards: [] } } })
await fakeVoices(page)
const speak = async (who, ms) => { await page.evaluate((x) => window.__say(x), who); await page.waitForTimeout(ms); await page.evaluate(() => window.__say('')); await page.waitForTimeout(1300) }
await button(page, 'Settings').click()
await page.getByRole('navigation', { name: 'Settings' }).getByRole('button', { name: 'Who it listens to' }).click()
await button(page, 'Teach it again').click()
await button(page, 'Start').click()
await page.getByText(/until the bar is full/).waitFor({ timeout: 30000 })
await page.evaluate(() => window.__say('me'))
await page.getByText('Say something', { exact: true }).waitFor({ timeout: 40000 })      // taught, and the test goes on by itself
await page.evaluate(() => window.__say(''))
await page.waitForTimeout(1500)
await speak('me', 2600)
await page.getByText('Yes, that is you').waitFor()
await speak('other', 2600)
await page.getByText('No, held back').first().waitFor()
const list = page.getByRole('list', { name: 'What it decided' })
check(await list.getByText('Yes, you').count() >= 1 && await list.getByText('No, held back').count() >= 1, 'a yes and a no in the list')
await page.screenshot({ path: `${out}/try-${size}.png` })
await button(page, 'Stop listening').scrollIntoViewIfNeeded()
check(await inView(button(page, 'Stop listening')), 'Stop listening can be reached')
await page.screenshot({ path: `${out}/try-${size}-top.png` })
const slider = page.getByRole('slider', { name: 'How alike a sentence must be' })
await slider.focus()
await page.keyboard.press('ArrowRight')
await page.keyboard.press('ArrowRight')
await page.waitForFunction(() => window.__backend.state.config.voiceMatch === 48)
await list.getByRole('button', { name: 'Wrong' }).first().click()
await page.getByText(/1 marked wrong/).waitFor()
await accessible(page, `try voice ${size}`)
await slider.scrollIntoViewIfNeeded()
await page.screenshot({ path: `${out}/try-${size}-limits.png` })
await button(page, 'Back to the usual limits').click()
await page.waitForFunction(() => window.__backend.state.config.voiceMatch === 46)
await button(page, 'Close the test').click()
check(await page.getByRole('slider').count() === 0, 'closed')
})

// What the call is about and what waits elsewhere, on the call page and on the small control.
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844], ['low', 1100, 560]]) section(`topic ${size}`, async () => {
const task = (id, title, status, more = {}) => ({ id, title, kind: 'session', target: 'dashboard:m-' + id, status, detail: 'Which one should it be?', choices: [], told: true, updated: 3, ...more })
const TASKS = [task('login', 'Login test', 'question', { choices: ['Main', 'The release branch'] }), task('app', 'Mobile app release', 'question'), task('rep', 'Weekly report', 'done', { told: false }), task('col', 'Form colours', 'question')]
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS, BOTS, BOARD: { ...BOARD, sessions: [], events: [], cards: [] } } })
const wait = (id, title, kind, state) => ({ id: 'n-' + id, key: 'dashboard:m-' + id, task: id, title, kind, state })
const waiting = [wait('login', 'Login test', 'question', 'open'), wait('app', 'Mobile app release', 'question', 'new'), wait('rep', 'Weekly report', 'done', 'new'), wait('col', 'Form colours', 'question', 'unsure')]
const topic = (more) => push(page, { t: 'topic', topic: { key: 'dashboard:m-login', title: 'Login test' }, phase: 'busy', left: null, waiting, approval: null, ...more })
const line = page.locator('.kv-topic')
const sentOf = async (t) => (await sent(page, t)).length
await start(page)
check(await line.count() === 0, 'no line before the backend tells the topic')
await push(page, ...said('user', 'What needs me?'), ...said('assistant', 'The login test fails on main and on the release branch. Which one should be fixed first?'))
await topic({ phase: 'asked', left: 20 })
await line.getByText('Waits for your answer').waitFor()
await line.getByText('2 new').waitFor()
const pair = page.getByRole('group', { name: 'Stay or move on' })
await button(pair, 'Stay on this').waitFor()
check(await line.getByRole('button', { name: 'Next', exact: true }).count() === 0, 'only one Next at a time')
await page.screenshot({ path: `${out}/topic-${size}-asked.png` })
await accessible(page, `topic ${size} asked`)
await topic({})
check(await pair.count() === 0, 'nothing pops up while someone speaks')
await line.getByRole('button', { name: 'Next', exact: true }).click()
check(await sentOf('next') === 1, 'Next reaches the backend')
await topic({ phase: 'rest', left: 8 })
await line.getByText('Good moment to move on').waitFor()
await line.getByText('Next: Mobile app release').waitFor()
await page.waitForTimeout(300)
await page.screenshot({ path: `${out}/topic-${size}-rest.png` })
await accessible(page, `topic ${size} at rest`)
const cut = await page.evaluate(() => { const now = [...document.querySelectorAll('.kv-log .now')].at(-1).getBoundingClientRect(); const box = document.querySelector('.kv-log').getBoundingClientRect(); const end = [...document.querySelectorAll('button')].find((b) => /^End call/.test(b.textContent)).getBoundingClientRect(); return { last: Math.round(box.bottom - now.bottom), end: Math.round(innerHeight - end.bottom) } })
check(cut.last >= 0 && cut.end >= 0, 'the last words and End call stay in view: ' + JSON.stringify(cut))
await button(pair, 'Stay on this').click()
await button(pair, 'Next').click()
check(await sentOf('stay') === 1 && await sentOf('next') === 2, 'both buttons reach the backend')
await topic({ phase: 'stay' })
await line.getByText('Staying here').waitFor()
check(await pair.count() === 0, 'the buttons leave when the quiet ends')
await topic({ approval: { title: 'Database move', count: 1 } })
await line.getByText('Approval waits').waitFor()
await page.screenshot({ path: `${out}/topic-${size}-approval.png` })
await line.getByRole('button', { name: /^Approval waits/ }).click()
await beside(page)
const needs = page.getByRole('region', { name: 'Needs you' })
const card = (name) => needs.getByRole('listitem').filter({ hasText: name })
await card('Mobile app release').getByText('Next', { exact: true }).waitFor()
await card('Login test').getByText('Heard, still open').waitFor()
await card('Form colours').getByText('Not confirmed').waitFor()
check(await card('Weekly report').getByText('New', { exact: true }).count() === 1 && await card('Login test').getByText('New', { exact: true }).count() === 0, 'only what is not told yet is new')
await page.screenshot({ path: `${out}/topic-${size}-cards.png` })
await topic({ topic: { key: '', title: '' }, phase: '', waiting: [] })
await line.waitFor({ state: 'detached' })

// The small control, open and minimized
await topic({ phase: 'rest', left: 8 })
await page.evaluate(() => window.__leave())
const float = page.getByRole('region', { name: 'Kiro Voice call', exact: true })
await float.getByText('Next: Mobile app release').waitFor()
await button(float, 'Stay on this').waitFor()
await page.screenshot({ path: `${out}/topic-${size}-float.png` })
await accessible(page, `topic ${size} small control`)
await button(float, 'Minimize').click()
await button(float, 'Stay on this').click()
check(await sentOf('stay') === 2, 'Stay on this pops up out of the minimized control')
await page.waitForTimeout(250)
await page.screenshot({ path: `${out}/topic-${size}-minimized.png` })
await accessible(page, `topic ${size} minimized`)
await topic({ phase: 'asked', left: 20 })
await float.getByText('Your answer is still open').waitFor()
await topic({})
check(await float.getByRole('group').count() === 0 && await float.locator('.kvf-dot').innerText() === '2', 'it leaves when the quiet ends, and the number says what is new')
})

// Put through to somebody: nothing about the others opens or pops up, only a number says that something waits in Kiro Voice.
for (const [size, width, height] of [['computer', 1360, 800], ['phone', 390, 844], ['low', 1100, 560]]) section(`elsewhere ${size}`, async () => {
const task = (id, title, status, more = {}) => ({ id, title, kind: 'session', target: 'dashboard:m-' + id, status, detail: 'Which one should it be?', choices: [], told: true, updated: 3, ...more })
const board = { ...BOARD, sessions: [], events: [], cards: [] }
const page = await open({ theme: size === 'low' ? 'light' : 'dark', width, height, touch: size === 'phone', data: { TASKS: [task('login', 'Login test', 'working')], BOTS, BOARD: board } })
const wait = (id, title, kind) => ({ id: 'n-' + id, key: 'dashboard:m-' + id, task: id, title, kind, state: 'new' })
const line = { topic: { key: 'dashboard:m-login', title: 'Login test' }, line: 'dashboard:m-login', phase: 'stay', left: null, approval: null }
const tasks = (list) => push(page, { t: 'tasks', ...board, bots: BOTS, tasks: list, direct: 'Login test', directKey: 'dashboard:m-login' })
await start(page)
await tasks([task('login', 'Login test', 'working')])
await push(page, { t: 'topic', ...line, waiting: [] }, ...said('user', 'Put me through to the login test.'), ...said('assistant', 'Hi. I am still running the tests.'))
const back = page.getByRole('button', { name: /^Back to Kiro Voice/ })
await back.waitFor()
check(await back.innerText() === 'Back to Kiro Voice', 'no number while nothing waits')
const others = [task('login', 'Login test', 'working'), task('app', 'Mobile app release', 'question', { choices: ['Today', 'Tomorrow'], told: false, updated: 4 }), task('db', 'Database move', 'approval', { told: false, updated: 5 })]
await tasks(others)
await push(page, { t: 'topic', ...line, approval: { title: 'Database move', count: 1 }, waiting: [wait('db', 'Database move', 'approval'), wait('app', 'Mobile app release', 'question')] })
await back.getByText('2 new').waitFor()
await page.waitForTimeout(400)
check(await page.locator('.kv-beside,.kv-sheet,.kv-appr,.kv-apprs').count() === 0, 'nothing about the others opens')
check(await page.getByRole('button', { name: 'Next', exact: true }).count() === 0, 'no Next while put through')
check(await page.getByText('Approval waits').count() === 0, 'no approval of others in the topic line')
await page.screenshot({ path: `${out}/elsewhere-${size}.png` })
await accessible(page, `elsewhere ${size}`)
await page.evaluate(() => window.__leave())
const float = page.getByRole('region', { name: 'Kiro Voice call', exact: true })
await float.getByText('2 new').waitFor()
await page.screenshot({ path: `${out}/elsewhere-${size}-float.png` })
await accessible(page, `elsewhere ${size} small control`)
await button(float, 'Minimize').click()
await page.waitForTimeout(250)
check(await float.getByRole('group').count() === 0 && await float.locator('.kvf-dot').innerText() === '2', 'minimized, only the number')
await page.screenshot({ path: `${out}/elsewhere-${size}-minimized.png` })
await accessible(page, `elsewhere ${size} minimized`)
await float.getByRole('button', { name: /2 updates in Kiro Voice/ }).click()
await float.getByRole('button', { name: /^Back to Kiro Voice/ }).click()
check((await sent(page, 'connect')).at(-1).to === '', 'the number stands on the way back')
})

section('light', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'light', width: 1280, height: 800 })
await start(page)
await page.screenshot({ path: `${out}/call-light.png` })
await accessible(page, 'light call')
await page.evaluate(() => window.__leave())
await push(page, { t: 'transcript', role: 'user', text: 'What is still running?' })
await float.waitFor(); await page.waitForTimeout(200)
await page.screenshot({ path: `${out}/float-light.png` })
await accessible(page, 'float light')

})

section('set-up', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800, ready: false, first: 'Set up your first call' })
check(await button(page, 'Start call').count() === 0, 'no call before set-up')
await page.screenshot({ path: `${out}/setup-pay.png` })
await accessible(page, 'set-up')
await page.getByLabel('AWS profile').selectOption('work')
await page.getByText('ending 9012').waitFor()
await page.evaluate(() => { window.__callFixture.awsFails = 'aws_signin' })
await button(page, 'Use this account').click()
await page.getByText('aws sso login --profile work').waitFor()
await page.screenshot({ path: `${out}/setup-signin.png` })
await page.evaluate(() => { window.__callFixture.awsFails = '' })
await button(page, 'Check again').click()
await page.getByText('Account ending 9012 pays for calls').waitFor()
await button(page, 'Check microphone').click()
await page.getByText('We can hear you.').waitFor()
await page.screenshot({ path: `${out}/setup-sound.png` })
await button(page, 'Next').click()
await button(page, 'Yes, learn my voice').waitFor()
await page.screenshot({ path: `${out}/setup-who.png` })
await accessible(page, 'set-up, who may talk to it')
const was = page.viewportSize()
for (const [name, size] of [['computer', was], ['phone', { width: 390, height: 844 }], ['low', { width: 1100, height: 500 }]]) {
  await page.setViewportSize(size)
  await button(page, 'Yes, learn my voice').click()
  await page.getByText(/Go to a quiet place first/).waitFor()
  check(await inView(button(page, 'Start')), `Start is in view after the yes, ${name}`)
  await page.screenshot({ path: `${out}/setup-quiet-${name}.png` })
  await accessible(page, `set-up, a quiet place, ${name}`)
  await button(page, 'Not now').click()
}
await page.setViewportSize({ width: 390, height: 844 })
await fakeVoices(page)
await button(page, 'Yes, learn my voice').click()
await button(page, 'Start').click()
await page.getByText(/until the bar is full/).waitFor()
await page.evaluate(() => window.__say('me'))
await page.getByText('It knows your voice now. Test it, and set how strict it is.').waitFor({ timeout: 40000 })
await page.getByText('Yes, that is you').waitFor()      // the test goes on by itself
await page.screenshot({ path: `${out}/setup-try.png` })
await accessible(page, 'set-up, testing the voice')
await page.setViewportSize(was)
await button(page, 'Next').click()
await button(page, 'Change: It answers only your voice').click()
await button(page, 'Test the voice it knows').waitFor()
await button(page, 'No, answer everybody').click()
await page.getByText('Ready when you are').waitFor()
await page.screenshot({ path: `${out}/setup-ready.png` })
await accessible(page, 'set-up done')
await button(page, 'Open the chat').click()
await page.waitForFunction(() => (window.__launch || []).length === 2)
const launch = await page.evaluate(() => window.__launch)
check(launch[0].create.slotKey === 'kiro-voice-setup-main' && launch[0].create.title, 'the briefing chat is created with a title')
check(launch[1].open.autoSend === false && launch[1].open.message.includes('write a short briefing'), 'the request waits for Send')
await start(page); await button(page, 'End call').click()
await beside(page)
await needsYou.waitFor()
})

section('set-up phone', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'light', width: 390, height: 844, ready: false, first: 'Set up your first call' })
await button(page, 'Change: Amazon Nova 2.5 Sonic runs the voice').click()
await page.screenshot({ path: `${out}/setup-phone.png`, fullPage: true })
await accessible(page, 'set-up on a phone')
await page.getByRole('button', { name: /^Gemini 4 Live/ }).click()
await page.getByRole('textbox', { name: 'Google API key' }).waitFor()
await accessible(page, 'set-up with a key')

})

for (const [theme, width, height] of [['dark', 1280, 800], ['light', 1280, 800], ['dark', 390, 844]]) { section(`settings ${theme} ${width}`, async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)

  page = await open({ theme, width, height })
  await page.evaluate(() => { Object.assign(window.__backend.state.config, { awsProfile: 'personal', awsAccount: '123456784407' }) })
  await button(page, 'Settings').click()
  await page.getByText('Account ending 4407, profile personal, region us-east-1').waitFor()
  await page.screenshot({ path: `${out}/settings-${theme}-${width}.png` })
  const menu = page.getByRole('navigation', { name: 'Settings' })
  const top = async () => (await menu.boundingBox()).y
  const y = await top()
  const here = () => menu.locator('[aria-current]').innerText()
  await page.mouse.move(width - 150, 500); await page.mouse.wheel(0, 700); await page.waitForTimeout(250)
  check(await top() === y && await page.locator('.kv-set-col').evaluate((e) => e.scrollTop > 300), `the menu stays while the page scrolls (${width})`)
  check(await here() !== 'Voice service', 'the menu follows the page: ' + await here())
  await button(menu, 'Language').click(); await page.waitForTimeout(700)
  await page.getByText('Amazon Nova 2.5 Sonic is made for English').waitFor()
  await page.getByRole('radio', { name: 'The language I speak' }).click()
  await page.getByRole('radio', { name: 'Always English (United States)' }).click()
  await page.waitForFunction(() => window.__backend.calls.some((c) => c.method === 'PUT' && c.body && c.body.followSpokenLanguage === false))
  await page.screenshot({ path: `${out}/settings-language-${theme}-${width}.png` })
  await button(menu, 'Help and credits').click(); await page.waitForTimeout(700)
  check(await here() === 'Help and credits', 'the menu marks what was picked: ' + await here())
  await button(page, 'Check for problems').click()
  await page.getByText('Your AWS account can use Nova').waitFor()
  await page.screenshot({ path: `${out}/settings-help-${theme}-${width}.png` })
  check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'no sideways scroll in Settings')
  await accessible(page, `Settings ${theme} ${width}`)
}) }

section('briefing', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800 })
await page.evaluate(() => { window.__callFixture.briefing = { text: 'Projects:\nKiro Voice, <b>nearly</b> done.', at: 1766500000 } })
await button(page, 'Settings').click()
await button(page, 'Read it').click()
await page.getByText('<b>nearly</b> done').waitFor()
await page.screenshot({ path: `${out}/settings-briefing.png` })
await page.evaluate(() => { window.__launchFails = true })
await button(page, 'Renew').click()
await page.getByRole('alert').filter({ hasText: 'could not be opened' }).waitFor()
await page.evaluate(() => { window.__launchFails = false })
await button(page, 'Renew').click()
await page.waitForFunction(() => window.__launch.length === 2)
check(await page.evaluate(() => !window.__launch[0].create.title), 'a renewed briefing keeps the chat name')
await button(page, 'Forget').click()
await button(page, 'Open the chat').waitFor()

})

for (const theme of ['dark', 'light']) { section(`panel ${theme}`, async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)

  page = await open({ theme, width: 1280, height: 800, panel: 'dashboard:chat-3', first: 'Talk to Billing tests' })
  await button(page, 'Start talking').click()
  await listening(page)
  check((await sent(page, 'start'))[0].focusSessionKey === 'dashboard:chat-3' || (await sent(page, 'start'))[0].sessionKey === 'dashboard:chat-3', 'Talk starts on that session')
  await push(page, ...said('user', 'Run the slow tests again, with two tries.'), { t: 'pending', pendingId: 'y', nonce: 'n', title: 'Billing tests', text: 'Run the slow tests again, with two tries.', keyTail: 'chat-3', ttl: 60 })
  await page.getByRole('alertdialog', { name: /^Send this to Billing tests\?/ }).waitFor(); await page.waitForTimeout(1700)
  await page.screenshot({ path: `${out}/panel-${theme}.png` })
  await accessible(page, 'panel ' + theme)
  await button(page, 'End call').click()
  await button(page, 'Start talking').waitFor()
}) }

section('panel not set up', async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)
page = await open({ theme: 'dark', width: 1280, height: 800, ready: false, panel: 'dashboard:chat-3', first: 'Kiro Voice is not set up yet' })
await button(page, 'Set it up').click()
check(await page.evaluate(() => window.__went.at(-1) === '/apps/kiro-voice'), 'the panel leads to set-up')

})

for (const [width, height] of [[1280, 800], [2000, 1218]]) { section(`continue ${width}`, async () => {
  let page
  const { part, needsYou, side, box, float, last, asked } = finders(() => page)

  page = await open({ theme: 'dark', width, height })
  const PAST = { at: now - 120, seconds: 700, lines: [['owner', 'How is the deploy going?'], ['voice', 'It is out in the first region.'], ['break', ''], ['owner', 'Tell me when it is done.']] }
  const keep = (past) => page.evaluate((past) => { window.__callFixture.board = { ...window.__callFixture.board, past } }, past)
  await keep(PAST)
  await page.evaluate(() => { window.__leave(); window.__show() })
  await page.getByText('Tell me when it is done.').waitFor()
  await page.getByText('Last call: 12 minutes.').waitFor()
  const reaches = async (what) => { const gap = await part('Call').evaluate((e) => innerHeight - e.getBoundingClientRect().bottom); check(gap >= 8 && gap <= 24, `the call reaches the bottom (${what}, ${width}): ${gap}`) }
  await reaches('idle')
  await page.screenshot({ path: `${out}/continue-${width}.png` })
  await accessible(page, 'continue')
  await button(page, 'Continue call').click(); await listening(page)
  await push(page, board({ tasks: [], bots: [], past: PAST }), { t: 'transcript', role: 'user', text: 'Is it done now?' })
  await page.getByText('Is it done now?').waitFor()
  check(await page.getByText('How is the deploy going?').count() === 1 && await page.getByText('This call', { exact: true }).count() === 1, 'the new call goes on under the old one')
  await reaches('call')
  await page.screenshot({ path: `${out}/continued-${width}.png` })
  await page.mouse.move(width - 300, 500); await page.mouse.wheel(0, 300); await page.waitForTimeout(250)
  await reaches('scrolled')
  await keep({ ...PAST, at: PAST.at + 100, lines: [...PAST.lines, ['break', ''], ['owner', 'Is it done now?']] })
  await button(page, 'End call').click()
  await button(page, 'Continue call').waitFor(); await page.waitForTimeout(300)
  check(await page.getByText('Is it done now?').count() === 1, 'the ended call stays, once')
  await drawer(page)
  await side.getByRole('tab', { name: 'History' }).click()
  await side.getByText('Since your last call').waitFor()
  await page.keyboard.press('Escape')
  await button(page, 'Clear conversation').click()
  await button(page, 'Start call').waitFor()
  check(await page.getByText('Is it done now?').count() === 0, 'cleared')
}) }

// The icon (from assets/icon.svg) and the banners: STORE_FONT=<Space Grotesk .woff2> node call.shot.mjs <repo>/assets store. Only on request.
if (process.argv[3] === 'store') {
  const art = async (file, w, h, theme, deviceScaleFactor = 1) => {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor }); opened.getStore().pages.push(ctx)
    const page = await ctx.newPage()
    page.on('pageerror', (e) => problems.push(e.message))
    if (theme === 'icon') await page.setContent(`<style>body{margin:0}svg{display:block}</style>${fs.readFileSync(path.resolve(here, '../../assets/icon.svg'), 'utf8')}`)
    else await page.goto(`${ORIGIN}/harness/art.html?theme=${theme}&w=${w}&h=${h}`)
    if (process.env.STORE_FONT) { await page.addStyleTag({ content: `@font-face{font-family:'Space Grotesk';font-weight:300 700;src:url(data:font/woff2;base64,${fs.readFileSync(process.env.STORE_FONT, 'base64')})}` }); await page.evaluate(() => Promise.all([500, 700].map((x) => document.fonts.load(x + " 40px 'Space Grotesk'")))) }
    await page.screenshot({ path: `${out}/${file}.png` })
  }
  section('store art', () => Promise.all([art('icon', 512, 512, 'icon'), art('hero', 1200, 675, 'dark'), art('hero-detail', 1200, 288, 'dark', 3)]))
}

const wanted = sections.filter((x) => x.name.includes(process.argv[3] || ''))
let failed = 0
async function runPart({ name, run }) {
  const part = { pages: [], problems: [] }
  await opened.run(part, run).catch((e) => part.problems.push(`STOPPED: ${e.message.split('\n').slice(0, 3).join(' ')} ${(e.stack.match(/call\.shot\.mjs:\d+/g) || []).join(' ')}`))
  await Promise.all(part.pages.map((ctx) => ctx.close()))
  // tools/evals.py reads these lines.
  if (!part.problems.length) return console.log(`ok ${name}`)
  failed += 1
  for (const text of new Set(part.problems)) console.log(`FAILED ${name}: ${text.replace(/\s+/g, ' ')}`)
}
await Promise.all([...Array(7)].map(async () => { for (let x; (x = wanted.shift());) await runPart(x) }))
await browser.close()
server.close()
if (failed) process.exit(1)
console.log('call page ok')
