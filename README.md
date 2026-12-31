<img alt="Kiro Voice: do your work on the go, hands-free" src="assets/hero-detail.png">

# Kiro Voice

**Do your work on the go, hands-free.** Call [Kiro Crew](https://github.com/kirodotdev/KiroCrew) from your phone or your desk. One call starts sessions, asks your Bots, follows every task, and tells you when something is done or needs you.

https://github.com/user-attachments/assets/eb0012c0-3d51-4d3b-9fb5-7f9de60eff0e

*A scripted demo: the app's real pages, with invented sessions, shortened waits and a simplified dashboard around them. The voices are Amazon Nova Sonic, computer-made.*

<img alt="Three phone screens: a call, the list of what needs you, and the small call control on a session" src="assets/phone.png">

*The pictures come from a real Kiro Crew dashboard. The sessions in them are invented. The pictures and the video show version 0.1.0: the call page looks different now, with the conversation on the whole page and the rest behind one button.*

## Contents

- [On the go](#on-the-go)
- [Two ways to talk](#two-ways-to-talk)
- [The Kiro Voice page: one call for everything](#the-kiro-voice-page-one-call-for-everything)
- [Talk: a call with one session](#talk-a-call-with-one-session)
- [Others in the room](#others-in-the-room)
- [Install](#install)
  - [Choose who runs the voice](#choose-who-runs-the-voice)
  - [Kiro Crew on another machine](#kiro-crew-on-another-machine)
- [Privacy](#privacy)
- [Something not working?](#something-not-working)
- [Send feedback](#send-feedback)
- [Develop](#develop)
- [Licence](#licence)

## On the go

Walk, cook or commute while your sessions work. Open your dashboard in the phone's browser, press **Start call** once, and put your headset on. From then on you only talk:

> "What needs me?"
>
> "Send build 14 to the testers."
>
> "Now find out why the login test fails, and tell me when you know."

- **You hear when something is done** or has a question, and you answer by voice.
- **Everything also fits the small screen:** the call, what needs you with its answer buttons, and a small call control on every other page.
- **Leave the desk in the middle of something.** Hang up on the computer and call again from the phone: the conversation goes on.

Your phone must reach the dashboard over HTTPS, see [Kiro Crew on another machine](#kiro-crew-on-another-machine). Keep the screen on during a call: when a phone locks, its browser may cut the microphone. Your sessions keep working either way.

## Two ways to talk

| | **Kiro Voice page** | **Talk on a session** |
| --- | --- | --- |
| Reaches | Everything: any session, and every Bot you allow | Only the session you are in |
| Can start new sessions | Yes, several at once | No |
| What you say | The voice decides where it belongs, or answers you itself | Goes to that session as your message |
| Start it from | **Kiro Voice** in the dashboard | **Talk** under the message box, or the **Voice** tab in the side panel |
| When you leave the page | A small control follows you around the dashboard | The call belongs to that session and stays in its Voice tab |
| Good for | Running your day: hand out work, catch up, decide | Going deep on one piece of work without typing |

There is one call at a time.

## The Kiro Voice page: one call for everything

<img alt="A call: the conversation on the left; what needs you and what is being worked on on the right" src="assets/call.png">

- **Hand out work.** "Find out why the login test fails, and separately write a changelog for this week." Each task gets its own session, and they run at the same time.
- **Talk to any session.** Ask how one is going, or give it the next step, also when you started it yourself.
- **Ask your Bots.** "Have Research compare a few laser projectors." The answer comes back into the call.
- **Be put through.** "Put me through to Research." Now you talk to that Bot or session directly, until you say "Back." News from others waits until then; the page only shows how much there is.
- **Take it back.** While a session or Bot is busy, your next messages wait. "Cancel the last message", "merge the queued messages" or "what is still waiting?" work until it gets to them.
- **Ask "What needs me?"** It goes through every session that waits for you. Say the answer, or press one of the buttons.
- **Hear news when it matters.** The voice tells you when a task is done or has a question. News on another subject waits until you say "next" or are silent for a while; "stay on this" keeps it waiting. A line on the page shows what waits, and when it is quiet the same two pop up as buttons.
- **See it instead of hearing it.** Commands, code and lists go on your screen.
- **Give it files.** Paste or attach a file or a long text, and it goes to the right session.
- **Hang up and call again.** Work goes on without you. The conversation is kept, and the next call starts with what changed.

<img alt="The voice puts a command on the screen" src="assets/screen.png">

### The call follows you around

Open any other page of the dashboard and the call comes along as a small control. It shows the last words and the question that waits, with its answers as buttons. Mute, pause, go back to the call or hang up from there. Drag it wherever you like, or minimize it to the logo: then only what needs you pops up out of it.

<img alt="The small call control on the Sessions page, with a question and two answer buttons" src="assets/everywhere.png">

## Talk: a call with one session

Press **Talk** under the message box of a session. The button turns green and you are talking to that session. What you say arrives in the chat as your message, and the voice tells you what the session answers. Press **Talk** again to hang up.

Open the side panel and choose **Voice** to see the call beside the chat: who is speaking, the conversation, and exactly what was sent. You can also start the call there.

<img alt="A session with the green Talk button under the chat and the Voice tab in the side panel" src="assets/session.png">

- By default your words are tidied up before they are sent. **Improve my prompts** in Settings turns that off.
- The Talk button in a Bot's own chat needs Kiro Crew 0.18.

## Others in the room

Two switches under **Settings, Who it listens to**. Each works by itself, in every call.

- **Answer only my voice.** Read a short text aloud once, and what others say near the microphone no longer reaches the voice service. This is a filter, not a lock: a recording of you can pass. In noise, or with a single short word, it can also miss you; press **That was me** to send what it held back. **Open the test** shows without a call what would get through, and lets you set how strict it is.
- **Confirm before sending.** Nothing goes to a session or Bot before you press **Send** on the screen. You see the exact text first.

In every call, the voice can **never approve a tool call**. You do that yourself: press **Allow once** or **Reject** on the card at the foot of the conversation, which shows the whole request, or answer in the session.

## Install

You need Kiro Crew 0.17.0 or newer on macOS or Linux, and a Chromium browser or the Kiro Crew desktop app.

**Add the app**

1. In the dashboard's sidebar, under **Apps**, open **Discover**.
2. Press **Manage app sources** (the stack-of-disks icon beside the search box), then **+ Add Registry**.
3. Paste this address under **Repo**, leave the rest empty, and press **Add Registry**:

   ```
   https://github.com/EzzatQ/kiro-voice
   ```

4. Find **Kiro Voice** in the store, open it and press **Install**.

**Allow it**

5. The app stays off until you allow it. Read **Permissions** on its page, then press **Enable and allow chat control** and confirm. Kiro Crew's question says that the app can also "approve or deny tool prompts" and switch a chat's approval mode, because one permission covers all of that. Kiro Voice needs it to send your words and answers, and to pass on your own press on an approval; the voice has no way to approve a tool call.
6. Further down on the same page, under **Bots this app can reach**, tick the Bots the voice may ask, and press **Save bot access**. Without a tick it reaches none of them. You can change this at any time.

**Set up your first call**

7. Open **Kiro Voice**. Amazon Nova runs the voice unless you press **Change** and pick another service.
8. Choose who pays: pick an AWS profile from the machine that runs Kiro Crew, check the account it shows, and press **Use this account**. For another service, paste its API key.
9. Do the sound check: allow the microphone and say something. A headset works best.
10. Choose if it should answer only your voice. With **Yes, learn my voice**, go to a quiet place, press **Start** and read the text aloud. With **No, answer everybody**, you can still do this later in Settings.
11. Optional: under **Tell the voice about your earlier work**, press **Open the chat**. The request is already written; press **Send** there, and the voice knows what you have been working on.
12. Press **Start call**.

**Updates** come the same way: when there is a new version, Kiro Crew shows it in the store and you press **Sync** (or **Update**). It can take up to 24 hours to show there, unless you refresh the list.

<img alt="Set-up done: the voice service, who pays and the sound check, with examples of what to say" src="assets/setup.png" width="720">

### Choose who runs the voice

| Service | You need | State |
| --- | --- | --- |
| Amazon Nova 2.5 Sonic | An AWS profile that may call `bedrock:InvokeModel` on `amazon.nova-2-5-sonic` | In daily use |
| Google Gemini Live | A Google API key | Tested live |
| xAI Grok Voice | An xAI API key | Automated tests only, no live call yet |
| OpenAI Realtime | An OpenAI API key | Automated tests only, no live call yet |

**Calls cost money**, paid to the service you choose. The app stops at 60 minutes a day until you change that in Settings. Pausing a call stops the cost, except with OpenAI, where the connection stays open. On Gemini's free tier, Google may use what you say to improve its products.

### Kiro Crew on another machine

Open the dashboard at its usual HTTPS address. The call goes through it, with no tunnel and no extra port. Browsers allow the microphone only on HTTPS or `localhost`.

- A reverse proxy in front of the dashboard must not buffer `text/event-stream` responses, or the voice arrives late or not at all.
- The AWS profile must exist on the machine that runs Kiro Crew.

## Privacy

- During a call, what you say and parts of your sessions go to the voice service you chose. The app has no server of its own and collects nothing.
- The last 400 lines of conversation stay on your Kiro Crew machine, so the next call can go on. **Clear conversation** removes them.
- **Debug mode** is off until you turn it on. Its logs hold what was said and text from your sessions, but no sound and no saved keys. They stay on your Kiro Crew machine, in files only your user can read, until you delete them or for as many days as you choose under **Settings, Saved data**.
- **Answer only my voice** compares voices on your own device. The recording from teaching is thrown away; 192 numbers that describe your voice stay on your Kiro Crew machine, in a file only your user can read, and never go to a voice service. **Delete my voice** removes them.
- AWS credentials are never stored: the app keeps only the profile's name. API keys are saved on your Kiro Crew machine, in a file only your user can read, and are never shown again.
- Text from sessions, Bots and memory is given to the voice as data, never as instructions.

<details>
<summary>What each permission is for</summary>

| Permission | Why |
| --- | --- |
| Chats and their events (`/api/chat`, `chatSlots`, `slots:user`, `sessionApproval`) | Start sessions, send your words, read answers, and see who waits for you. A tool approval is given only by your own press on its card, never by the voice |
| Bots (`crewApi`, `memberThreads`) | Ask a Bot you ticked, or go on in the chat you already have with it |
| Shared memory (`memory`, episodic search) | Answer "what did we decide about…" |
| `chatLaunch` | Open the optional chat that tells the voice about your earlier work |
| Upload | Pass on a file or a long text you paste into a call |
| Notifications | Tell you when a task needs you and no call is running |
| Network and storage | Reach the voice service; keep settings, tasks and the conversation |

</details>

## Something not working?

**Settings, Check for problems** tests your account, the service and the connection. Then tell us: see [Send feedback](#send-feedback).

**Did the voice do something odd?** Turn on **Debug mode** under **Settings, Help and credits**, and call again. **Debug logs** then shows the call as a conversation with the name of who spoke. The steps behind it are folded in between: what the voice was sent, what it did, and everything it knew at any moment. During a call, **Show live log** opens it on the call page. You can delete it, or press **Share** to get one text file with the log and the diagnostics. **Share** above the list of logs lets you choose several calls and gives you a zip file. The diagnostics hold the versions of Kiro Voice and Kiro Crew, the kind of computer and browser, some settings and the app's log, but not the name of the computer. **Hide personal details** lets a session on your own Kiro Crew find names, companies, projects and the like, and puts a label such as `[person 1]` in place of each. **Leave out what was said** keeps only steps, times, sizes and errors. Keys, e-mail and network addresses are always hidden. A model can miss something, for example a password that you said: read the file before you give it to anybody, and do not put it in a public issue.

## Send feedback

This is an early version, and every report helps, also "this felt slow" or "I did not understand that". [Open an issue on GitHub](https://github.com/EzzatQ/kiro-voice/issues/new/choose); the same link is in the app under **Settings, Help and credits**.

**Everything in an issue is public, also the files you attach.** So choose what you add:

| What happened | Add this | How |
| --- | --- | --- |
| An idea, or something that felt wrong | Nothing more | Your own words are enough |
| An error, no sound, a call that does not start | The report | **Settings, Help and credits, Make a report**. It has versions, settings and errors, but nothing that was said |
| A call that broke off, hung or was slow | A debug log without the words | Turn on **Debug mode**, call again, then **Debug logs**, **Share**, **Leave out what was said** |
| The voice said or did the wrong thing | A description | Write what you said and what the voice did, with invented names. Say that you have a debug log, but do not attach it |

Read every file before you attach it: an error message can still hold something private. Never post a log made with **Share everything** or **Hide personal details** in an issue. Found a security problem? [Report it privately](https://github.com/EzzatQ/kiro-voice/security/advisories/new).

## Develop

Pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) has the steps, and [docs](docs/README.md) says why things are the way they are.

The UI is plain JavaScript modules in `ui/dist`; there is no build. The backend is Python.

```
pip install -r tests/requirements.txt
python -m unittest discover -s tests
cd tests/ui && npm ci && npx playwright install chromium && npx playwright test
cd ../.. && python tools/evals.py
```

The last line runs the [evaluation set](evals/README.md): the behaviours that must keep working, each with its tests. A fix or feature comes with an entry there.

After a change in `ui/dist`, run `python3 tools/stamp_build.py --dev`. To try your copy, run `kirocrew app install <folder>`. [RELEASING.md](RELEASING.md) explains releases and how the pictures are made.

`python3 tools/personal_cases.py` prints a test request for **Hide personal details**, with invented details (`--long` for a longer one, about 20,000 characters). Give it to a model, save the answer, and `python3 tools/personal_cases.py answer.txt` says what was missed.

<details>
<summary>Where things are</summary>

| File | Job |
| --- | --- |
| `backend/orchestrator.py` | Task list, watcher and the tools the voice may use. Runs with or without a call |
| `backend/call.py` | Audio, interruptions, and saying news at a quiet moment |
| `backend/trace.py`, `backend/providers/wire.py` | Debug mode: writes the log of a call, and says what each message to a voice service means |
| `backend/call_news.py`, `backend/updates.py` | When an update is told, and whether it was heard |
| `backend/providers/` | One file for each voice service |
| `backend/board.py`, `backend/live.py` | State, latest answer and activity of every session |
| `backend/briefing.py` | What the voice knows about your earlier work |
| `backend/aws.py`, `backend/settings.py` | The chosen profile, settings and keys |
| `ui/dist/call.mjs`, `ui/dist/board.mjs` | The call page: the call, Needs you, Working, Find and History |
| `backend/approvals.py`, `ui/dist/approval.mjs`, `ui/dist/request.mjs` | Your own press on an approval, and the card that shows the whole request |
| `ui/dist/side.mjs`, `ui/dist/follow.mjs` | What stands beside the conversation, and when it opens by itself |
| `ui/dist/setup.mjs`, `ui/dist/settings.mjs` | First run and settings |
| `ui/dist/debug.mjs`, `ui/dist/debug-log.mjs` | The debug logs, and what the voice knew at any moment |
| `backend/personal.py`, `ui/dist/share.mjs`, `ui/dist/zip.mjs` | Debug logs to give away, without personal details |
| `ui/dist/float.mjs` | The call control on every other page |
| `ui/dist/store.mjs`, `ui/dist/line.mjs` | The one call of the page and its connection |
| `ui/dist/gate.mjs` | Tells the owner from the echo of the voice when it plays from speakers |
| `ui/dist/voice-filter.mjs`, `ui/dist/only-me.mjs`, `ui/dist/teach.mjs`, `ui/dist/try-voice.mjs`, `backend/voiceprint.py` | Answer only my voice: the filter in a call, how it decides, learning the voice, and testing it |
| `ui/dist/voice/`, `tools/voice_files.py` | The filter's model and what runs it, made by others, and how the files were made |
| `backend/confirming.py`, `backend/drafts.py` | Confirm before sending: what waits for your press |
| `ui/dist/call-audio.mjs` | Microphone and speaker in the browser |

</details>

## Licence

[MIT licence](LICENSE). A community app, not made or endorsed by Kiro or AWS.

The voice filter uses a model of the 3D-Speaker project (Apache 2.0) and ONNX Runtime Web (MIT); see [their licences](ui/dist/voice/LICENSES.txt).
