# Stage 1 priority list — pre-registered

**Status: APPROVED 2026-12-22 and frozen.** Ayan approved this list in the Planner chat (shared channel, Planner row 34). Progress is tracked in `JARVIS_EXECUTION_LOG.md`, not here. Drafted 2026-12-22 by the builder from `JARVIS_BLUEPRINT.md` (Stage 1, §4.4b, §3.4) and the "JARVIS automation project review" chat, because the owner asked that it be taken from that chat. That chat never wrote this list: it always said the owner had to produce it. So the ranking below was drafted from the plan's own content, then approved.

**Why this file exists.** Stage 0.5's exit criterion S05-E2 says physician feedback must *visibly reshape* Stage 1 priorities. That is only checkable if the priorities were written down **before** any physician used JARVIS. This file is that "before". Its git history is the proof. **Do not edit the ranking after a physician session without adding a dated "changed after feedback" note that keeps the old order visible.**

As of this commit, no physician has used JARVIS in a clinic.

## Ranked

**Working order since 2026-12-22 (Planner, shared channel row 13; Ayan: "keep development rolling, don't change the plan").** It replaces the builder's first draft, which is kept below so the change stays visible. Approved by Ayan 2026-12-22.

| # | Item | From the plan | Gate before it can ship |
|---|---|---|---|
| 1 | **Boundary Ledger instrumentation**: records every place the work stops and acts on nothing. | Stage 0.5 S05-E3 | None to build; its *usage* criterion needs a real OPD |
| 2 | **Read-only Bahmni/OpenMRS harness + discharge-summary validator** (flag only, DRAFT field list). | Stage 1a; Ayan kept "claim-denial prevention at the point of documentation" | Clinical **writes** gated on UNK-03′; a real hospital connection needs Ayan's decision |
| 3 | **Indic OCR, Track A** (non-patient documents only): PP-OCRv5_mobile as resolver Tier 2, UI-TARS-2B as Tier 3, the 20-document comparison. | §3.4 | Track B blocked on DPDP consent |
| 4 | **Speech vocabulary** (D38: "ceftriaxone", "Jhargram"): measure the large Vosk model on a target-class PC, try a vocabulary boost, tier by first-run probe; Whisper only as a measured comparison with Ayan's go-ahead. | Row 11; live run D38 | None |
| 5 | **1c remote access** over WhatsApp/Telegram. | Stage 1c | **Authentication first** (second factor, timeout, audit) |
| 6 | **1b ambient, suggestions only.** | Stage 1b | Recording consent-blocked |
| — | **ABDM/FHIR exchange** moves to **Stage 2** (claims rail; Phase Omega LAW05: standards govern exchange between institutions, not operations inside them). | Row 8 | |

### Builder's first draft (superseded 2026-12-22, kept for the record)

| # | Item |
|---|---|
| 1 | 1a — one real clinical system, read first (Bahmni/OpenMRS harness; ABDM/FHIR as primary path) |
| 2 | Clinical speech vocabulary (D38) |
| 3 | Boundary Ledger in shadow mode |
| 4 | 1c remote access, authentication first |
| 5 | 1b ambient, suggestions only |
| 6 | Indic OCR Track A |

## Freezing

Before any physician session: commit this file as final, record that commit's SHA in the Stage 0.5 section of `JARVIS_BLUEPRINT.md`, and from then on only add dated "changed after feedback" notes below. Stage 0.5 as a pre-launch gate must never be used to lower S05-E2.

## Not in Stage 1 (kept out on purpose)

Hospital-wide orchestration (Stage 3), the discharge-to-claim command center (Stage 2), outbound calling to third parties (separate hard stop), cloud processing of clinical data.

## Approval

- [x] Ayan approved this order on 2026-12-22 (Planner chat; recorded in the shared channel, Planner row 34).

## Changed after feedback

*(Dated notes only. Nothing yet.)*
