# AM-0054 ACRA-1 — CURRENT STATUS (errata branch, 30 Nov 2026)

**CLOSED. Official registered study verdict: INCOMPLETE** (`results/registered/decision.json`, sha256 632ec7ff…).
* Search and confirm completed under the frozen PREREG (sha256 05db0289…22022, freeze e87e669, registered HEAD
  2ae9993). Transfer was killed by the OOM killer after its SHIFTED opening; an exploratory retry failed the same way.
* All three sealed sets (FINAL, ABL, SHIFTED) are consumed. No registered relaunch is possible (PREREG §6).
* All claim, commercial and module words: SUPPRESSED_INCOMPLETE. Confirm values are "registered confirm stage; study
  INCOMPLETE" outputs only.
* Read first: `ERRATA.md` (governs over REPORT/POSTMORTEM/DEVIATIONS/TRIAGE), `PUBLICATION-WORDING.md`,
  `RERUN-PROVISION.md`, `evidence/PROVENANCE.md`.
* Frozen and unchanged: `PREREG.md`, `results/**`, `REPORT.md`, `POSTMORTEM.md`, `DEVIATIONS.md` (D1–D8),
  `ENGINEERING-TRIAGE-D8.md`, code.
* Engineering item D8 is open for separate triage; it is not fixed and must not be used to reopen this study.
* Synthetic, offline, simulated prices; no paid inference; nothing merged, deployed or published.

---
*Historical README text below (pre-registration state, rev6; superseded by the status above, retained unchanged):*

# AM-0054 ACRA-1 — Adaptive Cognitive Resource Allocation (follow-on study, Forge-owned)

Status 28 Nov 2026: rev6 (reviews t_f344c8b0, t_201e13c4, t_86b566be, t_ef6c60d8 all CHANGES_REQUIRED; all binding findings addressed in
CHANGES-APPLIED.md; FAIRNESS.md); PREREG DRAFT rev6 awaiting a NEW independent GPT review. No registered search, no seal, no
sealed opening. Disclosures: DEVIATIONS.md (D1 mini search touched search:/select: keys -> namespaces rotated;
D2 n_search 16->12 for compute; D3 design-key dress rehearsal outcomes seen, nothing changed in response).
Nothing merged, pushed, deployed or published. Synthetic, offline, simulated prices; no paid inference.

Files: `PREREG.md` (draft protocol), `CAPABILITY-INVENTORY.md` (what exists, cited), `cb1/` (task family, gateway
= immutable budget guard, references, baselines A–C, engine policy D/E, sealed4 = held-out shifts + seal),
`acra.py` (search / confirm / transfer driver, `--mini` for tests), `probe/` (P0 rev3 `p0_design-p0v2.json`, superseded rev2 P0, disclosed
headroom check, design-key rehearsal `rehearsal_rev3/`), `cb1/decide.py` (decision layer),
`tests/test_auto_am_0054_cb1.py` (56 tests).

## Relation to AM-0042 (and the rest of the SI line): extends, does not duplicate
* AM-0042 asks whether the brain's OWN error diagnosis directs better architectural edits than blind proposals
  (diagnosis-directed improvement on cf3, cost-free specialists). Its P1 go/no-go failed (accepted by the Founder as
  a valid negative; same-family review VERIFIED_WITH_CAVEATS; GPT review still owed). AM-0054 does not touch the
  diagnoser question, reuses none of AM-0042's code, and does not revive it.
* AM-0049..0053 study brain-owned / meta-improvement (edit-credit, self-trial controller). AM-0054 uses blind
  external search (AM-0041 arms) and is not evidence about brain-owned improvement.
* What is new: a compute budget and prices enter the environment for the first time (cf2/cf3 consultations are
  free), the score is net verified value under a hard budget, strong conventional baselines (tuned cascade router,
  kNN-cache router) at equal search budget, and held-out price / outage / complexity / misleading-memory / budget /
  composition shifts. The question — does evolution improve the ECONOMICS of cognition — has not been asked by any
  registered study.
* Reused unchanged by import: engine `degenbrain/circuits/{model,engine,memory,evolve}` (read-only), AM-0041
  `cf2.agent` (engine agent + modules), `cf2.search` (arms), `cf2.safety` (+AM-0032 caps), `cf2.stats` (bootstrap,
  Holm). New seal `audit/si-v4-seal`; the AM-0041 si-v2 and AM-0042 si-v3 seals are never read.

## Order preserved
AM-0041 GPT QA (t_2cc7b54c) finished CHANGES_REQUIRED on report wording (H1–H4 retained) — corrections are AM-0041
work, untouched here. AM-0053 Fable review (t_f73f5049) is running. AM-0054's first GPT review ran after t_f73f5049
finished; the re-review card is queued the same way; the registered run waits for APPROVE + freeze + seal.
