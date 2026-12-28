# Browser tests of the Kiro Voice pages

The real files of `ui/dist` in Chromium, inside a small stand-in for the Kiro Crew dashboard. No server and no network.

    npm ci
    npx playwright install chromium     # once; or KIRO_VOICE_CHROMIUM=<browser binary>
    npm test
    npm test -- settings -g "dark 390"  # a part of it

- `pages.spec.mjs`: the rules for every page (errors, width, axe, keyboard, contrast) in both themes and two sizes
- `settings.spec.mjs`: what Settings does
- `needs.spec.mjs`, `layout.spec.mjs`: what must stay within reach in a low window and on a phone
- `harness.spec.mjs`: the stand-in, and that the measures find planted faults
- `lib/`: `base.mjs` (answers requests from the files), `rules.mjs`, `measure.js` (runs in the page), `call-data.mjs`
- `harness/`: the stand-in: `index.html`, the fake SDK, and the backend in `fixtures.mjs`

`npm run refresh-tokens [-- <dist folder>]` takes the colours of an installed dashboard into `harness/host-tokens.css`.

`REACT_UMD=<node_modules> node call.shot.mjs <out folder> [part]` takes the pictures and checks whole calls. `python tools/evals.py` runs it too, and so does CI.
