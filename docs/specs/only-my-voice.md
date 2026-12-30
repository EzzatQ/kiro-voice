# Only my voice, and only with my press

**State:** in review. **Pull request:** #42. The design was reviewed before building; what the review changed is worked in below.

## Goal

In a shared room anybody near the microphone can talk to Kiro Voice and start or change work. Two settings close that, each on or off by itself, both off at first:

- **Answer only my voice.** The app learns the owner's voice at set-up. What others say near the microphone never reaches the voice service.
- **Confirm before sending.** Nothing the voice wrote or passes on is sent until the owner presses Send. Today this exists only in Talk, not in calls from the Kiro Voice page.

The first keeps others out most of the time. The second is the one that holds when the first is wrong, or when somebody plays a recording.

## Decisions

### Part 1: Answer only my voice

#### What was tried first

A demo page with the same filter was tried by the owner in an office. Others were never let in. The owner was missed at times: short words, and with others talking close by. After a repair (it goes on learning during the call) the owner was content.

Measured with public recordings: with voices behind the owner nearly as loud, 28% of the owner's words came through, 94% in quiet. With learning during the call, 13 of 26 people were recognised in that noise instead of 5; others 0 of 650. Single words of half a second are too short to be sure of.

- **It runs in the page, not in the backend.** The sound of others then never leaves the device. In the backend it would need onnxruntime and numpy, and one way of installing puts an app's packages into Kiro Crew's own Python, where another numpy could break something. Price: about 12 MB of files, loaded once for each browser, and work for the phone's processor.
- **Model:** CAM++ "zh_en common advanced" of the 3D-Speaker project (Apache 2.0), the best of seven that were compared. Runtime: onnxruntime-web 1.22.0 (MIT), one thread. Both ship in `ui/dist/voice/` with their licences: the app must work without asking another server.
- **How the files fit into Kiro Crew.** Its server gives out an app's page files only with certain endings (no `.wasm`, no `.onnx`) and up to 8 MiB each, and an update of an app must be fetched within 30 s. So the weights are kept as 8-bit numbers and turned back into full ones when the model opens (28 MB become 8; no difference in the comparisons above), the runtime is packed, and both are text in `.json` parts. `tools/voice_files.py` makes them from the originals and checks their sums.
- **The worker starts from a `blob:` address.** Kiro Crew forbids scripts loaded as a worker straight from an app's folder to do anything; a worker made by the page has the page's rules, and those allow WebAssembly.
- **Nothing is loaded while the switch is off.** When it is on, loading starts with the Kiro Voice page or with the call, whichever comes first. The parts are kept in the browser's Cache storage under the model's name, so an update of the app does not load them again.
- **Where it sits:** microphone, then the echo gate that exists, then the filter, then the line. Echo of the voice is silence before the filter sees it. It covers every call: Kiro Voice page, Talk, the small control, because all go through `Line`.
- **How it decides**: speech is held back; after 1.2 s of speech the first comparison, then every 0.4 s; alike enough (0.46) twice in a row: everything held goes out at once, and what follows goes out as it comes. Two low scores in a row: somebody else goes on, and it closes. A word under 1.2 s is judged when it is over (0.7 s of quiet), with a lower limit (0.35, at first 0.20) within 8 s after a sentence that was recognised in full. The time in which the voice talks does not count, so "stop" or "yes" after a long answer is still short of nothing. A short word never starts these 8 s anew: otherwise somebody else could go from one short word to the next. While something is held or refused, frames of silence go out in its place, so the voice service keeps its sense of time (the echo gate does the same).
- **The loudness logic runs in the page's own thread and never waits.** Only the comparison runs in a worker. Each answer names the piece of speech it belongs to, and sound leaves in the order in which it was spoken. On a slow phone comparisons are made less often instead of piling up.
- **The rest of the app hears that somebody speaks before it is known who.** Otherwise a sound cue or news would start in the middle of the owner's first word. That message carries no sound. Over the voice there is an early look after 0.5 s: if it could be the owner (0.20), the voice goes quiet at once, and goes on where it was if it was somebody else.
- **It learns during a call** from long sentences it is clearly sure of (0.60, at first 0.52). What was taught at set-up always counts for half. This lasts for the call, also over a broken line, and is not saved, so an error cannot grow from day to day.
- **Loading is not failing.** While the model loads, the microphone stays off, the page says so, and it opens by itself.
- **If it cannot run, the microphone stays off.** A notice says that the voice filter did not start, with the button "Talk without it in this call". Letting everybody in silently would be worse than no filter.
- **"That was me".** When speech was refused that was a little like the owner (0.25), the call page and the small control show for 10 s "Held back: 2 seconds that did not sound like you", with this button, and a soft sound. A press sends exactly that piece. It teaches the filter nothing: a press on somebody else's words would let them in for the whole call. What is clearly somebody else gives no notice.
- **Push to talk goes past the filter:** whoever holds the key is at the owner's computer. A pause does not.
- **Teaching:** set-up asks "Should it answer only your voice?" after the sound check. After a yes it first sends the owner to a quiet place and shows the text, and the microphone opens only with "Start". The owner asked for this after the first version, which offered teaching with a button and did not name the quiet place. Settings teach in the same way. The owner reads a text aloud, or talks about anything in any language, until 12 s of speech are collected; then the test begins (below). At first one more sentence tried it out of sight; the test shows the same and more. Refused when the pieces do not sound like one person. The same microphone settings as in a call.
- **The voice print is kept on the computer that runs Kiro Crew,** in the app's data folder, readable only by the owner's account, one for computers and one for phones, because microphones differ. A device uses its own kind, else the other. It is 192 numbers; the recording is thrown away. It is never sent to a voice service, not in debug logs, reports or shared files. "Delete my voice" removes it and turns the switch off.
- **Debug mode** logs for each piece of speech: let in, held back or released by a press, its length, by which rule and limit, every comparison, and whether the filter learned from it. No sound.

#### Stricter, after the first real call

In the first real call with this filter, 4 of the 11 turns that came through were somebody else's. Two of them were short words that passed only the lower limit, with scores from 0.25 to 0.28; the owner's own short words had 0.51 to 0.56. The other two were long sentences that passed the full limit at some moment. The log kept only the last score, so why was partly a guess.

- **A short word after the owner needs 0.35.** 0.40 kept out a little more, but missed the owner more often with others talking (70% instead of 82% came through).
- **Two looks in a row, not one.** In the measurement below this alone changes little. It stays because one look can be luck, and costs 0.4 s in which the speech is held, not lost.
- **Learning needs 0.60**, so that the voice of somebody who passed by luck is not learned. In the measurement this alone changes little too.
- **The limit for sentences stays at 0.46.** 0.55 halves what gets through of very similar voices (9% to 5%), but with others talking the owner's sentences then come through in 89% instead of 95%, and in much noise in 48% instead of 72%. No number is right for everybody, so the owner can set it.

Measured with the app's code and public recordings of single words (Speech Commands, CC BY 4.0) joined to sentences: 24 owners, each against 2 people picked without regard to their voice and the 2 most similar of 47. Percent that came through:

| | Before | Now |
| --- | --- | --- |
| Owner, sentence, quiet / others 15 dB below / 8 dB below | 100 / 96 / 74 | 100 / 95 / 72 |
| Owner, short word soon after, same | 100 / 96 / 68 | 97 / 82 / 38 |
| Anybody, sentence, same | 0 / 0 / 0 | 0 / 0 / 0 |
| Anybody, short word soon after the owner, same | 12 / 18 / 9 | 0 / 7 / 2 |
| Very similar voice, sentence, same | 11 / 12 / 8 | 9 / 10 / 5 |
| Very similar voice, short word soon after the owner, same | 49 / 47 / 18 | 7 / 11 / 2 |

#### Testing it, and the owner's own limits

- **A test without a call,** right after teaching in set-up and at any time in Settings, asked for by the owner after the first real call. It is the demo's screen: two lanes, a yes or no for each thing said, its score, and what it needed. It runs the same filter as a call, on the device, and costs nothing.
- **Two limits,** one for a sentence and one for a short word soon after the owner, from 20 to 70 of 100. A short word never needs more than a sentence, so one limit takes the other along. What was said before is decided again when a limit moves, so nobody has to say it all once more. "Wrong" marks a mistake, and the mark goes when a limit repairs it.
- **They are saved as settings** (`voiceMatch`, `voiceShort`) and count from the next call, on every device. One pair for computers and phones, although their microphones differ: simpler to explain, and it can be split when somebody needs it.
- **Left out of the demo's screen:** playing back what was said.

#### What it cannot do

It is a filter, not a lock. Somebody who goes on right after the owner without a pause gets through for up to about 2 s, and the last 0.8 s of somebody who spoke right before the owner can go along. A recording or a copied voice can pass, and so can somebody who sounds very alike. Others talking at the same time as the owner go through with them. Settings say this in one sentence.

### Part 2: Confirm before sending, in every call

- **One switch for all calls.** The switch that exists, `confirmBeforeSending`, now also covers calls from the Kiro Voice page. Who had it on for Talk gets it there too: the name says so already.
- **What waits:** `start_task` and `send_to_task`, also while put through to somebody, and also when the owner typed to the voice, because the voice words it anew. Not what the owner pressed or typed on a card. Reading, listing, showing cards and going to somebody need no press. Stopping a task and taking back a waiting message need none either: they must be quick, and they start nothing. Settings say so.
- **First the plan, then the sending.** Each way of sending is split in two: finding out where it goes, with every check and the exact text, and carrying that out. With the switch off, one follows the other at once. With it on, the plan waits on the card and is carried out as it stands after the press. (First idea, dropped: running the voice's tool call again after the press. It could find another target by then.)
- **The voice gets "waits for the owner's press",** never "sent". The reminders that make the voice call a tool again when it only claimed to have sent something are silent while a card waits.
- **The card** is the one Talk has, with the name of the session or Bot, or "a new session: title". The press carries a one-time code that only the page gets; the voice has no tool to press it.
- **Several at once:** "Do A, and separately B" gives two cards, one after the other; the first says "1 more after this". At most 3, each for 120 s from when it was made: something old must not go out.
- **Changing one's mind:** new text for the same target takes the place of the old, and the voice is told what was replaced, so that no wish is lost without a word.
- **An answer to a question** goes out only while that question stands. A new question in between refuses it. The voice also gets a tool to drop what waits.
- **After the press** the voice hears that it was sent, and says nothing or a word. After Cancel or 120 s it hears that nothing was sent.
- **A line that breaks** keeps what waits on the Kiro Voice page, and shows it again when the call is back within that time. Hanging up drops it.

### Settings

A new section "Who it listens to" with both switches. "Confirm before sending" moves there from "Talking in a session".

### Tests

- Filter logic with made-up scores: held, let in, somebody else goes on, short word soon and late, a refused start before the owner, slow comparisons, failure closes the microphone, "That was me".
- The voice print of a fixed sound in Node equals the one from the Python reference.
- In a browser with the same page policy and file rules as Kiro Crew: the model opens and compares.
- The simulation with public recordings (not in the repository) must not get worse than the demo.
- Backend: nothing reaches Kiro Crew before the press, for each of the ways of sending; wrong or used code; two waiting; new text for the same target; no reminder to send again; expiry; broken line; typed and pressed answers go at once.
- Browser tests: teaching, switches, notices and the card, on a computer, in a low window and at phone size.
- Real voice (Nova): the voice says that a press is needed and never claims it was sent; two tasks at once; "no, leave that"; it copes with speech that arrives in a burst after silence.
- For a person: an office, a phone, other languages.

## Result

- Both parts are built as described above, with a set-up step, the section "Who it listens to" in Settings, and the notices on the call page and the small control.
- **Tested:** the automated checks, among them the model opening in Chromium under Kiro Crew's page and file rules, and the pages at computer and phone size and in a low window. With public recordings and the app's own code, words of the owner that came through: 94% in quiet, 91% with noise 15 dB below the voice, 80% at 8 dB, 23% at 3 dB. Of others: 0%, 0%, 2.9%, 0%.
- **The stricter rules and the test screen:** automated tests, the measurement above, and the screen at computer and phone size and in a low window. Not tried by a person yet.
- **Not tested:** the stricter rules in a real call, a phone, Safari, an office with this version, other languages, and voice services other than Nova.
- **Left:** in loud surroundings the owner is missed often. "That was me" and push to talk help there. The repair of short results that are told twice is work of its own.
- **Real voice (Nova):** the five new cases passed 28 of 30 runs, nine older cases 9 of 9, once each. Nothing went out before the press, and the voice never claimed that it had. Both failures, in `confirm-on-the-line`, told a result twice: an answer under 2 s counts as heard only when it has three longer words of the news in it, and "Done. The message is orange." has two. `main` does the same without this feature.

Behaviours: `only-my-voice`, `confirm-before-sending` in `evals/behaviours.md`.
