# Changelog

## [Unreleased]

### Added

- **Answer only my voice.** Set-up now asks if you want this, and learns your voice while you read a short text aloud. Then you test it without a call: talk, let somebody else talk, and see a yes or a no each time. Two limits set how strict it is. You can also do it later under **Settings, Who it listens to**. After that, what others say near the microphone no longer reaches the voice service. It runs on your own device. It is a filter, not a lock, and it is off until you teach it. The first use loads about 12 MB, once for each browser.
- **Confirm before sending works in every call.** It was only for Talk; now it also covers calls from the Kiro Voice page. If you had it on, messages from that page wait for your press on **Send** too. The voice cannot press it, also not when you say "yes".

### Fixed

- **A Bot that Kiro Voice has no access to.** Ask for one, and the voice now says that the Bot exists but access is missing, and where to tick it. It no longer says that it does not know the Bot, and it does not hand the work to somebody else. Tick the Bot during the call and ask again: it works at once. Kiro Crew shows the app such a Bot only if you have a chat with it. For any other name the voice says that it does not find it, and that access may be missing.
- **Getting through to the same Bot or session again.** The second time in one call, the voice could go straight back to Kiro Voice before you had said a word. Now you stay until you ask to go back.

## [0.2.0] - 2026-12-29

You can now interrupt the voice when it plays from speakers, approve from the call page, and talk to a session or Bot as if it were on the line itself; and with debug mode you can see why the voice did what it did.

**Try it and tell us.** This is an early version. What felt slow, wrong or confusing helps most: [Send feedback](https://github.com/EzzatQ/kiro-voice#send-feedback) says what to add for which problem. An issue on GitHub is public, and so is every file in it. Attach a debug log only if you made it with **Leave out what was said**, and read it first.

**New here?** You need Kiro Crew 0.17.0 or newer on macOS or Linux, and an AWS profile with access to Amazon Nova 2.5 Sonic or a key for Gemini, Grok or OpenAI. [Install](https://github.com/EzzatQ/kiro-voice#install) has the steps. Calls cost money, paid to the service that you choose.

**Coming from 0.1.0?** Press **Sync** (or **Update**) in the store. The app asks for no new permissions, and your settings and conversation stay. Hang up first. If you installed 0.1.0 from a registry, please update: that install could replace a package of Kiro Crew itself (aiohttp). This version no longer does. It does not put back what 0.1.0 replaced.

**Known limit.** In Talk, a pause of about three seconds in the middle of a request sends it as two messages. Nothing is lost, and the order is right.

**Not tested yet**

- Calls on a real phone. The pages are tested at phone size in a browser on a computer only. When a phone locks, its browser may cut the microphone.
- Grok and OpenAI Realtime in a real call. They have automated tests only.
- Most of what is new here in a real call. It has automated tests, and the voice's behaviour was tried in test conversations with Amazon Nova. With Gemini it may differ.

### Added

- **Take back or merge what waits.** Messages to a session or Bot that is still busy wait for their turn. Say "cancel the last queued message", "merge the queued messages" or "what is still waiting?". This works in a call from the Kiro Voice page, also while you are put through.
- Debug mode, under **Settings, Help**. It keeps a log of each call: the exact text the voice was sent, what it did, what was said, and why each thing happened. It reads as a conversation with the name of who spoke, and the technical steps are folded in between. For any moment, it shows everything the voice knew. During a call you can open the log on the call page and watch it grow, on a phone too. Logs stay on your Kiro Crew machine until you delete them, or are deleted after a number of days that you choose under **Settings, Saved data**, and you can share one as a text file, or choose several calls and get a zip file with the versions, the kind of computer and browser, and the app's log, with personal details replaced by labels or with everything that was said left out. It is off until you turn it on.
- **What the call is about, and when to move on.** One line on the call page and on the small control names the topic, counts what is new elsewhere and shows when an approval waits. When it is quiet, "Stay on this" and "Next" pop up. The cards under Needs you say what is new, next, heard but still open, or not confirmed.
- **A voice for each Bot and session.** Put through to one, you hear its own voice. The app picks them, and under **Settings, Sound** you can choose others for each voice service, or turn it off.
- A soft tick when an update waits for its turn, with a switch in Settings, and a clearer sound when an approval waits.
- **Dismiss anything under Needs you.** Each item has a × now, also questions and approvals. This only hides it in Kiro Voice, on every device: the session goes on waiting, the voice stops bringing it up, and it shows again when the session asks something new. "Undo" and "dismissed" bring it back.
- **Approve from the page.** What waits for your approval stands at the foot of the conversation. Open the card to read the whole request, where it comes from and why, then press **Allow once** or **Reject**, without going to that session. A press counts only for the request you see: if it changed or was answered elsewhere, nothing is sent. The voice still can never approve anything. Requests of Bots are answered in their own chat.
- The floating call control can be minimized to the logo. A question of the voice, an approval that waits and a dropped call pop up out of it.
- A link to the feedback form under **Settings, Help and credits**, and a guide to what is safe to post.

### Changed

- **The conversation has the whole page.** The rest stands behind one button: what the voice shows or what waits for you in full, then Needs you with one line each, and what is being worked on. It opens by itself for a new question or something the voice shows, and goes when that is settled, but never while you type or read back. Find and History are behind "Sessions". On a phone the same opens between the conversation and the keys, in place of the two tabs.
- A message to a busy Bot, or to a busy session that Kiro Voice did not start, now waits in Kiro Voice and appears in that chat when its turn is over. Kiro Crew does not let an app take such a message back once it is in the chat's own queue. It outlives the call and a restart; after three hours, or if it cannot go out, the voice tells you that it was not sent.
- A new logo: the purple call card with its eyes and waves.
- The call page, the small control and the Voice tab show the new logo: its waves move with the sound, and buttons, links, ticks and highlights have the same purple. The app no longer takes the accent colour of the dashboard, which is green by default.
- The README has a short demo video and a table of contents.
- **"Tell me more" gives you more.** The first telling of an answer stays short. When you ask for more, the voice goes on with what it has not said yet, part by part, up to the end of a long answer. You can also ask about one point or for the whole text. This works in a call from the Kiro Voice page and in Talk on a session. The app now keeps up to 40,000 characters of an answer, not 8,000.
- **One subject at a time.** In a call from the Kiro Voice page, news from other sessions no longer comes in between. It waits until you say "next", ask what is new, go to that session, or are silent for 8 seconds (20 after a question). Say "stay on this" to keep it waiting. An update that was cut off is told once more, and one you heard is not repeated.
- **Put through to a session or Bot, you talk to it.** The voice speaks as that session or Bot, in the first person, instead of about it. Talk on a session does the same. Until you go back, or ask, nothing about other sessions is said, opens or pops up: "Back to Kiro Voice" only shows how much is new there. It is told when you are back.
- Questions and approvals of sessions that you never used through Kiro Voice are now announced in a call too.
- An evaluation set, in `evals`: what must keep working, each with its tests. It runs in CI. `tools/voice_evals.py` also tries the voice's behaviour with a real voice model, by hand.

### Fixed

- An update that you talked over with Amazon Nova is told once more, as it should be. The late caption of the cut-off sentence counted as told.
- The voice no longer says twice in a row that something is on your screen.
- "Back to Kiro Voice" no longer leads straight back to the session when the name was misheard.
- Asked what it would choose, the voice of a session or Bot no longer makes up an answer. It tells what the session wrote, or asks the session.
- The waves at the top of the call are smooth again in a wide window.
- A card of a Bot under "Needs you" leads to its chat and shows its name, not an internal id.
- What sessions say shows without `**` and backticks on the cards.
- **You can interrupt the voice with speakers too.** The microphone was off while the voice talked. Now it stays on, and the app tells you from the echo of the voice. The voice is quiet as soon as you talk, also when the voice service needs seconds to notice; after a mere noise it goes on where it was. Speaking over an answer also stops it when the voice service has already sent all of it. If the voice stops by itself in your room, turn off **Stop when I talk** in Settings, under **Sound**. The debug log shows what stopped the voice.
- An install from a registry no longer replaces the aiohttp of Kiro Crew 0.17: the app now also works with version 3.13.4.
- In a low window, a long card on your screen no longer pushes "Start call" out of reach.
- On a narrow phone, "Open" is no longer cut off beside the line for an answer.
- A single "Needs you" card is no longer cut off in a low window.
- The time of the call no longer covers "Listening" in a call without a microphone, and who you talk to stays on one line, on a phone and in a window of medium width.
- When the connection drops, what was said stays on the screen, also in the small control.
- With Amazon Nova, the words of the voice show as soon as it starts to speak. Before, it could speak for ten seconds without a caption. Words that it did not get to say disappear.
- One answer of the voice shows as one line, also when it puts something on the screen in the middle of a sentence.
- A picture that you send along shows in the conversation. Before, only its file name was listed.
- A widget of a session on a card shows its title, with the code folded away.
- The words of the conversation no longer touch the line with the topic.
- The conversation no longer scrolls on into empty space.
- The small control grows for a question and comes back down after the answer, also a spoken one. Opened from the button for what popped up, it goes back to the button. In a call with a Bot or a session it shows the name in full.
- The voice is told to say what a task wants when it waits for your approval, not only that it waits.
- The voice is told not to start work for a plain remark, not to call something saved that was not, and to put a card on your screen before it says so.
- Asked for a story, the voice is told to tell one.
- When the connection to the page breaks during a call and comes back, the call is still on the same subject, and the voice goes on where it was cut off.
- The voice can take a card off your screen. It used to say so without doing it.
- An answer with a numbered list near its start reaches the voice in full. It got only the first 80 characters, and went round in circles when you asked for the rest.
- The voice is told not to repeat what it said while it was still looking something up.
- An update that you already replied to is not told again.
- Cut off in an update, and then asked to go on, the voice finishes it and does not tell it a second time.
- A session on the line that has only the start of its latest message looks in its own chat, and no longer offers to "ask the session". Asked about all of its work, it does not pass its latest message off as everything.
- Asked whether anything needs you, the voice is told to look first, and to correct itself when it spoke too soon.
- When a call drops, the log now says on both sides how long the connection was open and when something last came through.
- After a question of the voice it is your turn: an update on the same subject no longer follows at once, and "Good moment to move on" no longer shows while you wait for an answer.
- A session whose name ends with the name of a Bot is no longer mistaken for that Bot.
- Asked for more work while a task waits for your approval, the voice sends it on or says that it did not.
- "Talking about" shows the name of the Bot or session, no longer the start of your message to it, and it goes away when you go back to Kiro Voice or ask about all sessions.
- A question for one of your Bots goes to that Bot. The voice could start an ordinary session and still say that it had asked the Bot.
- The voice is told the dates of the coming days: it could give a task the wrong date for "tomorrow".
- Asked how your sessions stand, the voice is told to begin with the one that waits for you.
- A spoken "yes" to an approval is no longer sent to the session: the voice says that you must tap the card.

## [0.1.0] - 2026-12-27

First release: one call for all of Kiro Crew, with your existing sessions and Bots in it, and a conversation that goes on from call to call.

### Added

- **Orchestrator**: the voice starts sessions, answers their questions, asks Bots, looks things up in shared memory and can put you through to one task or Bot.
- **Task ledger**: lives in the backend, not in the call. Tasks keep running after you hang up, and untold news waits for the next call.
- **Amazon Nova 2.5 Sonic** through an AWS profile. The account is shown and confirmed first.
- **Calls over HTTPS**: audio goes through the dashboard's own address, so the browser can be on another computer than Kiro Crew.
- **Call page**: animated voice, task cards with replies, mute, speaker, captions, typing, pasting, files and @ mentions.
- **The voice answers in**: the language you speak, or always one language (Settings, Language). The old switch for this had no effect. Settings also says which languages Nova is made for.
- **An answer you give out loud is not lost**: when a session's question is still open after you spoke, the voice is told to send your answer, in any language. The check that it really sent what it says it sent now also knows Arabic, Hebrew, French, German, Spanish, Italian, Portuguese and Hindi.
- The voice knows today's date, stops steering you back to work when you are only chatting, and repeats a complaint about the app in one sentence so you can correct it.
- **New design for every page.** During a call the ghost fills the top of the call: in your accent colour while it speaks, grey when paused, yellow when it needs something from you. It names who you talk to, and that is also where you switch.
- **Set-up for a first call**: who runs the voice, who pays, a sound check without a call, and what you can say. The page asks Nova once if your account may use it, so a missing permission shows before the first call.
- **When something goes wrong**, the page says what happened, what to do and has the button for it: an expired AWS sign-in, no access to Nova, a blocked microphone, a lost connection, a reached limit.
- **Find and History**: one search over all your sessions and Bots, and one list of what finished and what changed. They replace the Bots list, Recent sessions, Finished tasks and Activity.
- A result you have not heard yet waits in **Needs you** until you dismiss it or the voice tells it.
- The floating call control shows the voice's question with its answer buttons, and says so when a call broke off while you were on another page.
- You can type a call without a microphone and turn it on later.
- **The conversation goes on from call to call**: what was said stays on the page after a call and after a restart, and the next call picks up from there (within a day). The last 400 lines are kept on your host, enough for a long call; Clear conversation removes them.
- The call page uses the whole window: three columns on a wide screen, two on a laptop, one on a narrow window or phone. What waits for you is shown as cards side by side, and the call stays in view.
- **A floating call control** on every other dashboard page, in place of Kiro Crew's bar: move it where you like, mute, pause, open or end the call, and read the last two lines.
- **Pause** holds a call: the microphone sends silence, the voice stops where it is and goes on from there, and news waits. With Nova, Gemini and Grok the voice connection closes a few seconds into a pause, so a pause costs nothing and does not count toward the daily limit. A paused call ends after 30 minutes.
- **Needs you** takes the free height of the page, scrolls in its own space and can be folded, and so can each card in it. The page remembers it; a card opens again when its session asks something new.
- **Your sessions on the call page**: every session with its state (waits for you, working and at which step, interrupted), the ones that wait first, each with Talk and Open.
- **Answer buttons**: when a task or session offers answers (`[OPTIONS: ...]`, a short list under a question, or a plain yes/no question), one press sends the answer. Tool approvals never get buttons.
- **Activity**: a short line for each step your sessions take while the page is open or a call runs. It stays between calls and after a restart.
- **On your screen**: the voice can show a command, code, a link, a list or a task's whole result on the page instead of reading it out.
- A link in a session's text is shown by its name instead of its Markdown code.
- Finished tasks show their whole answer, and a question shows the question instead of the start of the message or the sources under it.
- **New call page**: a ghost whose hem moves with the sound, the whole conversation as text, the length of the call and today's minutes, call keys with icons, and questions you can start a call with. Tasks are grouped into Needs you, Working and Finished; finished ones are one line until you open them.
- **Your existing sessions**: say "put me through to" one, or tell the voice what to write into it, also when Kiro Voice did not start it. Its answers are told. The voice cannot stop such a session or approve anything in it.
- **A Kiro Voice folder**: every session a call starts is filed there. The folder is made on first use, and you may rename or move it.
- **Status of every session**: the voice says who waits for you, who is working and what was said last, and can read one session's latest reply. Full replies are available for messages that arrive while the app runs; for older ones, the first 80 characters.
- **Get to know my Kiro Crew**: a button on the Kiro Voice page opens a chat of yours that reads your sessions, Bots and shared memory and writes the voice a briefing. Every call starts with it, and you can read, refresh or forget it on the page. Needs the new permission `chatLaunch`.
- **Bots without the Crew API**: where Kiro Crew keeps that API to its owner, the voice uses your existing chat with each Bot. Needs the new permission `memberThreads`, so the app must be turned on again after this update.
- **Talk to a Bot** from the Bots list on the Kiro Voice page. On Kiro Crew 0.18 the Talk button also shows on the Bots page itself.
- The log names each tool the voice used and whether it worked, without any content.

### Changed while it was built

- Needs Kiro Crew 0.17.0, before 0.18.0.
- New icon, and pictures for the app store.
- **Settings** has a menu that stays in place while the settings scroll. It shows only the key of the voice service you chose. "Check for problems" tests the service, your account and the connection in plain words.
- The Test voice tab is gone: the sound check needs no call and costs nothing.
- An answer that comes after the question changed is refused with a note, not sent to the wrong question.
- Opening a session's panel no longer ends a call that runs on the Kiro Voice page.
- The Bots list on the Kiro Voice page is folded away under "Talk to a Bot". The Talk button in a Bot's own chat needs Kiro Crew 0.18.
- In Talk, the voice now writes the request it sends to the session, and your own words go along with it. "Improve my prompts" is used only when the voice sends your words alone.

### Fixed while it was built

- A message to a Bot from the Kiro Voice page failed on most agent engines. It now goes into the chat you already have with that Bot. A Bot without a chat gets one clear answer: open its chat once.
- The voice connection was replaced in the middle of a long sentence, and the words said meanwhile were lost. The app now waits until you have finished, and what you say while a new connection opens is sent afterwards.
- The voice started a second session for a subject that already had one. It now goes on in the first, also after that one has answered, unless you ask for a separate session.
- When something did not work, the voice only said so. It now gives the reason and what you can do, and says when it does not know the reason.
- Long Gemini calls became more expensive with every turn, because all of the call was sent again each time. Gemini now keeps about the last 12,000 to 24,000 tokens.
- What was said in a call was saved only when the call ended. It is now saved every 10 seconds.
- Tasks are no longer marked failed while Kiro Crew restarts or updates. They are checked again when it is back, and tasks marked that way before are checked once after this update.
- A task that had answered before is no longer marked "The session never answered" after Kiro Crew restarted.
- The next call never knew how the last one ended, and Kiro Crew was not notified when a task needed you between calls: the app never noticed that a call was over.
- The voice went from one subject to another without saying so. It now names the new subject first.
- The call area on a wide page ended above the bottom of the window.
- A result that came after "a worker is checking" was never told. Kiro Voice now follows a session for three hours after its answer and tells what is new, in the call or at the start of the next one. It stops following when you go on in the session yourself.
- A stopped session could go on: a message still waiting in it started the next turn. A stop now takes waiting messages out first, checks that the session rests, and stops it again if a helper wakes it. A session you start again yourself is left alone.
- The voice could say "I sent it" or "I'll start a task" when nothing had gone out. It now hands over first and speaks after, and the app checks its words (English only) and has it correct itself.
- Connected to a Bot from the Kiro Voice page, nothing you said reached it ("no such task"). Your words now go to that Bot's chat, and its answers are told.
- Talk sent only the last piece of what you said when you paused in the middle, and sent words the way they were misheard. It now sends one complete request, and asks first when a sentence is cut off.
- Talk went deaf after the first answer: what a Bot or session said later on its own was never told. It now listens to it for the whole call.
- Talk on one Bot went on when you switched to another Bot on the Bots page.
- Reaching the daily minute cap, also in the middle of a call, now says what happened and links to the setting.
- A long answer turned into fast, scrambled speech after a while. Nova sends speech about six times faster than it plays, and the page kept only 10 seconds of it. The audio files now carry the build number too, so the browser cannot keep an old one.
- An answer could be told very late or never: news that met the renewal of the Nova connection (every 6 to 8 minutes) was lost. It now waits for the new connection, no renewal starts right after news, and news the voice does not take up within 6 seconds is given once more.
- An answer with links in it reached the voice as an 80-character preview.
- In Talk, a finished session is noticed within 2.5 seconds, before up to 6.
- Every follow-up question was sent to the session again. The voice now answers from what the session already said, then looks the answer up, and asks the session only if it is not there or you tell it to. It gets up to 4,000 characters of an answer, before 1,200, and keeps them when its connection is renewed.
- The Bots list also showed plain agents, under their agent names. It now holds only Bots, which have a private memory, under the names you gave them.
- A call ended at once when Nova's content filter disliked a word in the briefing or the task list (clone, mimic, imitate, impersonate, deepfake). The set-up chat is told to avoid them, the opening text rewords them, and any other refusal costs the background text, not the call.
- News was always told 20 seconds late with Nova: its caption arrives after its turn ended and marked the voice busy again.
- A session that simply finished could be taken for one that asked a question.
