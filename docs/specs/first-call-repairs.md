# Repairs after the first calls

**State:** in main since 2026-12-29. **Pull requests:** #23 the page, #25 the app, #28 words while speaking, #35 updates and a session's own work, #40 the screen said once, #44 an update that was talked over, #49 failures looked up and no stand-in on the screen.

## Goal

The first real calls showed faults that no test had. Each one is repaired and has a test with invented content.

## Decisions

- **A dropped connection between page and app loses nothing.** The page keeps its lines. The new call keeps its subject, "stay on this" and its cards, and the voice goes on where it was cut off. This holds
  for ten minutes.
- **The voice can take a card off the screen.** It used to say so without a way to do it, so it got a tool.
- **A tool's answer carries what the voice already said in that turn,** with the rule not to say it again.
- **An answer with a numbered list near its start is recognised as the full text of its preview.** The voice had only 80 characters and went round in circles.
- **Nova's planned words show at once, paler.** Nova sends the caption after the sound, so the voice could speak for ten seconds without words. Planned words are never kept as said.
- **"Go on" after an interruption counts as told** when the voice tells the rest. That is judged by at least three words that the rest and the update share, so an update told in another language than it was
  written in can still come twice.
- **Words count as the rest of an update only once the voice speaks again.** Nova sends the caption of a sentence after its sound, so the caption of the cut-off sentence came after the interruption and was taken for
  the rest. The update then never came back.
- **A session on the line that has only the start of its latest message looks in its own chat.** The app has the full message only if it arrived while the app was running.
- **"Does anything need me?" is looked up every time.** If the voice spoke first, the list tells it to correct itself.
- **The page and the app both log how a connection ended,** because the old logs did not show the cause of a drop.
- **"It is on your screen" is said once.** The app waited one second for these words and then told the voice to say them. While the voice still speaks it now waits up to four.
- **"Did it work?" is looked up,** and the tools say that something failed, and why (added after 0.2.0). News of a failure waits for a pause, so for a moment the voice did not know it and answered from memory. Reading
  the task or its session did not name the failure either, only the last thing it wrote.
- **A stand-in is no card** (added after 0.2.0). Asked for a picture, the voice showed "[Image of ...]" and said that it was on the screen. The app now refuses a card that is only such a line in brackets, and says what
  is true instead. A made-up text without brackets is not recognised.
- One answer stays one line, also when the voice uses a tool in the middle of a sentence.

## Result

- **Tested:** automated tests. With Nova, the last run of the app's part passed 13 of 13.
- **Later repairs, with Nova:** the four new cases of #35 passed 3 of 3 each, and 21 of 21 runs passed joined with #39. For #40, `show-me-the-command` passed 8 of 8; it had failed 3 of 8 before. For #44, five cases passed 3 of 3
  each. The case `interrupted-news` had passed before in spite of the fault, because it took the late caption for the second telling; it now looks only at what follows the answer.
- **#49, with Nova:** `did-it-work`, `did-it-work-on-the-line` and `draw-me-a-picture` passed 3 of 3 each. In a first trial the voice told a failure twice and refused a picture without asking its work; both are
  repaired. Not tried in a real call.
- **Left:** why the connection dropped is not known. Talk splits a request at a pause of about three seconds.
- **Not tested when it was merged:** another real call, and Gemini.

Behaviours: `picks-up-after-a-drop`, `says-it-once`, `only-the-start`, `card-goes-away`, `the-right-one-on-the-line`, `more-while-an-approval-waits`, `not-told-once-replied`, `top-of-the-call`,
`readable-conversation`, `words-while-speaking`, `control-goes-back`, `one-session-knows-its-work`, `heard-once`, `did-it-work`, `no-stand-in-card`.
