# Updates by topic

**State:** in main since 2026-12-29. **Issue:** #12. **Pull requests:** #20 the app, #21 the page, #25 shorter waits. Step 2 of the [calls design](../design/calls.md).

## Goal

News from one session came in while the user was still talking about another. It should wait until the topic is done, without getting lost.

## Decisions

- **Nothing barges in.** News on the current subject comes at the next pause. Anything else waits for "next", a question about what is new, a move there, or a rest.
- **The rest is 8 seconds, 20 after a question of the voice.** The first guess was 20 and 60. They are constants in `backend/call_news.py` with their own voice cases, because only real calls show
  what feels right.
- **"Stay on this"** by voice or by a button. It also works when the voice has just begun on the next subject.
- **An approval sounds at once** and once more after a minute. It is not spoken in between, and comes first when the subject is over.
- **Questions and approvals of sessions that Kiro Voice never used are announced too.** Their finished answers are not.
- **After a question it is the user's turn:** more news on the same subject waits 10 seconds.
- Questions and approvals come before results.

## Result

- **Tested:** automated tests. With Nova, the ten new cases passed 30 of 30. Of 39 older cases 36 passed. Two of the failures and a wrong date were repaired and passed again. The third is the split
  request that the [evaluation set](evaluation-set.md) lists.
- **Not tested when it was merged:** how the sounds sound.

Behaviours: `one-subject-at-a-time`, `stay-on-this`, `heard-once`, `your-turn`, `approval-elsewhere`, `other-sessions-ask`, `topic-line`, `held-sounds`.
