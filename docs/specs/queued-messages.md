# Queued messages

**State:** in main since 2026-12-29. **Issue:** #7. **Pull request:** #26.

## Goal

A message to a busy session or Bot waits for its turn. The user can hear what waits, take a message back, or have all of them made into one, by voice.

## Decisions

- **A message to a busy Bot, or to a session that the user started, waits in Kiro Voice.** Kiro Crew lets an app change the queue only of sessions that the app started. So the message shows in that chat only
  when the turn is over. For its own sessions the app uses the queue of Kiro Crew.
- **The queue is not part of the call.** It outlives the call and a restart.
- **After three hours, or when it can not go out, a message is not sent, and the voice says so.**
- **Taken out of the list before it is sent,** so it never arrives twice. In that short moment it can be lost.
- **When it is not clear which message is meant, nothing is cancelled** and the voice asks.
- An answer to a question of the session goes first.
- Code that sends to a session or Bot goes through `_deliver` in `backend/queued.py`. Otherwise the message can not be taken back.

## Result

- **Tested:** automated tests. With Nova, the four new cases passed 11 of 11 after three answers were repaired.
- **Not tested when it was merged:** a real Kiro Crew, Gemini, and with a real voice: merging for a Bot, "cancel all" and an unclear choice.
- **Left from the issue:** the queue on the call page and changing the order. Joining a message into a turn that already runs is not possible for an app.

Behaviours: `queued-messages`.
