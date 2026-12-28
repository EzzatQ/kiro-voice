// Runs in the page, before everything else: what a person sees there, as numbers. window.__see
(() => {
  // -- colours ----------------------------------------------------------------------------------------------------
  const pen = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true })
  const parsed = new Map()
  const over = (top, under) => under.map((x, i) => top[3] * top[i] + (1 - top[3]) * x)
  const mix = (a, b, share) => a.map((x, i) => x * share + b[i] * (1 - share))
  // Any CSS colour, read by the browser: painted over black and over white, the difference is its transparency.
  function rgba(color) {
    if (!parsed.has(color)) {
      if (!CSS.supports('color', color)) throw new Error(`Not a colour: ${color}`)
      const on = (paper) => { pen.fillStyle = paper; pen.fillRect(0, 0, 1, 1); pen.fillStyle = color; pen.fillRect(0, 0, 1, 1); return [...pen.getImageData(0, 0, 1, 1).data].slice(0, 3) }
      const [black, white] = [on('#000'), on('#fff')]
      const alpha = 1 - (white.reduce((s, x) => s + x, 0) - black.reduce((s, x) => s + x, 0)) / 765
      parsed.set(color, [...black.map((x) => (alpha ? Math.min(255, x / alpha) : 0)), alpha])
    }
    return parsed.get(color)
  }
  const light = (c) => { const [r, g, b] = c.map((x) => { const v = x / 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
  const ratio = (a, b) => { const [x, y] = [light(a), light(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05) }
  const hex = (c) => '#' + c.map((x) => Math.round(x).toString(16).padStart(2, '0')).join('')

  const chainOf = (el) => { const list = []; for (let e = el; e; e = e.parentElement) list.unshift(e); return list }
  // A drawing filled with a gradient from top to bottom: its colour at the height `y`.
  function gradientAt(el, id, y) {
    const box = el.getBoundingClientRect()
    const at = (y - box.top) / box.height
    const stops = [...document.getElementById(id).querySelectorAll('stop')].map((e) => [e.offset.baseVal, rgba(getComputedStyle(e).stopColor)])
    const next = stops.findIndex(([offset]) => offset >= at)
    if (next <= 0) return stops.at(next)[1]
    const [[from, a], [to, b]] = [stops[next - 1], stops[next]]
    return mix(b, a, (at - from) / (to - from))
  }
  const paintOf = (el, y) => {
    const s = getComputedStyle(el)
    if (!(el instanceof SVGGeometryElement)) return rgba(s.backgroundColor)
    const gradient = /^url\("#(.+?)"\)/.exec(s.fill)
    return gradient ? gradientAt(el, gradient[1], y) : rgba(s.fill === 'none' ? 'transparent' : s.fill)
  }
  const opacityOf = (el) => Number(getComputedStyle(el).opacity)

  // What is painted at a point under `el`: its parents, and what lies between them without being one (the wave of the band).
  // With `ink` the colour of the text itself, dimmed like the box it is in.
  function painted(el, x, y, ink) {
    const chain = chainOf(el)
    const between = new Map(chain.map((e) => [e, []]))
    const stack = document.elementsFromPoint(x, y)
    const at = stack.indexOf(el)
    if (at >= 0) {
      for (const e of stack.slice(at + 1).reverse()) {
        if (chain.includes(e)) continue
        let share = 1
        let up = e
        for (; !chain.includes(up); up = up.parentElement) share *= opacityOf(up)
        const [r, g, b, a] = paintOf(e, y)
        between.get(up).push([r, g, b, a * share])
      }
    }
    const paint = (i, under) => {
      if (i === chain.length) return ink ? over(ink, under) : under
      let inner = over(paintOf(chain[i], y), under)
      for (const layer of between.get(chain[i])) inner = over(layer, inner)
      return mix(paint(i + 1, inner), under, opacityOf(chain[i]))
    }
    return paint(0, [255, 255, 255])
  }

  // -- what is there ------------------------------------------------------------------------------------------------
  const page = () => document.querySelector('.kv')
  const name = (el) => (el.getAttribute('aria-label') || (el.labels && el.labels[0] && el.labels[0].textContent) || el.textContent || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 50)
  const tell = (el) => `${el.tagName.toLowerCase()}${typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).join('.') : ''}${name(el) ? ` "${name(el)}"` : ''}`
  const visible = (el) => { const r = el.getBoundingClientRect(); return el.checkVisibility({ visibilityProperty: true }) && r.width > 1 && r.height > 1 }
  const CONTROLS = 'button,a[href],input,select,textarea,summary,[role=button],[role=tab],[role=switch],[contenteditable=true]'
  const controls = () => [...page().querySelectorAll(CONTROLS)].filter((el) => visible(el) && el.type !== 'hidden')
  const FIELD = 'input:not([type=radio],[type=checkbox],[type=file]),textarea'

  function texts() {
    const found = new Map()
    const walk = document.createTreeWalker(page(), NodeFilter.SHOW_TEXT)
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const el = t.parentElement
      if (!t.data.trim() || found.has(el) || el.closest('style,script,option,svg') || !visible(el)) continue
      const range = document.createRange()
      range.selectNodeContents(t)
      found.set(el, range)
    }
    for (const el of page().querySelectorAll(FIELD + ',select')) if (visible(el)) found.set(el, null)
    return found
  }

  // The text of an element against what is painted behind it, both as they reach the eye.
  function contrastOf(el, range = null) {
    el.scrollIntoView({ block: 'center', inline: 'nearest' })
    const r = (range || el).getBoundingClientRect()
    const x = (Math.max(r.left, 0) + Math.min(r.right, innerWidth)) / 2
    const y = (Math.max(r.top, 0) + Math.min(r.bottom, innerHeight)) / 2
    const hint = !range && el.matches(FIELD) && !el.value ? '::placeholder' : null
    const style = getComputedStyle(el, hint)
    const [red, green, blue, alpha] = rgba(style.color)
    const under = painted(el, x, y)
    const text = painted(el, x, y, [red, green, blue, alpha * (hint ? Number(style.opacity) : 1)])
    return { ratio: ratio(text, under), text: hex(text), under: hex(under), hint }
  }

  // -> what is hard to read, one line for each look. `state` only names it; `mine` limits it to the texts of controls.
  function unreadable(state, mine = false, inside = '.kv', least = 4.5) {
    const bad = new Map()
    for (const [el, range] of texts()) {
      if (!el.closest(inside) || (mine && !el.closest(CONTROLS + ',label')) || (!range && el.matches(FIELD) && !el.value && !el.placeholder)) continue
      const { ratio: got, text, under, hint } = contrastOf(el, range)
      if (got >= least - 0.01) continue
      const look = [state, el.tagName, el.className, hint, text, under].join()
      if (bad.has(look)) bad.get(look).more++
      else bad.set(look, { more: 0, line: `${state}: ${tell(el)}${hint || ''} ${got.toFixed(2)}:1 (${text} on ${under})` })
    }
    return [...bad.values()].map(({ line, more }) => line + (more ? `, and ${more} more like it` : ''))
  }

  // -- the sides ----------------------------------------------------------------------------------------------------
  const scrollsX = (el) => /auto|scroll/.test(getComputedStyle(el).overflowX)
  function sideways() {
    const bad = []
    for (const [what, el] of [['the document', document.documentElement], ['the page', page()], ['the box of the page', page().parentElement]]) if (el.scrollWidth > el.clientWidth) bad.push(`${what} is ${el.scrollWidth - el.clientWidth}px too wide`)
    const edge = page().getBoundingClientRect()
    for (const el of page().querySelectorAll('*')) {
      if (el.closest('svg') && el.tagName !== 'svg' || !visible(el)) continue
      const r = el.getBoundingClientRect()
      if (r.left >= edge.left - 0.5 && r.right <= edge.right + 0.5) continue
      let free = false
      for (let p = el.parentElement; p && p !== page(); p = p.parentElement) if (scrollsX(p) && p.scrollWidth > p.clientWidth) free = true
      if (!free) bad.push(`${tell(el)} crosses the edge: ${Math.round(r.left - edge.left)} to ${Math.round(r.right - edge.left)} of ${Math.round(edge.width)}`)
    }
    return bad
  }

  // Boxes that scroll, and neither take the focus nor hold anything that does.
  function stuck() {
    return [...page().querySelectorAll('*'), page()].filter((el) => {
      const s = getComputedStyle(el)
      const scrolls = (/auto|scroll/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 1) || (/auto|scroll/.test(s.overflowX) && el.scrollWidth > el.clientWidth + 1)
      if (!scrolls || !visible(el) || el.matches('textarea,select') || el.tabIndex >= 0) return false
      return ![...el.querySelectorAll(CONTROLS + ',[tabindex="0"]')].some((x) => x.tabIndex >= 0 && !x.disabled && visible(x))
    }).map(tell)
  }

  // -- the keyboard ---------------------------------------------------------------------------------------------------
  // What Tab must reach. Of a group with one tab stop (radio, tabs) only the chosen one.
  let numbers = new WeakMap()
  let count = 0
  const id = (el) => { if (!numbers.has(el)) numbers.set(el, ++count); return numbers.get(el) }
  function stops() {
    return controls().filter((el) => !el.disabled && !(el.type === 'radio' && !el.checked && document.querySelector(`input[name="${CSS.escape(el.name)}"]:checked`)) && !(el.matches('[role=tab]') && el.getAttribute('aria-selected') !== 'true'))
      .map((el) => ({ id: id(el), what: tell(el) }))
  }

  const clips = (el) => { const list = []; for (let p = el.parentElement; p; p = p.parentElement) if (getComputedStyle(p).overflow !== 'visible') list.push(p.getBoundingClientRect()); return [...list, { left: 0, top: 0, right: innerWidth, bottom: innerHeight }] }
  let resting = new WeakMap()
  const rest = () => { resting = new WeakMap([...page().querySelectorAll('*')].map((el) => [el, getComputedStyle(el).boxShadow])) }
  // What has the focus, and what is wrong with its ring ('' = nothing).
  function focused() {
    const el = document.activeElement
    if (!el || el === document.body || !page().contains(el)) return null
    return { id: id(el), what: tell(el), wrong: ringOf(el) }
  }
  function ringOf(el) {
    const near = [el, el.nextElementSibling, ...el.querySelectorAll('*'), el.parentElement, el.parentElement && el.parentElement.parentElement].filter((x) => x && x !== page())
    const ring = near.find((x) => { const s = getComputedStyle(x); return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 1 })
    if (!ring) return near.some((x) => getComputedStyle(x).boxShadow !== 'none' && getComputedStyle(x).boxShadow !== resting.get(x)) ? '' : 'no focus ring'
    const s = getComputedStyle(ring)
    const r = ring.getBoundingClientRect()
    const out = parseFloat(s.outlineOffset) + parseFloat(s.outlineWidth) / 2
    const [cx, cy] = [(r.left + r.right) / 2, (r.top + r.bottom) / 2]
    const sides = [[r.left - out, cy], [r.right + out, cy], [cx, r.top - out], [cx, r.bottom + out]]
    const seen = sides.filter(([x, y]) => clips(ring).every((c) => x >= c.left && x <= c.right && y >= c.top && y <= c.bottom))
    if (seen.length < 2) return `focus ring cut off: ${seen.length} of 4 sides to be seen`
    const behind = out < 0 ? ring : ring.parentElement
    let least = Infinity
    for (const [x, y] of seen) { const under = painted(behind, x, y); least = Math.min(least, ratio(over(rgba(s.outlineColor), under), under)) }
    return least < 3 ? `focus ring ${least.toFixed(2)}:1` : ''
  }

  window.__see = { contrastOf, unreadable, sideways, stuck, stops, focused, rest, ratio, rgba, painted, controls: CONTROLS }
})()
