# Calls on a phone: what happens when it locks

Checked on 2026-12-26 against browser source code and bug trackers. **Nothing here has been tried on a real phone yet.**
The test script at the end is how to find out.

## Short answer

A web page cannot promise a call that goes on behind a locked screen.

| Where | Locked call works? | How sure |
|---|---|---|
| iPhone, Safari tab | **Probably yes**, while the microphone is on and not muted. Open iOS 27 bugs can make it silent. | WebKit engineers say so, users report it. Not measured by us. |
| iPhone, home-screen web app | **No.** The microphone is reported lost at once. | Several reports, none on iOS 26 or 27. |
| Android, Chrome tab | **No.** The microphone goes silent after about 5 seconds. | Repeated by Chromium testers on several phones. |
| Android, installed web app | **No.** Same engine, so the same limits. | Our conclusion; little direct evidence. |

So Kiro Voice keeps the screen on during a call, and comes back by itself when you unlock.

## What each part does

"Documented" is the browser maker's words, docs or source code. "Reported" is a bug report. "Guess" is our reasoning.
Most sources do not separate locking the phone from switching apps; assume both act alike unless the table says otherwise.

| | iPhone, Safari tab | iPhone, home-screen app | Android, Chrome tab or installed |
|---|---|---|---|
| Microphone (`getUserMedia`) | Goes on; a phone call stops it (documented, 2020 [1]). On iOS 27 it can go silent while it still says it is live (reported, 2026-09 and 2026-11 [2][3]) | Lost at once (reported, 2023-12 [4], and 2024-10 [5]) | Silent about 5 s after the page is hidden, back after unlock (reported, 2024-10 [6], and by a tester on Android 15, 2025-09 [7]) |
| Web Audio, worklets | Stopped in the background, unless the page sets `audioSession.type` to `play-and-record` (documented in source [8]) | Same code; useless without the microphone (guess) | Keeps playing (reported [7]); a page that is silent may be frozen after 1 min (documented in source [9]) |
| `<audio>` | Keeps playing. Since iOS 27.3 a hidden page cannot start sound after 10 s of silence (documented in source [10]) | Keeps playing since 15.4 (reported) | Keeps playing (reported [7]) |
| Streaming `fetch`, repeated POSTs | Go on while the microphone is captured (documented [1]) | Stop with the page (guess) | Go on while the page makes sound, else stop after about 1 min (documented in source [9]) |
| WebRTC | Same microphone rules (guess) | Same (guess) | Stays connected, but sends silence (reported) |
| Screen wake lock | Since 16.4, 2023-03 (documented) | Since 18.4, 2025-03 (documented [11]) | Yes (documented) |

A wake lock only stops the phone locking *by itself*. The side button still locks it, and the browser may refuse the
wake lock when the battery is low [12]. What iPhone Low Power Mode does to it is unknown.

## Options

| Option | Effort | What it gives | Limits, battery, privacy |
|---|---|---|---|
| **Wake lock, and come back after unlock** | Small, **built** | The phone does not lock during a call. After a lock or lost signal the call returns, with the same conversation | The screen stays lit, which costs battery. Nothing is heard while locked, except perhaps in a Safari tab |
| **Pocket screen** | Small | A black page that ignores touches, so the phone can go in a pocket during a call | Needs the wake lock. On OLED screens black saves power. The phone is unlocked in the pocket |
| `<audio>` element and Media Session | Medium | Call controls on the lock screen, where supported | Does not bring back the Android or home-screen microphone |
| WebRTC | Large | Copes better with bad networks | Same microphone rules, so it does not solve this. Needs new ports or a relay server |
| **Native app** | Large | The only dependable locked call in an app | iPhone: background audio mode and native microphone code. Android: a foreground service with a notification. Store or sideload releases |
| Phone number you call | Large | Works on any locked phone, and in a car | Costs per minute, the phone company carries the audio, needs a public address and a check of who is calling |

**Recommendation:** ship the wake lock with automatic return. Add the pocket screen next: it gives hands-free use on
every phone for little work. Build native audio only if calls must go on with the phone really locked.

An iPhone app that only wraps the web page is not enough: it needs the background audio mode, and most likely
its own microphone code.

## What the prototype does

- Keeps the screen on during a call on a phone, not while paused. If the phone refuses, the call page says so.
- After an unlock it checks the connection, starts sound again, and opens the microphone again if the phone took it or
  left it silent.
- If the connection was lost it calls back, keeps your mute, and does not say hello again. News you missed is told.
- It never opens a microphone behind a locked screen. Away longer than the quiet-call limit (3 minutes unless changed),
  it does not call back: it shows "Continue call".
- While the page is hidden only words keep a quiet call open. Street noise does not.
- In Safari it asks for `play-and-record`, so a locked call has a chance to go on.

Known limits:

- News spoken while the phone slept may count as told. It is still under "Needs you".
- Other people's words near a locked phone keep a Safari call open. iPhone shows its orange microphone dot.
- If the phone throws the page away, the call does not come back.
- A call about one session loses the voice's short-term memory of it when it reconnects.
- Typed calls keep the screen on too.

## Test on a real phone

Start this on the machine that runs Kiro Crew. 

```bash
tail -f "${KIROCREW_HOME:-$HOME/.kiro/crew}"/apps/kiro-voice/data/logs/backend.log | grep -E 'module=call|voice (started|stopped)|stream (accepted|closed)|sent nothing'
```

Do it in: an iPhone Safari tab, an iPhone home-screen app, an Android Chrome tab. Write down the phone, its system
version and the browser version. Reload the page first so it has the new code.

| # | Do | Expect | Look for |
|---|---|---|---|
| 1 | Start a call. Do not touch the phone for 2 min (auto-lock at 30 s) | Screen stays on | `awake-on`; no `hidden` |
| 2 | Lock with the side button. After 10 s say "what time is it?", unlock, ask again | The second question is answered. If the first is too, locked calls work here | `hidden`, `visible after 10s`, `woken` |
| 3 | The same for 1 min, asking at 45 s | The call goes on or comes back within a few seconds | `visible after 60s`, then `woken`, or `dropped` and `back` |
| 4 | Lock 5 min without talking | The call has ended; "Continue call" shows and works | `voice stopped: idle` or `gone` |
| 5 | Lock 5 min and talk once a minute | Safari tab: maybe goes on. Others: as 4 | As 3 or 4 |
| 6 | Ask something long, lock while it speaks | See whether the voice goes on | `play=` in `visible` |
| 7 | Mute, lock 1 min, unlock | Still muted | `back` or `woken` |
| 8 | Switch to another app for 10 s, then 1 min | As 2 and 3 | The same |
| 9 | Repeat 2 and 3 with a Bluetooth headset | Sound returns to the headset | `mic=live`, `sound=0s` |
| 10 | Take a phone call during a call, then return | The call comes back | `mic-lost`, `mic-silent` or `woken` |
| 11 | Turn on Low Power Mode or battery saver, repeat 1 | Unknown | `awake-on`, `awake-refused` or `awake-released` |

Reading `visible after 60s mic=live capture=running play=running link=1 sound=58s`:

- `sound=` is how long ago the microphone last gave anything. Close to the lock time means it was silent while locked;
  `0s` means it was heard all along.
- `mic=ended` means the phone took the microphone.
- `capture=` or `play=` other than `running` means the phone stopped Web Audio.
- `mic-silent` means the microphone still gave nothing after unlock and was opened again.

A page writes at most 20 log lines a minute, so leave a minute between tests.

## Sources

1. [WebKit 204681](https://bugs.webkit.org/show_bug.cgi?id=204681), WebKit engineer, 2020-03-23
2. [WebKit 325272](https://bugs.webkit.org/show_bug.cgi?id=325272), 2026-09-25, comment 2026-10-26
3. [WebKit 332401](https://bugs.webkit.org/show_bug.cgi?id=332401), 2026-11-19
4. [WebKit 239602](https://bugs.webkit.org/show_bug.cgi?id=239602), comment 2023-12-26
5. [WebKit 226620](https://bugs.webkit.org/show_bug.cgi?id=226620), report 2024-10-19
6. [Chromium 374374232](https://issues.chromium.org/issues/374374232), 2024-10-19
7. [Chromium 406162248](https://issues.chromium.org/issues/406162248), 2025-03-25, tester comment 2025-09-16
8. [WebKit `AudioContext.cpp`](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/Modules/webaudio/AudioContext.cpp), read 2026-12-26
9. [Chromium `page_scheduler_impl.cc`](https://source.chromium.org/chromium/chromium/src/+/main:third_party/blink/renderer/platform/scheduler/main_thread/page_scheduler_impl.cc), read 2026-12-26
10. [WebKit commit a09645c2ee47](https://github.com/WebKit/WebKit/commit/a09645c2ee47), 2026-09-30
11. [Safari 18.4 features](https://webkit.org/blog/16574/), 2025-03-31
12. [Screen Wake Lock, W3C](https://www.w3.org/TR/screen-wake-lock/), 2026-10-29
