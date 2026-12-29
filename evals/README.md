# Evaluation set

[behaviours.md](behaviours.md) lists what the owner asked for and must keep working. Most entries name tests. Some also
have a **Real voice** case, because they depend on what the voice model does, or a **Live** step for a person with a real call, Kiro Crew or phone.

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
well a voice model follows its rules, or how a call sounds, only the next part shows.

## With a real voice

`tools/voice_evals.py` has the conversations of `tools/voice_cases.py` with a real voice model. It speaks the owner's lines with the computer's
own voice, and uses the app's own prompt, tools and call. Kiro Crew is a stand-in with invented sessions, so nothing reaches a real one.

```
python tools/voice_evals.py --list                  # the cases; calls nobody
python tools/voice_evals.py follow-up --repeat 1    # one case, once: a first try
python tools/voice_evals.py                         # every case three times
python tools/voice_evals.py --aws-profile NAME      # where Kiro Voice is not set up: Nova, paid by this profile
```

- **It costs money**, so CI never runs it. No new run starts after 90 minutes of calls (`--minutes`). The report has an estimate of the cost.
- It runs on the computer where Kiro Voice is set up, and uses the voice service chosen there: the AWS account that was confirmed, or the saved
  key. Neither is copied or printed. With `--aws-profile` it runs on any computer that has the profile. It needs a Mac or `espeak-ng`, and `pip install -r requirements.txt`.
- A model answers differently each time, so a case is "passed 2 of 3", not right or wrong.
- The report in `evals/results` (not in git) has every conversation. The checks look at tools and key words. Each case also names what to
  judge by reading.
- **At its end it prints a block for the text of the pull request.** The check **Real voice results** (`tools/voice_results.py`) fails when a pull request
  touches the voice and has no such block for the newest code. Commit before you run. [CONTRIBUTING.md](../CONTRIBUTING.md#tests-with-a-real-voice) has the steps.
- The owner's lines are clean computer speech. Real rooms, headsets and accents still need a person.

`tools/nova_history.py --aws-profile NAME` measures how much history Nova takes when a connection opens, what it still knows of it, and how much it
reads aloud in one turn. It costs money too.

## Rules

- **A fix or feature comes with an entry.** Write the behaviour in one or two sentences, then a test that failed before.
- **Do not remove or weaken an entry to make a change pass.** If the behaviour itself should change, ask the owner first.
- **A known failure** is marked in its test with `test.fail`. The run breaks when it starts to work: then remove the mark and
  the "Broken now" line.
- **Before a release** run the real voice cases and go through `--live` as well.
- The repository is public: invented examples only.
