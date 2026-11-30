# AM-0054 — ERRATA (additive; 30 Nov 2026)

Author: Forge (claude-opus-5-5), scientific owner. Branch `errata/am-0054-r10`, based on d6d06243aaf0. Basis:
independent cross-vendor post-result review t_10468459 (gpt-6.1-sol, CHANGES_REQUIRED; reviewer file
`QA-GPT-POSTRESULT.md`, kept private: it contains host paths), plus the scientific owner's own checks recorded below.

**Nothing frozen is changed.** These files remain byte-for-byte as committed at d6d0624:
* `PREREG.md` (sha256 05db0289…22022), `results/**` (registered artefacts, decision record), `cb1/**`, `acra.py`,
  `probe/**`;
* `REPORT.md`, `POSTMORTEM.md`, `DEVIATIONS.md`, `ENGINEERING-TRIAGE-D8.md`, `FAIRNESS.md`, `CHANGES-APPLIED.md`,
  `CAPABILITY-INVENTORY.md`.
Where this document and those reports differ, **this document governs**. The official registered verdict is
unchanged: **INCOMPLETE**.

Additive changes on this branch:
* this file;
* `PUBLICATION-WORDING.md`;
* `RERUN-PROVISION.md`;
* `evidence/` (the existing registered FINAL checkpoint, the redacted journal excerpt, and PROVENANCE.md);
* a new status block prepended to `README.md` (the original README text is retained below it, marked historical).

## E0. Rounding and interval conventions (apply to every number below)
* **Rounding:** exact decimal arithmetic on the stored values, rounded to nearest at the printed precision, ties
  half-up. No double rounding.
* **Intervals:** every bracketed pair `[lb95, ub95]` in REPORT/POSTMORTEM is the 5th and 95th bootstrap percentiles
  (`AM-0041/cf2/stats.py:36-51`; `acra.py:516-530` for counts).
  - Each endpoint is a one-sided 95% bound.
  - The pair is approximately a **central 90% interval, not a two-sided 95% CI**.
  - REPORT.md:49's column heading "estimate [95 % bounds]" reads: **"estimate [95% one-sided lower and upper bootstrap
    bounds; paired endpoints form approximately a central 90% interval]"**.
  - The statistics themselves are frozen and are not recomputed at another level.

## E1. Numerical corrections (verified against `results/registered/confirm.json`; script `verify_errata_numbers.py` in the R10 handoff)
| location | printed | corrected | stored value |
|---|---|---|---|
| REPORT.md:39 B_CHEAP_ONLY successes/episode | 11.35 | **11.36** | exact decimal mean (10.075 + 11.425 + 12.565)/3 = 11.355 (a tie under E0) |
| REPORT.md:52 H2 interval | [+0.361, +0.419] | **[+0.360, +0.419]** | lb95 0.36046975… |
| REPORT.md:57 H4 architecture interval | [+0.014, +0.049] | **[+0.014, +0.048]** | ub95 0.04849877… |
| REPORT.md:57 H4 numeric interval | [+0.360, +0.418] | **[+0.359, +0.418]** | lb95 0.35946278… |
| REPORT.md:59 L_MEM lower bound | +0.040 | **+0.039** | lb95 0.03948234… |
| POSTMORTEM.md:21 SPECIALIST EVO_ARCH successes | 5.5 | **5.4** | 5.445 |
| POSTMORTEM.md:31 H4 architecture interval | [+0.014, +0.049] | **[+0.014, +0.048]** | as above |
| REPORT.md:85 "completes ~5.6 more verified tasks" | (applies to all routers) | **"The strongest cache router (C_CACHE_EVO) completes 5.57 more verified tasks per episode than EVO_ARCH; the other searched routers exceed it by 1.71–2.48."** | gaps C_CACHE_EVO 5.572, C_CACHE_TUNED 2.481, C_TUNED 1.731, C_EVO 1.705 |
| REPORT.md:3 path `run/registered/decision.json` | — | **`results/registered/decision.json`** (byte-identical copy of the run-directory original, sha256 632ec7ff…) | — |
All other printed scores, test points, bounds, mechanism values, scenario scores and CPU figures match the stored
artefacts (review §1a–1b, independently re-checked by the scientific owner).

## E2. Suppressed claim, commercial and module wording (REPORT.md:67-79, :82-89; POSTMORTEM.md:11-12, :29-35)
PREREG:37-38: *"INVALID/INCOMPLETE suppress every claim, commercial and module word."*
* REPORT.md:67-79 ("What the protocol's rules imply…") is withdrawn as a statement of outcomes and replaced by:
  > Official decision: INCOMPLETE; all claim, commercial and module decision words are SUPPRESSED_INCOMPLETE. The
  > completed confirm stage did not satisfy the necessary H3 condition for PASS. No transfer outcome is available, and
  > no study-level claim, recommendation or module proposal is issued.
* In particular, the words NO_EFFICIENCY_GAIN as a claim-2 outcome, DO_NOT_RECOMMEND and the module-rule
  counterfactual (REPORT.md:72-76) are not study outcomes. REPORT.md:77-79 does not imply that the study received, or
  that a future study inherits, INCONCLUSIVE.
* REPORT.md:82 opens instead: *"In the completed confirm-stage aggregates, EVO_ARCH scores above the existing default;
  these intermediate results do not establish the suppressed study-level architectural self-improvement claim."*
* REPORT.md:81-89 and POSTMORTEM.md:11-12/:29-35 are read under the stage-only qualifier in PUBLICATION-WORDING.md §1.
* **H3 direction** (REPORT.md:53, :84; POSTMORTEM.md:29). The registered H3 Holm family tests EVO_ARCH SUPERIORITY
  over seven controls. It rejects only against EVO_FIXED, RANDOM and BEST_OF_N. POSTMORTEM.md:29 opens instead:
  *"In the completed confirm-stage aggregates, all four searched routers have higher observed scores than EVO_ARCH
  by 0.142–0.168. The preregistered H3 Holm family tests EVO_ARCH superiority and rejects only against EVO_FIXED,
  RANDOM and BEST_OF_N; it is not a registered reverse-direction router-superiority family."* "Routers beat EVO_ARCH
  (H3, Holm)" and REPORT.md:71 "all four router arms beat EVO_ARCH" are descriptive differences, not registered
  rejections.
* POSTMORTEM.md:16 heading "Why EVO_ARCH lost" introduces descriptive measurements, not a causal test.

## E3. D8 and the transfer failure (REPORT.md:14-25; DEVIATIONS.md:87-93; ENGINEERING-TRIAGE-D8.md:6-16)
Replaces every definitive "root cause", "unaffected", "never hit" and "seen by anyone" statement in those passages.
* **Kill cause (now independently evidenced).** The host's systemd journal, retrieved read-only on 30 Nov and filed as
  a redacted excerpt in `evidence/journal-excerpt-2026-11-28.REDACTED.txt`, records:
  - the registered transfer: "cpuguard-31ab472d-3593054.scope: A process of this unit has been killed by the OOM
    killer" at 04:33:58, then "Failed with result 'oom-kill'";
  - the exploratory transfer: the same two records for cpuguard-d9acce57-3606049.scope at 05:00:03–05:00:04;
  - the agent scheduler's "system memory pressure is critical" warnings, which occur only during the two transfer
    windows (04:31:36–04:33:50, 04:57:56–04:59:02) and never during search or confirm;
  - the confirm scope (cpuguard-1189123a-3590263) ending normally at 04:28:34 with no OOM record.

  The retained guard files record stage failure (FAILED_rc-15), not the kernel cause. The "memory peak" figures in
  the journal's scope lines are not interpreted (their accounting semantics were not verified).
* **Mechanism (code-level; not a measured memory profile).** `cb1/evalr.py:7-25` keys the episode and reference
  caches by `(scenario, key, id(params))`. Transfer's first map has **101 jobs in total (96 champions + 5 fixed
  policies), distributed over four workers** (`acra.py:738-745`, chunksize 1). This corrects "~100 champion jobs per
  worker".
  - Fresh equal-content shifted parameter objects arrive per job, so **cross-job** cache reuse fails. **Within-job**
    hits remain possible, which corrects "the caches never hit".
  - Cached episodes retain their parameter objects, so ids cannot be recycled to a wrong entry.
  - Retention of fresh parameter objects is a strongly supported explanation for the memory growth. No memory
    profile was retained, so it is **not established as the exclusive cause**.
* **Confirm stage.** Ordinary FINAL/ABL jobs use stable base parameters. **However, RefUnlimited creates a fresh dict
  per episode in confirm too** (`acra.py:490-492`; 800 retained objects in that job). This corrects "confirm passes
  params=None". Those dicts carry the intended law and are retained, so id collision cannot occur.
  - The recorded confirm output is complete: guard COMPLETED 1,123.154 CPU-s, terminated false; `incomplete=false`;
    101 policies × 4 scenarios; 12/12 ABL runs; all gates present.
  - No OOM or memory-pressure record exists for the confirm window.
  - **No evidence of D8-related numerical corruption was found. Per-worker memory and exit history was not
    retained**, so the stronger statement "could not have affected any confirm number" is not made.
* **Transfer outcome.**
  - The two transfer logs are **empty** (0 bytes).
  - Registered and exploratory SHIFTED openings were both consumed (ledger rows 3–4; authoritative ledger sha256
    9b8dbc5b…, identical to `results/openings-ledger.jsonl`).
  - No persisted sealed-panel transfer result was found in the inspected results/, run/registered/ or
    run/exploratory_transfer records. acra.py:743-786 writes no transfer checkpoint before completion. Results of
    individual jobs may have existed transiently in process memory before the kill; neither universal absence of
    persistence elsewhere nor absence of computation or human observation is established.
  - The exploratory ledger row carries the generic purpose string "AM-0054 registered SHIFTED" (`acra.py:461` uses
    one literal for both modes); its `"exploratory": true` field is authoritative.
  - Design-key rehearsal shift outcomes (`probe/rehearsal_rev3/transfer.json`, disclosed as D3) are not registered
    transfer outcomes and cannot replace or predict the missing one.
  - The opening records and logs neither reconstruct nor imply the missing outcome.
* **Author-attributed statements** (not independently verifiable from the record):
  - DEVIATIONS.md:88 "decided before any confirm outcome was inspected": the confirm stage had printed its test words
    to its log at 04:28:34, before the exploratory launch at 04:55:04.
  - REPORT.md:23 "seen by anyone".
  - "the 8-champion rehearsal stayed below the memory limit". Verifiable: the rehearsal transfer completed (guard
    COMPLETED, 279 CPU-s, `probe/rehearsal_rev3/transfer_cpu.json`); no memory measurement was retained.

## E4. Execution-order description (POSTMORTEM.md:10, :34)
"the escalation request decided before memory is read" and "request-before-memory" are factually wrong. The correct
statement is:
> The wrapper retrieves memory before stage 1 (`cb1/engine_policy.py:75`). The engine's request-intent formula does
> not use the retrieved memory drive (`degenbrain/circuits/engine.py:303-310`: attention, threat and risk veto only). Actual specialist purchase is also
> conditioned on stage 1 not entering (`cb1/engine_policy.py:87`), so memory can indirectly suppress purchase through
> the action decision.

The Founder's scope limitation (POSTMORTEM.md:8-14) stands in substance. The circuit is price-, remaining-budget- and
availability-blind, has a static consulted specialist set per genome, and does not use memory in its request formula.
Interface causation remains untested.

## E5. README status
README.md:1-34 described the pre-registration state (rev6, "no seal, no sealed opening", 56 tests). It is superseded
by the status block prepended to README.md on this branch. The original text is retained below that block as
historical.

## E6. Statistical reproducibility from the record
* The committed `results/` bundle holds confirm-stage aggregates only. **This errata adds the existing registered
  FINAL checkpoint** `evidence/confirm_final_tables.json` (provenance in `evidence/PROVENANCE.md`):
  - sha256 742fbc2e48c0d9c28d935e78ab92d6ddbe9b1264a3029f724f80a8ac16a306e0;
  - written 28 Nov 04:24:10 by the registered confirm stage (`acra.py:602-603`), attempt ab922d5b…, label REGISTERED;
  - 101 policy tables and 11 reference tables, 200 per-key values each;
  - no episode keys or salt material.

  With it, FINAL-panel statistics (H1, H2, H3, H3b, THROUGHPUT, H6, L-tests) can in principle be regenerated by pure
  computation. **That has not been done.**
* **ABL per-episode tables were never persisted** (`acra.py:685-724`). H4 and mechanism-group intervals cannot be
  regenerated from the record.
* Independent review verified aggregate arithmetic, decision rules and transcription, not full statistical
  recomputation.
