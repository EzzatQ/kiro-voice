# The logo's look

**State:** in main since 2026-12-28. **Pull request:** #18.

## Goal

The logo is new, but the pages still drew the old character. The call page, the small control and the Voice tab should show the logo, in its purple.

## Decisions

- **One purple in the whole app, no green.** The app set no accent before and took the dashboard's, which is green by default. The colours are set once, on `.kv` in `ui/dist/parts.mjs`.
- The Talk button under a session stays as it is, because the dashboard draws it.
- The top of the band is slightly darker than in the icon, so that white words on it can be read.
- States: bright while the voice speaks, darker while it listens, grey when paused, yellow when something is wrong.

## Result

- **Tested:** automated tests in both themes at phone size, computer size and in a low window. The contrast check now reads gradients.
- **Left:** the pictures in `assets/` must be taken again on a real dashboard.

Behaviours: `logo-on-the-call-page`, `one-purple`.
