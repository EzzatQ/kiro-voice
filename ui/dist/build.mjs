// Which build this is. The release tool rewrites the three lines below.
export const VERSION = '0.2.0'
export const BUILD = '0.2.0+dev.20261230.4'
export const UI_HASH = 'c7019f71da4ce369'

// The same for every copy of this module in the page: the dashboard may load the chip and the page apart.
export const PAGE_ID = globalThis.__kiroVoicePageId ||= Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) => 'abcdefghijklmnopqrstuvwxyz234567'[n % 32]).join('')
