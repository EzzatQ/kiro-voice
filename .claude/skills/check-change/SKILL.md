---
name: check-change
description: Run every check of this repository and report the result honestly. Use before saying that a change works, before opening a pull request, and after merging main.
---
# Check a change

1. `python3 --version` must be 3.12 and `node --version` 22. If not, get them first (for example with `uv venv --python 3.12`). Other versions make some tests fail falsely.
2. If `ui/dist` changed, run `python3 tools/stamp_build.py --dev`.
3. Run these. They do not depend on each other, so the first four can run at the same time:

   ```
   ruff check .
   python -m unittest discover -s tests
   node --test tests/*.test.mjs
   python tools/private_details.py
   cd tests/ui && npx playwright test --trace off
   python tools/evals.py
   ```

   The browser tests and `tools/evals.py` both start browsers. Run them one after the other.
4. When something fails, repair the cause and run only what failed until it passes. Then run everything once more if you changed anything else.
5. Go through the checklist in `.github/pull_request_template.md`.

## Report

- What passed, what failed, what was skipped, and what no test here can show: a real call, a real Kiro Crew, a phone, how a voice model behaves.
- A failure that was there before is still a failure: check it on `main` and say so.
- `known` in the evaluation set is a fault that is listed. `BROKEN` is new.

## When `private_details.py` finds something

It says where, not what. Look at that line yourself. Do not repeat what you find in a commit message, a pull request or a log. For a key, tell the person at once to replace it at its service. Take other things out of
the commit they are in, because a later commit leaves them readable. Do not rewrite commits that others have, or that are in `main`, without asking.
