// Text of a session as the page shows it: a Markdown link becomes its name. Nothing here is clickable, so the address is noise.
// The addresses of a cut text may miss their end. The limits keep a hostile text from costing time.
const LINK = /!?\[([^[\]\n]{1,300})\]\((?:https?:\/\/|mailto:|\/)(?:[^\s()]|\([^\s()]{0,200}\)){0,2000}(?: "[^"\n]{0,200}")?(?:\)|$|\([^\s()]{0,200}$)/g

export const plain = (text) => String(text || '').replace(LINK, '$1')
