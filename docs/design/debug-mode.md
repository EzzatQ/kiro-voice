# Design: debug mode

Written 2026-12-28. Built in steps, see the [task spec](../specs/debug-mode.md).

## The question it answers

What did the voice know at this moment, and why did it do that? So the log must hold the exact text that was sent, not what the app meant to send.

## How it records

- **At the last step before the network.** Text can still change on the way: for Nova the app rewords terms that its filter refuses, and shortens what it carries over.
  So the providers report each message where it leaves, and `backend/providers/wire.py` says what it means. A message it does not know is still shown.
- **Every attempt to open a connection, with its outcome.** Otherwise a briefing that Nova refused would look like something the voice knew.
- **One JSON line for each event** (`backend/trace.py`), with a number, a time, a kind and its call. The first line has the format version, the kind of call and whom it is with.
- **The context is rebuilt, not stored.** Going through the events up to a moment gives what the voice knew then. No copies are needed.
- **A thread for each log** cleans and writes, so a call never waits for the disk. When the disk fails, the log ends and the call goes on.

## Privacy

- Off by default, for everyone. The switch is the user's.
- Logs stay on the machine that runs Kiro Crew, in files only that user can read, until they are deleted or for as many days as the user chose.
- Sound is never written. Saved keys and texts with the shape of a key are taken out before anything is written, in one place that every event passes.
- A password that is said or typed has no shape the app can recognise, so it is in the log. The page says so.
- A shared copy also hides e-mail and network addresses, account numbers and user names in paths. The bug report never includes a log.
- **Hide personal details:** a session on the user's own Kiro Crew looks for names and the like, so no other company sees the text. The model only names what to hide.
  The app puts the labels, so the model can not change the log. If this check fails, there is no file.

## Limits

It can not show what happens inside a voice service. Gemini shortens its own memory and does not say what it dropped. The page says that instead of guessing.

## Not built

- Comparing two moments, and how full the context is.
- The steps of each update while it waits.
- A list of calls with going in and coming back, together with the later steps of the [calls design](calls.md).
- Turning a recorded moment into a case for the evaluation set, with invented content.
