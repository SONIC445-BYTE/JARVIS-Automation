# The JARVIS app for Android

## Install (test version)
1. Open the release page on the phone and tap `JARVIS-phone.apk`.
2. Android asks whether the browser may install apps: allow it once. Play Protect may say that it doesn't know the maker; that is true, this is a test build.
3. Open JARVIS, type your name, choose the language. It asks for the microphone when you first talk to it.

Android 8 or newer. A newer test build doesn't go over an older one: uninstall the old one first (its notes and lists go with it).

## Alone on the phone
Reminders and alarms, timers, opening apps, search, calls and messages (you press Call or Send), notes, a to-do list, the day's overview, torch, volume, battery, sums, units, dates. In English, Hindi and Bengali, spoken or typed. "What I can do" in the app has examples to tap.

To make it the phone's assistant: More, then "Make me the assistant". The talk button for the home screen is in the same place.

## Ask anything
More, then "Online AI": tap "Get a free key", sign in at Google AI Studio (or Groq), make a key, copy it, paste it in the app, Save. After that JARVIS answers open questions too, in chats you can search, pin and delete. With + you attach a photo or a PDF.

With a free key the maker may use what you write to make its AI better, and people there may read it. Never write about a patient; JARVIS holds such sentences back, but it can miss one. It gives no doses, treatments or normal values.

## With JARVIS on the PC
1. Both in the same Wi-Fi. At the PC say "Jarvis, pair my phone" and "yes". A code appears on the PC's screen. If Windows asks, allow JARVIS on **private** networks.
2. In the app: My PC, type the code, Pair.

Then the phone shows what JARVIS does, has a Stop button, shows its simple questions, takes a few safe orders ("open Notepad", "remind me at 5 pm to call the lab", "volume 30", "close Notepad") and tells you when a job is done.

**Take control**: when a website wants to know whether you are human, or wants you to sign in, bring that browser window to the front and tap "Take control" on the phone. You see the window and tap in it. Escape at the PC ends it.

"Forget my phone" at the PC, or "Forget this PC" in the app, ends the pairing.

## What never goes to the phone
By itself JARVIS never shows the phone words that seem to be about a patient, messages to people or what it read on the screen. With "Take control" you see the page of the browser window in front, whatever it is (your mail too), but no page that looks like a patient's and no other program. Records, messages, files and code can't be touched from the phone.

## For developers
`phone/web` screens and understanding (`node phone/test/understand.test.js`), `phone/android` the Android side, `phone/preview.py` a page to look at in a browser. `.github/workflows/phone-app.yml` builds the app and tries it on an emulated phone (`phone/test/emulator.py`). The PC side is `AgentCore/phone_link`, its tests `tests/test_phone_link.py` and `tests/test_phone_door.py`.
