# Opening the repository to contributors

**State:** in main since 2026-12-29. **Pull request:** #38.

## Goal

Anybody can change the app and send a pull request, with a person or a coding agent. All checks run on every pull request, and nothing personal becomes public by accident.

## Decisions

- **One set of rules for people and agents.** `AGENTS.md` holds the rules for agents, `CLAUDE.md` only includes it, and `CONTRIBUTING.md` is for people. Steps that belong to one kind of work are skills in
  `.claude/skills`.
- **A task spec for every new feature, in this folder.** So the reasons stay with the code. Features from before were written down afterwards from the changelog, the pull requests and the evaluation set.
- **The check for personal details holds no private names,** because it is public itself. It knows shapes. Names come from a list that each person keeps to themselves.
- **It reads every commit of a pull request,** not only the last state, because a removed text stays in the history.
- **It says where, never what,** because the log of a check is public.
- **CI has no key of a voice service.** Checks of pull requests run the code of that pull request, so a key there could be taken. Contributors run the voice cases with their own account, or the maintainer runs
  them before merging.
- `pull_request_target` is not used, for the same reason, and a test holds that in place.

## Result

- **Not tested:** a pull request from a fork.
- **Left:** the settings on GitHub, which only the maintainer can change. They are in [Settings of the repository](../repository-settings.md).
