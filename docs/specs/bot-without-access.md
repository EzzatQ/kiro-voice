# A Bot without access

**State:** in main since 2026-12-31. **Issue:** none. **Pull request:** #45.

## Goal

The app reaches only the Bots that the owner ticks under "Bots this app can reach", on its page in Kiro Crew. Asked for another one, the voice said that it does not know that Bot and got confused. It should say
that the Bot exists, that access is missing, and how to give it.

## Decisions

- **What the app can know.** Kiro Crew leaves Bots without a tick out of the list it gives an app, on purpose, so that an app can not learn which others exist. But the app may see the owner's sessions, and the owner's
  chat with a Bot is one of them. A Bot that has a chat and is not in the list exists without access.
- **No other way to the names.** The page runs in the owner's browser, where the whole list may be in reach. Not used: it would go around a limit that Kiro Crew sets for apps. No new permission is asked for.
- **For any other name the voice does not guess.** It says that it does not find the Bot, that a Bot without access can be hidden from it, and where access is given.
- **The tick counts for the chat too.** The app may write into the owner's chats with Bots, also without a tick. It does not: the owner reads "The app reaches only the bots you tick here". When Kiro Crew gives the
  app no list at all, the chats are used as before.
- **The answer of the tool says what to say,** with the names of the page and the button. That kept the voice from making things up in earlier features.
- **The voice is told these names when a call begins,** so that it does not start an ordinary session for work that was meant for such a Bot.
- **The list is read again when a Bot without access is asked for.** So a tick during the call works at once.
- **The app asks for 100 Bots instead of the usual 20.** Otherwise the 21st Bot with a tick would be called one without access.

## Result

- Built as decided. Choosing such a Bot on the page gives the same explanation in short.
- **Tested:** automated tests with a stand-in for Kiro Crew. Five real voice cases with Nova passed 3 of 3, three of them new: put through, work for such a Bot, and a Bot that the app can not see. Asked again after the
  tick, the voice connected in the same call.
- **Seen when reading them:** asked to pass on work, the voice says that it has no access yet and to ask again. It does not add in words that nothing was sent.
- **Not tested:** a real Kiro Crew, and Gemini, Grok and OpenAI.
- **Left:** a button on the page that opens the place where access is given.

Behaviours: `bot-without-access`.
