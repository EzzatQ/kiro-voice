# Feedback and diagnostics from testers

**State:** in main since 2026-12-29, part of 0.2.0. **Pull request:** #41.

## Goal

Somebody who tries the app can say what went wrong and add what helps to find the cause, without making private things public. Before, the app had no link to the form, the form named
a button that does not exist, and nothing said which debug log may go into a public issue.

## Decisions

- **GitHub issues only.** The app sends nothing by itself and has no server of its own. The price: everything in an issue is public.
- **One debug log is meant for an issue:** the one made with "Leave out what was said". It keeps steps, times, sizes and errors. "Hide personal details" depends on a model, which can miss
  something, so that log does not belong there.
- **When the words matter,** the person describes them with invented names and says that a log exists. A private way to send the full log is left open.
- The form for security problems is private, but only for those.

## Result

- A link and a warning in Settings under "Help and credits", a part "Send feedback" in the README, and a field for the debug log in the issue form.
- **Tested:** automated tests, and the page on a computer, at phone size and in a low window.
- **Not tested:** the form with a real report, and attaching a file to it.
- **Left:** a private way to send a full log.

Behaviours: `feedback-says-that-it-is-public`.
