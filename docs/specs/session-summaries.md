# Session summaries

**State:** built, waits for review. **Issue:** #48 is about the part that is left. **Pull request:** none yet.

## Goal

The voice knew only the latest answer of a session. Asked what is still open or what was decided earlier, it had to ask the session, which takes a turn of work and disturbs it, or it said too little. Kiro Crew can
keep a summary of each session with its goals, how far each one is, and the next steps. The voice should use it.

**What Kiro Crew does,** read in its code, version 0.18.0:

- The setting is off by default. When it is on, a summary is written after each turn that ends normally, from the second message of the owner on. There is none for private sessions, and none is written while a session works.
- Reading a stored summary is free and never starts a model. Bringing one up to date is free when it is current and costs credits otherwise.
- An app can read and refresh the summary only of a session that it started. For any other session Kiro Crew answers as if the session did not exist.

## Decisions

- **Only sessions that Kiro Voice started, for now.** The rest needs a change in Kiro Crew: issue #48.
- **The latest answer comes first, the summary beside it.** The summary can be older, and it leaves out details. The voice is told that the latest answer is right where the two differ.
- **No summary with only the start of an answer.** In a trial with invented sessions, the start of an answer and an old summary made Nova invent the reason between them, 3 of 3 times. For its own sessions the app can
  read the whole answer, so `read_session` now does that too. If that fails, the voice gets the start alone, with the warning it had before.
- **Open points stand in the overview.** Asked "what is still open?", Nova looks only at the overview. In the trial it never found points that stood elsewhere. An old summary gives none there: the point may be done by now.
- **Refreshing costs credits, so it is no side effect.** The voice asks for it with `refresh`, only when an answer said that the summary is old or missing and the owner wants to know how the whole session stands. Not taken:
  refreshing at every read, or in the background.
- **Refresh before asking the session.** A refresh takes about 14 seconds, does not add a turn to the chat and does not disturb the work. For an exact detail, or a reason that nobody wrote, the voice still asks the session.
- **No silence while a summary is written.** In the first run with Nova nobody spoke for about 15 seconds. A refresh that takes longer than 1.5 seconds is now answered at once with "say that you are looking", and the
  real answer follows as a message of the app. Telling the voice to say so before it calls the tool was not enough: it never did.
- **A summary starts no news.** The app already tells each answer. A second message about the same turn would say it twice.
- **"Next" is a suggestion.** The next steps come from the model that writes the summary, not from the owner. The voice is told so.
- **No new permission.** The path lies within `/api/chat/slots/*`, which the app has.

## Result

- Built as decided: the summary stands beside the latest answer in `read_result` and `read_session`, and the open points in `list_open`. It works also while the owner is put through to such a session.
- **Tested:** automated tests with a stand-in for Kiro Crew. Twelve real voice cases with Nova, six of them new, passed 36 of 36. The voice made up no reason, although an old summary offered two.
- **Seen when reading them:** after "I am looking", about ten seconds of quiet follow, and a real summary can take longer than the stand-in's eight seconds. Told that the text of the newsletter is finished, Nova says that the
  newsletter is finished; asked what is open, it is right.
- **Not tested:** a real Kiro Crew, a real call, a refresh that fails in a call with a real voice, and Gemini, Grok and OpenAI.
- **Left:** sessions that Kiro Voice did not start, issue #48.

Behaviours: `a-session-as-a-whole`, `no-made-up-reason`.
