# Repairs after the first calls

**State:** in main since 2026-12-29. **Pull requests:** #23 the page, #25 the app, #28 words while speaking.

## Goal

The first real calls showed faults that no test had. Each one is repaired and has a test with invented content.

## Decisions

- **A dropped connection between page and app loses nothing.** The page keeps its lines. The new call keeps its subject, "stay on this" and its cards, and the voice goes on where it was cut off. This holds
  for ten minutes.
- **The voice can take a card off the screen.** It used to say so without a way to do it, so it got a tool.
- **A tool's answer carries what the voice already said in that turn,** with the rule not to say it again.
- **An answer with a numbered list near its start is recognised as the full text of its preview.** The voice had only 80 characters and went round in circles.
- **Nova's planned words show at once, paler.** Nova sends the caption after the sound, so the voice could speak for ten seconds without words. Planned words are never kept as said.
- One answer stays one line, also when the voice uses a tool in the middle of a sentence.

## Result

- **Tested:** automated tests. With Nova, the last run of the app's part passed 13 of 13.
- **Left:** at times the voice still says twice that something is on the screen.
- **Not tested when it was merged:** another real call, and Gemini.

Behaviours: `picks-up-after-a-drop`, `says-it-once`, `only-the-start`, `card-goes-away`, `the-right-one-on-the-line`, `more-while-an-approval-waits`, `not-told-once-replied`, `top-of-the-call`,
`readable-conversation`, `words-while-speaking`, `control-goes-back`.
