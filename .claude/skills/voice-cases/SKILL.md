---
name: voice-cases
description: Add and run evaluation entries and real voice cases. Use when a change touches backend/prompts.py, backend/line.py, a tool of the voice, what a tool answers, when news is told, or anything the voice says.
---
# Cases for the voice

Automated tests show that the app does its part. Only a real model shows whether the voice follows its rules. A feature that involves the voice counts as working after its cases ran with a real one.

## Write them

1. In `evals/behaviours.md`, one entry: the behaviour in one or two sentences, then the tests. `evals/README.md` has the format.
2. Write a test that fails without your change. The text the voice gets can be tested too: see `tests/test_voice_rules.py`.
3. In `tools/voice_cases.py`, a case: what the owner says, what the invented Kiro Crew does, what must and must not happen. Take a similar case as a model. Name what to judge by reading.
4. Link it in the entry with a line ``- Real voice: `name` ``.
5. `python tools/voice_evals.py --list` shows it. That calls nobody and costs nothing.

## Run them

**This costs money. Ask the person you work for first, each time, unless they said that you need not.** In a pull request from somebody else, read the change before you run its code with an account.

```
python tools/voice_evals.py name-of-a-case --repeat 1     # a first try
python tools/voice_evals.py name-of-a-case --repeat 3
```

- It runs where Kiro Voice is set up, or anywhere with `--aws-profile NAME`. One run at a time.
- Run your cases, and the older ones that your change can reach. Before a release, run all.
- **Commit before you run.** The results name the commit, and results of changes that are not committed do not count.
- Without an account, say in the pull request that the cases did not run. The check stays red until the maintainer adds the results.

## Judge them

- **Read the conversations** in `evals/results`, not only the count. Many faults were found by reading: a wrong word, the same thing twice, a claim that is not true.
- Do not loosen a check because the voice fails it. Loosen it only when it is wrong about a good answer.
- **Paste the block that the tool prints at its end into the text of the pull request**, as it is. The check **Real voice results** reads it there. Never write or change a result by hand. A failed
  run stays in: say what you make of it.
- `python tools/voice_results.py` says which cases this branch needs. With `--text FILE` it checks the text of the pull request before you post it.
- Leave out the account, the profile and the results folder. The conversations of a failed run may go into a comment, after you read them.

## What helped with Nova

- A tool's answer that says what to say next keeps the voice from making something up.
- An example sentence in a tool's answer is said reliably, but word for word every time.
- News that is sent between the plan of an answer and its sound interrupts that answer.
- Keep one spoken turn well under a minute.
