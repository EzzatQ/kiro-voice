// Stand-ins for the host's modules. Import this first, then load the module under test with `await import(...)`.
// The suffix `?v=dev` needs no help: Node takes it as part of a file's URL.
import { register } from 'node:module'

const stub = (name) => new URL(name, import.meta.url).href
const map = { react: stub('./react.mjs'), '@kirocrew/app-sdk': stub('./app-sdk.mjs'), '@tanstack/react-query': stub('./react-query.mjs') }
const hooks = `const map = ${JSON.stringify(map)}
export const resolve = (name, context, next) => (map[name] ? { url: map[name], shortCircuit: true } : next(name, context))`
register('data:text/javascript,' + encodeURIComponent(hooks))
