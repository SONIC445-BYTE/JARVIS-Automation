# Stage 2 design: who goes home today, and what is holding them

**Status: DRAFT, 23 December 2026.** Written by the builder from `JARVIS_BLUEPRINT.md` (Stage 2, "Discharge-to-Claim Command Center"). The owner and the Planner haven't approved it yet. Only part 1 below may be built before that, because it uses invented patients on one PC.

## In one paragraph

When a doctor says "this patient can go home", six or seven people still have work to do: summary, medicines, bill, insurer, papers, bed. Nobody sees the whole. JARVIS keeps one list per patient of what is still missing, who has to do it and how long it has waited. Anyone may ask out loud, "what is holding bed 4?" JARVIS records and reminds. People decide and approve.

## Why this problem first

- An audit of 100 surgical patients in an Indian tertiary hospital names NABH's limits as 2–3 hours for patients who pay and 3–4 hours for insured ones ([Indian J Surg, 2023](https://link.springer.com/article/10.1007/s12262-023-03724-0)). It found most of the delay in ordering the medicines, in entering the discharge in the system and in handing over the summary.
- In a study at a large hospital, 14 insured patients took 572 minutes on average and 61 uninsured ones 88 ([CHRISMED J, 2015](https://doaj.org/article/b69c0ba466e84733b1e730a807759c5d)). Small, old and very uneven (the spread among the insured was over 1,300 minutes, so a few very long cases weigh heavily).
- A study in north India looked at 1,000 discharges before some changes and 200 after. The clearance at the Ayushman Bharat counter took 436 minutes on average before and 163 after; at the ECHS/CGHS counter 91 and 32 ([IJCMPH](https://www.ijcmph.com/index.php/ijcmph/article/download/14327/8619/71272)).
- The insurance regulator gives an insurer one hour for a cashless request and three hours for the final approval at discharge ([Tribune](https://tribuneindia.com/news/irdai-sets-three-hour-limit-to-settle-cashless-health-claims-626490); the circular itself still has to be read). So a hospital that notes *when it asked* can show whose delay it is.

These are other hospitals' numbers. Ours must be measured first (see "How we will know it helps").

## What JARVIS will never do here

1. Decide that a patient is fit to go. A doctor says so; JARVIS writes down who and when.
2. Choose a diagnosis or billing code, submit a claim or change a bill.
3. Mark medicines as given, or any step as done, because it "looks" done.
4. Message a colleague, a family or an insurer without asking first.
5. Hold clinical facts. The hospital's own record keeps those (UNK-001). JARVIS holds "summary: not ready since 11:20", never what the summary says.

## The parts

### 1. Steps, as a list a hospital can change

A file, not code (principle 4). A first **draft** for a hospital to correct:

| Step | Who does it | Comes after | Only for |
|---|---|---|---|
| Doctor says the patient may go | Doctor | | |
| Discharge summary | Doctor | 1 | |
| Medicines returned and given | Pharmacy | 1 | |
| Final bill | Billing | 2, 3 | |
| Insurer's final approval | Insurance desk | 2, 4 | insured, government scheme |
| Payment settled | Billing | 4 (and 5) | |
| Papers given and explained | Nurse | 2, 6 | |
| Patient has left | Nurse | 7 | |
| Bed cleaned | Housekeeping | 8 | |

### 2. The state of a step

`waits for another step` → `open` (whose, since when) → `said to be done` → `confirmed`.

**"Said to be done" and "confirmed" stay different.** That is the blueprint's pharmacy case: ten "dispensed" entries from one person prove nothing. A step is confirmed when a *second, independent* source agrees: the hospital's system, another role, or the family's answer. Without one it is not refused; it is shown as said by one person. A step that only the hospital's system shows is `seen` (2.2). **In part 2.1 there is one person at one PC, so "confirmed" is only that person's report** ("the family confirms it") and is shown as such. Independence comes with 2.4 (each person at an own PC).

**What counts as two sources (2.2):** the pharmacy's word and the pharmacy's own entry in the system are *one*. So are the doctor's word and the doctor's discharge entry. The family's word on top of either is a second one.

**Two sources that disagree (2.2):**
- A "no" is stronger than a "yes". When the nurse says the medicines aren't there, the step is open again, whatever the system holds. JARVIS says that the entry should be checked. Only an entry clearly newer than the "no" counts against it: for medicines, everything must have been given out again after it. An entry from before the "no" never counts again, also not after somebody says "given".
- Nothing in the system isn't a "no". Things are written down late. The step stays as said, and the difference is told and shown. No answer at all changes nothing.
- What is kept: the stay's ID in the board's own record and in the audit trail ("who read which record"), never on the screen and never spoken.

### 3. The record

The signed event log that the practice patient list already uses (`AgentCore/event_log.py`). Every fact holds its time and, where somebody else is named, who said so. How sure it is, and consent, are added with real patients (2.3); they aren't there yet. The list is worked out from the events. An undo is an event. Nothing is edited or removed.

### 4. Three planners instead of one

The blueprint says to split the planner when Stage 2 starts:

| Planner | Question | First version |
|---|---|---|
| Task | What still has to be done for this patient? | the step list, less what doesn't apply |
| Workflow | What can start now, and what waits for what? | the "comes after" column |
| Resource | Who or what is free? | **not built**: there is no data on staff or beds until a hospital gives it |

### 5. Asking and saying

"Bed 4 can go home." "What is holding bed 4?" "The summary for bed 4 is ready." "What is waiting for the pharmacy?" "Who can leave now?" "What has waited longest?" "What happened with bed 4?" "Undo the last discharge change."

### 6. The screens

- **Board:** a row per patient, the step that holds them, whose it is, how long.
- **One role's list:** only their open steps, the oldest first.
- **Numbers for the management:** median time from "may go" to "has left", and which step used it. It shows **roles, not names of staff**. A tool that ranks people would be fed false entries.

### 7. Late steps

Each step has a time in the step file. The one open longest stands at the top; a late one is marked, and said when someone asks. JARVIS doesn't speak up by itself (that is 1b) and doesn't message anyone by itself.

## Order of building, and what each part waits for

| Part | What | Waits for |
|---|---|---|
| **2.1** | The board with invented patients, on one PC, by voice. **Built**: `AgentCore/hospital/discharge_board.py`, steps in `discharge_steps.yaml` | nothing |
| **2.2** | Fill in facts by *reading* a test hospital system. **Built** for OpenMRS: `AgentCore/hospital/hospital_facts.py`; which entry means what is in `openmrs_words.yaml` | 2.1 |
| **2.3** | One real ward, **recording only** | Ayan's decision, a hospital's written permission, the liability answer (UNK-03′), patient-data rules (DPDP) |
| **2.4** | Several PCs and roles: logins, a hospital PC as the server, copies in case it fails, work without network | 2.3, and its own security design and review |
| **2.5** | Draft claim packet: is every paper there? A person approves and sends | 2.4, real checklists from an insurance desk |
| **2.6** | Exchange over ABDM / the national claims exchange (NHCX) | 2.5, registration; its present state has to be looked up then, I couldn't confirm it |

### What a system like OpenMRS can tell, and what not

Looked up in its demo data with `tools/hospital_survey.py`, not assumed:

| Step | In the system? |
|---|---|
| May go home | Yes: an entry of the kind "Discharge" |
| Medicines for home | Yes, if the pharmacy records what it gives out. All orders of the discharge entry must be there |
| Has left | Yes: the stay has an end time |
| Summary, papers | No: documents aren't offered |
| Bill, payment | Not readable so far: invoices answered with an error |
| Insurer | No: neither coverage nor claims |
| Bed cleaned, which bed | No |

So even with a connection, **people have to report six of the nine steps**. At another hospital, run the survey on its **test** system first; it refuses any other.

**How to try it on a PC with a test system:** set `JARVIS_FHIR_BASE_URL`, `JARVIS_FHIR_USER`, `JARVIS_FHIR_PASSWORD` and `JARVIS_FHIR_TEST_SYSTEM=1`, then say "start the discharge board from the test hospital" and later "check the discharge board".

## How we will know it helps

1. **Measure first:** in 2.3 JARVIS only records for one to two weeks. That gives the present times.
2. Then compare: median time from "may go" to "has left"; share of discharges where a missing paper was found *before* billing; number of steps "said to be done" that turned out not to be.
3. **Stop if** staff spend more time telling JARVIS than they save, or if more than 1 in 20 entries is wrong when checked against the paper file.

## What could go wrong

| Risk | Answer |
|---|---|
| A second record that disagrees with the hospital's | Only operational state is held. A word and the system's entry from the same role are one source; a "no" said here keeps the step open; every difference is told and shown |
| Heard wrong: "bed 14" for "bed 40" | The answer always repeats bed and step; changes can be undone; a bed that isn't on the list changes nothing |
| Entries made only to look good | "said" and "confirmed" are shown differently; roles, not names, in the numbers |
| The board is trusted when it is old | Each open step shows how long it has been open. Not yet built: when somebody last touched the row |
| Patient details on a wall screen | Bed number only, on any screen others can see |

## Decisions for Ayan (none is needed for 2.1 and 2.2)

1. Which hospital or ward could be the first, and who there could give permission?
2. Is the list of steps right for that hospital? A ward nurse and someone from the billing desk should correct it.
3. Who pays for a hospital PC that stays on (2.4)?
