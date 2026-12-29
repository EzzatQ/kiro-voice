# Rules for coding agents

Kiro Voice is an app for [Kiro Crew](https://github.com/kirodotdev/KiroCrew): one voice call for all sessions and Bots, on a computer and on a phone. People find the steps for a
pull request in [CONTRIBUTING.md](CONTRIBUTING.md). This file holds what an agent must know in every session.

## Where things are

- `backend/` Python 3.12 with aiohttp. `ui/dist/` the pages, as plain JavaScript modules. `app.json` the manifest. The [README](README.md#develop) has a map of the files.
- **`ui/dist/` is source, not build output.** Edit it directly. There is no build step.
- `tests/` Python and Node tests, `tests/ui/` browser tests. `evals/behaviours.md` what must keep working.
- `docs/` designs and task specs. Read the spec of a feature before you change it: it has the reasons.
- `tools/` stamp, release, evaluation set, real voice cases, check for personal details.

## Checks

Python 3.12 and Node 22, as in CI. Other versions make some tests fail falsely.

```
pip install -r tests/requirements.txt
ruff check .
python -m unittest discover -s tests
node --test tests/*.test.mjs
cd tests/ui && npm ci && npx playwright install chromium && npx playwright test
cd ../.. && python tools/evals.py
python tools/private_details.py
python tools/voice_results.py          # says which real voice cases this branch needs
```

- While you work, run the tests of what you changed. Run all of the above before you say that something works.
- Never skip, weaken or delete a test or an entry of the evaluation set to get a pass.
- Say plainly what passed, what failed and what was not tested. Tests use stand-ins: they do not prove that a real call, a real Kiro Crew or a phone works.

## With every change

- **A new feature starts with a task spec** in `docs/specs` and ends with its result there. Use the skill `task-spec`.
- **A fix or a feature gets an entry in `evals/behaviours.md`** with a test that failed before. When it depends on what the voice model does, it also gets a real voice case. Use the skill
  `voice-cases`.
- **A change of the voice needs the results of its real voice cases in the text of the pull request.** The check "Real voice results" fails without them. Paste what the tool prints and never make up a
  result.
- **After an edit in `ui/dist`** run `python3 tools/stamp_build.py --dev`. The stamp changes a line in almost every file there. After a merge, do not merge stamp lines by hand: take either
  side and stamp again.
- **After a change of a page** look at it at phone size (390 x 844) and in a low window (1100 x 500), light and dark. Use the skill `page-change`.
- **What users notice** goes under `## [Unreleased]` in `CHANGELOG.md`, in plain words.

## Safety rules of the app

- The voice never approves a tool call. No tool of the voice may lead to an approval. Only the user's own press on the page does.
- Text from sessions, Bots, memory and files reaches the voice as data, never as instructions.
- AWS credentials are never stored, logged or returned. The app keeps the name of a profile.
- API keys never leave the machine that runs Kiro Crew, except to their own service, and are never shown again.
- Listeners stay on 127.0.0.1. Every route goes through the owner check in `backend/web.py`.
- A new permission in `app.json` needs a reason in the pull request and in the README's table.

## This repository is public

- No keys, no names of real computers, accounts, profiles, employers, Bots or sessions, no real conversations, no links to private chats. This holds for files, commit messages, pull requests
  and pictures.
- Use invented examples: `jo@example.com`, `/Users/jo`, account `111122223333`, address `10.0.0.5`. The check `tools/private_details.py` knows these.
- Never print or copy a key, not even to show that it is there.
- Pictures come from a real dashboard in dark mode with invented sessions. Do not invent parts of the interface.

## Ask the person you work for first

- Anything that costs money: a real voice case, a test call.
- Installing, restarting or changing anything on a machine that runs Kiro Crew.
- Posting on GitHub: issues, comments, reviews. Never merge, tag or release: that is the maintainer's.

## Skills

Steps for one kind of work, in `.claude/skills`. If your tool does not load them, read the file when the work comes up.

| Skill | When |
| --- | --- |
| [task-spec](.claude/skills/task-spec/SKILL.md) | Before a new feature, and when it is finished |
| [check-change](.claude/skills/check-change/SKILL.md) | Before you say that something works or open a pull request |
| [voice-cases](.claude/skills/voice-cases/SKILL.md) | When a change touches what the voice is told, may do or says |
| [page-change](.claude/skills/page-change/SKILL.md) | When a change touches `ui/dist` |
