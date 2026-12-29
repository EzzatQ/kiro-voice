// A zip file made in the page, so that nothing leaves it and no library is needed.
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { let c = n; for (let i = 0; i < 8; i++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0 })
const crc32 = (bytes) => { let c = 0xffffffff; for (const b of bytes) c = TABLE[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0 }

// Fields of 2 or 4 bytes, the low byte first.
function fields(...list) {
  const view = new DataView(new ArrayBuffer(list.reduce((sum, [size]) => sum + size, 0)))
  let at = 0
  for (const [size, value] of list) { if (size === 2) view.setUint16(at, value, true); else view.setUint32(at, value, true); at += size }
  return new Uint8Array(view.buffer)
}

// An older browser cannot compress. Its file is only larger.
async function packed(bytes) {
  try {
    const stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream('deflate-raw'))
    return [8, new Uint8Array(await new Response(stream).arrayBuffer())]
  } catch (_) { return [0, bytes] }
}

// `files`: [{ name, text }]
export async function zip(files, now = new Date()) {
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1)
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()
  const body = []
  const index = []
  let offset = 0
  for (const file of files) {
    const name = new TextEncoder().encode(file.name)
    const bytes = new TextEncoder().encode(file.text)
    const [method, data] = await packed(bytes)
    // version, names in UTF-8, method, time, date, checksum, both sizes, length of the name, nothing extra
    const about = [[2, 20], [2, 0x0800], [2, method], [2, time], [2, date], [4, crc32(bytes)], [4, data.length], [4, bytes.length], [2, name.length], [2, 0]]
    const head = fields([4, 0x04034b50], ...about)
    body.push(head, name, data)
    index.push(fields([4, 0x02014b50], [2, 20], ...about, [2, 0], [2, 0], [2, 0], [4, 0], [4, offset]), name)
    offset += head.length + name.length + data.length
  }
  const size = index.reduce((sum, x) => sum + x.length, 0)
  return new Blob([...body, ...index, fields([4, 0x06054b50], [2, 0], [2, 0], [2, files.length], [2, files.length], [4, size], [4, offset], [2, 0])], { type: 'application/zip' })
}
