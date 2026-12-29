# Debug mode

**State:** step 1 in main since 2026-12-29. **Pull requests:** #16 the log, #27 the conversation view, #34 sharing several calls. **Design:** [Debug mode](../design/debug-mode.md).

## Goal

See exactly what the voice was sent, what the app did and when, and how the context changed. A user can look at it during a call, delete it, or share it without their personal details.

## Decisions

- **For every user, off by default.**
- **Logs are kept until they are deleted,** or for a number of days that the user chooses. The default is never to delete, so that nothing disappears by itself.
- **The live log only reads.** It never covers the call controls.
- **It opens as a conversation.** In the first real call the plain list was hard to follow: every row looked the same and nobody could see who spoke. Now the user is on the right, Kiro
  Voice is purple, sessions and Bots are blue with their names, and the steps in between are folded. The full list is still there.
- **Three ways to share:** hide personal details, leave out what was said, or everything. The user reads the file first.
- **Several calls go into one zip,** with one text file for each call and the diagnostics. The same detail has the same label in all of them.
- The diagnostics say where it ran, but not the name of the computer.

## Result

- **Tested:** automated tests on a computer and at phone size. The search for personal details was tried with a real model on invented text: 15 of 15 details in each of 9 answers.
- **Not tested:** that check on a real log, and "Send" on a real phone.
- **Left:** the later steps in the design.

Behaviours: the entries under "Debug mode" in `evals/behaviours.md`.
