# Evaluation set

[behaviours.md](behaviours.md) lists what the owner asked for and must keep working. Most entries name tests. Some also
have a **Live** step, because only a real call, Kiro Crew or phone can prove them.

```
python tools/evals.py                 # everything, about a minute
python tools/evals.py needs-you       # only entries whose name contains this
python tools/evals.py --no-browser    # without the browser tests
python tools/evals.py --live          # the steps for a person, as a checklist
```

It needs what the tests need: `tests/requirements.txt`, Node 22, and `npm ci` in `tests/ui`.

| Result | Meaning |
| --- | --- |
| `ok` | Every check passed. If the entry has a Live step, that part is still open. |
| `BROKEN` | A check failed, or was not found. Something that worked no longer does. |
| `known` | It does not work yet, and the entry says so under "Broken now". It does not fail the run. |
| `not run` | A check was skipped, or left out with `--no-browser`. |

The checks use stand-ins for Kiro Crew, the voice services and the microphone. They show that the app does its part. How
well a voice model follows its rules, or how a call sounds, only a live call shows.

## Rules

- **A fix or feature comes with an entry.** Write the behaviour in one or two sentences, then a test that failed before.
- **Do not remove or weaken an entry to make a change pass.** If the behaviour itself should change, ask the owner first.
- **A known failure** is marked in its test with `test.fail`. The run breaks when it starts to work: then remove the mark and
  the "Broken now" line.
- **Before a release** go through `--live` as well.
- The repository is public: invented examples only.
