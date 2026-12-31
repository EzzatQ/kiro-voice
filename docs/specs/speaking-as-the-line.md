# Speaking as the session or Bot

**State:** in main since 2026-12-29. **Issue:** #14. **Pull requests:** #32, #37 quiet while on the line, #39 going back once and opinions, #46 a second visit. Part of step 5 of the [calls design](../design/calls.md).

## Goal

"Put me through to Research" should feel like talking to Research itself, not to an assistant that passes things on.

## Decisions

- **The voice speaks as that session or Bot, in the first person,** all the time. Talk on a session does the same.
- **A conversation of its own with the voice service** for each one on the line, with its own instructions and tools (`backend/line.py`). Coming again in the same call goes on there.
- **Other news waits** until the user goes back or asks for it.
- **Only the one on the line is heard and seen until then.** Nothing about others opens or pops up, also no approval card. "Back to Kiro Voice" shows how much is new there, and one soft tick at a pause says that
  something came in. Asked "what else is new?" on the line, the voice still tells it, and the one on the line stays the subject.
- **What the user answers or dismisses about others on the screen** is told to Kiro Voice on the way back, not to the Bot on the line.
- **"Go back to Kiro Voice" is held back** when the voice tries to send it to the session.
- **Going back leads back once.** The name was misheard, and the voice took the same words for a new request and returned to the session. The app now refuses that for those words, unless they name the session or Bot.
  Wording in the instructions did not stop it, the refusal does.
- **No opinion that the session did not write.** The voice had made one up. What the session would take, or why it did something, is now asked in the session, in the user's own words.
- **An old goodbye does not count on the next visit** (added after 0.2.0). The conversation goes on when the user comes again, and it ended with "back to Kiro Voice", so Nova went back at once. Two repairs:
  with Nova, whose conversation the app keeps, those words are taken out when the user leaves; and with every service, for the first seconds of a visit the app does not leave unless the user has spoken.
  Only for seconds, because a service can be late with the user's words, and a real "back" must not be refused for long. Telling the voice in words was not enough in an earlier repair of the way back.
- **A voice for each Bot and each session** (`backend/voices.py`). The app picks them and the user can choose others, for each voice service on its own. The plan was one voice for all sessions; that changed
  because sessions should be told apart too.
- Nova has only two voices that speak every language, so with several languages its voices repeat. Settings says so.
- If a service does not take a conversation up again on the way back, a new one begins and the call goes on.

## Result

- **Tested:** automated tests with all four services. With Nova: 20 of 22 for speaking as the one on the line, 8 of 8 for voices, 13 of 15 joined with interrupting and queued messages, and 8 of 8 after the
  repair of what that run found.
- **Quiet while on the line (#37):** 11 of 11 with Nova. **Going back and opinions (#39):** 19 of 19 with Nova. Nova still tried to return to the session in 5 of 12 returns, and the app refused each time.
- **A second visit (#46):** 15 of 15 with Nova, among them three visits in a row to the same Bot, three times. Not tried in a real call.
- **Lesson:** an example sentence in a tool result makes Nova say it reliably, but word for word every time.
- **Not tested when it was merged:** Gemini, Grok and OpenAI with a real connection, and a real call.
- **Left:** a session's whole earlier chat, and going on with it in another call.

Behaviours: `speaks-as-the-one-on-the-line`, `a-voice-for-each`, `put-through`, `quiet-while-put-through`, `back-once`, `no-made-up-opinion`.
