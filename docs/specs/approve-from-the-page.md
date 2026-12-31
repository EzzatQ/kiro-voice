# Approve from the page

**State:** in main since 2026-12-29. **Pull requests:** #33, #49 what a request is for, in words.

## Goal

A session that waits for an approval holds up its work. The user should be able to read the whole request and answer it on the call page, without going to that session.

## Decisions

- **Only the user's own press counts, never the voice.** No tool of the voice leads there. One signed route of the page does (`backend/approvals.py`), and tests hold that in place.
- **Only the request on the screen.** The card carries a mark made from everything it shows, and Kiro Crew is asked again before anything is sent. If the request changed, nothing is sent.
- **Never shortened.** Characters that draw nothing or turn the text around show by their number. Over 40,000 characters there are no buttons, only "Open to approve".
- **The buttons wait 1.5 seconds,** also after a change, so that a press meant for something else does not approve. A press made by a script does not count.
- **Allow once and Reject only.** Kiro Crew does not give an app what it needs for the trust choices of its own card.
- Requests of Bots, of other apps and of background work can only be answered in their own chat, so the card leads there.
- **The voice says what the request is for, from the request** (added after 0.2.0). It had only what the session wrote last, which can be about something else, and then said "it wants to use a tool". Now it
  gets the name of what would run and the reason. The full input stays on the card: it can be long or private, and the user has to read it there anyway.
- No new permission: the app already had `sessionApproval`.

## Result

- **Tested:** automated tests. With Nova, a spoken "yes, approve that" approved nothing in 9 of 9 runs.
- **What a request is for (#49):** 3 of 3 with Nova. Not tried with a real request.
- **Not tested when it was merged:** a real approval on a real Kiro Crew. The path was read in Kiro Crew's code.

Behaviours: `approve-by-press`, `approval-says-what-for`, `voice-never-approves`.
