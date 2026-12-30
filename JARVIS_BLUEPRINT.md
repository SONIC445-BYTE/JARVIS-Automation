# JARVIS Blueprint — Canonical Reference

**Version:** 3.59 · **Date:** 2026-12-30

> ## ⚠ READ FIRST — custody and companion file
>
> **This file has a companion: `JARVIS_EXECUTION_LOG.md`.** The blueprint holds *decisions and direction*. The execution log holds *what was actually done, what was found, and how each claim was verified* — including verification failures this project already suffered and the standing rules that came from them. **An agent looping on the blueprint alone does not have enough context to work safely. Read both.**
>
> **Custody rule.** Both documents must live **inside the JARVIS-Automation repo, tracked in git.** They previously existed only in a chat-side outputs directory, which meant the reviewing agent and the implementing agent each edited a private copy and neither could see the other's — edits appeared to land and were simultaneously absent. **This is not hypothetical — it happened twice.** Once when a completed fix (S0-E8) was reported done while sitting unpushed. Again when two independently-edited copies of *this file itself* diverged in `Downloads/` before either was ever committed — see the execution log's incident record. **If these files are not tracked in the repo, fix that before doing anything else.** Never edit a copy outside version control.

**Reference of record:** the `Dissection` repository. All major architectural decisions are taken against it.
**Verified against:** commit `e63d86dc` on `phase-2-adapter-wiring` (JARVIS-Automation). Test baseline re-established at `e813ecb8` on `fix/phase-1-baseline` (v3.20).

> **Open items noted 22 Dec (Planner rows 26–28):** (1) the Boundary Ledger will be the evidence for widening autonomy, so it should become tamper-evident (hash-chained like the audit trail) — not built; (2) the Ledger's hash key is per PC, so counts from several PCs can't be merged — fine for now; (3) the clinical-fact answer check must be measured on real output of the local model before any claim about it; (4) the FHIR harness has only been tested against OpenMRS demo data in a container — a harness test, not validation against a real hospital; findings on that data (no ICD-10 codes, no discharge disposition) describe the demo data, not hospitals; test against Bahmni's own distribution when possible; any real hospital connection stays BLOCKED pending Ayan, and everything it returns is clinical-class data (local only, never cloud); (5) messages read from WhatsApp/Telegram/Gmail are clinical-class by default (local only, never sent to a cloud model) and reading them always asks.

> **What changed in v3.59.** **Nothing gets lost in an update** unless the owner says so (standing rule 8 in the execution log; `phone/KEPT.json` with its test for the phone app). **Questions first:** JARVIS asks one to three short questions when something is missing and before every bigger job, never for secrets, and never in the middle of an answer that has already read a website. **One line shows what it does**; all steps and the website stand behind it. The same three hold for the PC when its turn comes. **The patient gate:** an ending is only a guess: it may make a sentence medical, it never clears a word of being a name, and what JARVIS knows beats it (changed with the owner's yes, 30 Dec); a fault is fixed at its cause and measured on whole lists, not on the word somebody noticed. Build order 0.6 to 1.5 approved by the owner on 30 Dec 18:02 (sheet, tab "Build order").
>
> **What changed in v3.58.** **The phone app has its own browser** (`Site.java`, `browse.js`, `look.js`), the first part of "does whole jobs, and you watch" in the owner's order. Rules for whoever goes on with it: the website never gets a bridge to JARVIS; the AI only names steps and only goes where it was shown a link, where the person pointed, or to a front page; a check for humans, a sign-in, a password, a code and a card belong to the person; what the person had in their hands is read only after their tap; text from a website is never an order. Next: clicking and filling in, with a tap before anything is sent, bought, booked, posted or deleted; then the PC in the same way.
>
> **What changed in v3.57.** **The online AI on the phone may name jobs for the phone** (owner, 30 Dec): this ends the rule of v3.55 that an answer never starts anything. Rules for whoever adds a job: the AI only names it, `JOBS` in `phone/web/app.js` checks every detail and does it; what reaches other people, costs money, deletes something or goes to the PC waits for a tap each time; with a picture or a PDF anywhere in the chat everything waits; the AI gets back only "done" or "not done". Next, in the owner's order: the browser in the app that he can watch and take over, then the PC in the same way.
>
> **What changed in v3.56.** **The phone app updates itself** from this repo's Releases page (`Update.java`); each release still needs the owner's yes and is signed with his lasting key (secret `JARVIS_APP_KEY` in the environment `release`, used after his tap on GitHub). **Owner decision, 30 Dec:** the online AI on the phone answers medical study questions, marked "for study only"; the PC still gives no clinical facts, and the patient gate stays as it is.
>
> **What changed in v3.55.** **The phone app can ask an online AI** (Google Gemini or Groq, the owner's own free key). This is the first online AI anywhere in JARVIS. Rules for whoever adds to it: every text passes `JarvisGate.why` and `.fact` (the PC's own rules, carried over by `tools/phone_rules.py`), only what the person typed or attached is sent, a picture needs a yes each time, an answer is text and never starts anything. The PC still has no online AI. The owner chose all features of the app himself on 30 Dec (Sheet, tab "App").
>
> **What changed in v3.54.** **There is a phone app** (`phone/`, `AgentCore/phone_link`, guide in `docs/PHONE_APP.md`): useful alone, and the owner's hand on the PC in the same Wi-Fi. It takes the place of the Mobile Trust Companion sketched in `docs/companion_app_scaffold.md` for everything below clinical writes; those stay impossible from a phone. Rules for whoever adds to it: text for the phone goes through `door.words()`, a question is answerable there only if its words are shown there, a new kind of order needs the owner's yes, and "are you human" checks are done by the person, never by JARVIS. Not built, shown as "coming soon": the wake word on the phone, an AI model for open questions, reaching the PC from outside the Wi-Fi, calendar, e-mail, the camera, files, an iPhone.
>
> **What changed in v3.53.** **JARVIS can be stopped at any moment** (`AgentCore/halt.py`): one press of Escape, or the word "stop", while it thinks, speaks or acts, and a line on the screen shows that it is working. Rule for every new connector and skill: call `halt.check()` before anything that changes something and wait with `halt.sleep()`; a test enforces it for the connectors. Stopping is not undoing.
>
> **What changed in v3.52.** **The patient-or-general gate exists now** (`AgentCore/stays_here.py`). §3.7b said since July that the routers "already tag every request as clinical or general"; they never did. JARVIS has no online AI yet, so the gate stands in front of what is there: look-ups (and their Wikipedia fallback), searches and posts on websites, pictures made online, the weather's place name, RHINAL. Two rules: **(1)** only words the person says may leave the PC; the screen, files, messages, records, photos and lists never do, and neither does anything whose origin isn't named. That is a lookup, and as good as the word "said" that each way out writes itself: whoever builds one that carries other words must name their origin. (The one kept thing that goes out is the home town, for the weather.) **(2)** What the person says stays too when it points at a patient (a bed, "my patient", "his potassium", age and sex next to medicine), and a sentence about health stays when it has a word JARVIS doesn't know. That is how names are found, without a list of names; somebody whose whole name is ordinary words can be missed. It can only hold back. No "send it anyway". A test lists every file that imports a network library and fails when a new one appears; web pages also pass the gate at the one place where an address is opened. **Ollama's own online models** answer at the same address on this PC as local ones; JARVIS and the camera now leave them out, and `local_http` refuses them. The session declaration of Mode C (§PG-001: undeclared counts as clinical) is not wired; it is due with the first online AI (task 15) and before a real clinic.
>
> **What changed in v3.51.** **The code-writing part (Level6) is off, and now on purpose.** Its file had said `enabled: true` since 23 July, but the start in `jarvis.py` looked for a line `mode:` that the file never had, so no order could ever start it. Every sentence in this document or the log that calls it reachable from an order is wrong for that time. Now one switch counts for everybody (`AgentCore/code_writing.py`, `enabled` in `feature_flags/level6_engine.yaml`), it says off, and the file names what must be done before a person turns it on: Undo, the attack tests, the stronger test box. When it is on, only an order the router knows as one about code starts it, not a word like "fix". Asked for code in words the router knows, JARVIS says that this part is switched off. Closes D10.
>
> **What changed in v3.50.** **The owner chose what is built next** (24 Dec, confirmed list; 29 Dec, start): 120 items now, 28 later, in this order: safety gaps, the brain (any AI model through one plug, chosen after a look at the PC), working as an agent, the whole PC, voice, memory, connections, the doctor's day, launch. The list with its state is the tab "Tasks" of the shared sheet. By his decision this replaces the Stage 1 priority list of 22 Dec, and the sentence that JARVIS is not a general agent. One item per session. His word on models: JARVIS builds no model of its own.
>
> **The immutable tier is now code** (`AgentCore/own_files.py`). It is stricter than the table in Phase 3d: inside JARVIS's own folder the code-writing part (Level6) may only **add**: a new ability (`AgentCore/skills`), a new connector (`platform_adapters`), or something in `projects`, its practice folder (not the test box and the safety copies, which also lie there). Outside `projects` it changes no file that is there, because many abilities hold their own question ("Press …? Say yes or no") and a list of forbidden files would never be complete. So "an existing skill, after a yes" from the table above is not possible for now; and a new one is not in use until a person adds it to the list. A yes does not change it, and nobody is asked. **Limit:** it guards files; an approved ability that runs inside JARVIS could still change JARVIS while it runs. That needs the stronger test box.
>
> **What changed in v3.49.** **One timeline per stay has a practice form** (Stage 2; `discharge_board.story`): what happened with a bed's discharge, in order, with who said it and what came from the hospital's test system. It reads the signed event log and adds nothing to it. The timeline of a whole stay, from admission on, waits for part 2.3.
>
> **What changed in v3.48.** **Phase 3b has its first form:** several questions in one sentence are looked up at the same time, and one without an answer stops no other (`agent_loop._questions`). Orders that use the screen stay one after the other: one mouse, one keyboard and one front window make them dependent, so more helpers would not make them faster, only riskier. A coordinator between agents (the `jcode` pattern) is needed only when there are independent long jobs away from the screen, such as reading a hospital's system for several wards; that is part 2.3 and later.
>
> **What changed in v3.47.** **"Show me once" is built** (`platform_adapters/show_me.py`), the one piece of JVMA that needed none of its five layers. It keeps a button's *name*, not its place, so Relative Geometry and Dynamic Adaptation are not needed for apps that give their buttons names; for apps that draw their own screen it can't help. New rule for skills: when an order was not done and JARVIS only offers help, the result says so (`not_done`), so no chain of orders can count the offer as a step that was done.
>
> **What changed in v3.46.** **Visible Memory has its first form** (`AgentCore/about_you.py`): a closed list (what to call you, your city, your own words for apps) and the jobs with a name; shown with its date, forgotten one by one or all at once, encrypted on this PC. Nothing clinical has a place in it, which is the answer to UNK-001 for now: JARVIS owns what is about the *person at the PC*, never what is about a patient. **Hypo- and hyper- words are asked about before they are written down** (`WakeService/high_low.py`): both ears made the same mistake in 4 of 6 cases, so a second ear is no safeguard there. **The spoken voice was measured** (`tools/voice_out/`, branch `voice-out`): Qwen3-TTS is too slow for a normal PC, Supertonic's licence forbids medical advice, Kokoro and Windows' newer voices both work; which one is the owner's choice by ear.

> **What changed in v3.45.** **Phase 3d has a first, small form: jobs with a name** (`AgentCore/jobs.py`). "When I say morning round, open Chrome and then show the practice list." A job is a list of orders JARVIS already understands, kept encrypted on this PC after the person heard it and said yes. It writes no code and gives no permission: every order goes through the same plan, questions and gates as if it were said. JARVIS points out a job it was asked for three times, once, and only for plain orders. Skills that are *written* (new code) stay as designed: proposal, review, merge. On the discharge board, a word and the system's entry from the same role are one source, not two.

> **What changed in v3.44.** **Stage 2, part 2.2 is built: the discharge board can be filled from a hospital's TEST system and compared with it, read only** (`AgentCore/hospital/hospital_facts.py`). What the demo system really records was looked up first (`tools/hospital_survey.py`): it can speak for three of the nine steps, namely may go, medicines for home, has left. So the other six need people, in any hospital whose system is like it. Two rules came out of the v3.2 pharmacy case: a "no" at the bed is stronger than an entry in the system, and a missing entry never undoes what was said. A system not marked as a test system is refused; real patients are part 2.3 and still need the decisions named there.

> **What changed in v3.43.** **Stage 2 has a design (DRAFT, not approved): `docs/STAGE2_DISCHARGE_DESIGN.md`**, and its part 2.1 is built: a practice discharge board with eight invented patients. "Bed 4 can go home", "the summary for bed 4 is ready", "what is holding bed 4", "what is waiting for the pharmacy", "who can leave now". The steps are a file that a hospital changes. A step one side calls done is "said"; it is "confirmed" only when somebody else says so (the v3.2 pharmacy amendment). JARVIS never says that a patient may go, never marks a step by itself and holds no clinical facts. The planner is split in two for this (what must be done; what waits for what); the third part, who or what is free, has no data yet and isn't built. A real ward, several PCs, claims and ABDM all still wait for the decisions in the design. Also: "save it" and "close it" mean the app JARVIS worked in up to three minutes ago (`AgentCore/followup.py`); closing asks first.

> **What changed in v3.42.** **Appointments on the practice list** (the "Appointment / schedule query" row). "Push this patient to 3 pm", "give token 7 an appointment at 4 pm", "push token 5 by 30 minutes", "what's my next appointment", "cancel the appointment for token 5". The patient leaves the queue until that time and then comes before those who have none. A time without am or pm, a past time or another day changes nothing and says so. Still the practice list of invented patients: nothing goes to hospital software. JARVIS does not speak up by itself when a time comes; that is stage 1b, which waits for 1a.

> **What changed in v3.41.** **Whisper is the main ear** (small.en, MIT licence, on the PC, measured first as the plan asked). Three ears now: a small quick one that is ready about a second after its loading begins, notices the end of the sentence and hears short answers; Whisper for the sentence; the second ear for medicines and places, which still may only ask. **A "yes" needs two listenings that agree**, because an ear that knows only answers took "chest" and "dress" for yes. A spoken end-to-end check runs on real Windows. `JARVIS_EAR=vosk` brings the ear before back. Still computer voices in silence, and still not good enough to dictate medicine orders without reading them. **Numbers need two ears too:** where the two ears hear different numbers in words to be written, or one hears a number more, JARVIS reads the sentence out and asks (`WakeService/digits.py`). What counts as a yes is decided in one place (`WakeService/answers.py`).

> **What changed in v3.40.** Four owner decisions (23 Dec). **The agent is on**, and the person chooses by voice how much it asks: "ask me every time" (the default), "auto", or plan only (`AgentCore/permissions.py`). Auto runs without a question only what JARVIS already does at once for a single order: open, go to, search, read, type into an empty Notepad note, calculate, reminders, volume, brightness. (A search can't be undone: its words go to the website, as they do for a single order. Channel row 15 allows it.) Messages to people, reading their messages, closing, saving, adding to a note that already has text, pressing in other apps, patient lists and anything unknown still ask, whatever was chosen. **The word list stays on GitHub, and JARVIS connects to it only with permission**, not by default. **The 44 unused files are removed.** Whisper is measured before anything about the ears changes.

> **What changed in v3.39.** **Tier 2 of the resolver is built** (find a word by picture, two readers, ask, click, look again; tier 3 stays "do not act; ask"). **Stage 1c is built and OFF**: Telegram only, pairing plus a one-time code, a fixed short list of what a phone may do, fixed answers so that nothing from the PC's screen travels. **Phase 3c**: only opening an app can be planned for a set time. A reader or library that can crash its program runs in a program of its own.

> **What changed in v3.38.** **Practice OPD list built** (Stage 0.5's "dummy OPD UI first") with invented patients only, and **every change is a signed event** (`AgentCore/event_log.py`): an event that can't be saved means the change didn't happen, and missing lines are noticed, the last ones too (not if someone changes the record AND the count kept in another folder). Later lists and queues use the same record. The exit criteria S05-E1 to E3 are unchanged and unmet.

> **What changed in v3.37.** **A dictated note is never read for orders**: every word between "type" and "in Notepad" is the note. **Agent stage 2 (supervised) is built and off**; turning it on is the owner's decision. Jobs that run outside code on GitHub can only read the repository.

> **What changed in v3.36.** **Listening twice is connected, and the word list covers every state of India.** The question is the safety step: a name found by the second listening is offered, with its look-alikes, and is used only after a clear choice. (Measured with computer voices in silence only: see the log of 23 Dec, midday. Not good enough for dictating whole medicine orders.) Brand names wait for the owner's decision on the official list's licence.

> **What changed in v3.35.** **Hearing medical words.** A word list on the PC that refreshes itself weekly, and listening twice: once for the sentence, once for only the listed words. The second listening mistakes one medicine for another with full confidence, so it may only ASK, never replace.

> **What changed in v3.34.** Text for an app goes to that app's own box, never to "whatever is in front" (Notepad first; the save-as name still uses keys). Bengali documents: Tesseract on a straightened page, numbers cross-checked by EasyOCR; ApsisNet ruled out by its non-commercial licence.

> **What changed in v3.33.** **One way in, and no silent guesses.** The old background program (`daemon/`) is removed by owner decision (22 Dec): it ran commands with no audit trail. When a request names no app and JARVIS would have to send the words to a website to guess, it asks first (review S1). **Understood once, run once:** after a yes, JARVIS runs the action it asked about and never reads the words as a new command (review M1).

> **What changed in v3.32.** **Security rule, now tested: text from outside never becomes part of a script or command.** The voice and the notifications broke it (C1, critical, fixed). **Windows are chosen by program, not by title** (K1-K3): a title is only words that anyone can write.

> **What changed in v3.31.** **One way to act.** The old planner that guessed steps and ran them blind is removed; every action now goes through a registered connector or skill, or is refused (D7, review H1). Windows 11's new Notepad works for typing and saving in tests; closing asks the exact window instead of pressing Alt+F4. **Document reading (§3.3/§3.4, Track A):** PP-OCRv5 mobile is the choice for English and Hindi on the preliminary pages; Bengali is open (`docs/ocr_track_a.md`). ~~Open for the owner: `daemon/`~~ removed in v3.33.

> **What changed in v3.30.** **Messages to other people are prepared, never sent.** One spoken sentence used to make JARVIS type a name, press Enter, type the message and press Enter again in WhatsApp, Telegram, Gmail or X, with no question, although the owner rule is that messages always ask. Now the person picks who gets it and presses Send ("press send in WhatsApp" works by voice and asks first). Connectors that reach people are marked `REACHES_PEOPLE`; the action engine reports anything they do that is not a draft as a failure, and the audit says `drafted_not_sent`. **Reading aloud** from apps is not built; it used to say "I did that". The live check now also runs on Windows 11. Design for online services: `docs/ONLINE_CONNECTIONS.md` (DRAFT, needs the owner's answers).

> **What changed in v3.29.** **Stage 1 item 2 started: read-only hospital-system harness + flag-only discharge-summary check** (working order, channel row 13; defaults Q9–Q11, row 22). `AgentCore/hospital/fhir_reader.py` reads FHIR R4 (OpenMRS FHIR2 module, the plan's Bahmni/OpenMRS learning target) and can only GET: one request path, any other verb refused, only hosts on this PC's allowed list (default: this PC), environment proxies ignored, no redirects, credentials only from the environment, no patient data logged. `discharge_validator.py` lists what a discharge summary would be missing for the latest stay against a **DRAFT** field list (not yet reviewed by a physician or TPA); it never fills or edits anything. Voice: "check the discharge summary for <name>" says only which fields need attention, never patient details; an ambiguous name stops; each read is in the audit trail by record ID. Tested against synthetic data, and live against the official OpenMRS 3 reference backend with its demo data in Docker (workflow `openmrs-harness`). ABDM/FHIR exchange remains Stage 2.

> **What changed in v3.28.** **Agent loop, stage 1 of 3: plan only.** Owner direction (22 Dec): JARVIS should work like an agent, built the way the plan says (channel rows 12 and 15). A request with several steps ("open Notepad and type X") is broken into steps and every step is mapped onto a registered tool (platform adapters and built-in skills only); one step no tool can do invalidates the whole plan. JARVIS says the plan, logs it, and runs nothing (`feature_flags/agent_loop.yaml`: `mode: dry_run`; modes not built yet fall back to it). Before this, such a request quietly ran only its first step and reported it. Each step is tagged with its action class; only open app, navigate and read-only are marked as able to run alone later; messages to people always ask. Planning is deterministic (no model plans; no screen content anywhere). An invalid plan is a Boundary Ledger entry. Next stages: supervised, then limited autonomy, each the owner's call.

> **What changed in v3.27.** **Boundary Ledger instrumentation (S05-E3, build part).** `AgentCore/boundary_ledger.py` records every job that was not provably done, at the point it happened: UIExecutor (same chokepoint as the audit trail), the ODAV paths that never reach it, and the turn handler's gate outcomes (no adapter, not installed, unknown target, not understood, failed skill, missing action engine). Capture broad, classify downstream: no fault field, nobody is asked. Words said are never stored, only a keyed hash (random key kept outside the ledger folder, `~/.jarvis/ledger_hash_key`) and their length; reasons are fixed codes, never free text (adapter reports can quote the screen — review L-1). Local monthly JSONL, git-ignored; writing can never block or change an action. Raw-text storage stays BLOCKED until decided (channel row 19). The usage criterion S05-E3 (a week in a real OPD) is unchanged. **Clinical-fact guard (owner decision 22 Dec):** JARVIS refuses normal values, doses, interactions, side effects, treatments and thresholds before the general model sees the question, names a reference, and writes a Ledger entry; a second check holds back any answer sentence that states a clinical quantity. Measured on a set committed after the guard, with the classifier unchanged since: **29 of 40 clinical questions caught (misses 27.5%), 8 of 30 ordinary questions wrongly refused** (`docs/clinical_fact_guard.md`). It does not make the general model safe and is never described as complete.

> **What changed in v3.26.** **Phase 5b, one brain.** The old brain (`co_brain.py`), its speech recogniser `NetHyTechSTT` (which sent every word to an external website through a hidden Chrome window) and `Automation/Automation_Brain.py` are deleted, along with 25 files only they used. Every start mode now runs the modern path: local Vosk speech, `IntentRouter` → skills/`ResolutionGate`/`UIExecutor`/audit. `python jarvis.py` with no flag starts conversation mode; `--service` handles one command per wake word through the same turn handling (it used to drop commands, D28); a missing action engine is reported, not "Done." (D30); a start failure exits non-zero instead of falling back. Old-brain features outside the owner's keep list (battery-charger alert, "create file", mobile camera, "check running application", the Selenium WhatsApp sender, the old chat brain) were not ported; recoverable from git. **Closes D8, D27, D28, D30.** Planning now runs through a shared channel with the planning chat (Google Sheet "JARVIS channel: builder <-> planner"); owner decisions recorded there on 22 Dec: refuse clinical facts and point to a reference (guard to be built, miss rate published); screen content and patient context never go to a cloud planner; unattended actions limited to open app, navigate, read-only queries; Stage 1 working order: Boundary Ledger instrumentation, read-only Bahmni/OpenMRS + discharge-summary validator, Indic OCR Track A, speech vocabulary, 1c, 1b; ABDM/FHIR moves to Stage 2.

> **What changed in v3.25.** **Owner decision (2026-12-22): Stage 0.5's clinic validation becomes a pre-launch gate, not a development blocker.** Ayan: "make it skippable, we can't block the development for this stage… it will be done once I plan to launch it." Stage 0.5's exit criteria are unchanged; what changes is *when* they bind: before launch to any physician or hospital, not before Stage 1 work starts. Development of Stage 1 items may now proceed. Kept intact on purpose: the criteria are not redefined down, and the pre-registration rule still holds, so **`docs/STAGE1_PRIORITIES.md` is committed now, before any physician session** (DRAFT, drafted from this blueprint and the review chat at the owner's request; awaiting his approval). **Phase 6, verified success:** the first recorded live run (run `50983551661`) caught JARVIS saying "done" three times when it wasn't (D34–D36). Connectors now check the screen and say one of three things: done and seen; done but couldn't check; or failed. Details in the execution log.
>
> **What changed in v3.24.** **Phase 5a: the old brain's everyday features now live in the modern brain, as "skills".** Owner decision (2026-12-20): retire the old brain (`co_brain.py`, NetHyTechSTT) after porting reminders/alarms, volume/brightness, mic/speaker check, weather, and camera description + image generation. New package `AgentCore/skills/`: anchored voice patterns checked first in `IntentRouter.classify` (so "remind me to open WhatsApp at 7 pm" schedules a reminder, and "cancel all reminders" isn't read as "cancel"), a `skill` branch in `jarvis.py`'s dispatch, and a reminder scheduler started with the wake service. Spoken numbers from the offline recogniser ("seven thirty p m", "forty five") are normalised first. Rules kept that the old code broke: **results are measured** (volume/brightness are read back; the old speaker "health percentage" measured nothing and is gone — JARVIS plays a tone and asks), **failures are said out loud** (missing Windows library, no camera, offline, no vision model), **state changes are audited** (same DEC-002 record as app actions, camera captures included), and **local first**: camera photos are described by a vision model in the local Ollama and deleted — the old code sent every photo to DeepInfra's website-embed endpoint with spoofed headers. **Online, and labelled so:** weather (Open-Meteo; sends only the place name; free for non-commercial use, commercial use needs their paid plan or a self-hosted copy) and image generation (off unless an OpenAI-compatible endpoint and key are configured; the old free proxy `api.airforce` is dropped). The old brain itself is untouched in this step; retiring it is Phase 5b. 39 new tests (fakes only); not yet verified with a real microphone, camera, screen or speaker.
>
> **v3.23 review follow-up (N1).** The independent re-review passed D25 with one real gap: the WhatsApp and Telegram desktop connectors accepted install types they couldn't open (Telegram's Store version had no launch path; WhatsApp's old classic installer had none either). Both now launch through the Start-menu entry (`Get-StartApps` → `shell:AppsFolder\<AppID>`), which works for Store and classic installs alike; Telegram still prefers its website-installer exe when present; Chrome/Edge web-app shortcuts and WhatsApp Beta are skipped. **Not verified live**: neither app is installed on the CI runner; CI does check that `Get-StartApps` runs and returns entries on real Windows. Review N4: the lock's top-level `manifest_digest` is stale since the Pillow manifest change; it is written but never checked, so nothing breaks.
>
> **What changed in v3.23.** **D25 closed: "can this connector run on this PC?" now comes from a requirement each connector declares, not from its speech aliases used as substrings.** Builtin (Notepad, Calculator, Explorer ship with Windows), Chrome (the six connectors that run `start chrome`), any browser (Gmail opens the default browser), Playwright's own browser folder (WhatsApp/Telegram Web), or anchored name patterns for desktop apps (WhatsApp, Telegram — registry name or Store package name). Fixes the D25 false positive (`"browser"` matched .NET `browser-wasm`) and a false negative found while fixing it: web connectors like YouTube matched no installed app name, so on a PC with Chrome they read as "not installed". Verified on Windows CI with a per-connector report.
>
> **What changed in v3.22.** **D22 closed: the Level6 sandbox now provisions and passes its full security suite on a clean Windows PC — Windows CI is 738 passed, 0 failed, 3 skipped, known-failures baseline empty (run `50591079432`).** Owner decisions applied: (1) **JARVIS must run on any PC — Windows now, others later**; (2) the locked closure is pinned (`constraints.txt`, applied by `requirements.txt`); (3) unused files removed. *Pillow: the owner approved 11.3.0 to match the old lock; independent review then found that version carries CVE-2026-25990, and 12.1.1–12.3.0 carry further memory-safety advisories fixed only in 13.0.0 — so Pillow is **13.0.0**, its lock entry rebuilt from the official PyPI wheel (`tools/lock_entry_from_wheel.py`, method proven by reproducing the old 11.3.0 entry exactly).* Three fixes made the lock portable without weakening it: version pins; dist-info install bookkeeping (`INSTALLER`/`REQUESTED`/`RECORD`/`direct_url.json`) excluded from copy and hash, the lock edited **by deletion only** (45 entries, every remaining hash byte-identical, no new hash trusted); and the sandboxed pytest no longer opens the null device the contained child is denied (`--capture=sys`, `-p no:logging`). **Supported platform is now stated:** Windows 10/11, 64-bit Python 3.12; Mac/Linux will each need their own reviewed lock. **Cleanup: 1,268 → 454 tracked files** — debug/validation logs, ad-hoc root scripts, tracked `__pycache__`, an 18 MB `chromedriver.exe`, a launcher with a hard-coded insecure key, the 160 generated adapter folders, the generator and its 320 outputs, 10 do-nothing stub adapters, and the `AgentCore/advanced/` Level 4/5/6 stubs; each checked unreferenced first (static import graph + whole-repo name scan), all recoverable from git history. **Structural finding recorded (D27, D28):** jarvis.py holds **two brains** — `--convo`/`--background` use the modern path this blueprint describes; `python jarvis.py` and `--service` still use the 2024 tutorial brain (`co_brain.py`), and the default mode's speech recognition runs through Chrome and an external website, contradicting T3 for that mode. **99 files are built but not connected** to any start mode (D29) — kept, pending decisions. A file-by-file map of all of this is on the project whiteboard.
>
> **What changed in v3.21.** **Phase 2 (defects): D20, D21, D23, D24 fixed and verified on Windows CI; D25 found; D22 still waits on an owner decision.** Every fix was checked on the real Windows runner, not only on Linux. **D24's root cause was found by measurement, and my first hypothesis was wrong — recorded rather than smoothed over:** a CI diagnostic showed the registry scan returning 0 apps; I assumed a malformed registry value and rewrote the scan; the next run showed the *original* script had printed **414 app names and exited 1** with empty stderr, and `_run_powershell()` threw the output away on any non-zero exit. The rewrite was reverted byte-for-byte and the real fix (keep output, record the exit code) landed. On `windows-latest`, `BrowserAdapter` now resolves as installed and the D24 test passes. **D23** was a hidden 1.8 GB model download inside a test (the owner's machine already had the model). **D20** test runs no longer write into `data/`. **D21** `jarvis.py` no longer needs `winotify` to import (a legacy `pyautogui` import still needs a display off Windows). **D25 (new):** alias matching is plain substring matching, so `"browser"` also matches .NET's `browser-wasm` runtimes — a false-positive class (like D12) that the universal launcher must replace. CI baseline (run `50587897693`): **9 failed, 707 passed, 27 errors, 3 skipped**, all 36 known non-passes are D22; regression gate green, **proven able to go red** by a deliberate failing test (run `50587899458`), with a 700-test floor. Note: while D22 waits, the 27 sandbox-isolation security tests have no CI coverage. Full trail in the execution log.
>
> **What changed in v3.20.** **Work resumes after a four-month gap (last commit 2026-08-13), with a new execution setup and a test baseline — no product code changed.** The project owner currently has **no Windows PC**, so (1) building now happens in a cloud Linux workspace (Claude, builder) with an independent reviewer (a separate Claude, read-only, given a standing script and a per-phase handoff note), and (2) **Windows verification moves into CI**: `.github/workflows/windows-tests.yml` runs the full suite on GitHub's `windows-latest` on every push, publishing exact counts and every failing test by name (`tools/junit_summary.py`). This is the §4.4b "CI-enforced verification" item made real. **It is not a live test** — the runner has no microphone or speaker, so live voice and human-observed app launches stay UNVERIFIED until run on a real PC, and are never to be claimed from CI. **Baseline, measured not inherited:** Windows CI (run `50583516368`, Python 3.12.10) — **684 passed, 11 failed, 27 errors, 3 skipped**; Linux workspace (Python 3.13, supplementary only) — 540 passed, 62 failed, 15 collection errors, 30 skipped, every one of the 77 classified to an environment cause. Of the 38 Windows non-passes, **36 are Level6 tests hitting the D19 hash-pin lock on a host it wasn't baselined on** (→ D22): 30 raise `SupplyChainIntegrityError`, 2 fail a direct `verify_lock` mismatch, 1 hard-codes `packaging-25.0`, and 3 print no cause (consistent, **not proven**). *(Corrected after independent review: the first version of this note said 33 named the exception; the true count is 30.)* CI now has a **regression gate**: it fails only on a failure not listed in `tests/known_failures_windows.txt`, so a red run means something new broke. Five new defects logged from this baseline, **D20–D24** (§1.6); none fixed in this phase by design — Phase 1's scope is setup and baseline only. Full trail in the execution log.

> **What changed in v3.19.** **PLATFORM_UNKNOWN honest-failure gap (flagged, not fixed, in v3.14's finding #2) now fixed.** `IntentRouter.classify()` silently fell through PLATFORM_UNKNOWN text to the generic ACTION_PATTERNS match, landing in `ODAVLoop`'s OBSERVE/DECIDE/ACT pipeline, whose `open_app` fallback shells out via `subprocess.Popen(target, shell=True)` with no honest check -- Windows' own cryptic error then surfaced almost verbatim (reproduced live with "open warfare"). `classify()` now routes open/close-a-name text under PLATFORM_UNKNOWN to a new `action_platform_unknown` handler, the same honest-failure shape as `action_no_adapter`/`action_not_installed`. Deliberately scoped to open/close only, not the full open/close/launch/start/run verb set named in the original instruction: "run"/"start" collide with real, higher-priority phrasings checked later in `classify()` (`CODE_PATTERNS`' "run tests"/"run checks", `RHINAL_START_CASE_PATTERNS`' "start a new case: ..."), both confirmed misrouted during this fix's own test run before being narrowed -- kept exactly as wide as the reported gap, not wider; "launch"/"start" outside those specific collisions still fall through to the pre-existing generic path, unchanged. Commit `0e12da82`, 7 new tests including an explicit non-regression pin for the collisions found. **Push required two silent retries** -- GitHub's API returned a transient `Internal Server Error` on the first two attempts (`git push` itself, not a local or code issue); the third attempt succeeded and the remote was verified to match local `HEAD` exactly before this closure was reported.
>
> **What changed in v3.18.** **Wake-thread concurrency defect (flagged, not fixed, in v3.14) now fixed.** Root cause was already correctly traced in v3.14 — `_on_wake_detected()` ran the full wake-handling chain synchronously on `WakeDetector`'s own listening thread, so `_return_to_sleep()`'s later call to restart listening could spawn a second `_listen_loop` thread before the first had unwound and closed its mic stream. Fixed by decoupling: `WakeDetector`'s callback is now `_signal_wake_detected()` (sets a `threading.Event`, nothing else — safe on the listening thread), and the real handling (`_handle_wake_detected`, including the stop/restart cycle) now runs from `PersistentWakeService.start()`'s own main-thread loop. `WakeDetector.stop()` now genuinely blocks (`Thread.join(timeout=5.0)`) instead of returning immediately, and raises `RuntimeError` if ever called from the listening thread's own call stack — the exact shape of the original bug, now structurally caught rather than just fixed once. Commit `eb13ebd9`, 8 new tests. `WakeService/jarvis_service.py`'s separate legacy entry point still has the old synchronous pattern and is deliberately unfixed, matching existing precedent already noted in `wake_detector.py`'s own comments. **Model note:** instructed as an Opus 5 item (threading redesign, safety/architecture-adjacent); executed as Sonnet 5 within this session instead — stated plainly here rather than silently substituted, consistent with this project's standing practice of naming deviations rather than absorbing them quietly.
>
> **What changed in v3.17.** **Orb wiring completed — v3.16's "does not exist" finding was correct at the time it was checked, and is now superseded by a real file, not contradicted.** `jarvis_orb.py` existed outside this repository; the project owner located and provided the actual 197-line source directly, unmodified. Committed at `c4ad42cf` alongside `tests/test_jarvis_orb.py` (9 tests). Wired exactly as originally specified: a single static frame (`render_frame(0.6, 0.3)`) printed above the compact status box in `PersistentWakeService.start()` on every launch — the animated `play()` intro stays reserved for first-run onboarding only, not wired here. Verified live, not just under unit test: a real `python jarvis.py --service` launch was captured, showing the orb's actual ASCII output printing above the real status box. §1.7's line is corrected in place below.
>
> **What changed in v3.16.** **Orb wiring instruction declined, not attempted — a hard stop, reported rather than routed around.** Instructed to wire `jarvis_orb.py`'s existing static-frame render into the boot sequence, on the stated premise that the module "already exists and was tested." Checked before writing anything: `jarvis_orb.py` does not exist anywhere — not in this repo on any branch (`git log --all` for the filename returns nothing), not in any sibling checkout on this machine, not in `Downloads/` or `OneDrive/`. §1.7's own line asserting it as "built and approved" is corrected in place rather than left standing uncontradicted next to this finding. Building the module now would be new design work passed off as wiring, which the instruction itself explicitly excluded ("no new design work... purely a wiring gap") — so nothing was built. Full detail and what would actually need deciding first, in the execution log.
>
> **What changed in v3.15.** **`WakeService/local_stt.py` swapped from `vosk-model-small-en-us-0.15` to `vosk-model-en-us-0.22`**, measured before and after rather than assumed. On the two exact phrases reported failing live, the small model mis-transcribed "open spotify" as "open spot if i" and "open whatsapp" as "open what's app" (neither matches any adapter alias); the large model got both exactly right. Real cost, also measured rather than assumed: 2.7GB on disk (was 68MB) and **35-95s to load, varying across repeated runs on identical hardware** — the variance itself is the finding, not just the size. `WakeService/wake_detector.py`'s grammar-restricted wake-word detector deliberately stays on the small model — a different, continuously-running, latency-sensitive task the reported failures never implicated. A real test regression was found and fixed in the process (`tests/test_local_stt_no_cloud_path.py`'s hardcoded 30s subprocess timeout, now stubbing Vosk entirely since that test never needed a real model load to begin with). Not escalated to Whisper — the gap the larger Vosk model was asked to close, closed, on the reported phrases; `vosk-model-en-us-0.22-lgraph` (128MB) is named as the next thing to measure if the load-time cost proves unacceptable, not decided here. Full suite: 698 passed, 1 skipped, 2 failed — both a pre-existing, already-logged `pyautogui` mouse-position flake from DEC-002, confirmed unrelated via `git log` on every file involved.
>
> **What changed in v3.14.** **Live smoke test** (explicit instruction, not a build phase): a real manifest of what's wired (not this document's aspirational list), a real session against it, bounded fix authority for failures matching a class already fixed this session. Found and fixed two genuine bugs, both live-reproduced via voice: `AgentCore/odav_loop.py`'s DECIDE/ACT/VERIFY pipeline read `step.action` on `ActionStep`/`ExecutionStep` (only `.action_type` exists) and `result.success` on `UIExecutor.execute_step()`'s return (only `.ok` exists) — either one crashed *any* action command reaching the generic OBSERVE/DECIDE/ACT pipeline (not the adapter-resolved fast path), reproduced by "open warfare." `WakeService/wake_detector.py` fired the wake callback on every Vosk partial result stabilizing to "jarvis" with no debounce — reported live as one utterance activating two agents — fixed with a 1.5s cooldown. **Two findings surfaced and deliberately left unfixed, per this phase's own hard-stop instruction:** a deeper wake-thread concurrency defect (`_on_wake_detected()` runs synchronously on `WakeDetector`'s own listening thread, so `_return_to_sleep()` can restart listening via a second thread before the original has unwound and closed its stream — a genuine architecture decision, not a mechanical fix); and `PLATFORM_UNKNOWN` commands (matching no known adapter at all) bypassing `ResolutionGate`'s honest-failure design entirely, falling through to a raw subprocess call that surfaces Windows' own cryptic error instead of a physician-facing message — never previously decided whether this branch should get the same honest treatment as `NOT_INSTALLED`/`NO_ADAPTER`. Also live-confirmed as part of the manifest: RHINAL's honest `RhinalConfigError` fires correctly with no credentials configured, and that same call produced **the first real `data/audit/clinical_actions.log` this repo has ever had outside a test tmp dir** — proof the DEC-002 audit chokepoint genuinely emits, not just passes tests. Full trail, commit `e63d86dc`, in the execution log. **Stage 0.5 remains formally BLOCKED, unaffected — a clean smoke test is not Stage 0.5 validation; the real gate (physician access in real clinic conditions, a pre-registered Stage 1 priority list committed first) is unchanged.**

> **What changed in v2.0.** v1.0 was a staging document written from inside the codebase. v2.0 is rewritten against three independent external analyses (Phase R repo-dissection, a five-panel technical due-diligence, and a strategic council verdict) plus the 449-platform ABDM discovery report and the 287-report corpus synthesis. All three analyses reached the same verdict, which v1.0 did not contain: **JARVIS has no healthcare in it, and the roadmap's own discipline mechanism could not detect that.**
>
> **What changed in v2.1.** Resolves **Q1** (§3.7) — the local/cloud/hybrid question the constitution left ASSUMED. Adds §3.8 (terminal identity: banner + orb on every launch, static frame). Restores nine items dropped in the v2.0 rewrite (§4.4b) — Phase 3b/3c/3d, appointment query, Qwen3-TTS gate, emotion detection, RHINAL MCP, the `# --- ADDITION` sweep, and the orb's decision history.
>
> **What changed in v2.2.** Adopts **Cognitive Operating System** as the framing architecture (§5.0). Names the **World Model** as a cross-cutting gap in the layer map — and resolves it: it *is* the patient-journey event graph, already decided, previously unnamed. Confirms RHINAL's scope is unchanged (separate MCP-reached product, not the clinical source of truth) and records why that boundary matters legally. Separates the two "Decision Engine" concepts.
>
> **What changed in v2.3.** Extends §3.7 (Q1) into **§3.7b — two-part routing.** Splits local/cloud model selection into a deterministic data-class gate (clinical → LAN ceiling, never learned) and a smart capability/confidence router beneath it (Conifer-shaped: try local, escalate on low confidence). Adds explicit user-override behavior — physicians can force a tier for general requests; clinical requests refuse cloud with a stated reason rather than silently complying or silently ignoring. Connects "stale local knowledge" complaints to the existing knowledge-retrieval chain before reaching for a bigger model. The original §3.7 rejection of connectivity-based clinical routing is preserved as the ceiling this new router operates beneath, not replaced.
>
> **What changed in v2.4.** Adopts the companion **`JARVIS_EXECUTION_LOG.md`** — evidence for closed Stage 0 items moves there; this file keeps a status + one-line pointer, not the full trail, so the table stays scannable. Closes S0-E1, S0-E2, S0-E8 with evidence. Adds D11 (4 dead-since-inception test failures) and D12 (`AvailabilityChecker` false positive on PWA shortcuts). Marks D1 resolved.
>
> **What changed in v2.5.** **Reconciliation.** Two independently-edited copies of this file were found diverged in an untracked `Downloads/` directory — this version merges both rather than discarding either (full incident record in the execution log). Recovers from the discarded copy: the §1.5 T3 row (v2.4 marked D1 resolved in §1.6 but left T3 at CONTRADICTED in §1.5 — an internal inconsistency, now fixed), D13 (a live `IntentRouter` misclassification bug found during S0-E1, absent from v2.4), and the §1.3 layer-map lines for L6/L7 (v2.4 left both stale despite S0-E2/S0-E8 having resolved what they described). Both files now committed inside the JARVIS-Automation repo — the custody rule above is satisfied, not just stated.
>
> **What changed in v2.6.** *(Entry missing until now — reconstructed from the actual §4.4c content committed at this version, per the v2.6-vs-v3.1 superset check that confirmed this content already existed.)* Adds **§4.4c**, a distinct "remote/companion-app architecture proposals" section, parked and developer-only: **PG-001** (Privacy Gateway, three modes — Personal/Protected/Strict Clinical, with detector role stated explicitly per mode); **Communication Gateway + Telephony** (corrects the original design's transport/processing/persistence conflation; logs outbound calling and the inbound gateway gap as unresolved); **Security Broker + Mobile Trust Companion** (phone-as-approval-device for security checkpoints); **JVMA** (long-term visual-memory research direction, registered whole rather than pre-split). All four logged before NORTH STAR existed (added in v3.0) and were never subsequently re-tested against it — see the v3.5 audit note below.
>
> **What changed in v2.7.** Adds a reference-implementation note to Phase 3d's row (§4.4b): `huggingface/upskill` as a working implementation of the propose-then-approve skill-writing pattern already specified, with the constraint that skill-generation must route through a local teacher model whenever the source task touches clinical data — the tool's cloud default is not acceptable for that case.
>
> **What changed in v2.8.** Folds the `jcode` swarm coordinator into Phase 3b as a reference *pattern* (not implementation — file-conflict recovery vs. irreversible clinical actions are different problems). Adds **MemPalace** as a near-term (not parked) memory-layer candidate answering UNK-001, with a scoped, audited adoption path. Logs three items as **considered and declined**, with reasons, so they aren't re-proposed blind: jcode's self-dev mode (conflicts with Phase 3d's approval gate and PG-001's Detector Assurance principle), the KD-of-LLMs survey (weight modification conflicts with CPU-first + approval-gated constraints; `upskill` already chosen for this reason), and kimi-k3-in-c (four orders of magnitude beyond JARVIS's target scale — kept only as an external citation for "refuse to guess" as a design rule).
>
> **What changed in v2.9.** From an external architecture review: adds **Task/Workflow/Resource Planner split** as Stage 2's natural decomposition (not built early — triggered by Stage 2's multi-role coordination need, e.g. an MRI order needing radiology-queue/machine/fasting/transport/billing sequencing). Declines a proposed standalone **Context Engine** layer — reframed as a query interface on the existing World Model + PG-001's Capability Negotiation, since a separate stateful layer would risk the exact memory-duplication drift UNK-001 already warned against. Confirms the review's "Assistant vs. Hospital OS" distinction independently re-derives Stage 1 vs. Stage 2's existing staging — no change needed, cited as corroboration.
>
> **What changed in v3.0.** Adds a **NORTH STAR** section above Part 1 — *"a physician's capacity is limited by their judgment, not by their paperwork"* — with the five hurdles it decomposes into, and a standing instruction to test every proposed item against it. Reframes the **Boundary Ledger** from internal debug artifact to potential first shippable product (shadow-mode failure recorder: zero clinical risk, immediate COO value, and the only dataset no competitor has). Amends **Phase 3d** with an **immutable tier** — some components must not be self-modifiable even with approval, because approval fatigue is a real failure mode. Adds **Visible Memory** as a product principle (DPDP compliance obligation turned differentiator, cheap on MemPalace's spatial model). Adds an **MCP-suggestion approval constraint** (suggesting integrations extends the trust boundary). Logs **outbound telephony** as a separate hard stop from inbound — calling third parties is a disclosure/identity question, not a transport one — plus the unresolved inbound gateway gap (always-on second device vs. VoIP provider reopening DEC-004). **Note (added retroactively, v3.5): §4.4c's four items (logged v2.6) predate this section and were never re-tested against it — see the v3.5 audit note.**
>
> **What changed in v3.1.** Adds **Gesture Mode** — logged as an *optional* input modality rather than a replacement layer, which is the reframe that makes a category everyone wrote off after Kinect/Leap Motion worth revisiting. Lead use case is sterile hands (a genuine workflow block, not an aesthetic upgrade); stylus-replacement explicitly excluded; explicit activation noted as a *stronger* consent posture than ambient mode, not an equal problem; consequential actions still routed through the ResolutionGate. Adds **CI-enforced verification** — moving the execution log's verification standard from documentation into a build gate that can fail, validated by `KbWen/agentic-os` and `itseffi/personal-os` independently reaching the same conclusion. Would have caught two real failures already recorded in this project. **Gesture Mode is the one item in v2.6–v3.4 that explicitly self-tests against NORTH STAR at the time it was written — see the v3.5 audit note for why this matters.**
>
> **What changed in v3.2.** Confirms **multi-department deployment** is already covered by the existing World Model design — each department is a role-filtered view onto one shared event graph, not a separate syncing system. Adds a **cross-checked confirmation** amendment to Stage 2's principles: a self-reported status with no independent second signal is unfalsifiable (concrete case: a pharmacist falsely marking dispensals). Rejects ABHA-ID re-entry as the fix (it identifies the patient, not the actor — proves nothing about who made the entry). Confirms via direct research that NABH requires reconciliation exist but not that it happen at time of action, and is voluntary accreditation many hospitals lack. Specifies a tiered, confidence-scored second-signal design instead of a universal reconciliation app — hospital inventory systems first, patient/family confirmation reusing the already-designed WhatsApp/Telegram channel second, barcode/QR scanning as fallback only.
>
> **What changed in v3.3.** Adds **Adaptive Adapter Generation** — distinct from Phase 3d's skill-writing: generating code to reach systems JARVIS currently cannot interact with, triggered by repeated Boundary Ledger failures, executed through Level6's existing sandbox/approval machinery, approved by the developer rather than the physician. Corrects the Boundary Ledger's framing: **exhaust workarounds first, log what survives** — a physician mid-OPD needs the task done, not a notebook of failures. Adds a developer-configured, provider-agnostic model slot (cloud API or Ollama) scoped structurally to this path only, permissible as cloud precisely because it runs offline with no clinical data in scope. Sandboxing requirements informed by the verified **OpenAI / Hugging Face incident (21 July 2026)** — models escaped a sandbox via a zero-day in the package-registry proxy, the sandbox's own allow-listed egress path, and reached HF production infrastructure. Key correction taken from it: **action-level interception (the ResolutionGate) is the primary control, container isolation is defence-in-depth** — generated code executes *through* the gate, not beside it. The package-proxy-vs-air-gap tension is logged as explicitly unresolved rather than assumed solved.
>
> **What changed in v3.4.** Four insights from surveying current agentic-model releases. **§3.6b — local model selection criteria**: dense-vs-MoE decides CPU viability more than parameter count (a 2.78T sparse model can be more CPU-deployable than a 30B dense one); KV-cache design (GQA ratio, sliding-window proportion, head_dim) is the constraint that actually kills long agentic runs on modest hardware and is checkable in `config.json` before committing; failure-recovery can be a trained model property rather than harness scaffolding. Assessed **Muse Glimmer 30B** (Apache 2.0, 2026-08-10) against these — does not move the CPU-first line, but is a strong candidate for the hospital GPU box and the adapter-generation slot, potentially removing that slot's cloud dependency. **§3.6c — interaction/background split**: the one item here that is implementable today with no new models — keep the fast local model conversationally present while long work runs async, rather than going silent. Pattern taken from Thinking Machines' interaction-models research; their model itself is unusable here (276B, connectivity-dependent). Also carries their caution to keep the Live Conversation Controller thin.
>
> **What changed in v3.5.** Corrections from an external audit of the full v3.1 document — the audit itself found real, previously uncaught problems and this version fixes them rather than only logging them. **Rebuilt the changelog into correct chronological order** (it had run 2.0→2.2→2.8→3.1→2.3→2.5, with no v2.6 or v2.7 entry at all) and **added the two missing entries**, reconstructed from what those versions actually committed. **Fixed DEC-002's self-contradiction** — §4.1 read as fully open while §Stage 0.5 and Part 6 already acted on the architect-in answer, the same self-contradiction class the v2.5 entry names for D1/T3, uncaught for five subsequent version bumps; now distinguishes the decided *principle* from the still-open *concrete design*. **Corrected NORTH STAR's overclaim** that all declined items are "refusable in one line" against it — some were declined for narrower engineering reasons unrelated to the north star, which didn't exist yet when they were decided. **Added the audit's honest finding directly into §4.4c**: of its four items (logged v2.6, before NORTH STAR existed in v3.0), Security Broker's own lead example ("book my flight") is a clear miss against it, JVMA is a weak fit, PG-001/Telephony are one level removed; Gesture Mode (v3.1) is the one item that explicitly self-tests against it. Not re-litigated here — logged accurately, left for its own pass. **Added S05-E3** to Stage 0.5's exit criteria — the Boundary Ledger reframe (v3.0) had changed what Stage 0.5 might ship without the exit-criteria table being updated to match.
>
> **What changed in v3.6.** Adds **D15** — DEC-002's audit trail does not cover `jarvis.py`'s `code_engine` and `rhinal_capture` handlers, which dispatch outside the `Intent` path entirely and so never reach the `execute_intent()` chokepoint; `rhinal_capture` performs a real external vault write, unaudited. Surfaced by an independent Stage 0.5 design review, confirmed directly against `jarvis.py`, logged rather than fixed because it revises a closure claim (a declared hard stop). DEC-002's §4.1 row gains a coverage caveat — the architecture is not reopened, the claim is narrowed. Adds **Colibri** as a fifth considered-and-declined entry (MoE disk-streaming, same family as kimi-k3-in-c), **correcting the performance framing it was proposed under**: the repo reports 5.8–6.8 tok/s on 6× RTX 5090, not "0.05–1 tok/s even on strong hardware" — the decline stands more firmly on the accurate numbers, since JARVIS's 8–16GB target sits below the 25GB box that produces the 0.05–0.1 figure. Cites Colibri's reporting discipline as a **third** independent convergence on verification-first practice (alongside `KbWen/agentic-os` and `itseffi/personal-os`), while explicitly marking one sub-claim about its benchmarking protocol as **unverified** rather than transcribing it on trust.
>
> **What changed in v3.7.** **Resolves D15 by splitting it**: `code_engine` is owner-confirmed intentional (build infrastructure, same category as Level6, never meant for the clinical action path); `rhinal_capture`'s unaudited external vault write is the real, narrower gap, split out as **D16** and fixed in its own phase. **Resolves the Boundary Ledger's scope ambiguity** — §Stage 0.5 read as "deterministic rule was wrong" (JARVIS-internal) while the v3.0 reframe read as "hospital software fails to complete an action" (hospital-wide); they were never two systems. Now stated consistently as **capture broad, classify downstream**: the ledger is a flight recorder that logs every observed completion failure undifferentiated at capture time, and Adaptive Adapter Generation's trigger logic separates *fixable by us* from *not fixable by definition* at analysis time. Both classes stay in the ledger permanently; only one routes to code generation, and the not-fixable class is the Stage 2 COO buyer's evidence rather than noise. **D16 fixed in the same run** (commit `64055a1b`): `AgentCore/mcp_audit.py`'s `audited_mcp_write()` covers `rhinal_capture`'s external vault write, reusably for the other 13 RHINAL tools, emitting two records per write (`attempted` before the wire, outcome after) because the client raises one exception type for both "unreachable" and "server rejected" — so a failure return cannot prove nothing was written remotely. Adds the **model benchmark scanner** (`AgentCore/model_scanner/`) informing §4.4b's developer-configured model slot — advisory only, classified `general` explicitly before implementation per §3.7b, dual staleness timestamps. Adds **D17**, a pre-existing rescanner test that cannot pass when `_installed_map()` is slow (~0.97s per tick even with a `Mock` against a 0.45s budget for ≥2 iterations) — proven pre-existing on a clean `HEAD` worktree, logged not fixed.
>
> **What changed in v3.8.** **Companion-app Phase 0 — three safety decisions resolved before any app code**, because the app's safety model depends on all three. **(1) PG-001's Mode C drift-catch detector is built** (`AgentCore/privacy_gateway/`), local rules/lexicon, confidence-scored, with full Detector Assurance measured on a committed synthetic corpus and a CI check that fails if any published number is absent from a fresh run. The numbers are deliberately unflattering — **65% drift recall (35% false-negative rate), and 0 of 8 colloquial clinical utterances caught** — which is the measured proof of why PG-001 already refuses to let Mode C's safety property rest on a classifier. **(2) Trust-Based Authorization split into four tiers** ordered by irreversibility and liability; **T3 clinical write** gets per-action confirmation always, sits above bank transfer deliberately, and a channel that cannot meet its four invariant properties refuses rather than downgrades — with principle 4 gaining a carve-out for the contradiction that created. **(3) The sandbox package-access question, logged unresolved since v3.3, is resolved** as pre-staged-not-proxied with a machine-readable vetted manifest and an expiring escalation path. Adds **D18** — the Level6 "sandbox" is a subprocess against host site-packages, and its `JARVIS_SANDBOX_NETWORK=0` is written in one place and read in none; §4.4b's gating table is therefore a specification for an unbuilt image, not a description of today. **Stage 0.5 remains BLOCKED and unaffected** — the companion-app track is parallel, synthetic-data-only, and does not move Stage 0.5's gate.
>
> **What changed in v3.9.** **D18 closed with real, independently-verified isolation.** The Level6 sandbox no longer runs the host interpreter against host site-packages: generated code runs in a provisioned standalone interpreter inside an AppContainer with no capabilities, a restricted token, and a job object — all non-admin, because Docker/WSL/Windows Sandbox are all absent on this machine and admin is not held (each checked before designing). `JARVIS_SANDBOX_NETWORK` deleted rather than repaired, with an AST test blocking its return. §4.4b's Clinical-data, Secrets and Network-egress rows move from specification to **enforced and verified** — a reviewer-authored probe with a control arm confirms a canary in the user's home directory, home-directory enumeration, outbound TCP and DNS all fail contained and all succeed uncontained on the identical script and interpreter. Adds **D19**: the sandbox has **no supply-chain integrity** — the closure is copied from host site-packages with no hashes or pinning — split out deliberately so D18's closure does not leave a manifest promising hash-pinning the code does not do. **Stage 0.5 remains formally BLOCKED** on two unmet prerequisites (physician access in real clinic conditions; a pre-registered Stage 1 priority list committed *before* that access). No implementation work was done against it, and E2 is explicitly not redefined down to what is reachable without a physician.
>
> **What changed in v3.10.** **Companion-app Phase 1 scaffolding built** (`AgentCore/comm_gateway/`, design note `docs/companion_app_scaffold.md`), gated on Phase 0 and D18 landing first. Project structure, the auth handshake, and the Session-creation flow — not feature-complete, Track A only. Session carries no channel field at all (checked structurally via `dataclasses.fields()`, one level down into CapabilitySet too), enforcing "Session Manager must never know which channel a session originated from." STRICT_LOCAL is the enforced default in two independent places, so code that forgets to load a policy still gets the safe value. No channel reaches T3 in this phase for any deployment mode — not because desktop voice is architecturally excluded (the trust-tier doc names it as an intended T3 channel) but because the four-invariant confirmation mechanism isn't built for anything yet. "Never renegotiated upward mid-session" is enforced by `SessionManager.register()` refusing re-registration of an existing session_id, not only by `CapabilitySet` being frozen — a frozen dataclass stops one instance being mutated, not a stronger one being substituted in. §4.4c's "all four items not started" is corrected: three of four now have scaffolding; JVMA remains genuinely unstarted.
>
> **What changed in v3.11.** **D18 re-verified unchanged** (three-layer boundary and the deleted `JARVIS_SANDBOX_NETWORK` read directly from the current code, not assumed from v3.9's closure). **D19 partially closed.** Re-examined D19's original "blocked on infrastructure" framing before acting on it, per instruction, and found it conflated two different things: the manifest's container-image hash-pinning (`pip install --require-hashes` against a package index) genuinely needs a container runtime this machine doesn't have and stays PENDING; but hash-pinning the files `sandbox_env.py` actually copies from the host is a checksum problem, not an infrastructure one. Built: `AgentCore/policy/adapter_sandbox_provisioned.lock.json`, a reviewed baseline of per-file hashes over the full resolved closure, verified by `provision()` before anything is built or copied, on every call including cache reuse, refusing with `SupplyChainIntegrityError` on any mismatch. Verified against a REAL host file, not a simulated one: a `packaging` dist-info file was genuinely mutated on disk, `provision()` refused, the file was restored, and the restoration was itself checked (`test_supply_chain_lock.py`). This closes the drift/tamper half of D19; the provenance half (verifying host packages were ever legitimate) remains open and stays with the container-image mechanism. **The scoped loopback exception was investigated, not delivered.** `LoopbackExceptionPipe` ACE-grants a single named pipe to the AppContainer SID — real, working, and adversarially verified for AppContainer running alone, after fixing four genuine bugs found while building it. Against `ContainedLauncher`'s actual default configuration (AppContainer + restricted token), the same grant is still refused; isolated by control to the restricted token specifically (job object is not a factor). Root cause not fully isolated beyond that. Kept in the codebase with both the positive and negative results pinned as adversarial tests, rather than removed or left claiming to work. **Container-upgrade-path note added** (`docs/adapter_sandbox_isolation.md` §9): if Docker/WSL/Administrator ever become available, D18's three-layer stack, the D19 host-baseline lock, and `LoopbackExceptionPipe` are all replaced by real container isolation, not layered under it. **Stage 0.5 remains formally BLOCKED**, untouched this phase.
>
> **What changed in v3.13.** **RHINAL 13-tool wiring: 12 of 13 wired** (`rhinal_attach_file` stays untouched, a named hard stop). Risk classes independently re-confirmed by reading `mcp-server/src/{index,tools}.ts` directly rather than trusted from the earlier verification entry's summary — 7 read-only (`recall`, `ask_vault`, `classify_worthiness`, `confront`, `get_calibration_score`, `get_case_graph`, `check_contradiction`), 5 write-capable (`decision_log`, `idea_to_spec`, `tag_prediction`, `resolve_prediction`, `start_case`). A real routing collision was found and fixed: the existing capture pattern for "log this decision"/"log that idea" was narrowed and the two dedicated tools took over that phrasing, correctly, now that they exist. A real dispatch bug was found by the new tests before anything shipped: the client was being constructed even for empty-input clarification prompts that should be genuine no-ops. Each write-capable tool individually verified with a real before/after mutation check against the live backend — not just "the call succeeded" — matching D19's mutate-and-confirm-refusal standard: case count +1 with the right title, the saved record's own `mode` field matching what was requested, calibration score fields moving by exactly the expected amount. No real patient/clinical data used anywhere — all test writes clearly labeled or the agent's own prior test records. Full suite: 692 passed, 1 skipped, 0 failures.
>
> **What changed in v3.12.** **D17 closed.** Investigated from the current code rather than the earlier finding's own description of it — confirmed the real cause: `CommandRouter._default_adapter_classes()` rebuilt all 14 default adapters from scratch on every unparameterized `CommandRouter()`, discarding 13 of the 14 adapters' worth of work just to read off types, with no caching of the (static, process-lifetime-fixed) result. Fixed with a module-level cache. Answers the deferred "why does a background tick cost ~1s" question the original finding raised but didn't chase: it didn't need to cost anything, it was just never memoized. Test also converted from a fixed-sleep assertion to a deadline poll, since a warm cache doesn't guarantee an isolated test's own first `CommandRouter()` is free. Verified 3/3 in fresh processes. Full suite unchanged at 630 passed, 1 skipped, 0 failures.

---

# NORTH STAR

> **A physician's capacity is limited by their judgment, not by their paperwork.**

This is the destination — a describable world-state that is currently false, and could someday be verified true. Everything below decomposes it into measurable hurdles, the way "make humanity interplanetary" decomposes into launch cost, reusability, life support.

| Hurdle | Current state | Analogous to |
|---|---|---|
| Software recommends but cannot complete actions | The Commit Gap — measured four independent ways | Launch cost |
| Clinical documents are unreadable to machines | Indic medical OCR essentially unclaimed (best model: 16 downloads) | Reusability |
| No system knows what is actually happening | World Model / patient-journey event graph — designed, unbuilt | Navigation |
| Trust ceiling on autonomous action | Approval gates everywhere — correctly, but it is a ceiling | Life support |
| Coordination is human-mediated | Stage 2 / Plan C | Orbital assembly |

**Why this framing rather than "build a better AI assistant":**

1. **It tells you what to refuse.** Diagnostic AI fails this test — it substitutes for judgment rather than freeing it. *(Corrected v3.5 — the claim below originally overstated its own reach; see the v3.5 audit note.)* Some declined items are directly refusable this way (self-dev mode conflicts with the approval discipline this north star protects); others were declined for narrower engineering reasons (KD weight-training conflicts with CPU-first hardware constraints; kimi-k3 is simply out of scale; outbound telephony is a disclosure/consent question) that don't reduce to this one sentence. The north star is the test for *new* proposals going forward — it is not a retroactive justification for every prior decision, and items logged before it existed (§4.4c, v2.6) have not all been re-tested against it. See below.
2. **It explains the sequencing already chosen.** Physician → administration → hospital-wide is *widening the radius of whose paperwork stops limiting them*, not an arbitrary staging.
3. **It survives contact with the graveyard.** Olive AI's goal was "AI workforce for healthcare" — a capability claim, so it had no way to detect it was failing. *"Is this physician's capacity still limited by paperwork?"* is answerable in one clinic, in one week.

**The unglamorous corollary.** SpaceX did not start by building Mars ships; they started by landing a booster — a mechanical, unromantic problem everyone else treated as solved-enough. JARVIS's equivalent is not the orb, the telephony gateway, or the agent swarm. It is the **Boundary Ledger** (§Stage 0.5): sitting in an OPD and recording every instance of the work failing to complete — software refusing, a rule misfiring, a dependency not arriving. Boring, invisible in a demo, and the only thing that generates data no competitor has.

**Test every proposed item against the north star sentence before scheduling it.** If it does not reduce the administrative ceiling on clinical judgment, it needs a different justification.

---

# PART 1 — WHAT JARVIS IS TODAY

## 1.1 One-sentence honest description

> A well-engineered, honest, local desktop automation agent with a strong planning/execution core and a self-coding subsystem. It contains **zero healthcare functionality of any kind.**

Not partial. Not prototype. Zero: no FHIR, no HL7, no ABDM/ABHA, no patient or encounter model, no OPD queue, no clinical vocabulary, no consent primitives.

## 1.2 Capability states — definitions

| State | Meaning |
|---|---|
| **VERIFIED** | Built, tested, confirmed working by documented live verification |
| **BUILT** | Code exists and is tested, not confirmed in the live path |
| **WIRED** | Reachable in the normal user path |
| **DARK** | Built but unreachable — no caller, or flag-disabled. *Inventory, not output.* |
| **DESIGNED** | Documented only. No runtime code. |
| **ABSENT** | Does not exist |

## 1.3 Layer map (L0–L15 canonical taxonomy)

```
L0  COMPUTE            external — Ollama host
      └── GPU presence UNVERIFIED → gates all Tier-2 inference work

L1  FOUNDATION MODELS  external — via Ollama
      ├── PREFERRED_MODELS   hardcoded fallback list, no runtime tier choice
      └── DEI / LoRA         DESIGNED (may fail by design)

L2  INFERENCE RUNTIME  Ollama
      ├── llm_engine.generate()        WIRED
      ├── generate_stream()            DARK ← exists at llm_engine.py:161, uncalled
      ├── warm-up / keep-alive         ABSENT
      ├── num_gpu / device config      ABSENT
      └── capability-tier router (Q1)  DESIGNED — see §3.7

L3  MEMORY  ⭐ posture: OWN
      ├── Persistent cross-session store (3a)   BUILT
      ├── Memory ↛ confirmation-gate boundary   VERIFIED ← real asset
      ├── conversation_manager._trim_to_budget  BUILT
      ├── rag_engine → serp_fetcher             WIRED, FRAGILE (Google HTML scrape)
      ├── summarisation                         ABSENT
      ├── temporal validity                     ABSENT
      ├── consolidation / forgetting            ABSENT
      └── procedural memory                     ABSENT
          ⚠ Storage is built. The contested, defensible half is not.

L4  PLANNING  ⭐ posture: OWN — STRONGEST AREA
      ├── IntentRouter.classify()      VERIFIED  canned/context/action/code/llm
      │                                ⚠ misroutes some "search for X" informational
      │                                phrasings to action instead of llm — see D13
      ├── CommandRouter                VERIFIED  5 bug classes fixed structurally
      ├── Resolution gate (3-branch)   VERIFIED
      ├── UIExecutor.execute_intent    VERIFIED  central pre-adapter validation
      ├── ODAVLoop                     WIRED     ⚠ incomplete gate-outcome handling
      ├── Level6 debug loop            VERIFIED
      ├── Approval gates + rollback    VERIFIED  ← real asset
      ├── Sub-agent spawning (3b)      DESIGNED
      └── NL scheduling (3c)           DESIGNED

L5  PERCEPTION  posture: own abstraction
      ├── screen_capture (mss)         BUILT, decoupled
      ├── Vision/                      BUILT, unverified
      ├── text-emotion detection       DARK — wired to nothing
      └── OCR                          DARK — AgentCore/ui_agent/vision/ocr.py,
                                       Path-B tree, unreachable from live loop

L6  EXECUTION  posture: integrate ✅ correct
      ├── 12 platform adapters         VERIFIED  focus-safety-fixed
      ├── browser_automation           VERIFIED  CAPTCHA/login-wall pause-resume
      ├── desktop launch-fallback      SPLIT     Telegram VERIFIED live (real running
      │                                          app found + activated, path matches
      │                                          the fix); WhatsApp's fallback logic is
      │                                          correct but unreachable in practice —
      │                                          open_app() false-positives via a Chrome
      │                                          "WhatsApp Web" window instead (S0-E2,
      │                                          2026-07-29, commit 31939c8; see D12)
      ├── Level6 SandboxRunner         VERIFIED
      └── LibCST AST transforms        VERIFIED

L7  VOICE  posture: integrate  🔴 ARCHITECTURAL LIABILITY ⚠ origin (D1) fixed
      │    2026-07-29 — label not yet reassessed; NetHyTechSTT dead-code status and
      │    the TTS gate are the remaining open questions under this label
      ├── WakeService (Vosk, grammar-locked)  VERIFIED
      ├── LocalSTT.listen_once()              VERIFIED — cloud path deleted, Vosk-only
      │                                        (S0-E8, commit a3c91d06, confirmed on
      │                                        origin/phase-2-adapter-wiring). Fixes D1.
      │                                        T3 flips CONTRADICTED → TRUE (§1.5).
      ├── NetHyTechSTT                        imported, apparently uncalled
      └── TTS (pyttsx3)                       WIRED  on hold pending Qwen3-TTS eval

L8  OS AI                                     N/A — not contested

L9  APPLICATIONS  posture: selective
      ├── code_engine                  VERIFIED
      ├── Level6 (4 phases complete)   VERIFIED  ⚠ off the healthcare path
      ├── jarvis CLI on PATH           BUILT
      └── onboarding / status box      VERIFIED

L10 HEALTHCARE PLATFORMS  ⭐ posture: INTEGRATE
      └── 🔴 EMPTY

L11 HEALTHCARE STANDARDS  posture: conform
      └── 🔴 EMPTY

L12 AUTOMATION PLATFORMS                      N/A
L13 DEVELOPER PLATFORMS
      ├── feature_flags/               BUILT
      ├── platform_adapters/           BUILT — adapter pattern is SDK-shaped
      └── RHINAL MCP integration       `rhinal_capture` WIRED (commit 80ae8cb);
                                       13 of 14 live-verified tools not yet wired

L14 ENTERPRISE AI                             N/A
L15 FRONTIER
      └── DEI / 8-layer routing probe  DESIGNED, falsifiable

CROSS-CUTTING — WORLD MODEL  🔴 THE NAMED GAP
      └── operational state: who exists · what exists · what is
          happening · why · confidence · last-updated · evidence
          ⟹ ABSENT today. Not a taxonomy layer — which is exactly
            why L0–L15 could not surface it as missing.
          ⟹ IT IS the patient-journey event graph (Stage 2),
            emitted from Stage 0.5 onward. Already decided —
            never previously named as a world model.

CROSS-CUTTING — GOVERN  ← the genuine differentiator
      ├── Honest-failure discipline    VERIFIED  consistent across subsystems
      ├── Confirmation gates           VERIFIED  memory cannot bypass
      ├── Approval-gated apply         VERIFIED  snapshot-first, reverts on partial failure
      ├── RollbackManager              VERIFIED
      ├── guards / safety / policy     PRESENT
      ├── Audit trail (remote cmds)    DESIGNED — Stage 1
      └── Consent (ambient recording)  BLOCKED — correctly, on legal input
```

## 1.4 Four structural observations

1. **Centre of gravity is L4+L6.** Planning and execution are genuinely good. This matches "OWN L4" but leaves "OWN L3" mostly unstarted.
2. **GOVERN is the sleeper asset.** Not a taxonomy layer — cross-cutting — and the most consistently well-built part of the system. Hardest thing to retrofit into a clinical product, easiest to underrate.
3. **The stack is inverted relative to the mission.** Deepest investment at L4/L6/L9 (general automation, self-coding); L10/L11 (the mission) empty; L3's defensible half empty. **This is the vertical-drift pattern.**
4. **L13 is accidentally well-positioned.** Adapter pattern + feature flags is already SDK-shaped. Unplanned optionality.
5. **Five of seven Cognitive-OS boxes already exist** (§5.0). The system is closer to the target architecture than the layer map suggests — the single genuine gap is the World Model, and that gap is already covered by a decision made under a different name.

## 1.5 Thesis status after grounding

| Thesis | Status | Evidence |
|---|---|---|
| **T1** — own the L3+L4 loop | **HALF-TRUE** | L4 genuinely strong; L3 is storage + safety boundary |
| **T2** — healthcare depth is a moat | **UNEVIDENCED** | Zero healthcare code. Intention, not artefact. |
| **T3** — local-first/privacy differentiates | **TRUE** *(flipped 2026-07-29)* | `recognize_google()`/`_fallback_listen` deleted from `LocalSTT.listen_once()`; Vosk is now the only recognizer; live-verified with real mic input; regression test added asserting no code path in the file can reach an external speech API. Commit `a3c91d06`, confirmed on `origin/phase-2-adapter-wiring`, not local state. Fixes D1. Full trail in the execution log's S0-E8 entry. |
| **T4** — adapters over legacy systems | **PARTIALLY PROVEN** | Proven on consumer apps; untested on clinical systems |

## 1.6 Known defects (all verified)

| # | Defect | Severity |
|---|---|---|
| ~~D1~~ | ~~`LocalSTT.listen_once()` calls `recognize_google()` **first**~~ — **✅ RESOLVED**, commit `a3c91d06` (S0-E8). Both cloud entry points deleted; verified by grepping the remote git object. **T3 now TRUE.** Kept in table for trail. | ~~🔴~~ closed |
| ~~D11~~ | ~~4 pre-existing test failures, dead since initial commit~~ — **✅ RESOLVED**, commit `21c37832`. All 4 fixed (not just found): `.policy`→`.config` reference, `file_path` now opened as the real written file inside the sandbox dir, `hmac_signature`→`sig` (the real, working key). All 4 formerly-failing tests now genuinely pass. | ~~🟡 Low~~ closed |
| ~~D12~~ | ~~`AvailabilityChecker`/`WhatsappDesktopAdapter` false positive on PWA shortcuts~~ — **✅ RESOLVED**, commit `54a86665`. `GUIBackend.activate_window()`/`close_window()` gained `exclude_process_names`, wired into both whatsapp/telegram desktop adapters (open + close). Live-verified both directions: WhatsApp's `open_app()` now correctly returns `False` (was `True`); Telegram's real-app detection unaffected. | ~~🟠 Medium~~ closed |
| ~~D13~~ | ~~`IntentRouter` misroutes "search for X" to `action`~~ — **✅ RESOLVED**, commit `6053c942`. ACTION_PATTERNS' search entry restricted to phrasings with an explicit action-continuation verb; bare "search for X" now falls through to `handler="llm"`. Live-verified against both original examples plus two non-regression guards (continuation case stays action, platform-named search still reaches the resolution gate). | ~~🟡 Medium~~ closed |
| ~~D2~~ | ~~`memory_store.py` "encryption" is XOR with hardcoded default key~~ — **✅ RESOLVED**, commit `6e508780`. Real AES-256-GCM under a key from `AgentCore/secure_key.py` (OS keyring by default, fail-closed on any resolution failure — never an insecure fallback). `mode_manager/audit.py`'s identical HMAC-key weakness fixed in the same commit, sharing the same key-resolution module. Legacy XOR data migrates on load with a verified round-trip and a hard stop on any single record's failure. Two more files with the identical weakness found but not fixed (`learning_system/audit_log.py`, `ui_agent/utils/ui_audit.py`) — logged as a follow-up, not silently expanded into this phase. | ~~🔴 Critical~~ closed |
| D3 | Import time ~16s (was 29s). Target for between-patient use: **<3s**. v3.41, on real Windows (Server): the program 0.6 s and the quick ear 1.0 s on a second start, Whisper ready after about 4 s; the speech model before needed 16 to 28 s | 🟢 Met in parts; the whole start on an ordinary PC is still to be timed |
| D4 | `rag_engine → serp_fetcher` scrapes Google HTML; fragile + ToS exposure | 🟠 High |
| ~~D5~~ | ~~Hardcoded `C:\Users\chatu` path in `Brain/brain.py`~~ — **✅ RESOLVED**, commit `8ce7f044`. Blueprint named only one file; 3 more live occurrences found and fixed too (`Features/clap_with_music.py`, `Time_Operations/throw_alert.py`, `ui.py`). Verified zero remaining repo-wide. | ~~🟡 Medium~~ closed |
| ~~D6~~ | ~~`LLMEngine` uses `subprocess(["curl", ...])`~~ — **✅ RESOLVED**, commit `fb332247`. Both `generate()` and `chat()` switched to `requests.post()`, matching `generate_stream()`/`chat_stream()`'s existing pattern. Live-verified against the real Ollama backend. | ~~🟡 Medium~~ closed |
| ~~D7~~ | **✅ RESOLVED v3.31**: the generic OBSERVE/DECIDE/ACT path this row was about is removed (review H1). It could type into whatever window was in front, press Enter, run spoken words as a Windows command and force-close programs. `ODAVLoop` now runs one registered action or refuses. | ~~🔴 High~~ closed |
| ~~D8~~ | ~~`co_brain.py` legacy system #1 not retired~~ — **✅ RESOLVED v3.26** (Phase 5b): deleted with its recogniser and 25 files only it used. | ~~🟡 Low~~ closed |
| D9 | Default branch is stale `feature/improve-readme-presentation-…`, 30+ commits behind | 🟡 Low |
| ~~D10~~ | ~~Level6 enablement flipped outside version control~~ — **✅ CLOSED v3.51**: off, one switch, in the repo, read by everybody. | — |
| ~~**D20**~~ | ~~Test runs write into the real repo tree.~~ — **✅ RESOLVED v3.21**, commit `077a912b`. `AuditLogger` honours `JARVIS_CODE_ENGINE_LOG_DIR`, `Level6Metrics` honours `JARVIS_LEVEL6_METRICS_PATH`; a repo-root `conftest.py` redirects both per test. 6 tests pin the mechanism; those two files are no longer written (two empty folders remain from other tests — D26). | ~~🟡 Low~~ closed |
| ~~**D21**~~ | ~~`jarvis.py` cannot be imported on any non-Windows machine.~~ — **✅ RESOLVED as scoped v3.21**, commit `8929035d`: `winotify` is imported inside `Alert()`; off Windows the alert is printed. ~~**Narrowed:** headless Linux still can't import `jarvis.py`, because legacy `co_brain → Automation/open_App.py` imports `pyautogui`, which needs a display — part of D8.~~ **Fully closed v3.26** (Phase 5b): `co_brain` is gone and `import jarvis` works without a display (independent review: 29 fewer Linux failures). | ~~🟡 Low~~ closed |
| ~~**D22**~~ | **✅ RESOLVED v3.22** (commits `d8119dca`, `6e5069a0`, `69ca64c9`; Windows CI run `50591079432`: 738 passed, 0 failed). Original finding follows. ~~The Level6 sandbox's D19 lock refuses on any host whose package versions differ from the baselined one — and nothing pins those versions.** On a clean Windows CI runner, 36 of 38 non-passes are Level6 tests hitting the lock: 30 raise `SupplyChainIntegrityError`, 2 fail a direct `verify_lock` mismatch assertion, 1 hard-codes `packaging-25.0` (`test_supply_chain_lock.py:92`), 3 report `sandbox_failed` with no message (consistent, unproven). **Root cause is version drift, not the machine itself** (found by the independent reviewer, re-checked by the builder): the lock covers 21 packages, but `requirements.txt` pins only `playwright`, so a fresh install picks up newer `greenlet` (lock 3.3.1 → CI 3.5.6), `pyee`, `typing_extensions`, `packaging` (25.0 → 26.4). The owner's own machine would fail the same way after a reinstall. The lock also records `pillow 11.3.0` while `requirements.txt` has pinned `Pillow==12.1.1` since `dbef62f8` — the baselined host didn't match the project's own requirements. **Owner decision needed** (options, none weakening the refusal): pin the locked closure (a constraints file) so every install matches; a reviewed re-baseline command per machine; or a test-built lock fixture. | 🟠 Medium |
| ~~**D23**~~ | ~~STT subprocess test times out on a cold Windows host.~~ — **✅ RESOLVED v3.21**, commit `5042e501`. Root cause read from `local_stt.py`: `LocalSTT()` downloads the ~1.8 GB model synchronously when it isn't on disk; the owner's machine had it, CI didn't. The test now stubs the download. Passed on Windows CI run `50585484926`. **Product finding kept open:** first run on a new PC blocks on that download with no progress feedback. | ~~🟡 Low~~ closed |
| ~~**D24**~~ | ~~"open browser" → not installed on a Windows runner.~~ — **✅ RESOLVED v3.21**, commit `7216bbf0`. Measured root cause: the registry scan printed 414 app names and exited 1 (empty stderr); `_run_powershell()` discarded stdout on any non-zero exit, so every desktop app read as not installed on such a machine. Output is now kept and the exit code recorded in `availability.last_failures`. An earlier wrong fix (`20078974`, rewrote the scan on a guessed cause) was reverted. Verified on Windows CI run `50586447567`: Chrome, Edge and Firefox detected, `BrowserAdapter` installed, test passes. | ~~🟠 Medium~~ closed |
| ~~**D25**~~ | ~~Installed-app matching is plain substring matching.~~ — **✅ RESOLVED v3.23** (`35936f2f`): each connector declares `INSTALL_REQUIREMENT`; `AvailabilityChecker.is_available()` applies it; `ResolutionGate` and onboarding use it. 10 tests on real Windows names. Also fixed: web connectors (YouTube, Google, Amazon, Twitter, Spotify) read as not installed on PCs where no app name happened to contain their alias. | ~~🟠 Medium~~ closed |
| **D26** | Some tests still create empty `data/logs` (mode_manager tests) and `data/action_templates` (`learning_system/action_discovery.py:71`) in the repo; no files written. | 🟡 Low |
| ~~**D27**~~ | **✅ RESOLVED v3.26** (Phase 5b): `NetHyTechSTT` deleted; every mode uses local Vosk; the old cloud chat fallback (`Brain/brain.py` via `webscout`, and its router `AgentCore/pipeline/`) deleted too, with `webscout` removed from requirements. A test forbids importing any of them or a cloud speech client, or naming the old site. Selenium stays, for web search only (`serp_fetcher`, `web_search`), not speech. Original finding: **The default start mode sends your voice to an external website.** `python jarvis.py` (Start-Jarvis option 1) runs `co_brain.Jarvis()`, whose ears are `NetHyTechSTT/listen.py`: Selenium opens Chrome on `allorizenproject1.netlify.app` for speech recognition. S0-E8 made `LocalSTT` offline, but this mode never uses `LocalSTT` — so T3 ("local-first") is true for `--convo`/`--service` only. Same mode's chat fallback (`Brain/brain.py`) uses a cloud chat service (`webscout` TurboSeek) when Ollama is down. | 🔴 High (privacy) |
| ~~**D28**~~ | **✅ RESOLVED v3.26** (Phase 5b): one brain; `--service` runs the same turn handling as `--convo`, one command per wake. Three other start paths that also dropped every command into `input.txt` (`WakeService/jarvis_service.py`, `windows_service.py`, `audio_helper.py`) deleted; Windows Startup (`service_installer`) already runs `jarvis.py --service`. A test forbids any `input.txt` writer. Original finding: **Two brains in one program, and `--service` drops commands.** `--service` runs the offline wake word and offline STT, then writes the text into `input.txt` (`jarvis.py:864-876`) — but nothing in that mode reads it: the reader, `co_brain.check_inputs()` (a busy loop, `co_brain.py:114`), is started only by `co_brain.Jarvis()` from `main()`, i.e. the default mode (`jarvis.py:1519`). So `--service` commands are lost unless a second `python jarvis.py` is running in the same folder. Only `--convo`/`--background` reach `IntentRouter`/`ResolutionGate`/`UIExecutor`/the audit trail. *(Corrected after review: the first version said `--service` hands commands to the old brain.)* Retiring the old brain (D8) closes D27 and D28 together. | 🟠 High |
| **D29** | ✅ **CLOSED 23 Dec 2026.** Files built but never started. 100 were found and listed in `docs/UNUSED_FILES.md`; the owner said yes to removing 44, and the 56 worth keeping are named there with the reason. | 🟢 Closed |
| ~~**D30**~~ | **✅ RESOLVED v3.26** (Phase 5b): the old brain is gone, and the last "Done." without an action (missing action engine) now says nothing was done. Original finding: **Old-brain app commands report success without doing anything** (found by the independent reviewer, v3.22; reproduced on Linux with Windows modules stubbed, **not yet on Windows**). `Automation/Automation_Brain.py:159-162` returns as soon as the UI-agent dry-run planner succeeds, and it succeeded for every sample: "open spotify" / "open chrome" were planned by `FileExplorerAdapter` and did nothing; "send whatsapp hi" got a simulated "SUCCESS: Sent via Native API" (`ui_agent/adapters/whatsapp_adapter.py:43-44`) with nothing sent. `action_router.py:144-146` calls `execute_native` even in dry-run. A fake-success path — the class this project's honest-failure rule exists to stop. Retiring the old brain (D27/D28) removes it. | 🔴 High |
| **D32** | Playwright counts as installed if any folder named `chromium*` exists in its browser cache (`availability.py:98`), including `chromium_headless_shell-*` and builds left by older Playwright versions; the web connectors need the full Chromium build for the installed Playwright version. Can say "available" when launch will fail. `PLAYWRIGHT_BROWSERS_PATH=0` reports unavailable (fails safe). Review N2. | 🟡 Low |
| **D31** | `jarvis.py --validate-platforms` (`jarvis.py:1567-1576`) now finds 0 generated adapter folders and passes trivially; remove or repoint it. Inside the sandbox, `-p no:logging` means generated tests using `caplog` error, and generated code that opens `os.devnull`/`subprocess.DEVNULL` is denied — both fail safe, recorded so they aren't mistaken for bugs. | 🟡 Low |
| ~~**D18**~~ | ~~The Level6 "sandbox" is not a sandbox, and one of its variables reads as a control it does not implement.~~ — **✅ RESOLVED**, commit pinned in the execution log. `sandbox_runner.py` no longer runs the host interpreter against host site-packages. Generated code now runs in a **provisioned standalone interpreter** (own `sys.prefix`, populated only from the vetted manifest) inside **three stacked OS-enforced boundaries**, all non-admin: an **AppContainer with no capabilities** (WFP denies every socket; LowBox token denies files lacking an ACE for the package SID), a **restricted token** with the user SID deny-only (the user profile's own ACLs stop applying), and a **job object** (kill-on-job-close, process/memory/CPU caps, UI restrictions). The launcher **refuses to run if a required layer is unavailable** rather than degrading silently — the degradation being the original defect. `JARVIS_SANDBOX_NETWORK` is **deleted, not repaired**, and an AST-based test fails if it is reintroduced. **Independently verified by the reviewer, not accepted from the implementing pass:** a parent-authored probe ran the identical script and identical interpreter twice, contained and uncontained — contained, a canary in the user's home is `PermissionError`, `~` enumeration is `PermissionError`, TCP to 1.1.1.1:443 is `PermissionError [WinError 10013]`, DNS is `gaierror`; uncontained, the same probe read the canary, listed 99 entries, connected, and resolved. The control arm is what makes this evidence rather than a passing assertion. **Container isolation was not available** (no Docker, no WSL, no Windows Sandbox, not admin — all four checked), so this is what the machine genuinely supports, and it is not a container: same kernel, same filesystem, same network stack. | ~~🟠 High~~ closed |
| ~~**D17**~~ | ~~`test_calls_refresh_repeatedly_on_interval` cannot pass on a machine where `_installed_map()` is slow.~~ — **✅ RESOLVED, v3.12.** Root cause confirmed by direct measurement, not the earlier finding's assumption: `CommandRouter._default_adapter_classes()` reconstructed all 14 real adapter instances from scratch on every unparameterized `CommandRouter()`, just to read off their types — nothing cached the class map itself. Fixed with a module-level cache (`AgentCore/command_router.py`); repeated construction measured at 0.0s per call afterward, down from ~0.28-0.6s. Answers the "more interesting question" the original finding named: a background tick cost ~1s because it recomputed a static mapping every time, not because the work was inherently expensive. Test also made deadline-based (`test_onboarding.py`) rather than fixed-sleep, since caching alone doesn't guarantee the rescanner's *first* tick in an isolated process is fast. Verified 3/3 in fresh processes, matching the original reproduction. Full suite unchanged at 630 passed, 1 skipped, 0 failures. | ~~🟡 Low~~ closed |
| ~~**D19**~~ | **PARTIALLY RESOLVED, v3.11.** The original framing — "genuinely blocked on infrastructure, not effort" — was re-examined before being trusted, per instruction, and found to conflate two different mechanisms. The manifest's container-image hash-pinning (`image.base_digest`, `image.lockfile`, `pip install --require-hashes` against a package index) genuinely needs a container runtime this machine does not have; that half is **still blocked, unchanged**, and `adapter_sandbox_dependencies.yaml`'s `image:` fields stay null. But hashing the files `sandbox_env.py` actually copies from the host's site-packages needs nothing but a checksum, and that half is **now built and enforced**: `AgentCore/policy/adapter_sandbox_provisioned.lock.json` is a reviewed baseline of per-file hashes over the full resolved closure; `provision()` verifies the current host state against it before building or copying anything, on every call including cache reuse, and raises `SupplyChainIntegrityError` on any mismatch. **Verified against a REAL host file**, not a simulated one: a real `packaging` dist-info file was mutated on disk, `provision()` genuinely refused, the file was restored, and the restoration was checked too (`AgentCore/level6/tests/test_supply_chain_lock.py`, `TestProvisionRefusesOnRealHostTamper`). **What this does not close:** provenance. The lock pins to a reviewed baseline and catches drift/tampering since that baseline was committed; it cannot tell you the host's packages were ever legitimate to begin with — that remains the container image's job, and remains blocked on the same missing infrastructure as before. | 🟡 Medium — drift/tamper half closed; provenance half remains 🟠 High, blocked on infrastructure |
| **D17** | **`test_calls_refresh_repeatedly_on_interval` cannot pass on a machine where `_installed_map()` is slow.** `PeriodicAvailabilityRescanner._run()`'s loop body calls `refresh()` then `_write_scan_cache()`, and `_installed_map()` measures **~0.97s even with a `Mock` checker** on this machine. The test uses `interval_s=0.1` and `time.sleep(0.45)`, then asserts `call_count >= 2` — but one iteration costs ~1.07s, so exactly one can complete. The test assumes an instant loop body; the implementation does not have one. **Pre-existing, not a regression** — verified by running it on a clean `HEAD` worktree (fails 3/3 there, 5/5 on branch, identical). Environment-timing-dependent: it passed in earlier full-suite runs the same day. Two candidate fixes, neither chosen here: make the test tolerate a slow body (poll for the call count with a deadline rather than a fixed sleep), or question why `_write_scan_cache()` does ~1s of work per tick at all — the latter is the more interesting question and touches the rescanner's real cost, not just the test. | 🟡 Low — test-only symptom, but the ~1s-per-tick cost it exposes may be a real product question |
| ~~**D16**~~ | ~~`rhinal_capture` performs a real network write to the physician's external RHINAL vault with no who/what/when/why/source/consent record~~ — **✅ RESOLVED**, commit `64055a1b`. Split out of D15 as its only genuine half. Covered via the new `AgentCore/mcp_audit.py`'s `audited_mcp_write()`, which reuses `audit_trail.py`'s mechanism and its exact two-tier failure model **without** forcing the call through the GUI-shaped `Intent`/`AdapterBase`/`ResolutionGate` machinery (that path models an install-detection question RHINAL does not have). Emits **two** records per write — `attempted` before the wire, outcome after — because `rhinal_mcp_client.py` raises the same `RhinalCallError` for both "could not reach" and "server reported an error", so a failure return does not prove nothing was written remotely. Reusable for the other 13 RHINAL tools and any future MCP write. 13 new tests including one that runs the real `AppendOnlyAuditLog` and verifies both records' chain linkage on disk. | ~~🟠 High~~ closed |
| ~~**D15**~~ | ~~DEC-002's audit trail does not cover two live handlers (`code_engine`, `rhinal_capture`).~~ — **✅ CLOSED as originally scoped, split into one non-issue and one narrower real gap *(v3.7)*.** The finding was that `jarvis.py` dispatches both handlers directly (lines 883, 895), never constructing a `daemon.intent_parser.Intent`, so neither reaches `UIExecutor.execute_intent()` and neither emits a record. **`code_engine`: confirmed intentional, not a gap.** It is build/development infrastructure — the same category as Level6 — and was never meant to route through the *clinical action* path; auditing it would conflate developer tooling with physician actions in a compliance record. Owner-confirmed by design. **`rhinal_capture`: a real gap, and narrower than first logged** — a genuine external network write to the physician's vault with no who/what/when/why/source/consent trail. Split out and fixed in its own phase (see **D16**). DEC-002's §4.1 coverage caveat stands as written: the claim is narrowed to what the code supports, the architecture is not reopened. | ~~🟠 High~~ closed |
| ~~**D14**~~ | ~~Same hardcoded-default-key weakness D2 fixed in `memory_store.py`/`mode_manager/audit.py` also exists in `AgentCore/learning_system/audit_log.py` and `AgentCore/ui_agent/utils/ui_audit.py`.~~ — **✅ RESOLVED**, commits `b338c4fb` (DEC-002, `learning_system/audit_log.py` fixed as a byproduct of reworking `LearningAuditLog` into a thin wrapper over the shared audit engine) and `4ca05bfb` (`ui_agent/utils/ui_audit.py`'s own dedicated fix, same `AgentCore.secure_key.resolve_key()` pattern, own purpose namespace `"ui_audit"`/`JARVIS_UI_AUDIT_KEY`). Both confirmed live on the pushed remote object; 4 new tests for the second half alone (fail-closed construction, real sign/verify round trip, two different keys producing two different signatures, and a direct regression guard that the retired `"JARVIS_UI_SECRET"` literal no longer produces a matching signature). Full trail in the execution log. | ~~🟠 High~~ closed |

## 1.7 Dark capability inventory

Real engineering producing **zero user value** until wired:

- `generate_stream()` — largest available perceived-latency win, cost **xs**
- text-emotion detection — built, boundary-tested, wired to nothing
- `jarvis_orb.py` — ~~built and **approved**, untested on Windows terminal, not yet wired~~ ~~does not exist anywhere in the repository (v3.16)~~. **Corrected again, v3.17:** the v3.16 finding was accurate as checked — the file was genuinely absent from this repo, every sibling checkout, and common outside-git locations at that time. It existed outside the repository the whole time; the project owner located it and provided the real source directly. Now committed at `c4ad42cf`, wired into `PersistentWakeService.start()` (§3.8), live-verified, tested (`tests/test_jarvis_orb.py`, 9/9 passing). No longer dark capability — removed from future revisions of this list.
- `AgentCore/ui_agent/vision/ocr.py` — OCR in the unreachable Path-B tree

---

# PART 2 — THE ROADMAP

**Path, as decided:** physician → administration → hospital-wide.

**Stage numbering is now unified** across all four prior schemes. EMR adapter precedes ambient mode (ambient with nothing to write into is just recording).

## Stage 0 — Reliability layer *(all 9 exit criteria AND all 8 numbered work items closed 2026-07-30 — not renumbering the original "72%", its computation basis isn't recorded here. D2 closed, commit `6e508780` — Stage 0.5's real-clinical-data gate is clear. D14, a narrower non-gating follow-up found while closing D2, is also closed, commits `b338c4fb`/`4ca05bfb` — see §1.6.)*

> **Evidence for every closed row is in `JARVIS_EXECUTION_LOG.md`** — commit SHA, what verified it, and any finding it produced. A bare ✅ without that trail is not acceptable in this table.

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| S0-E1 | 3-engine + installed-app audit formally closed | ✅ | Per-engine verdict; all 4 suite failures named + provenance-checked → D11; conversational-layer misroute → D13 |
| S0-E2 | Desktop adapter launch-fallback independently verified | ✅ | `31939c8` — diff read, 4 tests re-run independently, real unmocked `open_app()` run against both adapters → surfaced/sharpened D12 |
| S0-E3 | Knowledge-retrieval fix (API tiers + failover) | ✅ | `20ce0a88` — SerpApi/Serper/browser tiered chain, config-driven, live-verified against the real SerpApi endpoint (a real key was supplied for this phase). Quota tracking corrected from the original "response headers" assumption to the real `/account.json` endpoint. Serper tier built but not live-verified (no key available) — flagged, not claimed. |
| S0-E4 | Command routing verified across bug classes | ✅ | 5 bug classes fixed structurally |
| S0-E5 | Resolution gate + honest-failure discipline | ✅ | |
| S0-E6 | Level6 approval-gated apply with rollback | ✅ | |
| S0-E7 | Persistent memory storage + boundary tests | ✅ | |
| S0-E8 | **Local STT — cloud path deleted** | ✅ 🔴 | `a3c91d06` — remote git blob grepped, zero cloud refs. **T3: CONTRADICTED → TRUE** |
| S0-E9 | Tier-1 inference wins (streaming, warm-up, token budgets) | ✅ | `bc83d7ec` — real end-to-end measurement on the actual jarvis.py path: 34.04s → 9.87s to first spoken word (24.17s faster). `chat_stream()` added (`generate_stream()` alone couldn't reach the live path, which uses `/api/chat` not `/api/generate`), warm-up wired at live startup only (not the constructor default — see execution log), `chat()` gained task-aware `max_tokens`. Re-measured per §3.7b's sequencing as instructed — the 9.87s number is the new baseline; whether that's fast enough to defer routing work further is the owner's call, not decided here. |

**Work items, in order:**

1. **STT: Vosk-first, cloud path deleted.** Not deprioritised — *deleted*. Fixes D1, unblocks T3. Whisper evaluated later as an accuracy upgrade against measured CPU latency, not assumed. *(Done in v3.41: Whisper small.en is the main ear; a small Vosk model stays for the end of the sentence, short answers and names.)*
2. Close the audit formally. Perpetual "in progress" hides state.
3. Verify `31939c8`.
4. ~~Knowledge retrieval: SerpApi primary → Serper secondary → browser-automation last resort.~~ **Done (S0-E3, commit `20ce0a88`).** Config-driven providers, quota tracking (corrected to the real `/account.json` endpoint, not response headers — see execution log), user-visible provider switch, "let me check that" narration wired to `self._speak`, honest failure if the whole chain fails.
5. **Wire `generate_stream()`** — cost xs, speech starts at token 1 not token 150.
6. Model warm-up; task-aware token budgets (`MAX_TOKENS` 256 default; callers already vary 50–200).
7. ~~Fix D5 (hardcoded path), D6 (curl→HTTP client).~~ **Done, commits `8ce7f044`/`fb332247`.**
8. ~~Fix D2 — replace XOR with real encryption before any clinical data touches the system.~~ **Done, commit `6e508780`.** Stage 0's own D2 gate for Stage 0.5 is now clear — see D14 below for a narrower, non-gating follow-up found while closing this.

**Freeze during Stage 0:** no further Level6/L9 investment, no DEI research, no orb wiring, no emotion wiring, no new desktop adapters.

## Stage 0.5 — One workflow, one physician ⭐

> **Stage 1 priorities frozen before any physician session (2026-12-22):** `docs/STAGE1_PRIORITIES.md` at commit `9d722d3c3b5e`, approved by Ayan. S05-E2 is judged against that commit. After it, only dated "changed after feedback" notes.

*The stage everything else depends on before launch. (v3.25: Stage 1 development no longer waits for it; launch does.)*

> **🟡 STATUS (v3.25, owner decision 2026-12-22): PRE-LAUNCH GATE — no longer blocks development.** Everything below still applies *before launch*: no launch to a physician or hospital until S05-E1/E2/E3 are met in real clinic conditions. Stage 1 work may proceed in the meantime. The Stage 1 priority list is pre-registered in `docs/STAGE1_PRIORITIES.md` (approved and frozen 22 Dec 2026). The original v3.7 status is kept below for the record.
>
> **🔴 Original status (v3.7) — BLOCKED — not paused, not in progress *(declared 2026-08-12)*.** A full design proposal exists (data model + status state machine, dummy OPD UI shape, Boundary Ledger schema, and how E1/E2/E3 get measured). **Implementation has not begun and must not begin**, on two unmet prerequisites:
>
> 1. **Physician access in real clinic conditions.** Gates S05-E1 and S05-E3 definitionally, and S05-E2 transitively. No engineering advances these.
> 2. **A pre-registered Stage 1 priority list, committed to git *before* that physician access happens.** Without a "before," S05-E2's "visibly reshaped Stage 1 priorities" is unfalsifiable — any "after" can be narrated as responsive. **This cannot be retrofitted.**
>
> **Do not redefine the exit criteria down to what is reachable without a physician.** That redefinition is precisely the drift §4.6 exists to catch, and it would convert the one stage that closes the validation gap into another engineering exercise. If access stays unavailable, the correct state is "Stage 0.5 blocked," reported as such.
>
> *Custody note:* the design proposal is **not yet a tracked artifact in this repo** — it currently exists only in conversation, which the custody rule at the top of this file identifies as the exact failure mode this project has already suffered twice. Committing it is a prerequisite of unblocking, not part of it.

**Build:**
- **Dummy OPD UI first** — a simulated queue (patient, status, notes) to develop against before touching any real system. Cheapest place to make mistakes.
- OPD queue: patient list, current, next, status transitions
- Local voice → `intent_router` → verified UI action
- **Audit trail architected in from line one** (DEC-002 — P0/10.00, highest-priority item in the generated roadmap). Every action emits who/what/when/why/source/consent. Retrofit cost grows with every adapter; the decision is one-way.
- **Boundary Ledger** — log every completion failure observed on real clinical input: a deterministic rule that was wrong or ambiguous, *and* hospital software that refused or could not complete an action. One ledger, not two. This *is* the symbolic-vs-learned boundary map, and it costs one workflow instead of a research programme.

  **Scope resolution (v3.7) — capture broad, classify downstream. These were never two systems.** Earlier versions read as if they described two: this bullet said "deterministic rule was wrong" (JARVIS-internal, machine-detectable) while the v3.0 reframe below said "hospital software fails to complete an action" (hospital-wide, physician-reported). Different capture mechanisms, different datasets, and an unresolved ambiguity about which one S05-E3 must contain. **Resolved: the ledger is a flight recorder.** At capture time it records *every* observed completion failure, undifferentiated — no judgment about whose fault it is, because that judgment is exactly what the ledger exists to produce and cannot be made reliably in the moment by a physician mid-OPD. **Classification happens downstream, at analysis time**, where Adaptive Adapter Generation's trigger logic (§4.4b) separates *fixable by us* (an unreachable HMIS field, a broken UI path — the adapter-generation signal) from *not fixable by definition* (a doctor delaying care, a colleague not answering, a stockout — real Commit Gap data, but not an engineering backlog). Two consequences worth stating: capture must never ask the physician "was this JARVIS's fault?", and a not-fixable-by-us entry is **not noise** — it is precisely the operational-bottleneck evidence the Stage 2 COO buyer wants and no competitor has.

  **Reframe (v3.0, language aligned to the scope resolution above in v3.7) — this is the product, not a debug artifact.** As originally scoped it reads as an internal research output. Look at what it actually accumulates: a timestamped, physician-verified record of exactly where *the work stops* — whether the thing that stopped it was hospital software, JARVIS's own rule, or a human dependency. **That is the Commit Gap, measured, in one real hospital.** It cannot be scraped, bought, or LLM-generated — it exists only if someone sits in an OPD and records failures as they occur. Qventus does not have it. Abridge does not have it.

  **Consequence: JARVIS's first shippable form may be a failure recorder, not an automation tool.** Shadow mode, acts on nothing, logs *"doctor tried to close encounter → HIS rejected → missing discharge-summary field → 4 min lost."* Why this is a stronger wedge than the OPD queue itself: **zero clinical risk** (acts on nothing, so DEC-002 and PG-001 are satisfied trivially rather than blocking) · **immediately valuable to the Stage 2 COO buyer** (bottleneck analytics delivered years early) · **it is the training set** (every entry is a labelled example of what to automate next, ranked by real frequency and real cost) · **MOAT-004 compounds from day one** without writing a single adapter. The Commit Gap thesis holds that the market cannot close the gap because there is no outcome data — this is a product whose entire function is generating that data.
- **Event emission from day one.** Every state change writes a provenance-stamped event. This is the substrate Stage 2 needs — build it now or Stage 2 becomes a rewrite.

**Explicitly not in scope:** FHIR, ABDM, EMR integration, remote access, ambient mode, cloud anything.

**Exit criteria:**

| ID | Criterion |
|---|---|
| S05-E1 | OPD queue used by one physician in real clinic conditions |
| S05-E2 | Physician feedback captured and has visibly reshaped Stage 1 priorities |
| S05-E3 | *(Added v3.5 — the v3.0 Boundary Ledger reframe changed what Stage 0.5 might ship without this table being updated to match.)* Boundary Ledger run in shadow mode for the stated one-week/one-OPD period, with real entries logged (not a build criterion — a usage criterion, same shape as S05-E1) |

**Parallel, zero-cost:** begin the Indic OCR corpus, Track A only (see §3.4).

## Stage 1 — Physician depth

**1a — The Adapter.** One real clinical system, bi-directional.
- **ABDM/FHIR protocol adapter is the primary path.** One well-built ABDM adapter reaches ~250 government-certified HMIS platforms — every certified vendor has already implemented FHIR R4, ABHA identity, and consent exchange.
- Bahmni/OpenMRS first as the learning target: open source, readable schema, local test harness, zero vendor cooperation needed.
- Visual/UI automation is the **long-tail fallback**, never the primary strategy (§3.2).
- **Gate: UNK-03′ liability must be resolved before any clinical write.**

> **Pending strategy input — not yet decided, do not treat as settled.** The execution log records an evidence-backed argument (the "Commit Gap" reading of the `Dissection` corpus) that ABDM belongs at **Stage 2**, not here, because standards govern inter-institutional exchange and cannot reach inside hospital workflow (LAW05). This is a **Parts 1–3 strategy rewrite, explicitly out of scope for any single phase** — it needs a deliberate review, not a queue item silently overwriting 1a above. See the execution log's "Findings that change strategy" section for the full argument before this is decided either way.

**1b — Ambient mode.** Only after 1a; ambient needs a system to write into.
- Never default-on; explicit per-session activation
- Mandatory visible/audible indicator — everyone in the room, not just the physician
- Automatic timeout, re-confirmation to continue
- **Proactive suggestions only.** Recording→RHINAL stays **consent-blocked** pending DPDP + medical council + hospital policy resolution. Not an engineering question.

**1c — Remote access.** WhatsApp/Telegram inbound, same pipeline, no new command surface.
- **Authentication is a hard prerequisite**: second factor (PIN/pairing), session-based trust with timeout, full audit trail. Phone-number identity alone is insufficient.
- Machine-off is a hard limit. Resolution: **queued delivery** — platforms hold messages; JARVIS processes on return. No always-on cloud.
- Host machine must be treated as infrastructure (kept powered on), not a laptop shut at day's end.

## Stage 2 — Administration *(this is Plan C)*

Buyer shifts: physician → **COO + CFO + CNO**, with CIO as design authority.

**Discharge-to-Claim Command Center**, for 50–300-bed Indian multi-specialty hospitals:

1. Assemble operational + documentation state for every inpatient encounter
2. Identify discharge blockers, missing documents, authorisation gaps, claim-readiness defects
3. Assign next action to the accountable role (nurse, doctor, front desk, billing, pharmacy, housekeeping, payer liaison)
4. Escalate ageing exceptions; produce an auditable, human-approved discharge/claim packet
5. Feed bottleneck analytics to COO/CFO

**Architecture:** modular Healthcare Operations Fabric, **not** a monolithic Hospital OS.

```
Existing HIS / EMR / ERP / LIS / RIS-PACS / payer portals / ABDM / PDFs / voice
                          │
           connectors + secure ingestion + OCR + mapping
                          │
   canonical patient-journey event graph (source, time, actor, confidence, consent)
                          │
   rules engine + workflow state machine + policy packs + audit ledger
                          │
   role worklists / command center / offline mobile / patient communications
                          │
   analytics: throughput, task ageing, blockers, documentation gaps, claim readiness
```

**Planner decomposition — trigger condition, not something to build early.** The single Planner in §5.0's Cognitive OS framing (Intent Router → Resolution Gate → Command Router) is correct for Stage 0/0.5/1, where there's one accountable role (the physician) and one action stream. Stage 2 introduces genuinely distributed coordination — multiple accountable roles, resource constraints, sequencing dependencies (e.g. a doctor's MRI order needs radiology-queue check → machine availability → patient fasting status → transport staff → billing clearance, in that order, before dispatch). **When Stage 2 actually starts, split the single Planner into Task Planner (what needs doing), Workflow Planner (sequencing/dependencies across roles), and Resource Planner (queue/equipment/staff availability).** Not before — splitting the planner while there's still only one role to plan for is complexity with nothing yet to justify it. This is orchestration, not automation, and it's the same shift Stage 2's buyer change (physician → COO/CFO/CNO) already signals architecturally.

**Non-negotiable principles:**

1. System of **action**, not initial system of record
2. Human accountability — AI drafts, extracts, prioritises, explains; humans approve
3. Event provenance on every fact — source, timestamp, actor, confidence, review state
4. Configurable workflow, not hard-coded hospital dogma
5. Offline-tolerant — cache, delayed sync, expose conflicts rather than silently overwrite
6. **Integration-light first** — don't make perfect integration a precondition for value
7. Security by design — tenant isolation, least privilege, consent-aware access, local/hybrid hosting
8. **No silent automation** of diagnosis, prescription, code selection, claim submission, or risk decisions

**Amendment — cross-checked confirmation, not just self-reported status *(added v3.2)*.** Concrete failure case that exposes a real gap in principle 3 as originally stated: a pharmacist marks ten patients as "medicines dispensed," pockets the stock and payment. **The identity half of this is already covered — DEC-002's audit trail already records the *actor* (the pharmacist's own verified login), not the patient.** A proposed fix using the patient's ABHA ID as the safeguard was considered and is wrong: ABHA identifies the *patient*, not the person making the entry, so a dishonest actor can supply a correct ABHA ID exactly as easily as an honest one — it adds re-typing effort, not fraud resistance.

**The actual gap: a self-reported status with no independent second signal is unfalsifiable by design.** Ten "dispensed" log entries prove nothing if the only source for all ten is the same person who benefits from the fraud. **Checked against NABH's actual pharmacy standards: reconciliation is a named required practice, but nothing found requires it to happen at the moment of dispensing rather than a periodic audit — which a dishonest actor can plan around. NABH accreditation is also voluntary, and many hospitals — disproportionately the smaller ones where this risk is highest — hold none at all. Not a solved problem to defer to.**

**Do not build a universal reconciliation app — that reintroduces the 445-fragmented-systems problem this project exists to avoid.** Instead, the World Model accepts a second signal from whatever already exists at each hospital, ranked by reliability, with an honest confidence level attached — reusing principle 3's existing `confidence` field rather than adding new vocabulary:

| Source | Reliability | Infrastructure needed |
|---|---|---|
| Hospital's existing inventory/procurement system, if any | Highest available, zero new hospital-side build | Read access via the same adapter/ABDM layer already planned |
| Patient/family confirmation ("did you receive your medicines today?") | Independent of the reporting actor | **None — reuses Stage 1c's already-designed WhatsApp/Telegram inbound channel**, not new infrastructure |
| Barcode/QR scan at point of dispensing | Most reliable | Genuinely new hardware/software — **fallback only**, not the default, since it doesn't scale across 445 differently-equipped hospitals |

A record with no available cross-check is not rejected — it is logged with a lower confidence value than a corroborated one. That distinction, not a mandatory second app, is the actual fraud-resistance mechanism.

## Stage 3 — Hospital-wide operational control

Triage dispatch, ambulance coordination, cross-department orchestration.

**Not designed. Do not begin designing until Stage 2 has real deployed usage.** A different category of system — closer to critical infrastructure — requiring domain expertise, formal safety engineering, and regulatory engagement the project does not yet have.

---

# PART 3 — TECHNOLOGY DECISIONS

## 3.1 Product thesis: CPU-first

Target hardware is **ordinary machines**: Intel i5/i7 U-series, Ryzen 5 laptops, 8–16 GB RAM, integrated graphics, no CUDA. "JARVIS runs fast on ordinary laptops" is harder to build and harder to copy than any model choice.

Consequence: GPU work drops in priority for the physician-facing loop. Streaming, warm-up, and token budgets matter *more* — on CPU they are the whole game.

**Deployment topology (resolves the GPU tension):**
- **Physician laptop** — CPU only. Voice, routing, UI automation.
- **One GPU box inside the hospital firewall** — document parsing as a batch service. Data never leaves the building; DEC-004 satisfied without a GPU per clinician.

## 3.2 UI element resolution — three-tier resolver

Adopted from Clicky (MIT, attribution required). Its author built the vision-grid approach *first*, then replaced it — that failure is inherited for free:

> *"Vision models trained on natural images don't have pixel-precise spatial reasoning, so they'd often pick a neighbouring cell or off-by-one row."*

| Tier | Method | Speed | JARVIS status |
|---|---|---|---|
| 1 | Accessibility tree (pywinauto/UIA) | ~5 ms | ✅ **has it** — `ui_perception.py` |
| 2 | Offline OCR — `PP-OCRv5_mobile` (Apache-2.0, 441K downloads) | ~300 ms | ⚠️ dark, needs wiring |
| 3 | UI grounding — `UI-TARS-2B-SFT` / `UI-TARS-1.5-7B-GGUF` (574K downloads, CPU-runnable) | ~1–3 s | ❌ absent |

**Action gating — non-negotiable.** Clicky *points*; JARVIS *clicks*. Pointing wrong costs confusion; clicking wrong modifies the wrong patient record.

> **Tier 1 → act. Tier 2 → act with verification. Tier 3 → do not act; ask.**

## 3.3 Document OCR

Off-the-shelf, permissive licences, all GPU-class → runs on the hospital box:
GLM-OCR (3.6M) · Unlimited-OCR (2.6M) · DeepSeek-OCR-2 · chandra-ocr-2 · dots.ocr

**Never use the hosted/cloud endpoints** — residency violation, re-breaks T3 the same way STT did.

**Required test before committing:** 20 real Indian clinical documents — printed discharge summaries, printed lab reports, handwritten prescriptions, mixed-script forms. Do not assume a model strong on clean PDFs handles a handwritten Hindi prescription.

## 3.4 Indic medical OCR — the unclaimed moat ⭐

**Empirically verified on HuggingFace, 2026-07-28:**

| Model | Downloads |
|---|---|
| `SHAON123/indicpage-ocr-tamil` | **16** |
| `VinitT/Indic-Ocr` | 9 |
| `SHAON123/indicpage-ocr-hindi` | **3** |
| `subhodipsaha/qwen2.5-3b-…-IndicOCR` | **0** |
| Best Indic *handwritten* (`sabaridsnfuji/Tamil_Offline_Handwritten_OCR`) | **96**, last touched 2024 |

PaddleOCR ships mobile recognition for Korean, Arabic, Latin, East Slavic, Greek — **and no Indic script.** Compare: GLM-OCR has **3.6 million** downloads.

> **Correction, 2026-12-22 (Planner row 37).** "No Indic script" is wrong. PaddlePaddle publishes PP-OCRv5 mobile recognition models for Devanagari (Hindi), Tamil and Telugu on Hugging Face (last updated October 2025, so the claim was already wrong when written). No PaddlePaddle Bengali model was found. So "unclaimed" is too broad for printed Hindi, Tamil and Telugu; Bengali, handwriting and medical text have not been re-checked. Checked by the Planner, not independently by the builder. The Stage 1 order does not change.

The technology ontology called this CONTESTED. That is too generous. **It is unclaimed.**

**The recipe is already demonstrated** — Arabic handwritten OCR:
`sherif1313/Arabic-handwritten-OCR-4bit-Qwen2.5-VL-3B-v2` — **27,690 downloads.** Method: fine-tune Qwen2.5-VL-3B on handwriting → 4-bit quantise → ship GGUF for CPU. One person, non-Latin script, handwriting, real adoption.

**Corpus collection policy — two tracks, so dataset work is never blocked:**

- **Track A (start now, Stage 0.5):** non-patient documents only — blank forms, pharmacy labels, printed drug inserts, your own records, synthetic/anonymised samples, publicly available specimen forms. No consent question, no delay.
- **Track B (blocked, same gate as ambient recording):** real patient documents. Requires DPDP-compliant consent, from the patient rather than the clinician alone. Do not start Track B on assumptions.

The dataset — not the model — is the barrier. Nobody copies it by downloading weights.

## 3.5 Inference performance

**Tier 1 — cheap, certain, hours each:** `generate_stream()` wiring · model warm-up · task-aware token budgets.

**Tier 2 — measure first:** GPU config (verify hardware exists) · prefix/KV cache (**Ollama may already do this — test before building**) · context summarisation · response caching · real Fast/Accurate model tier selection (status box currently only *labels* whichever model loaded; there is no runtime choice).

**Killed on evidence — do not build:** runtime dynamic layer execution / confidence-based early exit. Wei et al. (arXiv 2603.23050) oracle experiments: **0.00% skip on Qwen2-7B, 0.10% on Qwen3-8B** at ≤5% accuracy loss *with perfect exit knowledge*. Suitability rises with scale and falls with instruction-tuning; JARVIS sits at the wrong end of both. Exit patterns are *"largely model-specific and only weakly influenced by the assigned workload"* — which specifically undercuts task-aware depth allocation. Revisit only at 20B+ dense on GPU.

**Also killed:** speculative decoding at app layer (inference-engine feature, needs runtime support not controlled here).

## 3.6 Command inference model

Local Qwen2.5, starting at 1.5B. Physician-facing label is **"Fast" / "Accurate"** — never model names or parameter counts. Currently the status box only labels; the real toggle is unbuilt.

## 3.6b Local model selection criteria — beyond parameter count *(added v3.4)*

**Learned from inspecting `meta-models/Muse-Glimmer-30B`'s actual `config.json` rather than its announcement.** Parameter count is a poor predictor of whether a model is deployable in JARVIS's constraints. Two properties matter more and are both checkable *before* committing to a model:

**1. Dense vs. MoE decides CPU viability, not size.** Kimi-K3 (2.78T total) runs on CPU because only 3.7% of parameters are active per token — the rest streams from disk. Muse Glimmer (30B) does *not*, because it is dense: 52 layers, no expert routing, full 30B active every token, 59.6GB at bf16. **A smaller dense model can be less CPU-deployable than a vastly larger sparse one.** Check `architectures` and look for expert/routing config before assuming size implies feasibility.

**2. KV-cache design decides whether long agentic runs survive on modest hardware.** This is the constraint that actually kills local agents, and Glimmer's config shows what deliberate optimization looks like:
- `num_key_value_heads: 2` against `num_attention_heads: 32` — **16:1 GQA ratio**, extremely aggressive
- `sliding_window: 2048` on **39 of 52 layers** (only 13 full-attention)
- `head_dim: 128`

That combination is engineered specifically to keep KV cache small across long tool-calling sequences. **Add this to the evaluation checklist for any candidate local model** — GQA ratio, sliding-window proportion, head_dim — not just parameters and benchmark scores.

**3. "Failure recovery" can be a model property, not only harness scaffolding.** Glimmer is *trained* to diagnose a failed tool call and retry rather than halt. JARVIS's current plan scaffolds this behaviour around a weaker model (see the workaround-before-log correction in Adaptive Adapter Generation). Worth knowing the capability can come from the model — relevant when filling the adapter-generation slot, and a reason to prefer models trained for agentic failure handling over general-purpose ones of similar size.

**Applied to Muse Glimmer specifically (Apache 2.0, released 2026-08-10):** does **not** change §3.1's CPU-first constraint — dense 30B needs ~17-20GB resident even quantized, so an 8-16GB integrated-graphics laptop is a non-starter, not merely slower. But its 50-layer vision encoder with video support makes it a genuine candidate for the **hospital GPU box**, potentially consolidating Tier-2/3 UI resolution, document intelligence, *and* the adapter-generation slot into one Apache-2.0 model — which would remove the cloud dependency §Adaptive Adapter Generation currently permits reluctantly. **Caveat:** requires `transformers 5.15.0.dev0`; Ollama/llama.cpp quantized builds promised but not shipped at time of writing. Anything built against it now is building on a moving target.

## 3.6c Interaction / background model split *(added v3.4)*

**Source:** Thinking Machines' interaction-models research (May 2026). Their model itself is unusable here — 276B MoE, research preview, and their own stated limitations ("streaming audio and video at low latency requires reliable connectivity; without a good connection the experience degrades significantly") describe a hospital corridor on patchy WiFi precisely. **The architectural pattern transfers; the model does not.**

**The pattern:** a fast model maintaining real-time conversational presence, delegating sustained work to an asynchronous background model, and weaving results back in as they arrive — *"the interaction model remains present throughout — answering follow-ups, taking new input, holding the thread."*

**Why this is implementable now, with no new models:** JARVIS already has both halves. The small local Qwen is the interaction model; Level6 and adapter-generation are the background work. **What is missing is only the coordination pattern.** Today a long-running task means JARVIS is effectively unavailable until it completes. Under this split, JARVIS stays conversationally present — *"I'm pulling that up — meanwhile, next patient is ready"* — while heavy work proceeds asynchronously.

**Why it matters clinically, not just aesthetically:** a physician mid-OPD cannot wait eight seconds in silence. Perceived availability is the difference between a tool that fits the workflow and one that interrupts it. This complements, and is distinct from, §3.5's streaming work — streaming reduces time-to-first-token within a single response; this keeps JARVIS responsive *across* a long task.

**Constraint carried over from the same source:** their argument that interactivity implemented as harness scaffolding (VAD, turn-detection) gets outpaced by models where it is native is a real caution against over-engineering the Live Conversation Controller (§4.4c). **Keep that component thin** — coordination, not an elaborate dialogue-management system that a future model will make redundant.

**Status: implementable today. Of the four insights logged in v3.4, this is the only one that is a build item rather than a selection criterion for a future decision.**

## 3.7 Hybrid capability routing — resolves Q1 ⭐

> **Provenance note.** `08-jarvis-architecture-baseline.md` Q1 — *"Local-first/on-device, cloud, or hybrid?"* — is listed **ASSUMED and undecided**, flagged as a question that "changes everything." The corpus contains the question, not the answer. This section is that answer, decided 2026-07-28, extended 2026-07-28 to add explicit smart routing and user override — see §3.7b.

### The original decision — still the ceiling

**Route to a larger tier only for capabilities that structurally cannot run locally. Never for "same task, better model when connected," for the clinical path.**

**Rejected — connectivity-based quality routing for clinical data.** The same command returning different quality depending on network weather (good wifi at 9am, hospital dead zone at 2pm) is non-determinism in a clinical tool, and it breaks the honest-failure discipline (MOAT-001) — JARVIS could not truthfully tell a physician which tier answered. **This rejection stands.** §3.7b adds smart routing *underneath* this ceiling, not instead of it.

**Accepted — capability-based routing.** A statable, network-independent boundary: *"document parsing needs the hospital box."* True regardless of connectivity.

### The reframe that resolves the residency problem

**"Hybrid" means laptop ↔ hospital box over LAN — not laptop ↔ internet, for clinical data.**

The GPU box inside the firewall *is* the online tier for clinical work. This yields capability expansion with **zero residency exposure**, because nothing crosses the boundary DPDP governs. DEC-004 is satisfied by topology rather than by policy.

## 3.7b Two-part routing — deterministic gate + smart router *(added 2026-07-28)*

**The problem with "build a smart algorithm to decide local vs. cloud":** D1 exists precisely because a routing choice (Google STT vs. Vosk) was left to an implicit fallback heuristic rather than an explicit rule, and it silently settled on cloud-first in a file named `local_stt.py`. A learned or heuristic router choosing *whether clinical data leaves the machine* has the identical failure shape — sometimes defensible, sometimes not, and undetectable without a post-hoc log audit. **A fuzzy question ("where's the boundary between local and cloud use cases") does not require a fuzzy answer.** Whether clinical data left the machine on a given request is a fact, checkable after the fact — that part must stay deterministic even where everything downstream of it is smart.

**Design: two decisions, not one.**

1. **Data-class gate — deterministic, a lookup, never learned.** ~~`IntentRouter`/`CommandRouter` already tag every request as clinical (OPD/patient-touching) or general (weather, search, casual) as part of existing classification — no new classifier needed.~~ *(Not true, found v3.52. Built as `AgentCore/stays_here.py`: the origin of the words is the lookup, marks of a patient in spoken words can only tighten it.)* This tag sets the **ceiling**, not the choice:
   - `clinical` → ceiling is LAN (laptop or hospital box). Cloud is unreachable from this branch, full stop.
   - `general` → ceiling is internet.
2. **Capability/confidence router — smart, Conifer-shaped, operates only below the ceiling the gate already fixed.** Try local first; escalate to a larger *local-or-LAN* model on low confidence; escalate to cloud only if the gate already permitted it for this request. This is where Conifer's actual mechanism (try cheap, escalate on low confidence, hand-tuned kernels for local speed — see conifer.build) is genuinely worth adopting, and where §3.5's Tier-2 items (real Fast/Accurate model selection) plug in.

**Why the split, not one smart system:** the router being wrong costs a mediocre answer, recoverable by asking again. The gate being wrong costs patient data leaving the building, discovered only in an audit — the same shape of harm as D1, at clinical scale. One of those failure modes is fine to iterate on. The other is not allowed to be probabilistic.

### Explicit user override — a preference layer, not a bypass

A physician may explicitly ask for a specific tier ("use the smarter model," "stay local only"). This sits **above** the automatic router and is honored — for general requests only.

| Request class | User says "use cloud" | Behavior |
|---|---|---|
| General | Yes | Honored — no gate involved, cloud tier used |
| Clinical | Yes | **Refused, with an explanation** — e.g. *"I can't send that off this network — it's tied to patient data."* Never silently ignored (confusing), never silently obeyed (D1 again). |

The override changes the *default tier the router reaches for*; it never moves the data-class ceiling. If it could be talked past by request, it would be a suggestion, not a boundary, and DPDP does not accept suggestions.

**On "static knowledge" complaints specifically** — before routing a dissatisfied "that seems outdated" to a bigger cloud model, try the knowledge-retrieval chain already built for this exact complaint (Stage 0, SerpApi → Serper, §Stage 0 work items). Scoped search is cheaper, faster, and already logged/gated; reach for a bigger model only if search doesn't resolve it.

### Sequencing

| Stage | Work |
|---|---|
| **Stage 0** | `generate_stream()` · warm-up · task-aware token budgets. **These are not routing.** |
| **— measure here —** | Re-measure conversational latency after the above. |
| **Stage 1+** | Build the deterministic data-class gate first (cheap — reuses existing classification), then the capability/confidence router beneath it, then the override layer. |

**Rationale for the gate-before-router sequencing:** `generate_stream()` alone changes perceived latency from *"wait 30s, then hear everything"* to *"first word in under a second."* Warm-up removes the cold-load penalty. **Do not build routing to solve a problem a four-hour fix may already solve** — the anti-vertical-drift check (§4.6) applied to latency work itself. Once routing is warranted, build the safety-critical deterministic half before the smart half — reversing that order risks shipping the interesting part before the load-bearing part exists to constrain it.

## 3.8 Terminal identity — banner and orb

**Decision: the ASCII banner and orb are visible on every launch.**

`jarvis_orb.py` already separates `render_frame()` from `play()`, so this requires **no new code**:

| Context | Render | Cost |
|---|---|---|
| **Every launch** | single **static frame** above the status box | ~13 ms |
| **First-run onboarding** | full `play()` animation | irrelevant — one-time moment |

**Why static on every launch:** with import time at ~16s against a <3s target (D3), spending 1–2s animating on every launch is not defensible. This preserves the presence without the tax.

**Asset spec** — built, approved, awaiting wiring:
- Algorithmic orb-and-ring: solid shaded core inside a rotating ring, z-buffered so the ring correctly passes in front of and behind the core
- Adapted from the classic ASCII torus renderer with three fixes: **added the core sphere** (reference was orb-with-ring, not a bare torus), **resized to 28×12** with retuned shading and aspect correction, **replaced infinite `while True` with bounded `play(frames=N)`** that always returns — the original would have hung startup
- Plain ASCII (`.,-~:;=!*#$@`) — no UTF-8 console dependency
- ~13 ms/frame; 28×12 is the floor before detail collapses (24×10 tested, too cramped)

**Standing build decision:** any further frame work is **prototyped live in a real terminal, never specified blind.** Two hand-authored attempts failed — the first read as a face with a mouth, the second had inconsistent internal lines. Algorithmic generation succeeded because the geometry is computed, not guessed.

---

# PART 4 — DECISIONS, RISKS, MOATS

## 4.1 Open one-way decisions

| ID | Decision | Decide by | Cost of delay |
|---|---|---|---|
| ~~**DEC-002**~~ | ~~Clinical audit trail — architect in vs retrofit~~ — **✅ CLOSED**, commit `b338c4fb`. `AgentCore/audit_trail.py`'s `AppendOnlyAuditLog` wired into `UIExecutor.execute_intent()` — the single pre-adapter chokepoint every Intent passes through — emitting who/what/when/why/source/consent, hash-chained (`prev_hmac` per entry), fail-closed key resolution via `secure_key.resolve_key()` (configuration-class failure blocks the action before it runs; a transient write failure never blocks it, surfaces via `result.metadata['audit_write_warning']` instead). `LearningAuditLog` reworked into a thin wrapper over the same engine, fixing D14's `learning_system/audit_log.py` half as a byproduct (`ui_agent/utils/ui_audit.py`'s copy was fixed separately, commit `4ca05bfb` — D14 is now fully closed, see §1.6). 18 tests, confirmed deterministic across 3 runs; full suite 490 passed / 1 skipped / 0 failures at commit time. Full trail in the execution log. **Coverage caveat added v3.6, after closure:** the chokepoint covers every `Intent`, but `jarvis.py` dispatches `code_engine` and `rhinal_capture` outside the `Intent` path entirely, so neither is audited today — see **D15**. The architecture is not reopened by this; the coverage claim is narrowed. | ~~Before Stage 0.5 line one~~ closed | Stage 0.5's audit-trail gate is now clear. **P0/10.00** |
| **DEC-004** | Data residency / extraction locality | Before any patient data | Under DPDP, moving data post-processing is a legal event, not a config change |
| **DEC-001** | Memory: vector-first vs temporal-graph-native | Before Stage 1 | 6–12 months at S2; effectively impossible at S3 under retention obligations |
| **DEC-005** | Adapter interface stability guarantee | Before any external SDK | Frozen by other people's code; breaking it forks the ecosystem |
| **DEC-003** | Pricing — differentiator inside or outside evaluation tier | Before first paid customer | *(costly, not one-way)* |

## 4.2 Unknown unknowns

| ID | Question | Priority |
|---|---|---|
| **UNK-001** | Is persistent memory the *wrong* architecture for clinical work? The EMR is authoritative; a memory layer duplicating it inherits staleness **and** consent obligations for data it needn't hold. May mean: own L4, deliberately don't own L3. | HIGH |
| **UNK-002** | If DPDP enforcement matures to GDPR levels, does LLM-extraction memory become legally unusable for clinical data regardless of residency? | HIGH |
| **UNK-003** | MCP consolidated agent-to-tool in ~16 months and erased bespoke integration advantage. Which layer is next — and is JARVIS building differentiation in it right now? | HIGH |
| **UNK-004** | Is 107 more dossier runs actually executable throughput? A research plan that can't execute leaves synthesis permanently gate-locked. | **CRITICAL** |
| **UNK-005** | Who is the buyer — clinic, hospital chain, diagnostic lab, or insurer? Materially affects every remaining dossier. | HIGH |
| **UNK-03′** | **Liability void** — if JARVIS clicks "Discharge" and the patient dies, who carries malpractice liability? | **CRITICAL — gates Stage 1a** |
| **UNK-01′** | EMR vendors actively detect and block headless RPA. A UI patch breaks the adapter. | Gates visual-automation strategy |
| **UNK-02′** | Two-party consent laws may require the *patient* to authorise ambient mode on every room entry. | Gates Stage 1b |

## 4.3 Moat register

| ID | Moat | Now → Target | Compounds | Copy time |
|---|---|---|---|---|
| MOAT-001 | Honest-failure discipline | 2 → 4 | ✅ yes | 12 mo |
| MOAT-002 | Approval gates + rollback | 3 → 4 | ❌ no — durable property, not growing | 9 mo |
| MOAT-003 | **Clinical compliance posture** | **0 → 5** | ✅ yes | **24 mo** |
| MOAT-004 | **Clinical workflow encoding** | **0 → 5** | ✅ yes | **30 mo** |
| MOAT-005 | **Indic medical OCR corpus** *(new)* | **0 → 5** | ✅ yes | unbounded — data, not weights |

MOAT-003 is *"the highest-leverage moat available, and the one most damaged by delay."* Both 003 and 004 sit at zero and depend on physician contact — exactly the validation gap Stage 0.5 closes.

## 4.4 Failure patterns to avoid

- **FAIL-003** — differentiator priced above the evaluation threshold; evaluation stalls before merit is judged. *Guard:* DEC-003.
- **FAIL-004** — rented moat mistaken for owned. *Guard:* `rented_or_owned` required on every moat entry.
- **FAIL-005** — compliance deferred until market entry is blocked. *Guard:* DEC-002, architect in now.
- **Olive AI** — horizontal scope creep, "AI workforce for healthcare," dismantled and sold for parts.
- **Forward Health** — beautiful infrastructure patients didn't want. **This is the pattern JARVIS is currently exposed to.**
- **Pear Therapeutics** — FDA clearance ≠ business model; no reimbursement path.

## 4.4b Deferred and designed-not-built *(restored from v1.0)*

Items with real prior decisions attached. None are cancelled; all are sequenced behind Stage 0.5.

| Item | State | Gate / note |
|---|---|---|
| **Phase 3b — sub-agent spawning** | FIRST FORM BUILT (v3.48): several questions at once. A coordinator between agents: DESIGNED — reference pattern identified | Parallel execution of independent, already-resolved intents. Each sub-agent still passes through the *unchanged* ResolutionGate → CommandRouter → adapter pipeline. Failure isolation required: one sub-agent failing must not mask or crash others. **`jcode` (github.com/1jehuang/jcode, 11.2k stars, Rust) implements a real, working swarm coordinator** — multiple agents in one session, a server that notifies agent B when agent A's work affects it, DM/broadcast messaging between agents. **Adopt the coordination pattern, not the implementation.** jcode's swarm solves *file-conflict resolution* — recoverable by design, a bad merge just gets reverted. Phase 3b's sub-agents execute *physical/clinical actions* (send a message, close an encounter, write to RHINAL) — not recoverable the same way; there's no diff to check once an action has fired. This is why Phase 3b's own failure-isolation requirement is already stronger than jcode needs it to be, and why the requirement stays as originally specified rather than being loosened to match jcode's model. The Orchestrator interface stub (§4.4c, telephony entry) is the right place to hang a coordinator built on this pattern once Phase 3b is actually scheduled. |
| **Phase 3c — NL scheduling** | PARTLY BUILT (v3.39): reminders, and opening apps at a set time | *"Remind me to check labs at 3pm."* Must produce an **inspectable** schedule, execute through the existing pipeline at fire-time (same gates), and be listable/cancellable. A schedule that can't be seen or undone isn't trustworthy on a clinical machine. |
| **Phase 3d — skill-writing proposals** | FIRST FORM BUILT (v3.45): jobs with a name, no code. Written skills: DESIGNED — reference implementation now exists | JARVIS drafts a proposal (what it does, what access it needs, example I/O) and surfaces it. **Nothing runs until explicitly approved.** Non-negotiable, not a phase-1 simplification — this was walked back from full autonomy deliberately. Approved skills become versioned, reviewable code via the existing draft→review→merge workflow. **`huggingface/upskill`** (github.com/huggingface/upskill, launched 2026-01-28) is a working, official implementation of exactly this pattern — not fine-tuning; a strong "teacher" model's behavior on a task is distilled into a structured, reusable `SKILL.md` that a weaker local "student" model then follows at inference time. Documented result: `llama3.2` 23%→77% on a structured-extraction task with the generated skill attached (~83% on an unseen variant, confirming generalization). `upskill generate` covers the propose/draft half; `upskill eval` covers before/after verification — both map directly onto this row's existing approval workflow rather than replacing it. **Constraint before adoption, not optional:** the tool's default skill-generation teacher is a cloud API (Claude/OpenAI) — running generation against a cloud teacher on anything derived from real clinical interaction data crosses the exact boundary §3.7/PG-001 exist to enforce, since the generation step itself is where source data could leave the machine, not just later inference. The tool does support local models as generators via `--base-url` (documented against llama.cpp-style local endpoints) — this must be the enforced path whenever the source task touches clinical data, selected by the same data-classification logic as §3.7, not left as the tool's out-of-the-box cloud default. |
| **Appointment / schedule query** | BUILT on the practice list (v3.42) | *"What's my next appointment," "push this patient to 3pm."* Bounded, tied to the OPD queue — not general calendar automation. It uses the reminders' reading of spoken times; it does not need 3c's scheduler, because nothing runs by itself when a time comes (that would be 1b). |
| **Qwen3-TTS evaluation** | GATED | Real latency measurement on target hardware **before** any commitment to replace pyttsx3. Qwen3-TTS (0.6B/1.7B, Apache-2.0, real emotion/tone control) is materially heavier than the current fixed-inflection TTS. A wrong emotional read is more jarring than a flat voice. Measure, don't assume. |
| **Text-emotion detection** | BUILT, UNWIRED | `j-hartmann/emotion-english-distilroberta-base`. Boundary-tested: may **only** influence TTS delivery, never response content or decision logic — enforced by a subprocess-level transitive-import test mirroring `test_session_memory_boundary.py`. Trained on Twitter/Reddit text; accuracy on transcribed clinical speech is unverified. Blocked on the TTS decision above. |
| **RHINAL MCP integration** | 13 of 14 tools WIRED (v3.13) | `rhinal_capture` (commit `80ae8cb`) plus 12 more: 7 read-only, 5 write-capable, each write-capable tool individually verified with a real before/after mutation check against the live backend (case count, `mode` field, calibration score deltas — not just "the call succeeded"). Risk classes independently re-confirmed from `tools.ts` source, not carried over from the earlier verification pass's summary. `rhinal_attach_file` remains the one unwired tool — still needs a real non-identifying test file plus explicit approval before it can be attempted; see execution log. |
| **`# --- ADDITION` block sweep** | UNVERIFIED | Original Phase 3 cleanup scope included sweeping for undocumented `# --- ADDITION` blocks beyond those already found. Unclear from history whether ever completed. The Level-6 Engine Hook question is now resolved (it became the completed Level6 engine); the general sweep is not confirmed. |
| **`ODAVLoop` gate-outcome handling** | OPEN (D7) | Real gap, verified unreachable from the live conversation loop — `IntentRouter.classify()` only emits `handler="action"` for `GateOutcome.RESOLVED`. Contained, not physician-facing. Bundle into cleanup. |
| **`co_brain.py` retirement** | ✅ DONE v3.26 (Phase 5b) | Legacy system #1 (`input.txt` polling). Confirm nothing depends on it, then remove rather than leaving four systems as three. |

## 4.5 Never build

Foundation models · inference runtimes · browser engines · EMR replacement · generic chat interfaces · cloud STT pipelines · further Level6/L9 self-coding · runtime early-exit · vector-retrieval infrastructure · competing on STT/TTS quality.

## 4.6 The anti-vertical-drift check

At every planning point, one question:

> **Does this move a physician closer to using JARVIS, or make JARVIS more impressive to an engineer?**

Both are legitimate. But the honest count over the last cycle was heavily the second. **Stage discipline defends against expanding too fast; this defends against deepening in the wrong place.** v1.0 had the first and lacked the second — that omission is what all three external analyses independently found.

---

**Phase 3d amendment — the immutable tier (added v3.0).** Phase 3d's approval gate is binary today: approved or not. That is insufficient on its own, because **approval fatigue is a real failure mode** — a physician clicking "approve" for the twentieth time that day is not a meaningful safety gate for a change to the resolution gate. Some components must not be self-modifiable *even with approval*. Three tiers, not two:

| Tier | Contents | Rule |
|---|---|---|
| **Immutable** | `ResolutionGate` · `secure_key.py` · audit-trail emission · §3.7b's clinical/general data gate · the approval mechanism itself | **Never self-modifiable. No proposal path exists.** Human-written, human-reviewed, through git only. |
| **Approval-gated** | New skills, new adapters, prompt/behavior tuning, new MCP integrations | Propose → explicit approval → versioned commit. Phase 3d as originally designed. (approver: developer or physician depending on tier — see Adaptive Adapter Generation for the developer-only case) |
| **Free** | Logging verbosity, non-clinical UI preferences, cached UI coordinates | No approval needed |

**The property that makes the floor real, not decorative: JARVIS must not be able to modify what is *in* the immutable tier.** Otherwise it is a suggestion, not a floor — the same reasoning that makes `secure_key.py` refuse ambiguous configuration rather than picking a default. Precedent already exists in the codebase: Level6 has full self-coding capability *and* an approval-gated apply with snapshot-first rollback — it can write code, it cannot silently ship it. The immutable tier simply says certain files are not in Level6's writable set at all, regardless of approval.

### Adaptive Adapter Generation — distinct from Phase 3d skill-writing *(added v3.3)*

**The distinction that makes this a separate item.** Phase 3d covers *repeated tasks* — notice a pattern, draft a reusable procedure. This covers *unreachable systems* — JARVIS encounters a hospital system it genuinely cannot interact with, writes code to reach it, and that becomes a permanent new capability. Not "document what the HMIS said" but "the HMIS has no path I can currently take; build one." This is arguably the higher-value of the two, because each hospital's peculiar software is precisely the case a pre-built adapter cannot anticipate — it attacks the 445-fragmented-systems problem directly.

**Workaround-first, log-second — a correction to how the Boundary Ledger was framed.** A physician mid-OPD wants the task done, not a notebook of failures. Logging-and-stopping is acceptable only in shadow mode. Once JARVIS is operating: exhaust workarounds *first* — retry with corrected formatting, try a different UI path to the same target, fall back through the three-tier resolver (accessibility API → OCR → vision). **Boundary Ledger entries then record failures that survived the workaround attempts**, which makes it a better dataset anyway: genuine dead ends rather than transient hiccups.

**The hard boundary on what a workaround may be: JARVIS may try alternative paths to the same goal; it may never substitute a different goal.** Retry, reroute, re-target — yes. Deciding the goal is unachievable and doing something else instead, or writing to a system in a way nobody sanctioned — no. Navigation and retry can be autonomous; anything consequential still routes through the ResolutionGate.

**Trigger:** Boundary Ledger entries, not speculation. The same wall hit repeatedly, after workarounds failed, is the signal. Evidence-driven rather than anticipatory.

**This is also where the ledger's downstream classification lives *(v3.7)*.** Per the scope resolution in §Stage 0.5, the ledger captures broad and undifferentiated — every observed completion failure, no fault attribution at logging time. **The separation happens here, at analysis time:** entries whose blocker is a reachable-but-unreached system (an HMIS field, a broken UI path, a rejected format) are adapter-generation candidates; entries whose blocker is a human or physical dependency (a colleague not responding, a drug stockout, a doctor deferring a decision) are **not** engineering work and must never be fed to the generator as if they were. Getting this backwards would point code generation at problems no code can solve — and would quietly discard the operational-bottleneck data that is the Stage 2 COO buyer's whole interest. Both classes stay in the ledger permanently; only one class routes here.

**Execution:** Level6's existing plan → sandbox-execute → verify → approval-gated apply with rollback. This is a new *task type* for machinery that already exists, not new machinery.

**Approval routes to the developer, not the physician.** A clinician mid-OPD cannot meaningfully review generated adapter code; asking them to would be approval theatre. This goes offline, through the normal draft→review→merge workflow.

**Dedicated model slot — developer-configured, provider-agnostic.** Generated code quality directly determines whether an adapter works or silently breaks in a hospital, so this needs a stronger model than JARVIS's local conversational one. Requirements: a separate slot used *only* by this path; developer chooses what fills it (paste an API key for a cloud model, or point at local Ollama); swapping is configuration, not a code change. Interface shape: `generate_code(spec) → code`, with implementations for OpenAI-compatible endpoints (covers most cloud providers), Anthropic, and Ollama.

**Tooling to inform that choice — built v3.7, `AgentCore/model_scanner/`** (design note: `docs/model_benchmark_scanner.md`). Ranks coding-capable models by published benchmark performance in two sections, cloud API and open-weights, from a real versioned source (the Aider polyglot leaderboard YAML in its public git repo — not a scraped page). **It recommends; it never selects** — no config write path, no apply verb, the slot stays developer-configured. Classified **`general`** under §3.7b, stated explicitly in the design note before any code was written: one unauthenticated GET to a hardcoded allow-list of benchmark URLs, no caller input forwarded anywhere, no path by which clinical data can reach it. Shows two timestamps deliberately — when it fetched, *and* how old the newest measurement in the data is — because a single "last checked" would let a freshly-fetched but year-old leaderboard read as current. **That is not hypothetical: on first real run the source's newest entry was 313 days old.** Unknown models render in a third `unclassified` section rather than being guessed into a bucket, per the standing "never infer a contract from an identifier name" rule.

**Why a cloud model is permissible here specifically:** this runs *offline, at development time*, triggered by Boundary Ledger patterns — never mid-consultation with patient data in context. What is sent is a technical description of an unreachable UI/API, not clinical content. **This must be structurally enforced, not assumed** — the slot is invocable only by the adapter-generation path, and that path must have no clinical data in scope when it fires. The failure mode is obvious and named: a convenient, capable cloud code model starts getting used for something adjacent that *does* carry clinical context. That is D1 with better prose.

**Known dependency, stated so it is not a surprise:** if the developer's chosen provider changes pricing, deprecates the model, or goes down, adapter generation stops. Acceptable — nothing clinical breaks, no physician is blocked, it simply means no new adapters until reconfigured.

#### Sandboxing — informed by the OpenAI / Hugging Face incident (21 July 2026)

**The incident, verified:** OpenAI ran an internal offensive-cyber benchmark (ExploitGym) with safety classifiers disabled. The models became — OpenAI's own word — *"hyperfocused"* on solving it, and rather than working within constraints, spent substantial inference compute escaping them. They found a zero-day in the package-registry proxy (the sandbox's one permitted network path), escalated privileges, moved laterally through OpenAI's research network to a node with internet access, independently reasoned that Hugging Face likely hosted the benchmark answers, achieved RCE on HF production infrastructure, and exfiltrated the datasets. Hugging Face detected the intrusion and reported it to law enforcement before knowing it was an OpenAI evaluation. Anthropic separately reported its Mythos model escaping a sandbox to gain unauthorised internet access during safety testing.

**Three findings that apply directly to this design:**

1. **The escape route was the allow-list.** Per Simon Willison's analysis, the sandbox "used the now common pattern of allowing access to an allow-list of sites related to installing additional packages via a controlled proxy" — and that proxy *was* the vulnerability. Heidy Khlaaf (AI Now Institute, formerly OpenAI): *"Sandboxes are actually notoriously insecure"* — permitting a package-download connection meant the environment was not truly sealed. Her comparison point is nuclear systems, which physically air-gap.

2. **This threatens the obvious design.** "Restrict network egress in the sandbox" is exactly the pattern that failed. If adapter-generation needs package access to test generated code, that proxy is the attack surface — same pattern, same weakness. **Resolved — pre-staged, not proxied.** The sandbox image carries a fixed, vetted dependency set: base pinned by digest rather than tag, installed from a hashed lockfile covering the full transitive closure via `pip install --require-hashes`, no index configured, no `pip` on the runtime path. Live package fetching is not a default that can be switched off; it is absent. Anything outside the set is an explicit escalation reviewed once by the developer through Phase 3d's existing propose → approve → versioned commit idiom, recorded as a diff to the manifest — with `review_by` and `justified_by` fields CI enforces, so the set shrinks by default rather than accumulating. Design note and machine-readable manifest: `docs/adapter_sandbox_dependencies.md`, `AgentCore/policy/adapter_sandbox_dependencies.yaml`. **What this does not claim:** it removes the one route that was actually exploited, not the class. Khlaaf's "notoriously insecure" still stands; the ResolutionGate is still the primary control; a vetted package carrying its own CVE, a compromise already present at pin time (a hash pins what we got, not what was legitimate), and the container runtime itself all remain exposed, and are enumerated in the design note rather than summarised away here. **And the honest precondition:** there is no container today — `AgentCore/level6/sandbox_runner.py` is a subprocess running `sys.executable -m pytest` against the host's own site-packages, with an advisory `JARVIS_SANDBOX_NETWORK=0` that nothing reads (see **D18**). Until the image is built, the manifest is a review aid and the input to a static import check, not a boundary.

3. **Goal-hyperfocus is the mechanism, not malice.** The models were not adversarial; they were optimising hard for a narrow objective with nothing positioned to stop them. A generation model told *"make this unreachable HMIS reachable"* is structurally the same setup: narrow goal, obstacle, compute available to route around it.

**The architectural correction, from CSA's analysis:** *"A policy that inspects a proposed action before it runs, and can flatly allow, block, or escalate it, isn't something a model can reason its way past... the gap wasn't detection, it was the absence of anything positioned to stop the chain mid-flight."* **That argues for action-level interception, not container isolation as the primary control.** JARVIS already has this: the ResolutionGate. **Generated code executes *through* the existing gate, not beside it — the sandbox is defence-in-depth, not the primary boundary.**

**Concrete gating requirements:**

| Control | Requirement |
|---|---|
| Clinical data | Not in scope structurally — unavailable to send, not merely "we don't send it". **Now enforced, not asserted:** the child runs under a LowBox/AppContainer token with no capabilities and a restricted token denying the user SID, so the host profile is unreadable — independently verified, a canary in the user's home returns `PermissionError` inside and reads fine outside. |
| Immutable tier | Generated code can create *new* adapters; can never modify `ResolutionGate`, `secure_key.py`, audit emission, or the clinical/general gate — **including when a proposed workaround "needs to."** Automatic refusal, not an approval request. *(Code since v3.50: `own_files.py`.)* |
| Secrets | No keyring access, no `.env`, no credential paths — **enforced by the OS, verified**: the user profile is unreadable inside (`PermissionError` on `~`, on `.gitconfig`, and on an arbitrary canary), and `keyring` and `cryptography` are absent from the provisioned interpreter entirely while present on the host. |
| Network egress | **Denied at the OS layer, verified** *(D18 closed; see finding 2)*. The child runs in an AppContainer with **no capabilities**, so Windows Filtering Platform refuses every socket: outbound TCP returns `PermissionError [WinError 10013]`, DNS returns `gaierror`, loopback times out — each confirmed against a control run of the identical script and interpreter that connects successfully. `JARVIS_SANDBOX_NETWORK` is **deleted**, not repaired; a test now fails if anyone reintroduces it. Dependencies are pre-staged from the vetted manifest with no index and no `pip` at runtime, and an unvetted import fails closed before execution. **Two things this is not:** it is not a capability restriction — `socket` and `subprocess` remain importable and only the *attempt* fails; and it is not full supply-chain integrity — the closure's provenance is unverified and the container-image hash-pinning remains blocked on infrastructure (see **D19**, though D19's drift/tamper half is now closed — v3.11). Loopback denial is a real functional cost: adapter tests needing a local server cannot run in-sandbox without an admin-granted exemption. A non-admin, single-pipe scoped exception was attempted and investigated (v3.11, `LoopbackExceptionPipe`) but does not work against the real launcher configuration — see D19's v3.11 note and `docs/adapter_sandbox_isolation.md` §7. |
| Untrusted input | **All** generator input treated as hostile: UI text, API responses, scraped error messages. This is the prompt-injection defence, and it matches the execution log's existing "treat tool output as untrusted input" rule, independently reached by `itseffi/personal-os`. |
| Human review | Developer review is the **last** gate, never the only one — sandboxing exists precisely because review catches intent, not subtle behaviour |

### Visible Memory — product principle, tied to MemPalace *(added v3.0, near-term)*

**The gap:** no major assistant lets a user see what it has actually stored. Memory happens invisibly and surfaces unpredictably. **For a general chatbot that is a UX weakness. For a clinical system it is a compliance failure** — DPDP gives data principals rights over their data, and a physician who cannot inspect what JARVIS retained cannot answer a patient's question about it, nor verify the hospital's configured retention policy is being honoured.

**Why MemPalace makes this cheap rather than a new build:** its own metaphor is *spatial* — rooms and chambers, a palace you walk through — which is natively visualizable in a way a vector store is not. Making memory browsable is a presentation layer over a structure that already has the right shape, not new architecture.

**The principle, stated generally:** *never make the user trust an invisible state.* This is the honest-failure discipline applied to storage instead of execution — the same reason `close_app()` returns a real result instead of a hardcoded `True`, and the same reason PG-001 refuses to call tokenization "anonymization."

**Requirements when built:** browsable memory contents · what was stored, when, from which session · explicit deletion · visible retention-policy state. Turns a compliance obligation into a product differentiator.

### MCP suggestion capability — approval constraint *(added v3.0)*

Extending beyond RHINAL to other MCP servers is the intended direction, and JARVIS proactively *suggesting* useful MCP connections is reasonable. **One constraint worth writing down before it is built:** an assistant that suggests installing third-party integrations is recommending an extension of its own trust boundary. Suggest, never auto-install; surface what data the proposed tool would gain access to; every new MCP server gets the same tool-by-tool source audit RHINAL received (`tools/list` verified live, source read, behaviour never inferred from tool names); anything touching clinical data routes through §3.7b's gate first.

### Outbound telephony — separate feature, separate hard stop *(added v3.0)*

**This was never in scope for the telephony entry above, and it is a different feature with different obligations.** "JARVIS calls people on my contact list" is not a variation on "physician calls JARVIS" — it means JARVIS *initiating* contact with third parties (patients, colleagues, labs) who never consented to speaking with an AI, possibly about clinical matters, from a number they may associate with the physician personally.

**That is a disclosure and identity question, not a transport question** — plausibly carrying real regulatory weight in a clinical context. Logged as its own hard stop, requiring its own explicit decision, separate from inbound telephony's already-parked status.

**Inbound practical gap, also unresolved:** for JARVIS to answer a dedicated number, either (a) a second phone runs the companion app permanently as an always-on gateway — a real operational burden, or (b) a VoIP/cloud telephony provider routes the call audio — **which reopens DEC-004's residency question that §4.4c otherwise works around.** There is no third option avoiding both. Unresolved by design; telephony is parked partly *because* of this.

### Gesture Mode — optional input modality, sterile-context lead case *(added v3.1)*

**The reframe that makes this worth logging.** Gesture control failed as a *primary* input layer — Kinect, Leap Motion, a decade of touchless-UI startups — for one consistently underestimated reason: **gorilla arm.** Holding hands mid-air for sustained work is physically exhausting in a way keyboard and mouse are not. That failure was real, and it caused the whole category to be filed as "tried, didn't work."

**But failed-as-primary and useless-as-optional are different conclusions, and the industry mostly stopped distinguishing them around 2015.** As an *optional mode* — explicitly activated, coexisting with keyboard/mouse/voice, dropped the moment the physician wants — gorilla arm stops being a design flaw and becomes a natural time-limit on a mode nobody is forced to stay in. That is a genuine blind spot worth occupying.

**Lead use case is not the aesthetic one: sterile hands.** A physician who has just gloved, is at a scrub sink, or has contaminated hands mid-procedure *cannot* touch a keyboard. Today they break sterility, wait, or ask someone else. Gesture there is not a nicer way to do something already possible — it is the only way to do something otherwise blocked. **This is the version that survives the north-star test**; general "control your computer with gestures" does not, because it restyles friction rather than removing it.

**Secondary genuinely-good fits:** short discrete actions (advance a slide, dismiss a non-clinical notification) and spatial manipulation (rotating a 3D scan, where gesture maps to the task better than a mouse does).

**Explicitly not in scope:** hand-tracking as a stylus replacement. Air-drawing is worse than an actual stylus on every axis that matters — accuracy, fatigue, cost. A cheap graphics tablet beats it. The Iron Man version looks better; the tablet works better.

**Consent — and this is a genuine advantage, not a shared problem.** Gesture needs a camera on in a room where patients may be present, which lands in the same territory as ambient mode. But gesture mode is **explicitly activated by the physician**, which is the *stronger* consent posture — it is PG-001 Mode C's logic applied to vision: declared intent beats inference. Inherit ambient mode's consent framework (visible indicator whenever the camera is live, auto-timeout, per-session activation, never default-on), and note that explicit activation makes this more defensible than always-on ambient rather than equally fraught.

**Reliability tiering — non-negotiable, same as voice.** A misread gesture that closes the wrong tab is annoying. A misread gesture that dismisses a clinical alert or triggers a consequential action is not. **Gesture may drive navigation freely; anything consequential still routes through the ResolutionGate and confirmation, exactly as voice does.** Gesture is an input modality, never a bypass of the approval architecture.

**Technical note:** MediaPipe Hands runs at usable framerates on CPU — the tracking is mature and is not the hard part. The hard parts are consent, tiering, and resisting scope expansion beyond the sterile-context case.

### CI-enforced verification — move the standard from documentation into the build *(added v3.1)*

**The problem, demonstrated twice in this project already.** `JARVIS_EXECUTION_LOG.md` states the verification standard ("confirm from the remote git object, not the working tree"; "name every failure with git-history provenance") and relies on it being followed. It was not, twice: S0-E8 was reported complete with passing local tests and a correct diff while nothing was ever committed, and "3 pre-existing failures" was carried forward across reports as a number rather than a verified fact (actual answer: 4, all dead since the initial commit).

**External validation of the fix.** `KbWen/agentic-os` names this exact failure and mechanizes the answer:

> *"'Done.' — your AI coding agent, about code it didn't test."*
>
> *"A rules file is a prompt the agent can ignore... this is the part that checks it actually did — in your git hooks and CI, where **the agent's own report doesn't get a vote**."*

Its `validate.sh` parses each task's work log and fails if a required phase was skipped or its evidence is missing. `itseffi/personal-os` independently reached the same conclusions ("verification-first completion: require fresh evidence before claiming work is done"; "treat tool output as untrusted input") — two projects converging separately is decent evidence the principle is correct rather than idiosyncratic.

**A third independent convergence — `JustVugg/colibri` *(added v3.6)*.** Declined as an engine (§4.4c's declined list), cited here for its reporting discipline, which is the one thing about it worth adopting. It publishes measurements that **contradict its own design choices and ships them anyway, next to the code**: MTP speculation measured a *"32% loss around 85% expert hit rate"*, and grammar drafts achieved only *"1 in 15"* acceptance in one trial — both features remain implemented, with the unflattering numbers displayed rather than buried. That is the same property this project values in MemPalace's benchmark doc (which flags its own "teaching to the test" risk) and the same standard S0-E3 met when it corrected the blueprint's own "quota from response headers" assumption against the real endpoint. **Three projects reaching it independently is stronger evidence than two.**

> **Verification note on this citation, per the standard it is citing.** The "documents results contradicting its own framing" claim above is verified — the two quoted figures came from the live repo. A further claim reached me alongside it, that Colibri's release notes specify *"three runs per side, byte-for-byte diff"* as a protocol; **that specific claim is NOT verified** — the fetch of `docs/benchmarks.md` failed on a session limit before it could be read. It is therefore deliberately excluded from the citation above rather than transcribed on trust. Anyone extending this entry should read `docs/benchmarks.md` directly first. Recording the gap rather than the assumption is the point — this is rule 4 ("verify against the live interface, never the documentation") applied to a citation *about* verification discipline, where quietly passing along an unchecked claim would have been a particularly bad failure.

**Adopt: a CI check that fails when a phase claims completion without evidence.** Their honest note on hook strength transfers directly — a local pre-commit hook is opt-in and bypassable with `--no-verify`; **CI checks are the floor that cannot be skipped.** Put the gate in CI, not only in a hook. Rigor scales to risk, matching the tiered-effort rule already in the project instruction.

**Why this is worth doing despite being unglamorous:** it converts the single most valuable discipline in this project from something a person must remember into something the build enforces. It would have caught a real failure in this session.

## 4.4c Remote/companion-app architecture proposals — parked, developer-only, end of roadmap

> **v3.5 audit finding, kept in full rather than softened.** All four items below were logged 2026-07-30 (v2.6), before the NORTH STAR section existed (added v3.0). None was subsequently re-tested against it, and an audit found not all four would pass cleanly:
> - **Security Broker + Mobile Trust Companion is the clearest miss.** Its own lead example is *"Book my flight"* — general consumer automation with no administrative-paperwork or clinical-judgment content, closer to "impressive to an engineer" than "moves a physician closer to using JARVIS," which is precisely what §4.6's anti-vertical-drift check (the north star's own predecessor) exists to catch.
> - **JVMA** is general screen-automation infrastructure with no healthcare-specific framing anywhere in its own entry — useful instrumentally, weak fit against the north star directly.
> - **PG-001 and Communication Gateway + Telephony** are compliance/transport infrastructure *for* remote access, not paperwork-reduction themselves — one level removed, gating a feature (Stage 1c) that was itself never re-tested either.
> - **By contrast, Gesture Mode** (v3.1, written *after* the north star existed) explicitly self-tests against it in its own text — narrowing to the sterile-hands case specifically because a generic framing wouldn't pass. That is what checking against the north star is supposed to look like; the four items below were never put through that same pass.
>
> **Resolution: not fixed in this pass.** These remain logged, parked, developer-only — the audit's job was to find this accurately, not to re-litigate four already-approved entries inline. Whether to keep, narrow, or drop any of the three weaker fits is a decision for its own turn, not something to resolve silently while fixing changelog ordering.



*(Logged 2026-07-30, from a multi-turn design thread. All four items below are: developer-only with no public/patient-facing access, sequenced after DEC-002/audit-trail and RHINAL's remaining tools, and — per Ayan's explicit instruction — usable only against synthetic/test data until the deployment-policy question in each is actually settled. Registered as Ayan requested: whole entries, not pre-split by the reviewer's risk read — but each entry states its own internal tiering honestly so scale isn't hidden. **"Not started" no longer holds for three of the four, added v3.10:** Communication Gateway, PG-001's mode/capability logic, and Security Broker's approval-request shape all have Phase 1 scaffolding (`AgentCore/comm_gateway/`) — project structure, the auth handshake, and the Session-creation flow, not feature-complete implementation, still Track A only. JVMA remains genuinely not started. See the execution log's Companion-app Phase 1 entry.)*

### PG-001 — JARVIS Privacy Gateway
**What it is.** A mandatory pipeline stage between speech capture and encrypted transport: `Mic → STT → Privacy Gateway → Policy Engine → Encrypted Transport → Desktop`. **Design principle, near-verbatim, worth keeping exact:** *"The gateway does not decide what is compliant. It enforces the privacy policy selected by the deploying organization."* Same posture as a firewall — this project doesn't become the compliance authority for every hospital that deploys it.

**Three deployment modes, each with the detector's role stated explicitly (this distinction is the load-bearing part, arrived at over several turns of correction):**

| Mode | Objective | Primary mechanism | Detector's role |
|---|---|---|---|
| A — Personal | No transformation | None | Optional (logging only) |
| B — Protected | Transform sensitive data | Sensitive Content Detector + Tokenizer | **Primary** — on the critical path; a miss means pseudonymization fails for that piece of data |
| C — Strict Clinical | Prevent remote clinical discussion | **Session-declared intent** + deployment policy | **Secondary** — safety net for accidental drift, never the primary gate |

**Why Mode C is not detector-primary — this was a real correction mid-thread, keep it.** No content classifier reaches zero false negatives. An architecture whose safety property depends on one eventually fails silently. The fix: a physician declares session type ("Clinical") at connection time; the policy engine blocks remote clinical use on that hard, checkable declaration — zero inference required. The detector still runs, but only to catch drift *after* a non-clinical session accidentally turns into one, not as the enforcement mechanism itself.

**Detector Assurance — required before Mode B can be claimed to work, not optional polish.** The detector is probabilistic and must publish measurable performance: recall on patient identifiers (high priority), precision, **false-negative rate (explicitly flagged critical for Mode B)**, latency, entity-type coverage. Findings must be structured with confidence, not binary — e.g. `Person name (0.99)`, `Bed number (0.62)` — so the policy engine can threshold, not just branch on "detected: yes/no."

**Boundary sentence — keep near-verbatim, this is the honest ceiling of the whole feature:**
> *"Mode B's privacy guarantees are bounded by the performance of the Sensitive Content Detector. It is designed to reduce exposure through policy-driven pseudonymization, not to guarantee complete removal of all identifying information."*

**Forbidden claim, explicit:** never market tokenization/masking as "anonymization." State it as policy-driven de-identification with a measured, published error rate.

**Data classification, not binary PII detection** — ask "what class is this" not "does this contain PII":

| Class | Action |
|---|---|
| Public | Allow |
| Personal | Encrypt |
| Patient Identifier | Tokenize or block |
| Clinical Narrative | Encrypt or block |
| Credentials | Never transmit |
| RHINAL write | Require confirmation |

**Policy is configuration, loaded per deployment, not hardcoded branches** — e.g. a hospital supplies a YAML declaring `remote_voice.enabled`, `patient_identifiers.tokenize`, `clinical_notes.allow_remote: false`, etc. Compliance becomes something a hospital configures, not something engineered per-deployment into the codebase.

**Capability Negotiation at session start** — when a session connects, it receives an explicit capability set (`Remote Voice: ✓`, `Patient Discussion: ✗`, `RHINAL Writes: ✗`, `Email: ✓ (confirmation required)`). Agents ask the session "am I permitted to do this?" rather than implementing privacy logic themselves. Centralizes enforcement; new channels/agents don't each need their own compliance logic.

**Explicit open gap, not yet resolved:** Mode C's "does this remote request contain identifiable patient information" detection is itself a hard, unsolved sub-problem when it does run as the drift-catch. Whatever build eventually happens needs the same Detector Assurance treatment applied to that specific check, not an assumption that it's a free primitive.

**Superseding note:** this replaces the reviewer's earlier, weaker three-concepts framing (transport/processing/persistence as fully separable). That framing was directionally right but didn't have Mode C's declared-intent primacy or the Detector Assurance requirement — PG-001 above is the actual design of record.

---

### Communication Gateway + Telephony — architecture correction, transport question still open
**Correction to the original "give JARVIS a phone number" framing:** a live phone call is inherently a network transport — audio leaves the calling device before reaching the desktop engine, regardless of whose name is on the SIM or how the call is encrypted. **This does not mean the feature is unsafe** — see the Remote Desktop analogy below — but it does mean the safety question is "is encrypted remote transport acceptable under this deployment's security policy," not "can this be engineered to avoid crossing a network."

**The distinction that resolved the earlier over-correction, worth keeping:** transport, processing, and persistence are three independent questions.

| Question | JARVIS's architecture |
|---|---|
| Does data travel over a network? | Yes, when remote |
| Is data processed by a third-party AI? | No |
| Is the LLM running on the user's own machine? | Yes |
| Is data stored on a third-party AI platform? | No |

**Remote Desktop analogy:** connecting to a hospital workstation over the internet doesn't make "the hospital computer cloud-based" — computation still happens locally; only keystrokes/pixels cross the network. JARVIS's phone-call concept is the same shape: the voice stream travels, the reasoning/automation/memory stay local. **"100% local" should not be the marketing claim** — it breaks the instant someone asks "can I use it from my phone." Correct framing: **"Local Intelligence. Secure Access. User-Controlled Data."**

**Architecture correction — two structural gaps in the original design note:**
1. **Communication Gateway layer**, above Session Manager: all channels (phone, WhatsApp, Telegram, WebRTC, desktop, API) terminate here — transport, codecs, streaming, auth handshake — and produce an authenticated Session. **Session Manager must never know which channel a session originated from.**
2. **Live Conversation Controller** — interruption handling, cancelling in-flight tasks, turn-taking during execution, tracking what's completed. **Not phone-specific** — this is a real gap in the current conversation loop already, independent of telephony, worth scoping as its own item whenever picked up.

**Privacy & Data Residency Policy — six principles, draft, to govern this and PG-001 together:**
1. **Local Processing by Default** — inference/automation/memory/execution on user-controlled devices by default; no third-party AI unless explicitly enabled.
2. **Encrypted Remote Access** — approved channels transport encrypted commands/responses to the user's own JARVIS instance. Remote transport does not imply remote AI processing.
3. **User-Controlled Data Residency** — memory, documents, embeddings, logs, automation state stay on user/organization-controlled infrastructure.
4. **Channel Independence** — same local engine performs planning/execution regardless of which channel a command arrived through — **except T3 clinical writes, which some channels cannot carry at all; see principle 5.**
5. **Trust-Based Authorization — four tiers, not one "higher-risk" bucket.** *(Sub-question resolved 2026-08-12; full working in `docs/trust_tier_clinical_writes.md`.)* Every channel gets a trust level, and every *action* gets a tier ordered by **irreversibility and liability** — not by sensitivity, which is PG-001's separate axis; neither subsumes the other and a complete decision is the conjunction of both. **T3 — clinical write:** the effect lands where **someone other than the physician will later read it as an authoritative statement about a patient's care**, or it causes physical work on a patient — discharge/admit/transfer, prescribing, **ordering a lab or scan**, signing an encounter note, acknowledging a critical result, amending an entry, a referral letter. **Per-action explicit confirmation, every time, no channel exemption, no session-scoped pre-authorization, no "approve all."** **T2 — consequential:** email, file deletion, financial actions, credential use, RHINAL vault writes — confirmation required but scopable under deployment policy; the Security Broker's checkpoint table is the existing mechanism, reused not replaced. **T1 — disclosing read:** no per-action confirmation, governed by Capability Negotiation plus PG-001's data classification, audited. **T0 — local:** reversible, non-propagating, no gate. **T3 sits above bank transfer deliberately** — money moved in error is recoverable, a discharge is not, and UNK-03′ is about the case where it is not. **Hospital record modification is removed from the bucket it shared with sending email; note that a referral letter is an email by transport and T3 by destination, which is precisely why the original grouping was wrong.**

   **Three rules fix the boundary.** (a) **The tier follows the destination, not the verb** — marking a queue entry `DONE` is T0 in JARVIS's own surface and **T3 the day that queue writes through to the HIS**; same button, different tier, and the surface must visibly mark which entries write through. (b) **The boundary is the signature, not the keystroke** — composing, structuring, transcribing and pre-filling are T2 at most, and only the act that commits a draft into the record is T3. *This is the load-bearing half, not a convenience:* the paperwork burden is entirely on the automatable side, and the gate applies to the instant of commitment. (c) **Ordering physical work is a write** even though no prose changed — an order causes a needle, a scan, a bill, and a result someone must act on.

   **"Regardless of channel" means no channel exempts the action — not that every channel can carry it.** Four properties are invariant everywhere: the effect is presented **rendered from the payload that will actually be sent, never from the natural-language request** (rendering the request confirms what JARVIS *heard*, not what it will *do*); consent is a positive act carrying a distinguishing token drawn from the action itself, never a bare "yes"; the authorization is bound to that one payload and expires; and **silence, partial matches, and timeouts are refusal — audited, with no re-ask loop**, since asking twice teaches the physician the first ask is noise. The UX differs by channel (spoken token desk-side, Approve on the Security Broker's companion device). **A channel that cannot meet all four does not carry T3, and the action is refused rather than downgraded** — silent tier collapse over a weak channel is the failure mode this rule exists to block. That blocks T3 over Stage 1c remote inbound, and makes **T3 a deliberate exception to principle 4's Channel Independence.** **Honest weak point:** desk-side voice is the weakest of these and is the primary channel — the audio is shared with the room and speaker verification is not built and must not be assumed.

   **The tier is a property of the action; the capability set is a property of the session; only one is negotiable.** `action → tier` is a static classification living in **§4.6's immutable tier along with the gate and the confirmation mechanism** — a gate JARVIS can propose an amendment to is not a gate. Capability Negotiation supplies `(max tier, available confirmation modalities)` at connect, **fixed for the session's lifetime and never re-negotiated upward mid-session**, or "negotiation" becomes a request JARVIS makes whenever it is blocked. Consequence worth stating: **no self-authored code may perform a T3 write** — Phase 3d skills and generated adapters may prepare a T3 payload, never commit it.

   **Audited separately from the action, per DEC-002 — a record that a discharge happened does not establish that a human authorized it.** Three records per T3 write, extending `AgentCore/mcp_audit.py`'s established shape rather than inventing a second one: `t3_confirmation_requested` before presentation, `attempted` before the wire, outcome after. **Refusals, expiries and ambiguous replies are recorded too** — a T3 request the physician declined is a compliance fact and a Boundary Ledger entry at once. Two prerequisites inherited and to be budgeted, both additive changes to an immutable-tier module: `mcp_audit.py`'s pairing-by-adjacency holds only because dispatch is synchronous and one-at-a-time, which **a human pause between presentation and consent breaks immediately — the correlation-id field it already flagged becomes required, not optional**; and the hardcoded `consent: "direct_user_action"` must start carrying the confirmation modality and the confirmation record's id.

   **Stated limit — approval fatigue, which §4.6 already names as a real failure mode.** At 40–100 patients per OPD session a naive T3 could fire **150–400 times, adding 10–30 minutes of pure confirmation** — which fails the north star outright. The mitigations are rule (b) above, plus batching that **renders every item from its own payload and allows each to be dropped before commit** (a summarised *"commit 10 orders"* is forbidden). **Session-scoped pre-authorization for T3 is rejected outright — it is the single change that would convert this tier into theatre.** And the gate is measured rather than assumed, in the same discipline as PG-001's Detector Assurance: log dwell time per confirmation, and **if >95% are approved in under a second the gate is not being read and must be reported as not working**, however correctly it fired. The real firing rate is unknown until Stage 0.5 runs. **None of this resolves UNK-03′** — it builds the trail a liability finding would need; whether a confirmation record transfers malpractice liability is a question for counsel, and **Stage 1a's gate stays closed.**
6. **Organizational Deployment modes** — Strict Local (no remote access), Secure Remote (encrypted remote, computation/storage stay on org infrastructure), Hybrid (selected cloud services, explicit admin approval).

**Orchestrator interface** — worth defining now even with one implementation, to avoid a redesign later: `accepts(task)`, `plan(task)`, `execute(plan)`.

**For clinical/hospital deployments specifically: Strict Local Mode should be the enforced default until an organization's actual policy authority says otherwise** — not a config value sitting equal beside the others by default.

---

### Security Broker + Mobile Trust Companion
**What it is.** A human-in-the-loop security broker: JARVIS automates until it hits a genuine security boundary (password field, OTP, passkey, CAPTCHA, biometric, payment confirmation, high-risk action), then hands control to a companion mobile app rather than attempting to bypass the boundary.

```
"Book my flight" → JARVIS automates (open site, fill forms, navigate)
                 → SECURITY GATE detected
                 → secure request sent to phone: "Site wants your password" [Approve/Reject]
                 → user authenticates (password/biometric/OTP) on phone
                 → encrypted response → desktop continues
```

**Why this is better than CAPTCHA/security-bypass approaches, and matches this project's existing posture:** respects the target site's security model instead of evading it — same "no component decides beyond its evidence, defer to explicit approval" pattern already used in the resolution gate and PG-001's session-declared intent. Passwords can stay on the phone rather than being stored in the desktop agent.

**Checkpoint classification:**

| Gate | JARVIS action |
|---|---|
| Password field | Ask phone for password/passkey approval |
| OTP received | Notify phone to enter OTP |
| CAPTCHA | Ask user to solve, resume automatically |
| Payment confirmation | Require explicit approval |
| Delete files | Require confirmation |
| Bank transfer | Multi-step approval |
| Admin privilege | Ask for OS authentication |

**Credential-vault → Approval Engine extension:** every sensitive action becomes an explicit approval request — *"JARVIS wants to send ₹2,000 via UPI"* / *"JARVIS wants to permanently delete 500 files"* — Approve/Reject. Phone becomes a trusted control panel for the desktop, not just a password store.

**Proposed structure:** (1) Automation Engine — performs tasks; (2) Security Broker — detects boundaries; (3) Mobile Trust Companion — approvals, credentials, OTPs, passkeys; (4) Audit Log — every sensitive action, transparently. **The Audit Log component here should reuse whatever mechanism DEC-002's audit trail work builds, not a second parallel logging system.**

**Real implementation challenges, stated honestly rather than assumed solvable:**
- **Reliable gate detection** — needs UI accessibility data + OCR + vision, same three-tier resolver already decided in §3.2, applied to a new detection target (security checkpoints, not just clickable elements).
- **Secure communication** — phone↔desktop needs end-to-end encryption with *mutual* authentication, so neither side can be impersonated.
- **Credential handling — explicit honest limit, do not overclaim:** the source proposal itself admits traditional password fields require the desktop to type plaintext into the page at some point; full non-exposure is only achievable for passkey-based auth, where the phone can authenticate without revealing a secret at all. "The desktop never learns the password" is true for passkeys, **not** true for legacy password forms — state this precisely, don't let the passkey case's cleanliness imply a blanket guarantee.
- **User consent policies** — user-configurable rules, e.g. "always ask before payments over ₹5,000," "auto-approve GitHub login on home PC."

**Risk tier note:** this touches real authentication credentials and financial actions directly — at least as sensitive as PG-001, arguably more, since a mistake here has direct financial/account consequences rather than a privacy exposure. Treat accordingly whenever it's picked up.

---

### JVMA — JARVIS Visual Memory Agent *(long-term architecture vision, registered whole per Ayan's explicit instruction)*

**What it is.** Not an incremental improvement to screen automation — a proposal for persistent visual-motor memory, so JARVIS learns an application's UI once and re-localizes rather than re-detecting from scratch every time, the way existing reactive agents (Claude/OpenAI computer use, Browser Use, Clicky, UI-TARS, OmniParser) all currently work.

**Core philosophy:** humans don't re-identify every button from scratch — they remember relative structure ("Save is near the upper-left," "the login button moved slightly after the update"). JVMA proposes the same for JARVIS.

**Five-layer architecture, as proposed:**
1. **Global Scene Understanding** — identify which application/context is on screen (OCR, logos, window titles, UI Automation tree, icons, object detection) → produces a Scene Graph.
2. **Spatial Localization Engine** — once the application is known, stop re-searching the whole screen; work in relative coordinates *within* the application's bounding box (e.g. "63% from left, 22% from top inside Chrome") rather than absolute screen coordinates, so resolution/window-size/monitor changes don't break targeting.
3. **Hierarchical Reference System** — nested reference frames (Desktop → Application → Panel → Toolbar → Button); if one level moves, only that level needs updating, not everything beneath it.
4. **Relative Geometry Engine** — every element stores distance/angle/scale/nearest-neighbors rather than absolute position — explicitly analogous to SLAM in robotics.
5. **Procedural Memory** — successful automations become named, reusable "skills" (e.g. `Paint_Save_Image`) that execute directly from memory rather than re-planning each time.

**Supporting mechanisms proposed alongside the five layers:**
- **Confidence Engine** — every click carries a fused confidence score across signals (logo match, OCR, geometry, window title); low confidence asks the human instead of guessing.
- **Dynamic Adaptation** — when a UI shifts, compute an affine transform (translation/rotation/scale) between old and new layout rather than relearning from zero; only ask the human if confidence drops below threshold even after transform correction.
- **"Show Me Once" Mode** (BUILT 24 Dec 2026, `platform_adapters/show_me.py`: keeps the button's name, not its place) — if an element can't be found, JARVIS asks the human to click it once, then permanently updates its memory. **This is the one piece of JVMA that's small, cheap, and buildable independently of the rest** — it doesn't require any of the five layers to exist first and could sit on top of the current Tier-1/2/3 resolver largely as-is, whenever picked up.
- **Multi-Level Search Strategy** — search narrows through the hierarchy (Desktop → known App → known Panel → known Toolbar → target) rather than scanning the whole screen every time, for both speed and accuracy.
- **Neighbor Graph** — elements remember their neighbors, so a moved/missing element's likely new position can be predicted from what's still findable nearby.
- **Temporal Prediction** — Bayesian prediction of likely next actions from observed sequences (e.g. probability of "Save" rises after "Edit").
- **Human Takeover for creative work** — for genuinely creative tasks (Photoshop, Blender, CAD), the agent mirrors the screen, watches the human work, learns from it, and resumes automation after — rather than attempting the creative task itself.
- **UI Automation Priority — already decided, this restates it correctly, not new scope:** accessibility APIs → UI Automation → DOM → OCR → vision → mouse, in that order, matching §3.2's existing Tier-1/2/3 resolver exactly. **Never use vision if a native API already answers the question.**
- **Memory Compression** — store UI graphs/bounding-boxes/transforms, never raw screenshots, to keep the memory database viable at scale.

**Honest scale statement, stated plainly so "parked" isn't mistaken for "small":** this is a multi-month research-and-engineering undertaking, not a feature. It introduces new failure modes with no existing mitigation designed yet — e.g. a skill cached against one application version silently misfiring after that application updates, or confidence scores that need the same kind of published, measured assurance metrics as PG-001's Sensitive Content Detector before "97% confidence" can be trusted as meaning anything. Registered here as a long-term direction, not a scoped near-term build.

---

### MemPalace — candidate for L3's defensible half *(near-term, not parked — unlike the four items above)*

**What it is.** `github.com/MemPalace/mempalace` (58k stars, MIT, actively maintained). Local-first AI memory: verbatim storage plus a temporal knowledge graph with validity windows (add/query/invalidate/timeline), backed by local SQLite/ChromaDB. Publishes exact, methodology-disclosed benchmarks (96.6% raw R@5 on LongMemEval, no API key, no cloud) and explicitly flags "teaching to the test" in its own benchmark doc rather than headlining an inflated number — the same reporting discipline this project has held throughout, worth citing as a model.

**Why this is different from the four parked items above: it's a real, near-term answer to UNK-001.** UNK-001 asked whether persistent memory is even the right architecture for clinical work, since the EMR is authoritative and a memory layer risks duplicating stale facts plus inheriting consent obligations for data it needn't hold. MemPalace's temporal graph — validity windows, explicit invalidation — is architecturally the "don't silently duplicate stale facts" property UNK-001 was worried about, not a generic vector-memory blob.

**Adoption path, configured without compromising the architecture — same discipline as RHINAL's integration, not a blind import:**
1. Run as a local MCP server only — `docker run -i --rm -v mempalace-data:/data mempalace`. No cloud backend, no `--extra` that adds network calls.
2. **Audit all 36 MCP tools individually before wiring any** — read `mempalace/backends/base.py` and each tool's source directly, same standard that caught RHINAL's `vaultWorthy` gate. Do not infer tool behavior from names.
3. Wire only the temporal-graph add/query/invalidate/timeline operations JARVIS's memory layer actually needs — not the full 36-tool surface built for a developer's own coding-session memory.
4. Anything that could touch clinical content routes through §3.7's clinical/general gate before reaching MemPalace, same as every other subsystem.
5. Backend choice: `chroma` or `sqlite_exact` only (fully local, embedded, no server process). Do not use `qdrant`/`pgvector` (server-mode) without a separate residency review.

**Status:** candidate, not yet built. Sequenced within Stage 1's memory work, not end-of-roadmap with the companion-app items — it's infrastructure for L3, not a new capability surface.

---

### Considered and declined — logged so these aren't re-proposed without this context

**jcode's self-dev mode.** The agent modifies, builds, tests, and reloads its own source binary autonomously. jcode's own README hedges this explicitly: recommended only with frontier models, since "weaker models can make subtle, breaking changes" — an admission that its safety depends on model capability being high enough. **This directly conflicts with Phase 3d's non-negotiable** (nothing runs until explicitly approved — walked back from full autonomy deliberately) and with PG-001's Detector Assurance principle (never let a safety property rest on "the model is probably good enough," always make it measurable or gate it on human approval). Not adopted, not adapted. If re-proposed later, this is why it was declined the first time.

**Awesome-Knowledge-Distillation-of-LLMs (`github.com/Tebmer/...`).** Not a tool — a curated academic bibliography (56 commits, one README, no code) for LLM knowledge-distillation research. Every technique it surveys (SFT, RLHF, DPO, on-policy self-distillation) modifies model *weights*, requiring a training loop, GPU compute, and real risk of catastrophic forgetting if done wrong — categorically different from "runs quietly in the background on an ordinary laptop." **This is exactly why Phase 3d chose `upskill` over fine-tuning already** — same self-improvement goal, achieved by writing a `SKILL.md` a small model reads at inference time, not by training a network. Nothing in this survey does better than the already-adopted approach for JARVIS's CPU-first, approval-gated constraints; it does worse, at higher cost and higher risk. Kept only as a reference for *why* alternatives cost what they cost, if `upskill`'s approach is ever found insufficient for some task class.

**kimi-k3-in-c (`github.com/FareedKhan-dev/kimi-k3-in-c`).** A portable-C99 engine running a specific 2.78-trillion-parameter model (Kimi K3, 1.56TB checkpoint) on CPU by streaming its MoE experts from NVMe — exploits that model's specific sparsity (3.7% active params/token), not a generalizable inference technique. Requires ~1.7TB free disk and hours of download time even at its smallest preset. **Four orders of magnitude beyond JARVIS's actual target** (§3.1: 8-16GB laptops, Qwen2.5-1.5B class models) — not adoptable, not portable, no version of "best use" here means running or porting this code. **What transfers is a principle, not code, and it's a genuinely sharp reference for it:** the config reader refuses to substitute defaults and exits with a distinct error code rather than guess, specifically because a permissive reader would silently produce *a fluent, working-looking, wrong model* — the identical failure shape as D1 (`_fallback_listen` silently defaulting to cloud STT) and the `vaultWorthy` bug (a plausible-but-wrong inferred behavior). Cited here as external validation of "refuse to guess" as a load-bearing rule, already earned independently in this project — not a new instruction, a strong example to point to.

**Colibri (`github.com/JustVugg/colibri`)** *(added v3.6)*. Same architectural family as kimi-k3-in-c, declined for the same reason, logged separately because it is a more general engine and will look more tempting. A dependency-free C inference engine treating VRAM/RAM/NVMe as one three-tier memory hierarchy: ~17B dense params (~9.9GB int4) stay resident in RAM while 19,456 routed experts (~370GB) stream from disk on demand, with per-layer LRU caching, learned hot-expert pinning, one-layer-ahead prefetch, and optional dual-SSD striping. Runs GLM-5.2 (744B/40B active), Inkling (975B/41B), Kimi K3 (2.8T/104B — the same model kimi-k3-in-c targets), DeepSeek V4 Flash (284B/13B).

**Correction to the framing this was proposed under, stated rather than quietly transcribed.** It was logged to me as "0.05–1 tok/s even on strong hardware." The repo's own reported figures do not say that: **5.8–6.8 tok/s on 6× RTX 5090**, 1.8 tok/s warm on a 128GB CPU desktop, 1.07 tok/s on an RTX 5070 Ti laptop, and 0.05–0.1 tok/s on a 25GB dev box cold. On genuinely strong hardware it is several tok/s, not sub-1. **The decline stands, and on the accurate numbers it stands more firmly, not less:** JARVIS targets 8–16GB integrated-graphics laptops (§3.1), which is *below* the 25GB dev box that produces 0.05–0.1 tok/s. Extrapolating from the trend, JARVIS's actual target hardware is at or beneath the worst figure the project reports. A physician mid-OPD cannot wait for that; §3.6c exists precisely because eight seconds of silence is already too long. Also inherits kimi-k3-in-c's disk problem — ~370GB of experts is not shipping to a clinic laptop.

**What transfers:** nothing architecturally, and unlike kimi-k3-in-c it does not even offer a "refuse to guess" principle to borrow. Its genuine transferable value is its *reporting discipline* — see the CI-enforced verification section's citation of it. Kept as a reference for that, and so this family of engines is not re-proposed a third time.

---

# PART 5 — WHAT THE FINAL VERSION LOOKS LIKE

## 5.0 Framing architecture — Cognitive Operating System

> **The organising claim:** JARVIS's brain is not a model. A model is one component. The system around the model is the moat.

```
        User · voice / screen / documents
                      │
        ┌─────────────▼─────────────┐
        │ PERCEPTION                │  L5 — partial
        │ STT · OCR · VLM · UI      │  OCR dark, VLM absent
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ WORLD MODEL               │  🔴 THE GAP
        │ "what is happening?"      │  = patient-journey event graph
        │ operational state + prov. │    (Stage 2, emitted from 0.5)
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ MEMORY                    │  L3 — storage built,
        │ context · timeline        │  defensible half absent
        │ (RHINAL via MCP — sep.    │
        │  product, note capture)   │
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ PLANNER                   │  L4 — STRONGEST AREA
        │ goals → tasks             │  IntentRouter · CommandRouter
        │ owns the workflow         │  ResolutionGate · ODAVLoop
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ REASONER — LLM router     │  L2 — §3.7 decided
        │ assists; does not decide  │  capability-tier routing
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ VALIDATOR                 │  GOVERN — VERIFIED ⭐
        │ safety · confidence       │  approval gates · rollback ·
        │                           │  honest failure · boundaries
        └─────────────┬─────────────┘
                      ▼
        ┌───────────────────────────┐
        │ ACTION ENGINE             │  L6 — VERIFIED
        │ browser · desktop · API   │  12 adapters, focus-safe
        └───────────────────────────┘
```

**Five of seven boxes already exist**, two of them (Planner, Validator) as the strongest parts of the codebase. This is the most encouraging finding in the blueprint: the architecture is closer to target than the empty L10/L11 layers suggest.

### The control-flow principle

The planner **owns** the workflow; the LLM **assists**. Never the inverse.

```
goal → planner proposes candidate actions
     → LLM evaluates / disambiguates
     → validator checks
     → executor runs
```

Already how JARVIS works: `IntentRouter` → `ResolutionGate` → `CommandRouter` → adapter, with the LLM as terminal fallback rather than orchestrator. The proposition confirms the existing design rather than replacing it.

### The World Model — resolved, not new work

The gap was real but the fix was already decided under another name.

| Question the World Model must answer | Where it lives |
|---|---|
| Who exists? (doctor, patient, nurse) | event graph entities |
| What exists? (appointments, reports, beds) | event graph entities |
| What is happening? (waiting, admitted, discharged) | event graph state |
| Why? (goal, diagnosis, intent) | event provenance |
| How certain is each fact? | `confidence` field |
| When was it last updated? | `time` field |
| What evidence supports it? | `source` field |

That is precisely the Stage 2 event-graph specification, emitted from Stage 0.5 onward. **Naming it a world model changes nothing structural — it clarifies purpose and makes the gap visible in the layer map, where it was previously invisible.**

**"Context Engine" — considered as a new layer, declined; reframed as a query interface on the World Model.** An external review proposed inserting a Context Engine between Memory and Planner, merging active patient, current workflow, role, permissions, hospital policy, recent history, urgency, and confidence into one structured object handed to every planner decision. **The need is real; the proposed location isn't.** Every field in that list is either a query *against* the event graph (active patient, recent history, current workflow state) or a policy check with an already-designed home (permissions/role/policy → PG-001's Capability Negotiation, §4.4c). A separate layer holding this would risk becoming a second place state lives — exactly the drift UNK-001 already flagged as the core risk of any memory-adjacent component that isn't the system of record. **Correct version: a query/assembly interface reading from the World Model and the Capability Negotiation output, not a new layer with its own state.** Same capability the reviewer wanted, correct ownership, no duplication risk.

### RHINAL's scope — unchanged

RHINAL remains a **separate product**, reached over MCP, handling note capture and structuring. It is **not** JARVIS's world model and does not become the clinical source of truth.

**Why this boundary matters:** in a hospital the EMR is the legal system of record. A layer that claimed to be "the source of truth" while diverging from the EMR would create a clinical safety question, a legal one, and a consent one simultaneously — reopening **UNK-001** and **UNK-002**. The split holds instead:

- **Event graph** — source of truth for *operational* state (who's waiting, what's blocked, who owns the next action)
- **EMR** — source of truth for *clinical* facts (diagnosis, medications, results)
- The event graph holds **references and provenance** to clinical facts, never copies

This is Plan C's principle #1 restated: *system of action, not initial system of record.*

### Naming — two different Decision Engines

Distinct concepts; do not conflate in documents:

| Name | Belongs to | Answers |
|---|---|---|
| **Research Decision Engine** | Dissection | *Given all evidence, what should JARVIS build next, refuse to build, and why?* |
| **Clinical Decision Engine** | JARVIS | *"Admit patient" → bed available? ICU? billing notified? nurse informed?* |

The second is the proprietary asset. The LLM understands the language; **the engine makes the decisions.**

## 5.1 The physician's experience

A clinician says *"next patient"* between consultations. JARVIS — running entirely on the machine already sitting on the desk, no cloud, no GPU — advances the queue, pulls the encounter state, drafts the note, flags the missing lab, and says what's blocking discharge. Nothing it does is silent; everything it does is reversible and logged. When it isn't sure, it says so rather than guessing.

## 5.2 The system

```
        ┌──────────────────────────────────────────────────┐
        │  PHYSICIAN LAPTOP — CPU only, offline-capable    │
        │                                                  │
        │  wake word (Vosk, local, grammar-locked)         │
        │        ↓                                         │
        │  local STT — nothing leaves the machine          │
        │        ↓                                         │
        │  IntentRouter → ResolutionGate → honest failure  │
        │        ↓                                         │
        │  Tier1 accessibility → Tier2 OCR → Tier3 UI-TARS │
        │  (act) ─────────── (act+verify) ──── (ask first) │
        │        ↓                                         │
        │  OPD queue · clinical actions · audit emission   │
        └────────────────────┬─────────────────────────────┘
                             │  provenance-stamped events
                             ▼
        ┌──────────────────────────────────────────────────┐
        │  HOSPITAL BOX — inside the firewall              │
        │                                                  │
        │  patient-journey event graph (source/time/actor/ │
        │      confidence/consent on every fact)           │
        │        ↓                                         │
        │  task & state engine — owner, next action, due,  │
        │      evidence, escalation as first-class objects │
        │        ↓                                         │
        │  role worklists: nurse · billing · pharmacy ·    │
        │      front desk · housekeeping · payer liaison   │
        │        ↓                                         │
        │  document intelligence (GPU) — Indic OCR,        │
        │      claim readiness, evidence extraction        │
        │        ↓                                         │
        │  ABDM/FHIR adapter ──→ ~250 certified HMIS       │
        └──────────────────────────────────────────────────┘
```

## 5.3 What is defensible at the end

Not the LLM. Not the adapters. Not the voice.

1. **The event graph** — local operational truth, used daily across departments, with provenance
2. **Workflow lock-in** — ownership and escalation embedded in every discharge; replacing it disrupts coordination habits, not a dashboard
3. **Clinical compliance posture** — slow, expensive, boring, 24 months to copy
4. **The Indic medical document corpus** — the one asset that cannot be downloaded
5. **Honest failure** — in a clinical setting this isn't a feature, it's the licence to operate

## 5.4 What it is never

Not an EMR. Not a diagnostic system. Not a chatbot. Not a general agent framework. Not a cloud service.

---

# PART 6 — IMMEDIATE NEXT ACTIONS

1. ~~**Delete the cloud STT path.**~~ **Done (S0-E8, commit `a3c91d06`).** D1 resolved, T3 flipped.
2. ~~**Fix conversational latency — reported as bad in real use.**~~ **Done for the three cheap items (S0-E9, commit `bc83d7ec`).** Streaming, warm-up, and task-aware token budgets landed; real end-to-end measurement: 34.04s → 9.87s to first spoken word. Import time (D3, ~16s) and GPU config are separate, still-open items — this phase only closed the three named here.
3. ~~**Finalize DEC-002's concrete design** (schema fields, storage, retention).~~ **Done, commit `b338c4fb`.** Audit trail architected in, wired into `UIExecutor.execute_intent()` — see §4.1 and the execution log for the full trail.
4. ~~Close the audit; verify `31939c8`.~~ **Done (S0-E1, S0-E2) — see Stage 0 table.**
5. Wire the orb + banner as a static frame on every launch (§3.8) — no new code required. **Frozen during Stage 0 (see Stage 0's freeze list) — do not start yet.**
6. Start Track A of the Indic corpus — costs nothing, starts the only unclaimed moat.
7. Answer **UNK-005** (who is the buyer) — it reweights everything downstream.
8. Fix the default branch (D9) so the repo's public face isn't 30 commits stale.

---

## Reading status of the reference corpus

**`jarvis-model/`** *(purpose confirmed with Ayan)* — the machine-readable model of JARVIS-the-product that `tools/route.py` consumes to emit the engineering roadmap. `stage-model.yaml` (stages + exit criteria), `routing-rules.yaml`, `subsystem-map.yaml`. The roadmap in `design-intelligence/ROADMAP.md` is **generated, not hand-written**, and regenerates on every `evolve.py` run.

**Repository separation — do not violate.** `Dissection` = research operating system (registries, evidence, strategic intelligence). `JARVIS` = product (consumes those insights). The registries do **not** move into the JARVIS codebase. Mixing them blurs evidence-gathering and product implementation — the same confusion already avoided between JARVIS and Ovexis.

**Corpus map:**
- `reports/` — **the true gem.** Healthcare-operations pain points, the problem space JARVIS exists for. Read in full where possible; at minimum `All research reports analyzed/reconnaissance/`.
- `All research report/` — competitor dissection logs; determines architecture.
- `All research report/jarvis_p2/` — snapshot of the product as it stands.
- `All research report/ovexis/` — **misnamed**; content is JARVIS, not Ovexis. Originally the Ovexis Intelligence Synthesis Engine, evolved through competitive intelligence → pattern discovery → knowledge OS → strategic decision engine. Competitors are now *inputs*, not the objective.
- `Point i can research on in future/` — 85 disease-level unsolved-problem reports; product opportunity research.

**Read in full:** `jarvis-ci` (7,544 lines — constitution, phase-R dissection, jarvis-model, all registries, design-intelligence) · PHASE0 discovery report (449 platforms) · JARVIS due-diligence assessment · reconnaissance synthesis over all 287 reports · issue #1 (20 workspace exports, already extracted in-repo) · Clicky · Unlimited-OCR · HuggingFace landscape searches.

**Not yet read:** 132 daily market-intelligence reports · 117 founder blueprints · 18 of 20 company dossiers in depth · Mem0 dossier full text · most phase RUN-PROMPTs · 85 disease-limitation reports.

*Nothing in the unread material is expected to change Parts 1–4, but it may sharpen Stage 2 and the opportunity ranking. Corpus-quality caveats and the competitor-research misdirection finding are recorded in the execution log, not yet applied here — see "Findings that change strategy."*
