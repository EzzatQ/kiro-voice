# Evaluation set

**State:** in main since 2026-12-28. **Pull requests:** #11, and #17 for the faults it found.

## Goal

New work must not break what was asked for before. Every fix and feature gets one entry that says what must keep working and names the tests that prove it.

## Decisions

- **A list that people can read** (`evals/behaviours.md`), tied to tests by name. A test fails when an entry names a test that is gone.
- **Known faults stay visible.** They are marked and do not fail the run, but the run breaks when they start to work, so that the mark goes.
- **Real voice cases are separate** (`tools/voice_evals.py`). Whether a model follows its rules only a real model shows. They cost money, so CI never runs them.
- **An invented Kiro Crew.** The voice cases use the app's own prompt, tools and call, but nothing reaches a real session.
- **A feature that involves the voice counts as working only after its cases ran with the real model.**
- A case is "passed 2 of 3", because a model answers differently each time. The conversations are read as well, not only counted.

## Result

- The first run with Nova had 30 cases, three times each: 80 of 90 passed. Reading the conversations showed faults that no test had: a plain remark became a task, the voice
  called something saved that was not, said that something is on the screen before it was, refused to tell a story, and told that an approval waits but not what for.
  #17 repaired them, and the cases passed 3 of 3 afterwards.
- **Lesson:** a tool result that says what to say next keeps Nova from making something up.
- **Left:** in Talk, a pause of three seconds in a sentence splits a request in two. Holding every request for some seconds would repair it and make Talk slower, so it stays.
- **Not tested:** real rooms, headsets and accents. The lines are clean computer speech.
