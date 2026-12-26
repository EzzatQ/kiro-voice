import test from 'node:test'
import assert from 'node:assert/strict'
import { isPresent, listInputs, listOutputs, revealLabels, useOutput } from '../ui/dist/devices.mjs?v=dev'

const dev = (kind, deviceId, label = '') => ({ kind, deviceId, label })
const md = (list) => ({ enumerateDevices: async () => list })
const all = [dev('audiooutput', 'default', 'Default'), dev('audiooutput', 'a', 'Desk'), dev('audiooutput', 'b'), dev('audiooutput', ''), dev('audioinput', 'm'), dev('audioinput', 'default')]

test('lists real devices and numbers those without a name', async () => {
  assert.deepEqual(await listOutputs(md(all)), { supported: true, labelled: true, devices: [{ id: 'a', label: 'Desk' }, { id: 'b', label: 'Speaker 2' }] })
  assert.deepEqual(await listInputs(md(all)), [{ id: 'm', label: 'Microphone 1' }])
  assert.equal((await listOutputs(md([dev('audiooutput', 'b')]))).labelled, false)
})
test('a browser that cannot or will not list has none', async () => {
  assert.deepEqual(await listOutputs({}), { supported: false, labelled: false, devices: [] })
  assert.deepEqual(await listInputs({ enumerateDevices: async () => { throw new Error('no') } }), [])
  assert.deepEqual(await listOutputs(null), { supported: false, labelled: false, devices: [] })
})
test('asking for names stops the microphone at once, and a refusal is no error', async () => {
  let stopped = 0
  const yes = { ...md(all), getUserMedia: async () => ({ getTracks: () => [{ stop: () => { stopped += 1 } }] }) }
  assert.equal((await revealLabels(yes)).devices.length, 2)
  assert.equal(stopped, 1)
  assert.equal((await revealLabels({ ...md(all), getUserMedia: async () => { throw new Error('no') } })).devices.length, 2)
})
test('sends a context to a speaker, or back to the system', async () => {
  const ctx = { sinkId: '', async setSinkId(id) { if (id === 'gone') throw new Error('gone'); this.sinkId = id } }
  assert.equal(await useOutput(ctx, ''), 'default')
  assert.equal(await useOutput(ctx, 'a'), 'applied')
  assert.equal(await useOutput(ctx, 'gone'), 'fallback')
  assert.equal(ctx.sinkId, '')
  await useOutput(ctx, 'a')
  assert.equal(await useOutput(ctx, ''), 'default')
  assert.equal(ctx.sinkId, '')
  assert.equal(await useOutput({}, 'a'), 'unsupported')
  assert.equal(await useOutput({}, ''), 'default')
})
test('the system default is always present', () => {
  assert.equal(isPresent('', []), true)
  assert.equal(isPresent('a', [{ id: 'a' }]), true)
  assert.equal(isPresent('x', [{ id: 'a' }]), false)
})
