# Real voice results on pull requests

**State:** in main since 2026-12-29. **Pull request:** #38.

## Goal

A change that touches the voice counts as working only after its cases ran with a real voice. Until now a pull request only had to say so. The results should be in the pull request, and it should be visible
when they are missing.

## Decisions

- **In the text of the pull request, not in a comment.** An edit of the text starts the check again by itself. A comment does not start the checks of a pull request, so a result there would leave the check
  red.
- **The tool prints the block to paste,** so nobody has to write a table. It names the voice service, the commit, the cases and how many runs passed, and no account or profile.
- **Results belong to a commit.** They stop counting when the branch changes the voice after them. Merging `main` does not count as such a change, because every merge would then cost money again.
- **Which cases:** all that the pull request adds or changes, and those it links to a behaviour. If there are none, at least one case, chosen by the author.
- **At least three runs of each case,** because a model answers differently each time.
- **A case that did not pass every time is a warning, not a failure.** Some faults are known and a model varies, so the reviewer judges.
- **"Not needed, because ..." is allowed,** for changes that can not reach the voice. It shows as a warning, so that the reviewer reads the reason.
- **CI does not run the cases.** They cost money, and a key there would be in reach of the code of any pull request.

## Result

- `tools/voice_results.py`, the check **Real voice results**, and the block at the end of `tools/voice_evals.py`.
- **Tested:** automated tests with invented branches and results. #44 was the first pull request with a block from a paid run, and the check read it.
- **Limit:** the check can not tell an honest result from an invented one. For a pull request from a stranger the maintainer runs the cases.
