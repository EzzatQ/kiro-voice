// Loads the voice model, once for each page, and asks it for voice prints.
//
// Kiro Crew gives out an app's files only with certain endings and up to 8 MiB, so the model and its runtime come as
// compressed text in parts. A worker loaded straight from an app's folder may do nothing there; one that the page makes
// itself has the rights of the page.
export const MODEL = 'campplus-zh-en-1'     // another model makes other prints: then the voice is taught anew
const FILES = { model: ['model-1', 'model-2'], runtime: ['runtime-1'] }
const STORE = 'kiro-voice-'
const OPEN_MS = 90000
const worker = new URL('./voice-worker.mjs?v=0.1.0+dev.20261229.28', import.meta.url).href

const storage = async () => {
  try {
    const { caches } = globalThis
    for (const name of await caches.keys()) if (name.startsWith(STORE) && name !== STORE + MODEL) await caches.delete(name)
    return await caches.open(STORE + MODEL)
  } catch (_) { return null }     // a private window: then it is loaded each time
}

async function part(store, name) {
  const url = new URL(`./voice/${name}.json`, import.meta.url).href
  const kept = store && await store.match(url).catch(() => null)
  if (kept) return kept.json()
  const got = await fetch(url)
  if (!got.ok) throw new Error(`The voice model could not be loaded (${got.status}).`)
  if (store) await store.put(url, got.clone()).catch(() => { /* no room: it goes on without */ })
  return got.json()
}

const bytes = (text) => (Uint8Array.fromBase64 ? Uint8Array.fromBase64(text) : Uint8Array.from(atob(text), (c) => c.charCodeAt(0)))
async function file(parts) {
  const packed = new Blob([bytes(parts.map((p) => p.data).join(''))])
  const data = new Uint8Array(await new Response(packed.stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer())
  if (data.length !== parts[0].bytes) throw new Error('The voice model is damaged.')
  return data
}

let opened = null
// Gives `print(samples)`. `onProgress` hears how much is there, from 0 to 1.
export function openModel(onProgress = () => {}) {
  if (!opened) { opened = make(onProgress); opened.catch(() => { opened = null }) }
  return opened
}

async function make(onProgress) {
  const store = await storage()
  const names = Object.values(FILES).flat()
  let there = 0
  const parts = Object.fromEntries(await Promise.all(names.map(async (name) => { const p = await part(store, name); onProgress(++there / (names.length + 1)); return [name, p] })))
  let data
  try { data = await Promise.all(Object.values(FILES).map((list) => file(list.map((name) => parts[name])))) } catch (e) { try { await caches.delete(STORE + MODEL) } catch (_) { /* none */ } throw e }
  const [model, runtime] = data
  const address = URL.createObjectURL(new Blob([`import ${JSON.stringify(worker)}`], { type: 'text/javascript' }))
  const w = new Worker(address, { type: 'module' })
  const waiting = new Map()
  let count = 0
  let broken = null
  const fail = (e) => { broken = e; opened = null; w.terminate(); waiting.forEach(({ no }) => no(e)); waiting.clear() }
  w.onerror = (e) => { if (e.preventDefault) e.preventDefault(); fail(new Error(`The voice model stopped${e.message ? `: ${e.message}` : '.'}`)) }
  w.onmessage = ({ data: { id, result, error } }) => {
    const one = waiting.get(id)
    waiting.delete(id)
    if (one) { if (error) one.no(new Error(error)); else one.yes(result) }
  }
  const ask = (message, give = []) => new Promise((yes, no) => {
    if (broken) { no(broken); return }
    const id = ++count
    waiting.set(id, { yes, no })
    w.postMessage({ id, ...message }, give)
  })
  const late = setTimeout(() => fail(new Error('The voice model did not start in time.')), OPEN_MS)
  try { await ask({ t: 'open', model, runtime }, [model.buffer, runtime.buffer]) } catch (e) { fail(e); throw e } finally { clearTimeout(late); URL.revokeObjectURL(address) }
  onProgress(1)
  return (samples) => ask({ t: 'print', samples })
}
