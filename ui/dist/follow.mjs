// When the side of the call page opens and closes by itself. Only the rule; side.mjs keeps the state and draws.

// `by`: what keeps it open. 'owner', or the ids of what opened it. `sel`: the item shown in full, '' for the newest card or the next question. `off`: cards the owner took off the screen.
export const SHUT = { open: false, by: [], sel: '', drawer: false, seen: null, known: false, off: [] }
export const SEEN = 300
export const cardId = (c) => 'card:' + c.id

// `asks`: open questions and approvals. `here`: every item that still has a place, also one just dismissed, with its Undo. `sessions`: the list of sessions is there; just
// after a start it can come later than the rest, and what waited in it is no news either.
export function follow(s, { asks, here, cards, busy, sessions = true }) {
  const now = [...asks.map((x) => x.fold), ...cards.map(cardId)]
  if (!s.seen) return { ...s, seen: now, known: sessions } // what waited before the page opened is no news
  if (sessions && !s.known) s = { ...s, known: true, seen: [...s.seen, ...asks.filter((x) => x.to && x.to.session).map((x) => x.fold)] }
  const fresh = now.filter((x) => !s.seen.includes(x))
  const seen = fresh.length ? [...s.seen, ...fresh].slice(-SEEN) : s.seen
  const by = s.by.filter((x) => x === 'owner' || cards.some((c) => cardId(c) === x) || here.some((y) => y.fold === x))
  const sel = here.some((x) => x.id === s.sel) ? s.sel : ''
  if (fresh.length && !busy) {
    const card = cards.some((c) => fresh.includes(cardId(c)))
    const ask = asks.find((x) => fresh.includes(x.fold))
    return { ...s, seen, open: true, by: [...by, ...fresh], sel: card ? '' : s.open ? sel : ask.id }
  }
  if (by.length === s.by.length && sel === s.sel && seen === s.seen) return s
  return { ...s, seen, by, sel, open: s.open && by.length > 0 }
}
