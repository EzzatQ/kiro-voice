# Interrupting the voice

**State:** in main since 2026-12-29. **Pull request:** #30.

## Goal

With "I listen with: Speakers" the voice could not be interrupted, with any voice service: the app dropped the microphone while the voice played, so that it would not hear itself.

## Decisions

- **The page decides what is the user and what is echo** (`ui/dist/gate.mjs`). While the voice plays, sound goes on only when it is louder than the echo that is left and does not rise and fall with what is
  played. Everything else goes on as silence. The first word is held for a moment and sent along.
- **The voice is quiet at once, before the service notices.** Nova takes 5 to 9 seconds to report an interruption.
- **If the service hears nobody, it was a noise,** and the voice goes on where it was. With Nova that costs about 12 seconds of silence after a cough.
- **Speaking over the rest of an answer stops it,** also when the service has sent all of it. Services say nothing in that case.
- What Nova still sends of an interrupted answer is dropped.
- **"Stop when I talk" can be turned off** in Settings, for rooms where the voice stops at its own echo.

## Result

- **Tested:** simulated rooms, the page's real sound code in Chromium, and all interruption cases with Nova: quiet 0.2 to 0.3 seconds after the first word.
- **Not tested when it was merged:** real loudspeakers in a real room, a phone, and Gemini.
- With almost no echo cancellation the voice can stop by itself now and then.

Behaviours: `interrupting`.
