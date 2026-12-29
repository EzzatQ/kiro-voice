# First release

**State:** released as 0.1.0 on 2026-12-27.

This spec was written afterwards from the changelog, which has the full list. Where no reason is given below, it was not recorded.

## Goal

Do your work on the go, hands-free: one voice call for all sessions and Bots of Kiro Crew, on the computer and on the phone.

## Decisions

- **Two ways to talk.** The Kiro Voice page reaches everything. Talk on a session reaches only that session. One call at a time.
- **Tasks live in the backend, not in the call.** They go on after you hang up, and news that was not told waits for the next call.
- **The voice never approves a tool call.** It reads text from sessions, so it can be talked into things.
- **The app stores the name of an AWS profile, never a credential.** The account is shown and confirmed first.
- **Audio goes through the dashboard's own address.** So the browser can be on another computer, with no extra port.
- **Four voice services** behind one interface: Amazon Nova, Google Gemini, xAI Grok and OpenAI.
- **The user's briefing comes from a chat of their own.** An app can not read earlier sessions itself, so the page opens a chat with the request written, and the user sends it.
- **Pause closes the connection** with Nova, Gemini and Grok, so that a pause costs nothing.
- **The conversation goes on from call to call.** The last 400 lines are kept.
- **On a phone the screen stays on and the call comes back after an unlock,** because no web page can promise a call behind a locked screen. See [Calls on a phone](../phone-calls.md).
- **No build step for the pages.** `ui/dist` is written by hand. Its imports carry a stamp, so that a browser never mixes two builds.

## Result

- **Tested:** automated tests, and calls with Nova and Gemini.
- **Not tested:** Grok and OpenAI in a live call, and locking a real phone.

Behaviours: most entries of `evals/behaviours.md` outside the ones named in the other specs.
