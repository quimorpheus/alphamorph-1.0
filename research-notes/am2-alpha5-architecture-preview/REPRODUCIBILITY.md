# Reproducibility

## What a reader can reproduce from this preview

Only the internal consistency of the published aggregate trace. `check_trace.py` is a consistency checker: it reads `TRACE.json` and does not execute AlphaMorph, re-run any search or reproduce the experiment.

```sh
python3 -B check_trace.py TRACE.json
```

Expected: 39 `PASS` lines followed by `0 failed check(s)`; exit status 0. The checker uses the Python standard library only; it was run with Python 3.9.6 and 3.14.0 with identical results. Twenty deliberately corrupted copies of the trace (including a changed gate count, a broken step link, a wrong retained count, a flipped decision, a changed or deleted counterfactual row, a deleted field, a wrong `last` context, a wrong inherited label and a broken proposer link) each produced at least one failure. A pass means every implemented check passed; it does not check p-values or record identity, and it does not verify the search, the private records or any causal claim.

## What cannot be reproduced publicly

The AlphaMorph 2.0 source, the search configuration, the task pools and the run records are private. The search itself, the step-chain preimages and the correspondence between the private records and this trace cannot be checked from public material. This preview is therefore an **architecture preview**, not a reproducible research release.

## Private reproduction performed

A reproducibility qualification rebuilt the exact milestone tree in a disposable isolated workspace, with a private accounting ledger carrying only this milestone's allocations:

| Check | Result |
|---|---|
| Release identity and dependency pins | Verified: tag, commit and tree agree; identical source archive in origin and copy; protected file hashes equal the run's recorded configuration |
| Release suites | Lifecycle checks: 38 of 42 in one run, plus one passing on a retest with output placed as the release convention requires. Protected-gate checks: 20 of 20 |
| Fixture lineage end to end | 2 generations; 12 programs acquired and inherited with provenance; chain intact |
| Archived real search run (generation 1 incumbent) | Replayed with the release's replay command: the same solves with the same programs and evaluation indices up to the smaller of the two evaluation counts. The result files differ in bytes because the run stops on a CPU budget |
| Continuation of the historical lineage | Not supported in isolation (refused) |
| Side effects | No shared state changed; scratch workspace removed |

Disclosures: (1) an import allow-list check fails at the tag (suite defect, not fixed because the release must not change); (2) two checks require the historical shared ledger; (3) the isolated ledger was seeded with the archived accounting rows of the replayed run; (4) the runbook is not turnkey, and pinned inputs and dependencies are read from outside the isolated tree (read-only, verified unchanged). A separate review session confirmed the pass verdict.

## Shared-ledger compatibility

Alpha.5's accounting check accepts only its own allocation list. After a later migration of the shared ledger to a longer allocation list, alpha.5 **refuses** the migrated shared ledger and accepts a private one; historical continuation of the recorded lineage is unsupported. A future public code release would need a standalone ledger mode.
