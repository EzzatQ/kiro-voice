// The settings of the app, asked for once and kept until something changed them.
import { apiBase } from './link.mjs?v=0.1.0+dev.20261229.19'

let asked = null
let known = null

export function loadSettings(api, force = false) {
  if (asked && !force) return asked
  const mine = asked = Promise.resolve().then(() => api.get(`${apiBase}/settings`)).then(
    (s) => { if (asked === mine) known = s; return s },
    (e) => { if (asked === mine) asked = null; throw e })
  return mine
}
export function invalidateSettings() { asked = null }

// The last ones that came, for what cannot wait
export const config = () => (known && known.config) || {}

export function isReady(settings, provider) {
  if (!settings) return false
  const chosen = settings.config && settings.config.provider
  const which = provider || chosen
  if (which === 'test') return true
  if (which === chosen && settings.ready !== undefined) return !!settings.ready
  const key = settings.keys && settings.keys[which]
  return !!(key && key.set)
}
