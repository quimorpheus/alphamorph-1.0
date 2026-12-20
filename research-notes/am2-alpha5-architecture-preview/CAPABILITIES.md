# Capability table — AlphaMorph 2.0 alpha.5

Each row states what was demonstrated, on what basis, and how it was checked. "Real" means the alpha.5 run on development tasks; "fixture" means a synthetic, planted check of the same code path.

**Checks referenced**

- **V-EXEC** — Execution verification of the real run by a separate verification session (see PROVENANCE.md): it audited the records without re-running the search, re-ran the gate decisions from the recorded results and regenerated the analysis record identically. Verdict **confirmed with disclosures**; no open material finding; four minor wording corrections made in the report.
- **V-REPRO** — Reproducibility qualification: the private milestone was rebuilt in an isolated workspace with a private accounting ledger; release suites were run; one archived search run was replayed. Verdict **pass with disclosures**, confirmed by a separate review session.
- **V-IMPL** — Six implementation review rounds by separate review sessions before the run. The first five found discrepancies, which were fixed and re-reviewed; the sixth accepted the implementation with one minor documentation finding.
- **TRACE** — `check_trace.py`, a consistency checker for the aggregate `TRACE.json` (it does not execute AlphaMorph): every implemented check passes. It checks the listed internal relationships only; p-values, cycle-run solve counts and record identity are not checked.

None of these is external peer review or an independent replication. Reviewer details are in [PROVENANCE.md](PROVENANCE.md).

| # | Capability | Result at alpha.5 | Basis | Checked by |
|---|---|---|---|---|
| 1 | Run two generations without manual steps | **Shown.** After calibration, freeze and family creation: one runner invocation, exit 0, six hash-chained steps, no recovery, no failure record | Real | V-EXEC; TRACE (step order) |
| 2 | Acquire knowledge from own search | **Shown.** Generation 1 acquired 1 program, generation 2 acquired 4 (work-block solves only) | Real | V-EXEC; TRACE (counts) |
| 3 | Retain knowledge to the end of a generation | **Shown.** Retained 1, then 5 = 1 inherited + 4 acquired | Real | V-EXEC; TRACE |
| 4 | Transmit state exactly | **Shown.** Three mechanism records byte-identical to generation 1's copies; separately, the inherited knowledge equalled generation 1's final knowledge, its digest matched the configuration, and its provenance was re-verified against generation 1's run record | Real | V-EXEC |
| 5 | Descendant consumes inherited state | **Shown, narrowly.** Inherited proposer state produced generation 2's proposal; the inherited program was an input to one receipted search run's prior. Per-solve use not identifiable | Real | V-EXEC; TRACE (prior counts) |
| 6 | Inherited state changes behaviour | **Shown for one decision** (R instead of F) | Real + re-derivation with the policy code | V-EXEC |
| 7 | The change reflects learning from the ancestor's outcome | **Not shown.** At this seed the advanced draw index sufficed; the ancestor's reward feedback was unnecessary for this choice | Synthetic probes | V-EXEC |
| 8 | Evaluate and reject candidate changes under a rule fixed in advance | **Shown.** Two candidates, two rejections (nets 0/0 and +2/0 against the necessary thresholds of ≥ +1 per block and ≥ +3 total) | Real | V-EXEC (decisions re-run); TRACE (arithmetic) |
| 9 | Keep evaluation outside candidate control | **Shown within scope.** Gate code pinned; protected file hashes unchanged at the execution commit | Real + suites | V-EXEC, V-REPRO |
| 10 | Task hygiene across generations | **Shown.** Zero task overlap between generations; the inherited program's own task is in no generation 2 pool | Real | V-EXEC |
| 11 | Detect harm after an adoption and roll back | **Fixture only.** A planted harmful successor was rolled back; not exercised on the real run (0 adoptions) | Fixture | V-IMPL, V-REPRO |
| 12 | Recover from a crash across the generation boundary | **Fixture only.** Crash-point resume equals an uncrashed run | Fixture | V-IMPL, V-REPRO |
| 13 | Replay one archived search | **Shown for one run.** The same solves with the same programs and evaluation indices up to the smaller evaluation count; the result files differ in bytes | Real (archival) | V-REPRO |
| 14 | Lifecycle accounting | **Shown.** CPU per step and per generation; family total under 6 CPU-minutes | Real | V-EXEC |
| 15 | Measured benefit of inheritance | **Not measured.** No knowledge-off or fresh sibling; the alternative candidate was not run | — | — |
| 16 | Improvement of the improvement mechanism; recursive self-improvement | **Not established.** No claim | — | — |

## Disclosed gaps from the reproducibility qualification

1. **Release suite at the tag:** 38 of 42 lifecycle checks passed in one run; one more passed on a retest with its output placed where the release convention requires. An import allow-list check fails at the tag (the list was not updated for later imports): a test-suite defect, not fixed because the tagged release must not change. Protected-gate checks: 20 of 20.
2. **Two checks depend on the historical shared accounting ledger** and cannot pass on an isolated private ledger by construction.
3. **Seeded accounting:** the isolated ledger was seeded with the archived accounting rows of the replayed run.
4. **Not turnkey:** the runbook has hard-coded locations and non-fatal checks; pinned inputs and dependencies are read from outside the isolated tree (read-only, verified unchanged).
5. **Shared-ledger compatibility:** the milestone refuses the later migrated shared ledger; historical continuation of the recorded lineage in isolation is not supported.
