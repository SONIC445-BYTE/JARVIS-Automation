# One-by-one live check, 22 Dec 2026

Run `51049828062` on a fresh Windows PC (GitHub, Windows Server), after the independent review failed the first version. Commands were given as text, so this checks the actions, not the microphone. App presses went through the real path: the sentence, JARVIS's question, then a yes. Rerun: workflow `live-check`.

> **Rerun `51054317601` at `7e32d0b9`:** 13 apps pressed and the change seen (Edge and Event Viewer now included), 3 can't tell (Task Manager, Resource Monitor, Chrome), Services still too slow. "New tab", "close tab" and "go to example.com" failed honestly: Chrome was not in front at that moment (it was later in the same run). One **false success**: a second "close notepad" said "closed" when only the save prompt had gone; a Save As window seems to have been open afterwards. Fixed after that run, with a test. The tables below are from the earlier run.

## Any app: 17 tried

| Result | Apps |
|---|---|
| Pressed, and the change was seen (12) | Notepad, Calculator, Character Map, File Explorer, Settings, Paint, Registry Editor, System Information, Control Panel, Remote Desktop Connection, Chrome, 7-Zip |
| Pressed, but the app's screen changes by itself, so JARVIS says it can't tell (3) | Task Manager, Event Viewer, Resource Monitor |
| Did not work (2) | Services (no answer in 100 seconds); Edge (a hidden character in its name; fixed after this run, not re-run) |

The first version reported 16 of 17. Three of those proved nothing, because their screens change without any press.

This proves it can find and press a named button. It does not prove whole tasks inside those apps, apps that need a sign-in, Microsoft Office, WhatsApp or hospital software; none were on that PC. Typing into a named box is tested only with fakes.

## Built-in commands (48 lines, 45 different)

| Result | Which |
|---|---|
| Worked, and seen on screen (15) | Notepad open and type; Calculator open, calculate, close; Google search; YouTube open and video page; Amazon open; Spotify open; Twitter open; Paint, Task Manager, Settings open; Notepad opened again |
| Worked, by the skill's own report (4) | Weather; set, list and cancel reminders |
| Attempted, not confirmed (9) | Open and close File Explorer; open Chrome; go to a website; new tab; close tab; open Gmail; read Gmail; type in Notepad a second time |
| Failed (3) | Close Notepad with unsaved text, twice (it was asking whether to save; JARVIS says so once, and the second time couldn't find the window); play on Spotify |
| Not proven (1) | Amazon search: the title was only a web address, which JARVIS wrongly accepted. Fixed after this run |
| Not understood or refused (3) | "open powershell" (now refused on purpose); Microsoft Word (not on that PC); "what can I press in notepad" (JARVIS said Notepad wasn't open) |
| Could not be tested there (13) | WhatsApp and Telegram, app and web (4); volume, mute, unmute, brightness, microphone, speaker (6, no such hardware); camera, image generation, hospital record (3, nothing connected) |

On a Chrome that had never been opened, eight website commands failed (cancelled run `51045086090`), probably because of its first-run screen.

**Unsaved text was probably lost.** After "close notepad" left Notepad open, JARVIS typed the next text without being able to read the document, and Notepad was then gone. The likely cause is that the typing answered the "Save?" prompt; the log doesn't show the prompt itself. JARVIS now types nothing when it can't read the document or sees that prompt.

The run was on commit `246a945e`. Later commits changed the code it tested; see the execution log for reruns.

**Not for real patient records yet.** If a record screen keeps one title and also changes by itself, a switch to another patient between question and yes can't be noticed. Nothing in the code enforces this limit.

## To fix

1. Closing an app with unsaved text: ask "save or not?" instead of leaving it on the prompt.
2. Check on screen after opening File Explorer, Chrome and Gmail, and after tab commands.
3. The Chrome first-run screen.
4. WhatsApp Web and Telegram Web are reported "not installed", though they are websites.
5. Services: too many rows to read quickly.
