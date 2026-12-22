# Stage 1 priority list — pre-registered

**Status: DRAFT, awaiting Ayan's approval.** Drafted 2026-12-22 by the builder from `JARVIS_BLUEPRINT.md` (Stage 1, §4.4b, §3.4) and the "JARVIS automation project review" chat, because the owner asked that it be taken from that chat. That chat never wrote this list: it always said the owner had to produce it. So the ranking below is a draft from the plan's own content, not a record of an earlier decision.

**Why this file exists.** Stage 0.5's exit criterion S05-E2 says physician feedback must *visibly reshape* Stage 1 priorities. That is only checkable if the priorities were written down **before** any physician used JARVIS. This file is that "before". Its git history is the proof. **Do not edit the ranking after a physician session without adding a dated "changed after feedback" note that keeps the old order visible.**

As of this commit, no physician has used JARVIS in a clinic.

## Ranked

| # | Item | From the plan | Gate before it can ship |
|---|---|---|---|
| 1 | **1a — one real clinical system, read first.** Bahmni/OpenMRS local test harness as the learning target; ABDM/FHIR adapter as the primary path to certified HMIS. Read-only before any write. | Stage 1a | Clinical **writes** gated on UNK-03′ (liability). Note: the ABDM-at-Stage-2 argument (LAW05 / Commit Gap) is still an open strategy question, not settled here. |
| 2 | **Clinical speech that hears clinical words.** Local medical + place vocabulary for the offline recogniser (the live run heard "ceftriaxone" as "triax one" and "Jhargram" as "johar graham"). | Live run D38; NORTH STAR (paperwork, not judgment) | None |
| 3 | **Boundary Ledger in shadow mode** on whatever system #1 reaches: records every place the work stops, acts on nothing. | Stage 0.5 build list, v3.0 reframe ("may be the first shippable product") | None to build; its *usage* criterion (S05-E3) needs a real OPD |
| 4 | **1c — remote access.** The physician messages or calls JARVIS over WhatsApp/Telegram; same pipeline; queued when the PC is off. | Stage 1c; telephony = physician calls JARVIS (not JARVIS calling others) | **Authentication first**: second factor, session timeout, full audit trail |
| 5 | **1b — ambient mode, suggestions only.** Explicit per-session activation, visible indicator for everyone in the room, timeout. | Stage 1b | Recording → RHINAL stays **consent-blocked** (DPDP, medical council, hospital policy) |
| 6 | **Indic medical OCR, Track A corpus** (non-patient documents only). | §3.4, "the unclaimed moat" | Track B blocked on DPDP consent |

## Not in Stage 1 (kept out on purpose)

Hospital-wide orchestration (Stage 3), the discharge-to-claim command center (Stage 2), outbound calling to third parties (separate hard stop), cloud processing of clinical data.

## Approval

- [ ] Ayan approves this order (or reorders it). Once approved, change the status line above to `APPROVED <date>` in a separate commit.
