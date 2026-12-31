# Talk opens the side panel

**State:** in review. **Pull request:** #47. **Design:** [Visual cues](../design/visual-cues.md).

## Goal

After a press on **Talk** nothing showed the call until the user opened the side panel and chose Voice there. The Voice tab should open by
itself. When it is closed, the small control should take over, as on other pages. Both should say whose call it is: a session, a Bot, or
Kiro Voice itself.

## Decisions

- **The app presses the dashboard's own controls.** Kiro Crew (looked at up to 0.19.0) has no call with which an app can open its tab. The app sends the
  event of the dashboard's own shortcut for the side panel, then uses the tab, or "+" and "Kiro Voice" in its menu. It finds them by marks that
  0.17, 0.18 and 0.19 all have. When Kiro Crew gets a call for this, `ui/dist/voice-tab.mjs` is the only file to change.
- **Each control is pressed once at most, for three seconds at most.** What the user does meanwhile wins: a panel closed while it opens stays closed.
- **When it does not work, the small control shows the call.** A later Kiro Crew can move its controls. The call must never depend on them.
- **Only for a call that begins.** When the settings are missing or the service does not answer, nothing opens.
- **The small control shows whenever the Voice tab is out of sight,** also when another tab of the panel is in front. It is hidden while the tab opens, so that it does not
  flash up. "Open the call" brings the tab back.
- **Closing the panel does not end the call. Leaving the chat still does.** A call with one session belongs to its chat, as before.
- **In a call with one session the small control says nothing about other sessions.** Such a call is about that session only.
- **The name stands on its own line** with the word "Session" or "Bot" before it. The general call is called "Kiro Voice"; put through, the line names who is on the line. The minimized control
  has the name under the logo, but not in the general call: the logo already says that.
- **The keyboard focus goes to the tab.** It would stay on "+", where Space, the key to talk, opens the menu again.
- **In a split view** the panel belongs to one of the chats. For another chat it stays closed, and the small control shows the call.

## Result

- Built as decided, in the pages only. What the voice is told, may do or says did not change.
- **Tested:** automated tests with a stand-in for the chat at computer size, phone size and in a low window. Also a real Kiro Crew 0.19.0 dashboard, for a session and a
  Bot, at computer and phone size in a browser, with a stand-in for the voice service.
- **Not tested:** a call with a real voice service, a real phone, a running Kiro Crew 0.17 or 0.18 (only their source was looked at), and a split view.
- **Left:** ask Kiro Crew for a call with which an app opens its own tab.

Behaviours: `talk-opens-the-voice-tab`, `whose-call-it-is`, `talk-button-and-panel`, `floating-control`, `minimized-control`.
