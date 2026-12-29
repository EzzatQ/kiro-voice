---
name: page-change
description: Change and check the pages in ui/dist. Use for any edit there, and when taking pictures of the app.
---
# Change a page

`ui/dist` is hand-written source. Plain modules with React from the dashboard, no JSX and no build.

1. Edit the file in `ui/dist`. Colours and shared styles are in `parts.mjs`: use the tokens there, never the dashboard's accent, which can be any colour.
2. Loading a new module: import it as `./name.mjs`. The stamp adds the version.
3. Add tests: logic in `tests/*.test.mjs`, what a user sees or presses in `tests/ui/*.spec.mjs`. Rules for every page are in `tests/ui/lib/rules.mjs`.
4. `python3 tools/stamp_build.py --dev`.
5. `cd tests/ui && npx playwright test --trace off`, and `REACT_UMD=$PWD/node_modules node call.shot.mjs <folder outside the repository>`. The second checks whole calls and takes pictures.
6. **Look at the pictures**: a computer, a phone (390 x 844) and a low window (1100 x 500), light and dark. Is the call within reach, is nothing cut off, do long names fit?

## What must stay true

- **Start call**, **End call** and what needs the user are always within reach, also in a low window.
- Nothing opens by itself while the user types or reads back.
- Colour is never the only sign.
- Text of sessions is shown as text, never as markup or a button of the app.
- A press on an approval counts only for the request on the screen. Read `docs/specs/approve-from-the-page.md` before touching it.

## Merging

Stamp lines conflict in almost every file. Merge the real changes, take either side of a stamp line, and stamp again. Never merge stamps by hand.

## Pictures for `assets/`

From a real Kiro Crew dashboard in dark mode, with invented sessions only. Do not draw parts of the interface that do not exist. `RELEASING.md` has the sizes. Look for names, accounts and addresses in every picture: no check
can read them.
