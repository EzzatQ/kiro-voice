# Documents

Why Kiro Voice is the way it is. What it does is in the [README](../README.md), what changed in the [changelog](../CHANGELOG.md),
and what must keep working in the [evaluation set](../evals/README.md).

| Folder | What | When |
| --- | --- | --- |
| `specs/` | One task spec for each feature: goal, decisions, result | Every new feature. Start with it, finish it in the same pull request |
| `design/` | Designs that several features share | When a decision reaches beyond one feature |

**A new feature:** copy [specs/TEMPLATE.md](specs/TEMPLATE.md), fill in the goal and the decisions, and add a line below. When it is
built, write the result: what was tested, what was not, and what is left. A later change of the same feature goes into the same spec.
A small repair needs no spec, only its entry in the evaluation set.

**These files are public.** Invented examples only, no names of computers, accounts, Bots or sessions, no real conversations, no links to
private chats or documents. If the reason for a decision is not known, write that instead of a guess.

## Designs

| Design | About |
| --- | --- |
| [Calls](design/calls.md) | The two kinds of call, when an update is told, what a voice connection carries over |
| [Debug mode](design/debug-mode.md) | What is recorded, how the context is rebuilt, privacy |
| [Visual cues](design/visual-cues.md) | The topic line, sounds, states of a card, the minimized control |
| [Calls on a phone](phone-calls.md) | What phones allow when they lock, the options, and a test for a real phone |

## Task specs

"In main" means merged with passing tests. What nobody has tried yet stands under Result in each spec.

| Spec | State | Pull requests |
| --- | --- | --- |
| [First release](specs/first-release.md) | Released as 0.1.0 | |
| [Evaluation set](specs/evaluation-set.md) | In main | 11, 17 |
| [Tell me more](specs/tell-me-more.md) | In main | 15 |
| [Debug mode](specs/debug-mode.md) | In main, later steps open | 16, 27, 34 |
| [The logo's look](specs/logo-look.md) | In main | 18 |
| [Minimized control](specs/minimized-control.md) | In main | 19 |
| [Updates by topic](specs/updates-by-topic.md) | In main | 20, 21, 25 |
| [Repairs after the first calls](specs/first-call-repairs.md) | In main | 23, 25, 28, 35, 40, 44 |
| [Interrupting the voice](specs/interrupting.md) | In main | 30 |
| [Queued messages](specs/queued-messages.md) | In main, parts of the issue open | 26 |
| [Speaking as the session or Bot](specs/speaking-as-the-line.md) | In main, later steps open | 32, 37, 39, 46 |
| [Page layout](specs/page-layout.md) | In main | 29, 31, 36 |
| [Approve from the page](specs/approve-from-the-page.md) | In main | 33 |
| [Session summaries](specs/session-summaries.md) | Built, waits for review | 50 |
| [A Bot without access](specs/bot-without-access.md) | In main | 45 |
| [Feedback and diagnostics from testers](specs/feedback.md) | In main | 41 |
| [Real voice results on pull requests](specs/voice-results.md) | In main | 38 |
| [Opening the repository to contributors](specs/contributing.md) | In main | 38 |
