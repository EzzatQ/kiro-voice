# Releasing

1. Write what changed under `## [Unreleased]` in `CHANGELOG.md`.
2. Run `python3 tools/release.py X.Y.Z`. It dates that section and sets the version in `app.json` and `ui/dist`. Add a one-sentence summary under the new heading.
3. If the pages changed, take the pictures in `assets/` again on a real dashboard: dark theme, 1440 x 900 at double size, invented sessions only, and three phone screens at 390 x 844 side by side in `phone.png`. `STORE_FONT=<Space Grotesk .woff2> REACT_UMD=$PWD/tests/ui/node_modules node tests/ui/call.shot.mjs assets store` makes the icon and the banners.
4. Run the tests and `python tools/evals.py`, go through `python tools/evals.py --live`, run `python tools/voice_evals.py` (it costs money), and open a pull request. Nothing can be pushed straight to `main`.
5. When it is merged, tag that commit: `git switch main && git pull && git tag vX.Y.Z && git push origin vX.Y.Z`. Do this on your own computer: GitHub refuses a tag from a coding agent in the cloud. The release workflow tests again and publishes the changelog section.
6. The app store installs a pinned commit, so ask for the new version there as well.
