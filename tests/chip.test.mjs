import test, { mock } from 'node:test'
import assert from 'node:assert/strict'
import { chipDiag, refreshChip, refreshChipSoon, setHostRefresh, setQueryClient } from '../ui/dist/chip.mjs?v=dev'

test('refreshes both ways, at most every 250 ms, never losing the last', async () => {
  mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1e12 })
  const got = []
  assert.deepEqual(chipDiag(), { qc: false, host: false, refreshes: 0, err: '' })
  setHostRefresh(() => got.push('host'))
  setQueryClient({ invalidateQueries: async (q) => { got.push(q); throw new Error('x'.repeat(200)) } })
  refreshChip(); refreshChip(); refreshChip()
  assert.deepEqual(got, ['host', { queryKey: ['session-control-status'], refetchType: 'all' }])
  mock.timers.tick(249)
  assert.equal(got.length, 2)
  mock.timers.tick(1)
  assert.equal(got.length, 4)
  await new Promise((r) => setImmediate(r))
  assert.deepEqual(chipDiag(), { qc: true, host: true, refreshes: 2, err: 'x'.repeat(120) })
  setHostRefresh(() => { throw new Error('gone') })
  setQueryClient(null, new Error('no client'))
  assert.equal(chipDiag().err, 'no client')
  mock.timers.tick(250)
  refreshChip()
  assert.deepEqual(chipDiag(), { qc: false, host: true, refreshes: 3, err: 'gone' })
  refreshChipSoon() // the backend knows of an end only a moment later
  mock.timers.tick(350)
  assert.equal(chipDiag().refreshes, 4)
  mock.timers.tick(1150)
  assert.equal(chipDiag().refreshes, 5)
})
