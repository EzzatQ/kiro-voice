---
name: task-spec
description: Write or finish the task spec of a feature in docs/specs. Use before building a new feature, when a feature changes in a way that reverses a decision, and when it is done.
---
# Task spec

A spec keeps the reasons of a feature with its code. One page, plain words. It is public.

## Before you build

1. Look in `docs/README.md` for a spec or a design of the same subject. If there is one, change that one.
2. Copy `docs/specs/TEMPLATE.md` to `docs/specs/<short-name>.md`. State: planned or being built.
3. Write the goal: what the user can do afterwards, and what is in the way today.
4. Write each decision with its reason. Ask the person you work for when a choice changes what users get. Do not invent a reason: write "reason not recorded".
5. Add a line to the table in `docs/README.md`. `tests/test_docs.py` fails without it.
6. When a decision reaches beyond this feature, put it into `docs/design` and link to it.

## When it is done

1. Write the result: what was built, what was tested with which outcome, what was not tested, what is left.
2. Name the entries in `evals/behaviours.md`.
3. Set the state and the numbers of the pull requests, in the spec and in `docs/README.md`.
4. Keep decisions that were changed, with why. That history is the point.

## Keep out

Names of people, computers, accounts, profiles, Bots and sessions, real conversations, links to private chats or documents. Describe what somebody asked for, not who said it when.
