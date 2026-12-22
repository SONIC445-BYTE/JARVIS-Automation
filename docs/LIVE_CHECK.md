# One-by-one live check, 22 Dec 2026

Run `51046583706` on a fresh Windows PC (GitHub, Windows Server). Commands were given as text, so this checks the actions, not the microphone. Rerun: workflow `live-check`.

## Any app: 16 of 17 worked

One connector, no app-specific code. It listed the app's own buttons, pressed one, and saw the app change: Notepad, Calculator, Character Map, Task Manager, File Explorer, Settings, Paint, Registry Editor, Event Viewer, System Information, Resource Monitor, Control Panel, Remote Desktop Connection, Chrome, Edge, 7-Zip. **Services** was too slow (no answer in 100 seconds).

What this proves: it can find and press a named button. It does not prove whole tasks inside those apps, apps that need a sign-in, Microsoft Office, WhatsApp, or hospital software; none were on that PC. Typing into a named box is tested only with fakes so far.

## 45 built-in commands

| Result | Count | Which |
|---|---|---|
| Worked, and seen on screen | 14 | Notepad open and type; Calculator open and calculate; Google search; YouTube open and play page; Amazon open and search; Spotify open; Twitter open; Paint, Task Manager, Settings open |
| Worked, by the skill's own report | 5 | Weather; set, list and cancel reminders; list buttons |
| Done, but JARVIS couldn't confirm | 8 | Close Notepad, close Calculator, open and close File Explorer, open Chrome, go to a website, open Gmail, read Gmail (not signed in) |
| Failed | 1 | Play on Spotify (not signed in) |
| Not understood or refused | 4 | "open new tab" and "close tab" (**bugs**); "open powershell"; Microsoft Word (not on that PC) |
| Could not be tested there | 13 | WhatsApp and Telegram, app and web (4, not installed or not found); volume, mute, unmute, brightness, microphone, speaker (6, no such hardware); camera, image generation, hospital record (3, nothing connected) |

On a Chrome that had never been opened, every website command failed (run `51045086090`): the first-run screen is in the way.

## To fix

1. "open new tab" / "close tab".
2. Check on screen after closing an app, opening File Explorer, Chrome and Gmail.
3. The Chrome first-run screen.
4. WhatsApp Web and Telegram Web are reported "not installed", though they are websites.
5. Services: too many rows to read quickly.
