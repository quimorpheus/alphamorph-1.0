# Generation-by-generation trace (aggregate)

Source: [TRACE.json](TRACE.json) (format v3c). Every number below is in that file. [check_trace.py](check_trace.py) checks the relationships it lists (lifecycle order, linkage, knowledge bookkeeping, gate arithmetic, counterfactual structure); it does not check sign-test p-values or record identity. Labels S1–S6 (lifecycle steps), P0–P2 (proposer states), K1–K5 (acquired programs, in order of acquisition), F and R (strategies) and B1 and B2 (gate blocks) exist only in this preview. Withheld: private identifiers, task identities, program contents, per-program attributes, timestamps, and task and block sizes, absolute solve counts, exact CPU usage, evaluation cutoffs, internal strategy and gate names, and dates of the private run.

## Family

| | |
|---|---|
| Design | 2 generations × 1 improvement cycle, fixed before the family was created |
| Proposer | Thompson-sampling composition-policy selector (acquired-proposer condition) |
| Gate | protected gate, equal-evaluation comparison on two gate blocks |
| Search budget | 50 CPU-seconds per search run (runs stop on this budget); solves are counted within a fixed evaluation cutoff |
| Execution | after calibration, freeze and family creation: 1 runner invocation, 6 hash-chained lifecycle steps (S1 → S6), provenance chain intact |
| Tasks | disjoint task sets in the two generations (**0 shared**) |
| Family CPU | under 6 CPU-minutes in total |

## Lifecycle

| Step | Generation | Kind |
|---|---:|---|
| S1 | 1 | initialise (fresh) |
| S2 | 1 | improvement cycle |
| S3 | 1 | final check |
| S4 | 2 | initialise from generation 1's final state |
| S5 | 2 | improvement cycle |
| S6 | 2 | final check |

## Generation 1

| | |
|---|---|
| Proposer at start | P0, fresh (draw index used: 1) |
| Knowledge | inherited 0 · acquired 1 (K1) · retained 1 (K1) |
| Search priors in the cycle runs (work block + two gate blocks) | incumbent: 0 stored programs; candidate: 1 stored program |
| Proposal | F (content filter on the search prior) |
| Gate block B1 | gained 0, lost 0, **net 0** |
| Gate block B2 | gained 0, lost 0, **net 0** |
| Total net; sign test | 0; p = 1.0 |
| Failing behavioural thresholds | B1 net 0 < 1; B2 net 0 < 1; total net 0 < 3 |
| Decision | **reject** (nothing adopted; no monitor look; no rollback) |
| Final check (hold-out) | final ACTIVE versus initial ACTIVE (the same record, because nothing was adopted): equal, net 0 |
| Proposer at end | P1 (updated with its reward, whose net component is the gate's net 0) |

## Generation 2

| | |
|---|---|
| Proposer at start | **P1, inherited** from generation 1 (draw index used: 2) |
| Knowledge | **inherited 1 (K1)** · acquired 4 (K2–K5) · retained 5 (K1–K5) |
| Search priors in the cycle runs (work block + two gate blocks) | incumbent: 0 stored programs; candidate: 5 stored programs, **including the inherited K1** |
| Proposal | R (refit the search prior from stored programs) |
| Gate block B1 | gained 2, lost 0, **net +2** |
| Gate block B2 | gained 0, lost 0, **net 0** |
| Total net; sign test | +2; p = 0.25 |
| Failing behavioural thresholds | B2 net 0 < 1; total net 2 < 3 |
| Decision | **reject** (nothing adopted; no monitor look; no rollback) |
| Final check (hold-out) | final ACTIVE versus initial ACTIVE (the same record, because nothing was adopted): equal, net 0 |
| Proposer at end | P2 (updated with its reward, whose net component is the gate's net +2) |

The gate compares candidate and incumbent only on the two gate blocks; its behavioural thresholds (≥ +1 net per block, ≥ +3 total) are necessary conditions, and validity and cost-matched clauses also apply (the cost clause was not reached).

## Transmission (generation 1 → generation 2)

- Three mechanism records (proposer, discovery mechanism, parent) were byte-identical to generation 1's copies.
- Separately, the inherited knowledge equalled generation 1's final knowledge and matched the configured digest; its provenance was re-verified against generation 1's run record.
- Generation 2's initial state was generation 1's final ACTIVE state.

## Counterfactual re-derivation of generation 2's proposal

| Variant | Selector | Bookkeeping | Inherited program available | Draw index | `last` context | Proposal | Programs in candidate prior | Inherited program in prior |
|---|---|---|---|---:|---:|---|---:|---|
| a — recorded | inherited | inherited | yes | 2 | −1 | R | 5 | yes |
| b — fresh proposer | fresh | fresh | yes | 1 | 0 | F | 3 | no |
| c — inherited program removed | inherited | inherited | no | 2 | −1 | R | 4 | no |
| d — no inheritance | fresh | fresh | no | 1 | 0 | F | 2 | no |
| e1 — synthetic | inherited | fresh | yes | 2 | 0 | R | 5 | yes |
| e2 — synthetic | fresh | inherited | yes | 1 | −1 | F | 3 | no |

In the reported rows the selected strategy follows the selector (and its draw index), not the inherited program or the `last` context; removing the inherited program changes the refit prior from five programs to four (variant c), not the strategy. These rows do not by themselves separate the draw index from the selector's updated beliefs; separate synthetic probes by the verification session (a separate session that audited the records without re-running the search) showed the advanced draw index sufficed at this seed and generation 1's reward feedback was unnecessary for this choice. The F alternative was not run in generation 2.

## Not in this trace

Benefit of inheritance (no knowledge-off or fresh-proposer sibling), per-solve use of any stored program, any adoption, monitoring or rollback on real data, and any comparison across generations (different, disjoint task sets).
