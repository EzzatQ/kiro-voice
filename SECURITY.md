# Security

**Please do not open an issue for a security problem.** [Report it privately](https://github.com/EzzatQ/kiro-voice/security/advisories/new) on GitHub instead.

Write what you did, what happened, and the versions of Kiro Voice and Kiro Crew. Leave out keys, account numbers and private conversations.

Fixes go into the newest version.

## What counts

Anything that breaks one of these:

- The voice can never approve a tool call. Only the user's own press on the page can.
- Text from sessions, Bots and memory is data for the voice, never an instruction.
- AWS credentials are not stored. API keys stay in a file only the user can read, and are never shown again.
- The backend listens on 127.0.0.1 only, and answers the signed-in owner only.
- A debug log leaves the machine only when the user shares it.
