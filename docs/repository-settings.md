# Settings of the repository on GitHub

For the maintainer. Files can not switch these on. Names of menus are from the GitHub documentation of 2026 and may move.

## 1. Make the checks required

**Settings, Rules, Rulesets,** open the ruleset for the default branch and add:

- **Require a pull request before merging,** with 0 required approvals. GitHub does not let you approve your own pull request, so 1 would lock out a single maintainer. Only people with write access can
  merge, so contributors still wait for you.
- **Require status checks to pass before merging,** with these checks. Each one can be chosen after it ran once:
  - `Tests (ubuntu-latest)`, `Tests (macos-latest)`
  - `Browser tests`
  - `Evaluation set`
  - `Lint`
  - `Private details`
  - `Real voice results`
  - `Analyze (python)`, `Analyze (javascript-typescript)`
- **Require branches to be up to date before merging,** if you want the checks to run on exactly what will be in `main`. Every merge then makes the other open pull requests run again.

Keep the two rules that are there: no deletion and no force push. A renamed job needs its new name here too, otherwise pull requests wait forever for the old one.

## 2. Look before a stranger's code runs

**Settings, Actions, General,** in the part about pull requests from forks: ask for approval for all outside contributors. Before you approve a run, look at changes in `.github/`, `tools/` and `tests/`. A pull
request runs its own version of these files, so it could also weaken a check.

Pull requests from forks get no secrets and a token that only reads. Keep it that way: never add a voice service key as a secret for a check, and never use `pull_request_target`.

## 3. Your private words

**Settings, Secrets and variables, Actions,** new repository secret `PRIVATE_WORDS`: the names that must never appear, one on each line, such as your computers, account names, Bots and employer. The check
`Private details` then looks for them in your own pull requests. It never prints them. Put the same list into `.private-words` in your folder to find them before you push.

## 4. Real voice before merging

A pull request that changes what the voice is told or may do needs its cases run with a real voice. Read the change first, because the cases run its code on your computer with your account. Then:

```
gh pr checkout NUMBER
python tools/voice_evals.py part-of-a-name --repeat 3
```

Add the block that it prints at its end to the text of the pull request: press **Edit** there. The check **Real voice results** then runs again by itself. It has neither the account nor the profile in it.

The check sees that results are there, for the right cases and for the newest code of the voice. It can not see whether somebody made them up. For a stranger's pull request, run the cases yourself. Look at
its warnings too: a case that did not pass every time, or the reason why somebody says that no results are needed.
