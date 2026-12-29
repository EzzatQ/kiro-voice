# Contributing

Thank you for helping. You can work by hand or with a coding agent: Claude Code reads the rules in [AGENTS.md](AGENTS.md) through `CLAUDE.md`, and many other tools read `AGENTS.md` itself.

## Before you start

- **A small repair:** open a pull request.
- **A new feature, a new permission or a change of how a call behaves:** [open an issue](https://github.com/EzzatQ/kiro-voice/issues/new/choose) first, so that you do not build something that will not be taken.
- **A security problem:** see [SECURITY.md](SECURITY.md). Do not open an issue.

## Set up

You need Python 3.12 and Node 22. Fork the repository, clone your fork, and make a branch from `main`.

```
pip install -r tests/requirements.txt
cd tests/ui && npm ci && npx playwright install chromium && cd ../..
```

You need no Kiro Crew, no key and no microphone for the tests. To try your copy in your own Kiro Crew, run `kirocrew app install <folder>`.

## Make the change

1. **A new feature starts with a task spec.** Copy [docs/specs/TEMPLATE.md](docs/specs/TEMPLATE.md), write the goal and the decisions, and add it to the list in [docs](docs/README.md). A small repair needs
   none.
2. **Every fix and feature gets an entry in the [evaluation set](evals/README.md),** with a test that failed before your change.
3. **After an edit in `ui/dist`,** run `python3 tools/stamp_build.py --dev`. There is no build step.
4. **Write what users notice** under `## [Unreleased]` in the changelog.

## Check it

```
ruff check .
python -m unittest discover -s tests
node --test tests/*.test.mjs
cd tests/ui && npx playwright test && cd ../..
python tools/evals.py
python tools/private_details.py
```

The same checks run on your pull request. When it is your first one here, the maintainer may have to start them.

If you changed a page, look at it on a computer, at phone size and in a low window.

## Keep private things private

Everything in a pull request is public, and stays public in its history: files, commit messages, pictures and the text.

- Use invented names, sessions and conversations. For addresses and the like use `jo@example.com`, `/Users/jo`, account `111122223333`, address `10.0.0.5`.
- `tools/private_details.py` finds keys, e-mail addresses, home folders, account numbers and private networks. It can not know names. Write yours into a file `.private-words` in this folder, one on each line: your
  computers, accounts, Bots, employer. Git ignores that file, and the check then finds them too.
- Your commits carry your e-mail address. If you do not want that, use the [noreply address of GitHub](https://github.com/settings/emails) for them.

**When the check finds something:** a key must be replaced at its service at once, because it has to count as known. For anything else, take it out of the commit it is in, not in a later commit: `git reset --soft
origin/main`, commit again, and push with `--force-with-lease` to your own branch. If the check is wrong about an invented example, use one of the examples above.

## Tests with a real voice

Automated tests can not show how a voice model behaves. If your change touches what the voice is told, may do or says, it needs cases with a real voice, see [the evaluation set](evals/README.md#with-a-real-voice).

- **With your own account:** `python tools/voice_evals.py part-of-a-name --repeat 3`. It costs money, paid by you to the voice service. `--list` shows the cases and calls nobody.
- **Without one:** write the cases, and say in the pull request that they did not run. The maintainer runs them and adds the results before merging. Until then the check stays red, which is fine.

**The results belong in the text of the pull request.** The check **Real voice results** fails without them.

1. Commit first. Results of changes that are not committed do not count.
2. Run every case that you added or changed, at least three times each. If you changed none, run those that your change can reach.
3. Read the conversations in `evals/results`.
4. Paste the block that the tool prints at its end, which starts with `Real voice:`, into the text of the pull request. A comment is not read by the check, but it is a good place for the conversations of a run
   that failed. Read them before you paste.
5. If you change the voice again after the run, run the cases again. Merging `main` needs no new run.

If your change is in one of these files but can not change what the voice hears, does or says, write one line instead: `Real voice: not needed, because ...`. The maintainer checks the reason.
`python tools/voice_results.py` tells you what your branch needs, without calling anybody.

Checks on GitHub never have a key of a voice service. Never put one into a file, a commit, a pull request or a workflow.

## What happens then

The maintainer reviews and merges. Pull requests are merged when the checks pass, the text says plainly what was tested and what was not, and the real voice cases ran if they are needed. Only the maintainer
releases.

By contributing you agree that your work is under the [MIT licence](LICENSE) of this project.
