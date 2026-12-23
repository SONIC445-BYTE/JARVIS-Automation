# JARVIS from your phone

**Built 23 Dec 2026. Off. Never tried with the real Telegram yet** (it needs a bot of yours and a PC); tested with a stand-in, 64 tests.

It uses a Telegram bot, because that is free and lets JARVIS ask for messages: nothing on the internet can reach the PC, and no port is opened. WhatsApp only offers this to businesses, through a paid service and a public server, so it isn't built.

## Setting it up (once, at the PC)

1. Close JARVIS and run `python -m AgentCore.remote.setup`.
2. In Telegram, make a bot with @BotFather and paste its token when asked. It is kept in Windows' own password store.
3. Put the key it shows into an authenticator app on your phone.
4. Send the bot the pairing code from the PC's screen, within five minutes.
5. Set `enabled: true` in `feature_flags/remote_access.yaml` and start JARVIS.

To undo it: `python -m AgentCore.remote.setup forget`.

## Using it

Send the six-digit code from the authenticator app, then what you want. "Lock" ends it; it also ends after 10 quiet minutes, or an hour.

| From a phone | |
|---|---|
| At once | open an app, the weather |
| After you answer yes | a reminder or alarm, the volume, closing an app |
| Never | typing, sending or reading messages, pressing buttons, files, searches, hospital records, patient lists, code, clinical anything |

Answers are fixed sentences ("It's open."). What is on the screen, in a note or about a patient is never sent, because the answers travel through Telegram's computers. For the same reason, don't write patient names to the bot. A weather question sends the place's name to a weather website.

## What protects it

- Two things are needed: the paired phone, and a fresh code. Each code works once. Five wrong codes lock it for 15 minutes, then 30, then 60...
- A stranger who finds the bot gets no answer at all.
- A message that arrives more than two minutes late (the PC was off) is not done; JARVIS says so and wants a new code.
- It never acts while someone at the PC is talking to JARVIS.
- It waits until nobody has used the keyboard or mouse for ten seconds.
- Every request is in the audit trail on the PC as "phone", without the words.
- Setting up again, or "forget", makes a new key. A lost phone, its authenticator app and old copies of the login file then stop working.

**Limits.** Someone who holds your unlocked phone has both the chat and the authenticator app. Telegram can read what you send. The PC must be on.
