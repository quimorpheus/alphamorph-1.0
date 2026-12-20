# AlphaMorph 2.0 alpha.5 — architecture preview

**A two-generation research lineage: what was passed on, whether it was used, and what actually changed the descendant's behaviour.**

AlphaMorph Research · Architecture preview of a private milestone · Documents and aggregate evidence only · **No software release**

Published December 20, 2026. Text, aggregate trace and diagram: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research. Consistency checker: Apache License 2.0.

| | |
|---|---|
| What this is | A description of the AlphaMorph 2.0 research architecture at its private alpha.5 milestone, an aggregate generation-by-generation trace of its first real two-generation run, a capability table stating the basis of each row, and a consistency checker for the trace. |
| What this is not | Not a code release (the AlphaMorph 2.0 source is private and nothing here runs it), not a deployment or a running system, not a numbered Research Release, and not evidence that inheritance improved anything. The only runnable file is `check_trace.py`, a consistency checker for the aggregate trace: it reads `TRACE.json` only and does not execute AlphaMorph or reproduce the experiment. |
| Identity | The private alpha.5 milestone. Private repository identifiers are not published; the mapping is kept in the private release record. |
| Headline | After calibration, freeze and family creation, one runner invocation ran the whole two-generation lifecycle. Generation 2 started from generation 1's final state, and inherited state was consumed by one proposal and one search run. At this seed the inherited position in the proposer's random-draw sequence was sufficient for the one changed decision; generation 1's reward feedback was unnecessary for it. Both proposed changes failed the protected gate. Benefit was not measured. |

## 1. What the system did

On OEIS development tasks (integer-sequence program search), after calibration, freeze and family creation, one runner invocation completed six lifecycle steps, using under six CPU-minutes in total:

1. **Generation 1** started fresh, ran one improvement cycle and **acquired one program** from its own search (solves on the work block only; gate and hold-out solves are never acquired).
2. Its proposer suggested a change to the discovery mechanism (strategy F, a content filter on the search prior). The candidate solved exactly what the incumbent solved on both gate blocks (net 0 and 0) and so failed the gate's behavioural thresholds (at least +1 net per block and +3 in total). **Rejected.**
3. **Generation 2 started from generation 1's final state.** Three mechanism records were byte-identical to generation 1's copies; separately, the inherited knowledge equalled generation 1's final knowledge and matched the configured digest, and its provenance was re-verified against generation 1's run record. The two generations shared no tasks.
4. Generation 2 **acquired four more programs** (five retained), and its proposer suggested a different change (strategy R, which refits the search prior from stored programs). The **inherited program entered that candidate's search prior**. Whether it contributed to any particular solve is not identifiable.
5. On the gate the candidate solved two more tasks than the incumbent on one block and the same number on the other (+2 and 0, total +2). It failed the behavioural thresholds. **Rejected.**
6. Nothing was adopted in either generation, so the post-adoption monitor never opened and no rollback occurred.

Full aggregate numbers: [TRACE.md](TRACE.md) and [TRACE.json](TRACE.json).

## 2. What changed the descendant's choice?

The generation 2 proposal was re-derived from the recorded inputs with the proposer's policy code, varying only what was inherited:

| Variant (generation 2, same incumbent) | Draw index | Proposal | Inherited program in candidate prior |
|---|---:|---|---|
| Recorded: inherited proposer, inherited program present | 2 | R | yes |
| Fresh proposer, inherited program present | 1 | F | no |
| Inherited proposer, inherited program removed | 2 | R | no |
| No inheritance at all | 1 | F | no |
| Inherited selector, fresh bookkeeping (synthetic) | 2 | R | yes |
| Fresh selector, inherited bookkeeping (synthetic) | 1 | F | no |

The proposer is a Thompson-sampling selector whose random draws are keyed by a position counter, so inheriting its state also inherits that position. In these rows the selected strategy follows the selector, not the inherited program or the bookkeeping. The rows alone do not separate the draw position from the selector's updated beliefs. Two further synthetic probes by the verification session (a separate session that audited the records without re-running the search; see [PROVENANCE.md](PROVENANCE.md)) did: generation 1's selector replayed without its reward update still leads generation 2 to R, and the updated beliefs with the position reset lead to F. **At this seed the advanced draw index sufficed for the switch, and generation 1's reward feedback was unnecessary for this choice.** The F alternative was never run in generation 2 and no matched sibling lineage was run, so whether either choice was better is unknown.

## 3. Why publish this

AlphaMorph 2.0 is the private successor architecture to the public AlphaMorph 1.0 research release: research mechanisms recorded as content-addressed records that can be evaluated, adopted or rejected, inherited and replayed. Before testing whether a lineage improves, three separate questions need checkable answers:

- **Does state cross the generation boundary exactly?** Here: yes, by content hash and provenance re-verification, along one unbroken chain of six lifecycle steps.
- **Is inherited state consumed by a decision?** Here: yes, by one proposal and one search run's prior.
- **When behaviour changes, what caused it?** Here: re-deriving the decision attributes the change to the inherited draw position; the ancestor's feedback was not needed.

The run also shows the evaluation boundary operating: a candidate that gained on development data was rejected under thresholds fixed before the run.

## 4. Architecture at alpha.5

![Architecture](ARCHITECTURE.svg)

| Component | Role | Status at alpha.5 |
|---|---|---|
| Content-addressed mechanism records | Every discovery mechanism and proposer is a hashed record with a pinned implementation | Exercised |
| Knowledge store | Programs acquired from search, each with provenance | Exercised |
| Proposer (composition policy) | Thompson-sampling selection among a fixed menu of mechanism changes, with an archive of evaluated modifications | Exercised; proposer self-modification not exercised |
| Discovery executor | Budgeted program search on integer-sequence tasks; the search prior can be refit from stored programs | Exercised |
| Protected gate | Equal-evaluation comparison on two gate blocks. Necessary behavioural thresholds: ≥ +1 net per block and ≥ +3 net in total; validity and cost-matched clauses also apply | Exercised (two rejections) |
| Lineage ledger | Hash-chained, crash-safe lifecycle steps; CPU accounting per step | Exercised |
| Generation link | Starts generation g+1 from g's final records and verified knowledge | Exercised once |
| Task hygiene | A generation's tasks and hold-outs never enter the next generation's pools | Exercised (zero overlap) |
| Post-adoption monitor and rollback | Detects harm after an adoption and rolls back | **Fixture only** (a planted harmful successor was rolled back) |
| Crash recovery across the generation boundary | Resume equals an uncrashed run | **Fixture only** |

Earlier private milestones, for continuity (none was released): alpha.1, a cumulative-discovery prototype with content-addressed records and a protected gate; alpha.2, typed record versions, an equal-evaluation gate and inheritable proposers; alpha.3, a gate calibrated against measured noise and the composition-policy proposer; alpha.4, compositional discovery integrated as an experimental mechanism (the compositional discovery result itself was published in the research note "From Discovery to Capability"). Alpha.5 is the first milestone in which a lineage crossed a generation boundary on real data.

## 5. What was checked

See [CAPABILITIES.md](CAPABILITIES.md). A separate verification session audited the run's records without re-running the search, re-ran the gate decisions from the recorded results and regenerated the analysis record identically; it confirmed the claims with four minor wording corrections and no open material finding. A reproducibility qualification rebuilt the private milestone in an isolated workspace and replayed one archived search run with identical solves up to the smaller evaluation count, with disclosed gaps. The published trace passes every implemented check of [check_trace.py](check_trace.py). None of this is external peer review or independent replication; details are in [PROVENANCE.md](PROVENANCE.md).

## 6. Limitations

- **One family, one seed, one cycle per generation.** All decisions are exploratory.
- **Benefit was not measured.** No knowledge-off or fresh-proposer sibling was run, and the two generations searched disjoint task sets; their solve counts are not a before/after comparison.
- **One behavioural effect**, on one decision, for which the inherited draw position sufficed at this seed.
- **Zero adoptions.** Monitoring, rollback and crash recovery are verified on fixtures only. The monitor's false-rollback bound is uncalibrated for nearly equal mechanisms.
- **Measurement scale.** Solves were scored within a fixed evaluation cutoff on scoped task sets (runs stop on a CPU budget and may evaluate further), while the gate's noise calibration was made at a larger evaluation budget on full task sets; efficiency was not claimed.
- **Per-solve reuse is not identifiable**: stored programs enter search only as weighted prior entries.
- **The gate has no separate retention check.** It nets gains against losses on its own blocks and keeps no set of previously solved anchor tasks, so it could in principle admit a candidate that wins new tasks while breaking old ones.
- **Random-draw position is inherited with proposer state**, so an inherited behaviour change can come from the draw position rather than from anything learned.
- The design size (2×1) was chosen from a calibration run on tasks used in an earlier study; that run fixed resource use only.
- Scoped task input is an in-process guard, not a sandbox.
- A follow-up calibration study of inherited state (15 proposals, no adoptions) stopped before its confirmation phase, and diagnostics of this search-prior route found effects near the measurement floor. No further investment in this route is planned; the lifecycle and evidence infrastructure is kept.
- **Not shown**: cumulative improvement across generations, an improved improvement mechanism, or recursive self-improvement.

## 7. Availability and checking

| Item | Status |
|---|---|
| AlphaMorph 2.0 source | Private. Not part of this preview. |
| Run records, programs, task identities | Private. Task identities and per-program attributes are withheld to reduce the risk of narrowing task pools reserved for future evaluation. This preview also omits task and block sizes, absolute solve counts, exact CPU usage, evaluation cutoffs, internal strategy and gate names, and the dates of the private run, for the same reason. F and R, B1 and B2, S1–S6, P0–P2 and K1–K5 are labels local to this preview. |
| This preview | Documents, [TRACE.json](TRACE.json), [ARCHITECTURE.svg](ARCHITECTURE.svg), [check_trace.py](check_trace.py) |
| What you can check | `python3 -B check_trace.py TRACE.json` (standard library, Python ≥ 3.9), a consistency checker for the aggregate trace that does not execute AlphaMorph: lifecycle order, generation linkage, knowledge bookkeeping, gate arithmetic and the declared counterfactual table. A pass means every implemented check passed; the checker's docstring lists what it does not check. |
| What you cannot check | The search, the transmission, the consumption or the causal attribution themselves: these rest on private records audited internally. See [EVIDENCE.md](EVIDENCE.md) and [REPRODUCIBILITY.md](REPRODUCIBILITY.md). |

## Files

`README.md` · `CAPABILITIES.md` · `TRACE.md` · `TRACE.json` · `ARCHITECTURE.svg` · `check_trace.py` · `EVIDENCE.md` · `REPRODUCIBILITY.md` · `PROVENANCE.md` · `LICENSE-APACHE-2.0.txt` · `SHA256SUMS`

Text, trace and diagram: CC BY 4.0, AlphaMorph Research. `check_trace.py`: Apache License 2.0 ([LICENSE-APACHE-2.0.txt](LICENSE-APACHE-2.0.txt)). Third-party components used by the private run are listed, not redistributed, in [PROVENANCE.md](PROVENANCE.md).
