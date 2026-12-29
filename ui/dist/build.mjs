// Which build this is. The release tool rewrites the three lines below.
export const VERSION = '0.1.0'
export const BUILD = '0.1.0+dev.20261229.15'
export const UI_HASH = '7a40c28744d76cd8'

// The same for every copy of this module in the page: the dashboard may load the chip and the page apart.
export const PAGE_ID = globalThis.__kiroVoicePageId ||= Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) => 'abcdefghijklmnopqrstuvwxyz234567'[n % 32]).join('')
