# Minimized control

**State:** in main since 2026-12-28. **Pull request:** #19. **Design:** [Visual cues](../design/visual-cues.md).

## Goal

The floating call control is always open and gets in the way. It should shrink to the logo, and still show what needs the user.

## Decisions

- **It stays minimized** on every page and in later calls, until the user presses it.
- **Only what needs the user pops up:** a question with its answers, an approval, a message on hold, an error, a dropped call. Other updates raise the number.
- **An approval can be opened there, not given.**
- A pop-up opens to the side that has room.
- "Stay on this" and "Next" came with [Updates by topic](updates-by-topic.md).

## Result

- **Tested:** automated tests, and checks of whole calls at computer size, phone size and in a low window.
- **Not tested when it was merged:** a real Kiro Crew and a real phone.

Behaviours: `minimized-control`, `floating-control`, `control-goes-back`.
