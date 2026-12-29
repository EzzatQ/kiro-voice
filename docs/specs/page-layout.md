# Page layout

**State:** in main since 2026-12-29. **Pull requests:** #29 dismiss, #31 the layout, #36 smooth waves and links on cards.

## Goal

The conversation is what matters during a call, but it shared the page with lists that mostly stood still. What needs the user should be easy to reach, answer and put away.

## Decisions

- **The conversation has the whole page.** One button opens the rest beside it. On a phone it opens between the conversation and the keys.
- **The side opens by itself for something new that needs the user** and closes when that is settled. A finished result only raises the number.
- **It never opens while someone types or reads back,** and closed by the user it stays closed until something new.
- **No line breaks anew when the side opens,** so nobody loses their place.
- **Dismissing answers nothing.** Kiro Crew has no way for an app to close a session's question. So it is hidden in Kiro Voice only, on every device, and shows again when the session asks something new.
- **A dismissed approval still counts** as waiting, because its session is held up.
- Cards show names and plain words, not ids and Markdown. The full text of an approval is never changed.

## Result

- Two known faults went with it: a long card pushed "Start call" out of a low window, and "Open" was cut off on a narrow phone.
- **Tested:** automated tests, and looked at on a computer, in a low window and at phone size, light and dark. The dismiss cases passed with Nova.
- **Not tested when it was merged:** a real Kiro Crew and a real phone.
- **Left:** the pictures in `assets/` show the old page.

Behaviours: `whole-window`, `opens-by-itself`, `start-call-in-view`, `needs-you-one-line-each`, `open-from-a-card`, `dismiss-what-waits`, `find-and-history`.
