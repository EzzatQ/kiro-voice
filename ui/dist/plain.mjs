// Text of a session as the page shows it, without the marks of Markdown: a link becomes its name, bold words, code and headings lose their signs. Nothing here is clickable, so the address is noise.
// The addresses of a cut text may miss their end. The limits keep a hostile text from costing time.
const LINK = /!?\[([^[\]\n]{1,300})\]\((?:https?:\/\/|mailto:|\/)(?:[^\s()]|\([^\s()]{0,200}\)){0,2000}(?: "[^"\n]{0,200}")?(?:\)|$|\([^\s()]{0,200}$)/g

const FENCE = /^```[^\n`]*\n([\s\S]*?)(?:\n```[ \t]*$|$(?![\s\S]))/gm
const CODE = /(?<!`)(`{1,2})(?!`)([^`\n]{1,1000})\1(?!`)/g
const BOLD = /(?<![\w*/.])\*\*(?=[^\s*])((?:[^*\n]|\*(?!\*)){0,2000}?[^\s*])\*\*(?![\w*])/g
const HEADING = /^#{1,6} +(?=\S)/gm
// The end was cut off, and with it the sign that closes.
const OPEN_BOLD = /(?<![\w*/.])\*\*(?=[^\s*/])([^*\n]{1,2000})$(?![\s\S])/
const OPEN_CODE = /(?<![\w`])`(?=[^\s`])([^`\n]{1,1000})$(?![\s\S])/
// Code is not Markdown: its own stars and brackets wait elsewhere until the rest is done.
const SIGNS = '*[#`'
const keep = (code) => code.replace(/[*[#`]/g, (c) => String.fromCharCode(0xe000 + SIGNS.indexOf(c)))

export const plain = (text) => String(text || '').replace(/[\ue000-\ue003]/g, '').replace(FENCE, (_, code) => keep(code)).replace(CODE, (_, _ticks, code) => keep(code)).replace(OPEN_CODE, (_, code) => keep(code))
  .replace(LINK, '$1').replace(BOLD, '$1').replace(OPEN_BOLD, '$1').replace(HEADING, '').replace(/[\ue000-\ue003]/g, (c) => SIGNS[c.charCodeAt(0) - 0xe000])
