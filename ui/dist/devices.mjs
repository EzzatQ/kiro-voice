// The microphones and speakers of this browser. Nothing here throws: a browser that hides them just has none.
const media = () => { try { return globalThis.navigator.mediaDevices } catch (_) { return undefined } }

async function list(md, kind) {
  try { return (await md.enumerateDevices()).filter((d) => d.kind === kind && d.deviceId && d.deviceId !== 'default') } catch (_) { return [] }
}
const named = (devices, word) => devices.map((d, i) => ({ id: d.deviceId, label: d.label || `${word} ${i + 1}` }))

export async function listOutputs(md = media()) {
  const found = await list(md, 'audiooutput')
  return { supported: !!(md && typeof md.enumerateDevices === 'function'), labelled: found.some((d) => !!d.label), devices: named(found, 'Speaker') }
}

export async function listInputs(md = media()) { return named(await list(md, 'audioinput'), 'Microphone') }

// Browsers give the names only after the microphone was allowed once.
export async function revealLabels(md = media()) {
  try { (await md.getUserMedia({ audio: true })).getTracks().forEach((t) => t.stop()) } catch (_) { /* refused: they stay without names */ }
  return listOutputs(md)
}

export async function useOutput(ctx, id) {
  if (!ctx || typeof ctx.setSinkId !== 'function') return id ? 'unsupported' : 'default'
  if (!id && !ctx.sinkId) return 'default'
  try { await ctx.setSinkId(id || ''); return id ? 'applied' : 'default' } catch (_) { /* gone, or not allowed */ }
  try { await ctx.setSinkId('') } catch (_) { /* it never left the system's */ }
  return id ? 'fallback' : 'default'
}

export const isPresent = (id, devices) => !id || (devices || []).some((d) => d.id === id)
