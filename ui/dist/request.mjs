// The text of a request as the owner reads it before they allow it. Nothing is left out, and nothing hides.

// Characters that draw nothing, or turn the text around, show by their number.
const HIDDEN = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}\p{Zs}\p{Default_Ignorable_Code_Point}]/gu
export const shown = (text) => String(text || '').replace(HIDDEN, (c) => (c === ' ' || c === '\n' || c === '\t' || c === '\ufe0f' ? c : `[U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}]`))

// The arguments of a tool by name, with their line breaks. Only when that is every word of the text: otherwise the text stays as it came.
export function parts(input) {
  const text = String(input || '')
  const bare = (s) => s.replace(/\s+/g, '')
  try {
    const all = JSON.parse(text)
    if (all && typeof all === 'object' && !Array.isArray(all) && bare(JSON.stringify(all)) === bare(text)) {
      return Object.entries(all).map(([name, value]) => [name, typeof value === 'string' ? value : JSON.stringify(value, null, 2)])
    }
  } catch (_) { /* a diff, or plain words */ }
  return text ? [['', text]] : []
}
