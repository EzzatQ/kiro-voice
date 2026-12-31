// The Voice tab in the side panel of a chat: opens it when Talk is pressed, and knows whether it is in sight.
// Kiro Crew has no call for apps to open their tab. So this presses the dashboard's own controls, found by the marks
// they carry for its tests and guides. Where one is missing it gives up, and the small control shows the call instead.
export const TAB = 'app:kiro-voice:voice'
const LABEL = 'Kiro Voice' // `menuLabel` in app.json, which the dashboard shows as it is in every language
const PANEL = '[data-testid=side-panel-root]'
const COMING = '[data-testid=side-panel-loading]' // it is open and still loads
const ADD = '[data-ui-location="chat.side-panel.add"]'
const TOGGLE = 'toggle-activity-panel' // the event of the dashboard's own shortcut for the side panel
const STEP_MS = 40
const GIVE_UP_MS = 3000
const MENU_GONE_MS = 300

const bare = (key) => String(key || '').replace(/^dashboard:/, '')
const listeners = new Set()
const seen = new Map() // a tab that is in sight → the session it belongs to
let opening = null // the session whose tab is on its way

export const subscribe = (fn) => { listeners.add(fn); return () => listeners.delete(fn) }
const tell = () => [...listeners].forEach((fn) => fn())
export const inSight = (key) => [...seen.values()].includes(bare(key))
// While the tab is on its way, the small control does not flash up for a moment.
export const shown = (key) => inSight(key) || (!!opening && opening.key === bare(key))

function setSeen(el, key, on) {
  if (on === seen.has(el)) return
  if (on) seen.set(el, bare(key)); else seen.delete(el)
  tell()
}

// Watches one tab: the dashboard hides a tab without taking it off the page. Returns what ends that.
export function watchTab(el, key) {
  if (!el || typeof IntersectionObserver === 'undefined') return () => {}
  const eye = new IntersectionObserver((list) => setSeen(el, key, list[list.length - 1].isIntersecting))
  eye.observe(el)
  return () => { eye.disconnect(); setSeen(el, key, false) }
}

const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.left < innerWidth && r.right > 0 && r.top < innerHeight && getComputedStyle(el).visibility !== 'hidden' }
const find = (what, within = document) => [...within.querySelectorAll(what)].find(visible)
// In a split view the side panel belongs to one of the chats, and the tab of another would be about the wrong one.
const isOf = (key) => { const sid = new URLSearchParams(location.search).get('sid'); return !sid || bare(sid) === bare(key) }

// The menu gives the focus back to its button, where Space would open it again. In the tab, Space is there to talk.
function leaveMenu() {
  const at = document.activeElement
  if (at && at.matches(ADD)) { const [el] = seen.keys(); if (el) el.focus({ preventScroll: true }) }
}

// Settles with whether the tab of this session is in sight. Each control is pressed once at most: what the person does meanwhile wins.
export function openVoiceTab(key) {
  if (inSight(key)) return Promise.resolve(true)
  if (opening && opening.key === bare(key)) return opening.done
  if (!isOf(key)) return Promise.resolve(false)
  const mine = { key: bare(key) }
  const pressed = new Set()
  const once = (name, press) => { if (!pressed.has(name)) { pressed.add(name); press() } }
  const until = Date.now() + GIVE_UP_MS
  let open = false // the panel was there: if it goes, the person closed it, and it stays closed
  const step = () => {
    const panel = find(PANEL)
    if (!panel) {
      if (open) throw new Error('closed')
      if (!find(COMING)) once('panel', () => window.dispatchEvent(new Event(TOGGLE)))
      return
    }
    open = true
    const chip = panel.querySelector(`[data-tab-chip-id="${TAB}"]`)
    if (chip) { if (chip.getAttribute('aria-selected') !== 'true') once('chip', () => chip.click()); return }
    const item = [...document.querySelectorAll('[role=menuitem]')].find((x) => x.textContent.trim() === LABEL)
    if (item) { once('item', () => item.click()); return }
    const add = find(ADD, panel)
    if (add) once('menu', () => add.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', code: 'ArrowDown', bubbles: true, cancelable: true })))
  }
  mine.done = new Promise((done) => {
    const end = (ok) => {
      if (!ok && pressed.has('menu') && !pressed.has('item')) { const menu = document.querySelector('[role=menu]'); if (menu) menu.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true })) }
      if (opening === mine) opening = null
      tell()
      if (ok && pressed.has('menu')) { leaveMenu(); setTimeout(leaveMenu, MENU_GONE_MS) }
      done(ok)
    }
    const look = () => {
      if (inSight(key)) { end(true); return }
      if (Date.now() > until || !isOf(key)) { end(false); return }
      try { step() } catch (_) { end(false); return }
      setTimeout(look, STEP_MS)
    }
    opening = mine
    tell()
    look()
  })
  return mine.done
}
