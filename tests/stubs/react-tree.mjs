// A small stand-in for react: it renders function components with state and effects into a tree the tests can read.
const TEXT = Symbol('text')
const Fragment = Symbol('fragment')
let now = null // the component being rendered
let app = null

export const createElement = (type, props, ...children) => ({ type, key: props && props.key !== undefined ? props.key : null, props: { ...props, children: children.length > 1 ? children : children[0] } })
const cell = (make) => { const c = now; const i = c.at++; if (i >= c.cells.length) c.cells.push(make()); return c.cells[i] }
const differ = (a, b) => !a || !b || a.length !== b.length || a.some((x, i) => !Object.is(x, b[i]))
export function useState(first) {
  const root = app
  const s = cell(() => { const x = { value: typeof first === 'function' ? first() : first }; x.set = (v) => { const next = typeof v === 'function' ? v(x.value) : v; if (!Object.is(next, x.value)) { x.value = next; root.dirty() } }; return x })
  return [s.value, s.set]
}
export const useRef = (value = null) => cell(() => ({ current: value }))
export const useMemo = (fn, deps) => { const c = cell(() => ({})); if (differ(c.deps, deps)) { c.value = fn(); c.deps = deps } return c.value }
export const useCallback = (fn, deps) => useMemo(() => fn, deps)
export const memo = (part) => part
let ids = 0
export const useId = () => cell(() => ({ id: `:r${++ids}:` })).id
export function useEffect(fn, deps) { const c = cell(() => ({ effect: true })); if (differ(c.deps, deps)) { c.deps = deps; app.jobs.push(() => { if (c.end) c.end(); c.end = fn() || null }) } }
export const useLayoutEffect = useEffect
export function useSyncExternalStore(subscribe, get) { const root = app; useEffect(() => subscribe(() => root.dirty()), [subscribe]); return get() }

const flat = (x, out = []) => { if (Array.isArray(x)) x.forEach((y) => flat(y, out)); else if (x !== null && x !== undefined && typeof x !== 'boolean') out.push(x); return out }

// `node(type, props)` gives the object a ref receives.
export function render(element, node = () => null) {
  const kept = new Map()
  const nodes = new Map()
  const root = { jobs: [], tree: null, queued: false }
  const visit = (el, path, used) => {
    if (typeof el !== 'object') return { type: TEXT, text: String(el), children: [] }
    if (typeof el.type === 'function') {
      const at = `${path}/${el.type.name}`
      used.add(at)
      if (!kept.has(at)) kept.set(at, { cells: [] })
      const c = kept.get(at)
      c.at = 0
      now = c
      const out = el.type(el.props)
      return { type: Fragment, children: many(out, at, used) }
    }
    const at = `${path}/${String(el.type)}`
    if (el.props.ref) { used.add(at); if (!nodes.has(at)) nodes.set(at, node(el.type, el.props)); el.props.ref.current = nodes.get(at) }
    return { type: el.type, props: el.props, node: nodes.get(at), children: many(el.props.children, at, used) }
  }
  const many = (x, path, used) => flat(x).map((el, i) => visit(el, `${path}.${el && el.key !== null && el.key !== undefined ? 'k' + el.key : i}`, used))
  const paint = () => {
    root.queued = false
    for (let n = 0; ; n++) {
      if (n > 50) throw new Error('It renders without end')
      root.again = false
      const before = app
      app = root
      const used = new Set()
      root.tree = { type: Fragment, children: many(element, '', used) }
      for (const [at, c] of kept) if (!used.has(at)) { c.cells.forEach((x) => x.end && x.end()); kept.delete(at) }
      for (const job of root.jobs.splice(0)) job()
      app = before
      if (!root.again) return
    }
  }
  root.dirty = () => { if (root.gone) return; root.again = true; if (!root.queued) { root.queued = true; queueMicrotask(() => { if (!root.gone && root.again) paint(); root.queued = false }) } }
  paint()
  const walk = function* (n) { yield n; for (const c of n.children) yield* walk(c) }
  const ui = {
    all: (test) => [...walk(root.tree)].filter((n) => typeof n.type === 'string' && (typeof test === 'string' ? n.type === test : test(n))),
    get: (test) => { const [first] = ui.all(test); if (!first) throw new Error('Not on the page. There is: ' + ui.text()); return first },
    role: (role) => ui.all((n) => n.props.role === role),
    button: (name) => ui.get((n) => n.type === 'button' && nameOf(n) === name),
    has: (name) => ui.all((n) => n.type === 'button' && nameOf(n) === name).length > 0,
    // The control a label or a group belongs to.
    field: (label) => { const l = ui.get((n) => n.type === 'label' && n.props.htmlFor && text(n) === label); return ui.get((n) => n.props.id === l.props.htmlFor) },
    text: () => text(root.tree),
    show: (el) => { element = el; paint() },
    unmount: () => { root.gone = true; kept.forEach((c) => c.cells.forEach((x) => x.end && x.end())) },
  }
  return ui
}
export const text = (n) => (n.type === TEXT ? n.text : n.type === 'style' ? '' : n.children.map(text).join(''))
export const nameOf = (n) => n.props['aria-label'] || text(n).trim()
export const settle = async (turns = 30) => { for (let i = 0; i < turns; i++) await Promise.resolve() }

export { Fragment }
export default { createElement, useState, useRef, useMemo, useCallback, useId, useEffect, useLayoutEffect, useSyncExternalStore, Fragment }
