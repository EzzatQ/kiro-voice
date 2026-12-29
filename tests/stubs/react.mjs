// Just enough of React to load a module and call a component once: effects do not run, state keeps its first value.
export const Fragment = Symbol('Fragment')
export const createElement = (type, props, ...children) => ({ type, props: { ...props, ...(children.length ? { children: children.length === 1 ? children[0] : children } : {}) } })
export const useState = (first) => [typeof first === 'function' ? first() : first, () => {}]
export const useRef = (current = null) => ({ current })
export const useMemo = (make) => make()
export const useCallback = (fn) => fn
export const memo = (part) => part
export const useEffect = () => {}
export const useLayoutEffect = useEffect
export const useId = () => 'id'
export const useSyncExternalStore = (_subscribe, get) => get()
export default { Fragment, createElement, useState, useRef, useMemo, useCallback, memo, useEffect, useLayoutEffect, useId, useSyncExternalStore }
