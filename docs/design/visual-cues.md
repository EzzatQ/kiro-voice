# Design: visual cues for calls

Written 2026-12-28. The user should see what the call is about, what waits elsewhere, and whether this is a good moment to move on.

## One line

One **topic line** on the call page and on the small control. Its words, border and buttons change together, so colour is never the only sign.

| The line shows | Meaning |
| --- | --- |
| Talking about, with a name | In the middle of a topic. Other updates are held and counted |
| Waits for your answer | The voice asked something |
| Good moment to move on | It is quiet. A bar shows how long until the next update is told |
| Staying here | The user asked to stay |
| Approval waits (yellow) | Work elsewhere is blocked |

- **"Stay on this" and "Next" pop up only when it is quiet and something waits.** Buttons that are always there would ask for attention during the talk.
- The first words for the line were "On this now". They were not understood, so it says "Talking about".
- The app sets the topic of an update, never the voice.

## By ear

Everything the line shows can be heard or asked for, because the phone may be in a pocket.

| Event | Sound |
| --- | --- |
| An update waits | One soft tick at the next pause. Several close together make one. It has a switch in Settings |
| An approval waits | A clearer double sound at once, and once more after a minute, because work is blocked |

## Cards

**New**, **Next**, **Heard but still open** and **Not confirmed**. The number on the line counts what is new.

## The minimized control

The floating control was in the way because it always stayed open. Minimized it is the logo as a round button, and only what needs the user pops up out of it: a
question, "Stay on this" and "Next", an approval, an error or a dropped call. Everything else only raises the number.

## Not built

- A card on the screen that folds when its topic is over.
- Later idea: a call where the display follows the talk and the voice brings up documents, diagrams or drawings. The app would draw them and the voice only
  describe them, so that text from a session can never add a button or approve anything.
