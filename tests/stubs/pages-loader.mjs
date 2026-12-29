// For the tests of the pages: react becomes react-tree.mjs; the dashboard and the call engine become pages-host.mjs.
const tree = new URL('./react-tree.mjs', import.meta.url).href
const host = new URL('./pages-host.mjs', import.meta.url).href
const ENGINE = /^\.\/(store|link|devices|call-audio|chimes|report|build|float|voice-model)\.mjs(\?|$)/
export function resolve(name, context, next) {
  if (name === 'react') return { url: tree, shortCircuit: true }
  if (name === '@kirocrew/app-sdk' || name === '@tanstack/react-query' || (ENGINE.test(name) && /\/ui\/dist\//.test(context.parentURL || ''))) return { url: host, shortCircuit: true }
  return next(name, context)
}
