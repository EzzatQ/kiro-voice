<!-- This text is public. No keys, no real names of computers, accounts, Bots or sessions, no real conversations. -->

## What changes

<!-- For the user first, then how it works if that is not obvious. Name the issue: "Closes #12". -->

## Tested

<!-- What you ran and what came out. For a page: the sizes you looked at. -->

<!-- Touches the voice? Paste the block "Real voice: ..." that tools/voice_evals.py prints at its end here, or write one line:
Real voice: not needed, because ... -->

## Not tested

<!-- Say it plainly, for example: a real call, a phone, another voice service. -->

## Checklist

- [ ] A new feature has a task spec in `docs/specs`, with its result, and a line in `docs/README.md`
- [ ] A fix or feature has an entry in `evals/behaviours.md`, with a test that failed before
- [ ] What the voice is told, may do or says changed: the results of its real voice cases are above, or I say that somebody else must run them
- [ ] `ui/dist` changed: stamped with `tools/stamp_build.py --dev`, and looked at on a computer, at phone size and in a low window
- [ ] What users notice is in `CHANGELOG.md`
- [ ] `tools/private_details.py` finds nothing, and I looked at new pictures myself
- [ ] No new permission in `app.json`, or its reason is above
