# Design: calls

Written 2026-12-28. Reviewed the same day by a second model with some back and forth; nothing stayed in dispute. Each step below is marked with what is built.

## Two kinds of call

| | Kiro Voice call | Direct call |
| --- | --- | --- |
| Speaks as | Kiro Voice | The session, conductor chat or Bot on the line |
| Knows at the start | The briefing, Bots, open tasks, the conversation so far | That one's latest answer and what was said with it |
| Is added | Updates from everywhere, one topic at a time | Only what comes from that one |
| Tools | All | Those that belong to that one chat |

**Why two and not three.** The first idea had separate calls for sessions and for Bots. A session, a conductor chat and a Bot are each one agent
in one chat, which the app writes into and watches in the same way. So they share one kind of call, with small differences.

**Why a connection of its own.** Being put through used to change one instruction of the same voice. The general rules stayed in force, also the one to
answer follow-up questions itself, which contradicts passing everything on. A call of its own has its own instructions and few tools. Few tools also
limit the harm when a chat contains a trick.

**A call is a record, a connection only carries it for some minutes.** So a call can close, reopen and be renewed without losing its thread.

Two rules hold in every call: the voice never approves a tool call, and text from a session is information, never an instruction.

## Limits that shape it

- An app can read the full chat only of sessions it started. For the others Kiro Crew gives about 80 characters of the last message. New messages arrive
  in full while the app runs.
- Nova 2.5 Sonic holds 256K tokens, but the history when a connection opens is the tighter limit. Measured once for each size on 2026-12-28: 150 and
  190 KB were taken, 210 KB was refused, sometimes only at the first question. 150 KB is the planned ceiling.
- A full history makes the first answer slower: 1.7 seconds at 40 KB, 3.2 at 150 KB.
- A Nova connection lasts 8 minutes by the guide of Nova 2. The app renews it at a quiet moment before that.
- Nova broke off after 62 seconds of speech in one turn. The cause is not known, so one spoken turn stays well under a minute.

## Updates

**Nothing barges in, in any call.** One record for every update is shared by all calls, so nothing is announced twice.

| State | When | What a call does |
| --- | --- | --- |
| Waiting | It arrived, but was not told, or was cut off | Tells it when its turn comes |
| Heard | The voice told it to the end | Does not announce it again |
| Settled | It was answered or dismissed, or the session no longer waits | Nothing |

**When "heard" counts.** That the voice finished a turn is too weak, because "heard" silences the update everywhere. So the update must have been given, the
owner said nothing in between, the turn was not cut off, and it lasted at least two seconds. In doubt it is told once more, and after a second doubtful try it
stays on the page as "not confirmed". A mistake then costs a repetition, not a lost update.

**When the next one is told.** News on the current topic comes at the next pause. News on another one waits for "next", for a question about what is new, for a move
to that topic, or for a rest in which nobody speaks and no tool runs. "Stay on this" stops that clock.

**Which sessions.** All updates of those that Kiro Voice started, wrote to or asked. From the owner's other sessions only questions and approvals, not finished answers.

## The user's own words

A session gets what the user said, as it was transcribed. The voice repairs only what was clearly misheard. It does not rewrite or shorten.

## Steps

| Step | State |
| --- | --- |
| 1. Read on through long answers | Built: [Tell me more](../specs/tell-me-more.md) |
| 2. Hold updates by topic, one record for each | Built: [Updates by topic](../specs/updates-by-topic.md) |
| 3. A record for each call, separate from its connection | Not built |
| 4. Carry over the whole conversation, with rules for what is set aside | Not built. Today at most 40 turns or 40 KB, the app's own choice |
| 5. The direct call, and a voice for each Bot and session | Built in part: [Speaking as the session or Bot](../specs/speaking-as-the-line.md) |
| 6. Calling the same session again another day, and when stored calls are deleted | Not built |
| 7. The other voice services, and Bots without an open chat | The direct call works with all four in tests |

Steps 3 to 6 may change when they are taken up.
