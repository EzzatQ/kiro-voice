import test, { beforeEach, mock } from 'node:test'
import assert from 'node:assert/strict'
import { api, env, install, last, parse, settle } from './stubs/call-env.mjs'
import { apiBase, openLink } from '../ui/dist/link.mjs?v=dev'

install()
beforeEach(() => { mock.timers.reset(); mock.timers.enable({ apis: ['setTimeout', 'Date'], now: 1e12 }); api.open = true; env.streams = []; env.calls = []; env.refuseUp = []; env.refuseStream = null; location.protocol = 'https:'; location.hostname = 'crew.example' })
const heard = (link) => { const got = { messages: [], codes: [] }; link.onMessage = (m) => got.messages.push(m); link.onClose = (c) => got.codes.push(c); return got }
const ups = () => env.calls.filter(([u]) => u.endsWith('/call/up'))

test('down: events cut anywhere, sound as bytes, nothing of the link itself', async () => {
  api.open = false
  const opening = openLink(api)
  await settle()
  const [url, init] = env.calls[0]
  assert.equal(url, apiBase + '/call/stream')
  assert.equal(init.cache, 'no-store')
  const sound = Buffer.from([1, 2, 3, 250]).toString('base64')
  const text = `: beat\n\ndata: j{"t":"_open","id":"${'x'.repeat(32)}"}\n\ndata: j{"t":"say","x":"é"}\n\ndata: a${sound}\n\n:\n\n`
  const bytes = new TextEncoder().encode(text)
  for (const b of bytes) last().out.enqueue(new Uint8Array([b]))
  const link = await opening
  const got = heard(link)
  await settle()
  assert.equal(got.messages[0], '{"t":"say","x":"é"}')
  assert.deepEqual([...new Uint8Array(got.messages[1])], [1, 2, 3, 250])
  assert.equal(got.messages.length, 2)
  last().say({ t: '_close', code: 4001 })
  await settle()
  assert.deepEqual(got.codes, [4001])
  assert.equal(link.open, false)
})
test('what came with the opening waits for a listener', async () => {
  api.open = false
  const opening = openLink(api)
  await settle()
  last().write(`data: j{"t":"_open","id":"${'x'.repeat(32)}"}\n\ndata: j{"t":"early"}\n\n`)
  const link = await opening
  await settle()
  assert.deepEqual(heard(link).messages, ['{"t":"early"}'])
})
test('a stream that just ends is a lost connection', async () => {
  const got = heard(await openLink(api))
  last().cut()
  await settle()
  assert.deepEqual(got.codes, [1006])
})
test('a lost connection says which way broke', async () => {
  const why = async (cut) => { const link = await openLink(api); let said = ''; link.onMessage = () => {}; link.onClose = (_, w) => { said = w }; await cut(link); await settle(); return said }
  assert.equal(await why(() => last().cut()), 'incoming: ended; open 0s, quiet 0s, last post none')
  assert.equal(await why(async () => { mock.timers.tick(40000); last().say({ t: 'x' }); await settle(); mock.timers.tick(24000); last().cut() }), 'incoming: ended; open 64s, quiet 24s, last post none')
  assert.equal(await why(async (link) => { env.refuseUp = [413]; link.send('x'); mock.timers.tick(100); await settle() }), 'outgoing: 413')
})
test('a link that does not open says why', async () => {
  env.refuseStream = Object.assign(new Error('503'), { status: 503, body: '{"error":"Too many calls","code":"busy"}' })
  await assert.rejects(openLink(api), (e) => /could not be reached: Too many calls/.test(e.message) && e.code === 'busy')
  env.refuseStream = null
  api.open = false
  const late = assert.rejects(openLink(api), /15 seconds/)
  await settle()
  mock.timers.tick(14999)
  await settle()
  assert.equal(last().gone, false)
  mock.timers.tick(1)
  await late
  assert.equal(last().gone, true)
})
test('up: byte by byte, one post at a time, 100 ms apart', async () => {
  const link = await openLink(api)
  link.send('hé')
  link.send(new Uint8Array([7, 8]).buffer)
  link.send('x')
  await settle()
  assert.equal(ups().length, 1)
  const [, init] = ups()[0]
  assert.equal(init.headers['content-type'], 'application/octet-stream')
  assert.deepEqual([...init.body.slice(32)], [1, 0, 0, 0, 1, 3, 0, 0, 0, 104, 195, 169])
  assert.equal(new TextDecoder().decode(init.body.slice(0, 32)), 'abcdefghijklmnopqrstuvwxyz012345')
  mock.timers.tick(99)
  await settle()
  assert.equal(ups().length, 1)
  mock.timers.tick(1)
  await settle()
  assert.deepEqual([...ups()[1][1].body.slice(32)], [2, 0, 0, 0, 0, 2, 0, 0, 0, 7, 8, 1, 1, 0, 0, 0, 120])
  assert.equal(link.waiting, 0)
})
test('up: at most 200 KB in one post', async () => {
  const link = await openLink(api)
  link.send('x')
  await settle()
  for (let i = 0; i < 70; i++) link.send(new ArrayBuffer(3200))
  assert.equal(link.waiting, 224000)
  assert.equal(link.limit, 128 * 1024)
  mock.timers.tick(100)
  await settle()
  assert.ok(ups()[1][1].body.length <= 200 * 1024)
  assert.equal(parse(ups()[1][1].body).frames.length, 63)
  mock.timers.tick(100)
  await settle()
  assert.equal(parse(ups()[2][1].body).frames.length, 7)
})
test('up: the same body again after a failure, four tries in all', async () => {
  const link = await openLink(api)
  const got = heard(link)
  env.refuseUp = ['lost', 503, 429]
  link.send('x')
  await settle()
  for (const ms of [200, 400, 800]) { mock.timers.tick(ms - 1); await settle(); const n = ups().length; mock.timers.tick(1); await settle(); assert.equal(ups().length, n + 1) }
  assert.equal(new Set(ups().map(([, i]) => i.body)).size, 1)
  assert.equal(last().posts.length, 1)
  assert.deepEqual(got.codes, [])
  env.refuseUp = ['hang', 500, 500, 500]
  link.send('y')
  mock.timers.tick(100); await settle()
  mock.timers.tick(8000); await settle()
  for (const ms of [200, 400, 800]) { mock.timers.tick(ms); await settle() }
  assert.deepEqual(got.codes, [1006])
})
test('up: another refusal ends the link at once', async () => {
  const link = await openLink(api)
  const got = heard(link)
  env.refuseUp = [410]
  link.send('x')
  await settle()
  assert.deepEqual(got.codes, [1006])
  assert.equal(ups().length, 1)
})
test('closing says goodbye, and ends by itself after 1.5 s', async () => {
  const link = await openLink(api)
  const got = heard(link)
  link.close()
  link.send('late')
  await settle()
  assert.deepEqual(last().frames.map((f) => [f.type, f.bytes.length]), [[2, 0]])
  mock.timers.tick(1499)
  assert.deepEqual(got.codes, [])
  mock.timers.tick(1)
  await settle()
  assert.deepEqual(got.codes, [1000])
  assert.equal(last().gone, true)
  const other = await openLink(api)
  const quick = heard(other)
  other.close()
  await settle()
  last().say({ t: '_close', code: 1005 })
  await settle()
  mock.timers.tick(5000)
  assert.deepEqual(quick.codes, [1000])
})
test('dropping is at once and without a word', async () => {
  const link = await openLink(api)
  const got = heard(link)
  link.drop()
  await settle()
  assert.deepEqual(got.codes, [1006])
  assert.equal(ups().length, 0)
})

const sockets = []
class FakeSocket {
  constructor(url, protocols) { Object.assign(this, { url, protocols, bufferedAmount: 5, sent: [], closed: [] }); sockets.push(this) }
  send(d) { this.sent.push(d) }
  close(code) { this.closed.push(code) }
}
const local = () => { location.protocol = 'http:'; location.hostname = 'localhost'; globalThis.WebSocket = FakeSocket; sockets.length = 0; api.answers['/ws-ticket'] = { port: 4321, ticket: 'T' } }

test('on this computer: the socket with its ticket', async () => {
  local()
  const opening = openLink(api)
  await settle()
  const ws = sockets[0]
  assert.equal(ws.url, 'ws://127.0.0.1:4321/ws')
  assert.deepEqual(ws.protocols, ['kv.v1', 'kv-ticket.T'])
  ws.onopen()
  const link = await opening
  const got = heard(link)
  assert.deepEqual([link.open, link.waiting, link.limit, ws.binaryType], [true, 5, 1024 * 1024, 'arraybuffer'])
  link.send('hi')
  ws.onmessage({ data: 'yo' })
  assert.deepEqual([ws.sent, got.messages], [['hi'], ['yo']])
  ws.onclose({ code: 4001 })
  assert.deepEqual(got.codes, [4001])
  assert.equal(env.streams.length, 0)
})
test('a socket that is late, refused or without a ticket gives way to the stream', async () => {
  local()
  const late = openLink(api)
  await settle()
  mock.timers.tick(3000)
  assert.equal((await late).limit, 128 * 1024)
  assert.equal(sockets[0].closed.length, 1)
  const refused = openLink(api)
  await settle()
  sockets[1].onerror()
  assert.equal((await refused).limit, 128 * 1024)
  api.answers['/ws-ticket'] = new Error('off')
  assert.equal((await openLink(api)).limit, 128 * 1024)
  assert.equal(sockets.length, 2)
})
