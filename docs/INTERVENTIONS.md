# Counterfactual interventions on single decisions (Research Release 3)

**Question.** One circuit candidate made one decision on one synthetic observation. If exactly one internal mechanism
had been different, would the decision change? If so, which mechanism changes it, and where in the decision pipeline
does the change first appear?

**Tool.** `degenbrain/braincore/intervene.py` (library), `tools/intervene.py` (command line) and E7
(`experiments/E7_interventions/`). Synthetic data only. Standard library only, offline.

## 1. Procedure

1. **Baseline.** The world's observations are replayed through `FixtureStepper`, the per-observation form of the E6
   driver `braincore.fixture.run_fixture` (same statements, same order). The authentic `CircuitLayer` runs with the
   R2 `EvalRecorder`. Every decision record in the circuit hash chain gets its R2 trace and the index of the
   observation that produced it. On the E6 planted arm the stepper reproduces the E6 chain head `641e2a29167209ce...`.
2. **Snapshot.** The stepper is replayed from scratch up to, but not including, the decision's observation. It is then
   frozen with a deep copy; the in-memory circuit store is copied with sqlite's backup API. Each arm starts from a
   fresh copy of this one snapshot, so every arm sees the same engine state: candidates, learned weights, memory,
   books, activations and token state.
3. **Arms.** The observation is processed once per arm. The baseline arm is the identity intervention, and it must
   reproduce the recorded decision and its R2 trace exactly (otherwise `TraceMismatch`). Each other arm changes one
   mechanism. The change applies only inside the target candidate's decision call on that observation, through an
   instance-level wrapper of the snapshot's `CircuitLayer._decide`. Everything else in the step runs unchanged: other
   candidates, the ensemble replica, exits and learning. The test suite checks that the other decisions in the step
   are identical in every arm.
4. **Trace and diff.** The intervened decision is explained with the R2 trace code. `trace.explain` re-runs the pure
   `circuits.engine.evaluate` under the same intervention and must reproduce the decision record. The trace is then
   compared field by field with the baseline trace. Fields are grouped into stages in pipeline order: `signals`,
   `plan` (votes, sensory proposal, plan), `attention` (salience, routing, attention), `threat`, `memory`, `conflict`
   (ACC, cerebellum), `competition` (settle: Go/No-Go activations, edge inputs, margin), `gate` (the decision rule's
   reason), `regime`, `execution` and `verdict`. The output reports the verdict (ACCEPTED / INHIBITED / REJECTED,
   action, reason), whether it differs from baseline, the first stage whose values changed, and every changed field.

## 2. Interventions and their seams

No algorithm source is edited. The seams are:

* **Data:** the candidate's genome (thresholds, `top_k`, edges) and its learned weight dict, swapped in for one call.
* **The diagnostic `relax` argument** of `circuits.engine.evaluate`. The source documents it as used by
  `circuits.diagnose` "to measure which single stage binds. Never set in production."
* **The authentic memory retrieval** with `k=0`.
* **A wrapper around `circuits.engine.threat`** that post-processes its authentic output.

The `relax` arms and the threat clamp replace a module attribute for one decision call and restore it in a `finally`
block. This is the technique of the R2 `EvalRecorder`, and it is a scoped monkeypatch, not a parameter.

| name | mechanism | seam (real code names) |
|---|---|---|
| `attention_route_all` | attention / signal routing | `genome['top_k'] := 5`: `circuits.engine.route` passes every salient channel (thalamic top-k) |
| `attention_floor_off` | attention / signal routing | `evaluate(relax={'attention'})`: the `no_attention` gate (`req_floor_ppm`) is skipped |
| `memory_ablate` | memory retrieval (hippocampus) | `memory.Episodic.retrieve(..., k=0)` replaces the retrieval passed to `_decide` (no episodes, hippocampal drive 0) |
| `nogo_gate_off` | inhibition: Go/No-Go decision rule | `evaluate(relax={'margin'})`: the `nogo` gate (`go_margin_ppm`, `go_floor_ppm`) is skipped |
| `nogo_bias_zero` | inhibition: tonic No-Go drive | `genome['nogo_bias_ppm'] := 0` (external drive of `basal_ganglia_nogo` in `settle`) |
| `threat_veto_off` | inhibition: amygdala absolute veto | `evaluate(relax={'threat'})`: the `threat_veto` gate (`veto_ppm`) is skipped; threat still drives No-Go through its edges |
| `amygdala_clamp_all` | threat (amygdala) components | wrapper of `circuits.engine.threat`: every routed component := 0 |
| `amygdala_clamp_top` | threat (amygdala) components | wrapper of `circuits.engine.threat`: the largest routed component := 0, noisy-or recomputed with `circuits.engine._noisy_or` |
| `acc_veto_off` | conflict (ACC) | `evaluate(relax={'acc'})`: the `acc_conflict` gate (`acc_abstain_ppm`) is skipped |
| `acc_edges_zero` | conflict (ACC) | learned weights `acc>basal_ganglia_go`, `acc>basal_ganglia_nogo` := 0 (the conflict term no longer enters the competition) |
| `go_pathway_x2` | Go pathway weight | learned weights of the excitatory edges into `basal_ganglia_go` (prefrontal, hippocampus, thalamus) x2, clipped to `WMAX` |
| `plasticity_reset` | learning (dopamine RPE plasticity) | learned weights := the genome's initial weights (`circuits.model.weights_of`) |
| `selection_swap` | evolution / selection | genome and learned weights of another candidate at the snapshot: the frozen control `c0` for an evolved target, or the newest alive evolved candidate for a `c0` target. The memory, book and activation state stay the target's own. Not applicable when no evolved candidate is alive yet |

Mechanisms without a clean single seam (stated, not invented):

* **ACC conflict term.** The conflict activation is computed inside `evaluate` from the vote spread and memory
  polarity, and no parameter clamps it. The two ACC arms act on its gate and on its outgoing edges. Neither changes the
  activation itself.
* **Specialist votes.** The risk specialist's veto is an input (a recorded vote), not an internal mechanism.
  `relax={'votes'}` only affects the legacy v1 path. No arm here overrides a risk veto.
* **Cerebellum and dopamine.** Their drives come from the candidate's learned state (`friction_ppm`, `da_ppm`). They
  are not intervened on here.
* **The performance and research generations themselves** cannot be intervened on within one observation.
  `selection_swap` compares genomes and weights that already exist at the snapshot.

When a `relax` arm changes the verdict, the R2 "why" sentence can quote a threshold comparison that was skipped. The
tool appends a note saying so.

## 3. Usage

```
python tools/intervene.py --list
python tools/intervene.py --pick borderline_nogo                 # an E7 decision, all interventions
python tools/intervene.py --seq 831 -i threat_veto_off -i amygdala_clamp_top
python tools/intervene.py --seq 257 --json                        # full traces of every arm
python experiments/E7_interventions/run_e7.py --check             # about 4 s
```

`--seq` numbers are the chain sequence numbers that `tools/decision_trace.py` prints for the E6 planted arm.
`--world/--seed/--n-tokens/--fee-bps/--tax-bps` select another synthetic world.

## 4. E7 pilot results (fixture host; planted arm of E6: seed 1, 160 tokens, 5,773 observations, 4,494 decisions)

Six decisions were chosen by rules fixed before they were run (`experiments/E7_interventions/run_e7.py`, `PICKS`). The rules were applied
to the baseline traces in chain order. Every decision was run with all 13 interventions. `=` means the verdict did not
change. `n/a` means the intervention was not applicable.

| intervention | rug_threat_veto (seq 831, c0) | rug_risk_veto (seq 74, c0) | hot_accepted (seq 5, c0) | borderline_nogo (seq 257, c0) | acc_conflict (seq 52, c0) | evolved_accepted (seq 37, c1) |
|---|---|---|---|---|---|---|
| baseline | INHIBITED/threat_veto | INHIBITED/risk_veto | ACCEPTED/sensory_only | INHIBITED/nogo | INHIBITED/acc_conflict | ACCEPTED/sensory_only |
| `attention_route_all` | = | = | = | = | = | = |
| `attention_floor_off` | = | = | = | = | = | = |
| `memory_ablate` | = | = | = | ACCEPTED | = | = |
| `nogo_gate_off` | = | = | = | ACCEPTED | = | = |
| `nogo_bias_zero` | = | = | = | ACCEPTED | = | = |
| `threat_veto_off` | REJECTED/no_plan | = | = | = | = | = |
| `amygdala_clamp_all` | REJECTED/no_plan | = | = | ACCEPTED | = | = |
| `amygdala_clamp_top` | REJECTED/no_plan | = | = | ACCEPTED | = | = |
| `acc_veto_off` | = | = | = | = | REJECTED/no_plan | = |
| `acc_edges_zero` | = | = | = | ACCEPTED | = | = |
| `go_pathway_x2` | = | = | = | ACCEPTED | = | = |
| `plasticity_reset` | = | = | = | ACCEPTED | = | = |
| `selection_swap` | = | = | n/a | = | = | = |

Verdicts that changed, per decision: rug_threat_veto 3, rug_risk_veto 0, hot_accepted 0, borderline_nogo 8, acc_conflict 1, evolved_accepted 0.

Reading (descriptive, about these six decisions only):

* **Rug, threat veto.** Removing the veto or silencing the amygdala does not make the circuit enter. The decision falls
  through to `no_plan`: the sensory plan, 420,600 ppm, is below its 450,000 threshold. The inhibition was sufficient,
  but it was not necessary for abstaining.
* **Rug, risk veto.** No mechanism changes it. The veto comes from the risk specialist's vote, an input that no arm
  overrides.
* **Hot, accepted (c0, and evolved c1).** No single mechanism changes the entry.
* **Borderline No-Go.** The margin was 37,353 ppm against a required 40,000 ppm. Eight of the 13 single changes flip
  it to ACCEPTED: the memory ablation (a negative memory had inhibited Go), the No-Go gate, the tonic No-Go bias, both
  amygdala clamps, the ACC edges, the Go weights and the plasticity reset. Attention, the three absolute vetoes and the
  candidate swap leave it unchanged. The first changed stage differs by mechanism (memory, threat, competition or gate).
  This is what a borderline decision should show: many mechanisms are each pivotal.
* **ACC conflict.** Only removing the ACC gate changes it, and then only to `no_plan`. Zeroing the ACC's edges into the
  competition does not, because the veto reads the ACC activation itself.

None of this is evidence about profitability, real markets, or whether any mechanism is beneficial.
`expected_e7.json` stores every arm's applied change, verdict and changed fields.
`sample_interventions.txt` stores the text rendering.

## 5. Limitations

1. One synthetic world, one seed, six decisions. The picks are rule-based, not representative samples, and the
   counts in the table are not rates.
2. The interventions are single and local. Each changes one mechanism for one decision call. Effects on later
   decisions (learning, memory, evolution) are deliberately not propagated.
3. `relax` and the threat clamp are scoped replacements of module functions (see section 2). The other arms change
   data only.
4. The decision path of this pilot is the E6 fixture driver. Its specialist votes are deterministic stand-ins. The
   exported engine (`brain.Engine`) drives the circuits only on the sensory path when no hosted model is attached.
   Sections 6-9 add an engine-driven mode and the pre-registered E7 that uses it.
5. The magnitudes (2x Go weights, clamp to 0, `top_k` 5) are illustrative choices, not calibrated.


## 6. Engine-driven interventions (R3 items A-C)

`degenbrain/braincore/engine_intervene.py` drives the AUTHENTIC exported engine instead of the fixture host:
`brain.Engine(cfg, risk, store, mode, inference=None)` (null model port) with its shadow circuit layer
(`DEGEN_CIRCUITS=shadow`), through `braincore/engine_run.py` with configuration `fast` and its fixed control schedule
(entries blocked/allowed, clean evaluation epoch at n//3, paper simulator v2 epoch at n//2, kill/resume at 2n//3).

1. **Baseline pass.** The engine runs over the whole observation list with the R2 `EvalRecorder`. Every circuit
   decision record gets its R2 trace and the index of the observation that produced it.
2. **Forward pass and snapshot.** A second engine runs to the decision's observation k (process plus the controls
   scheduled after every earlier observation). Its complete state is the source of every arm: engine, composition
   books, ledger, tournament, quality tracker, shadow circuit layer, and the in-memory sqlite store, copied with the
   backup API. Each arm processes observation k on its own deep copy.
3. **Arms.** The reference arm changes nothing. Each other arm changes one mechanism, either inside the target
   candidate's decision call only (scope `target`, an instance wrapper of the copy's `CircuitLayer._decide`) or while
   observation k is processed (scope `observation`).
4. **Engine step record.** Each arm records every stage of `Engine.process` in order: `quality` (validator verdict,
   enforcement, quarantine), `intake` (token state after the observation), `exits`, `halts` and `entries` (the ledger
   records the step appended), the target decision's R2 trace with its stages (`circuit:signals` ...
   `circuit:verdict`), the other circuit decisions of the step (`circuit_others`), `generation` (tournament records,
   circuit generations), `ledger` (head, length) and `state` (`hashes()`, ledger head, `lineage_hash()`, sha256 of
   the `state()` JSON, the run summary hash and a digest of the circuit layer). The arm's diff against the reference
   arm lists every changed field with its stage, and the first divergent stage. When the target decision is not made
   at all (the observation was quarantined), its verdict is `ABSENT`.

Usage: `python tools/intervene.py --engine --list`, `python tools/intervene.py --engine --stratum INHIBITED/nogo`,
`python tools/intervene.py --engine --seq N [-i NAME ...] [--json] [--full-traces]`.

### 6.1 Mechanisms and their code seams (engine mode)

No algorithm source is edited. "Entry" is the first stage the seam can reach; every earlier stage must stay unchanged.

| name | scope | entry | mechanism | seam (real code names) |
|---|---|---|---|---|
| `identity_repeat` | target | none | control | a second reference arm from a fresh copy; must equal the reference field for field |
| `placebo_unread_genome_key` | target | circuit:plan | control | genome key `r3_placebo_unread` := 1 (never read by `circuits.engine.evaluate` or the runtime) |
| `attention_route_all` | target | circuit:plan | attention / routing | genome `top_k` := 5 (`circuits.engine.route`) |
| `attention_floor_off` | target | circuit:plan | attention floor | `evaluate(relax={'attention'})` |
| `memory_ablate` | target | circuit:plan | memory retrieval | `memory.Episodic.retrieve(..., k=0)` |
| `nogo_gate_off` | target | circuit:plan | Go/No-Go decision rule | `evaluate(relax={'margin'})` |
| `nogo_bias_zero` | target | circuit:plan | tonic No-Go drive | genome `nogo_bias_ppm` := 0 |
| `threat_veto_off` | target | circuit:plan | amygdala absolute veto | `evaluate(relax={'threat'})` |
| `amygdala_clamp_all` / `_top` | target | circuit:plan | threat components | scoped wrapper of `circuits.engine.threat` |
| `acc_veto_off` | target | circuit:plan | ACC gate | `evaluate(relax={'acc'})` |
| `acc_edges_zero` | target | circuit:plan | ACC edges | learned weights `acc>basal_ganglia_go/nogo` := 0 |
| `go_pathway_x2` | target | circuit:plan | Go weights | learned excitatory weights into `basal_ganglia_go` x2 (clipped) |
| `plasticity_reset` | target | circuit:plan | learning | learned weights := `circuits.model.weights_of(genome)` |
| `selection_swap` | target | circuit:plan | circuit candidate selection | genome and weights of c0 / the newest alive evolved candidate |
| `circuit_risk_gate_off` | target | circuit:execution | paper risk gate (circuit execution) | `circuits.runtime.risk_gate` returns no violations for the target call |
| `risk_gate_off` | observation | entries | paper risk gate (compositions) | `brain.risk_gate` (called by `Engine._entries`, `_model_apply`) returns no violations |
| `region_gate_off` | observation | entries | signals: new-region entry filters | `brain.region_ok` returns True |
| `quality_force_quarantine` | observation | quality | data-quality validator verdict / quarantine | instance wrapper of the copy's `Engine.quality.observe`: the authentic `Tracker.observe` runs, the verdict returned to `Engine.process` is `quality.Verdict('intervention_forced_invalid')`; acts only where validator v1 is enforced |
| `selection_all_history` | observation | generation | epoch: clean-era selection rule | `epoch.selection_epoch` returns None (`Engine.sel_stats` uses all-history statistics) |
| `elimination_rule_off` | observation | generation | tournament elimination evidence rule | `evolution.judge_elimination` called with t_crit = +inf |

Scoped replacements of a module function (`relax`, the threat wrapper, the five `brain`/`runtime`/`epoch`/`evolution`
names) are restored in a `finally` block; a test checks that every name is the authentic function afterwards.
Mechanisms without a clean seam (not intervened on):

* ACC conflict activation (computed inside `evaluate`; only its gate and its outgoing edges have seams).
* Specialist votes and the risk veto: inputs, and absent with the null model port (every engine-driven circuit decision
  is sensory-only, so `INHIBITED/risk_veto` cannot occur).
* Cerebellum and dopamine drives (learned candidate state).
* The quality validator's enforcement switch: `quality.enforced` is shared by `Engine.process` and `epoch.is_clean`
  (clean accounting), so replacing it would change two mechanisms at once; only the verdict seam is used.
* The composition awareness/timing/risk filters: inline comparisons inside `Engine._entries`.
* Research and performance generations and tournament mutation act across observations; a single-observation arm can
  only change the generation that happens at observation k (`selection_all_history`, `elimination_rule_off`).
* `evidence_rule.py` (the R1 research evidence rule) is not called by `brain.Engine`.
* The hosted-model path is inert with the null model port.

### 6.2 Checks (tests/test_engine_interventions.py and every E7 decision)

* **A1** The reference arm reproduces the baseline R2 trace exactly and the post-observation state hashes of the
  unmodified forward engine (which processes observation k without any wrapper). `identity_repeat` equals the
  reference field for field. Negative control: a baseline trace with one changed field is refused (`Mismatch`).
* **A2** The source engine's state hashes are unchanged after all arms. The arms re-run in reverse order (and, in the
  test, in a shuffled order) give byte-identical results.
* **A3** Every arm leaves every stage before its entry stage unchanged; target-scoped arms leave the other circuit
  decisions of the step unchanged; the applied input change is exactly the declared one (for example only
  `genome.nogo_bias_ppm`, only the `acc>` weights).
* **A4** Every arm carries the complete engine step record, the full R2 trace of the target decision (rendered with
  the `tools/decision_trace.py` formatting), a stage-level diff and the first divergent stage.
* Known snapshot detail: the copied shadow layer's `emit` callback is a lambda that forwards to the ORIGINAL engine's
  `_event`, which does nothing because no emit callback is configured; it is shared, not copied.

## 7. Private vs public behavioural equivalence for interventions (R3 item B)

`experiments/E7_interventions/intervention_acceptance.py` runs the SAME harness file against a selected tree
(`--tree`, as in `engine_acceptance.py`; network disabled with its guard). Inputs: the exact E6 planted and null worlds
(seed 1, 160 tokens), one shared inputs file. For each, the tree's own baseline pass, one decision per non-empty
stratum (fixed sampling key `B:<input>`: 4 planted, 3 null decisions), the reference arm and all 21 interventions. The
output (verdicts, first divergent stages, changed stages and field counts, seam counts, A1-A3 checks, and a sha256 of
every arm's complete record including its full step and trace) was byte-identical for the offline read-only extraction
of the private release and for this tree on CPython 3.14.0 and 3.9.6: sha256 `4b16ab21daf9624fb29ffaf4e25a3c9939654bb453a8722f938b399a32829e90`, 0 network attempts
(`acceptance_interventions_private_vs_public.json`). The baseline engine acceptance (`engine_acceptance.py --check`)
still passes. `tests/test_engine_interventions.py` re-runs the public side for the null world.

## 8. Deterministic full-engine replay (R3 item C)

`degenbrain/braincore/engine_replay.py`, command line `tools/engine_replay.py record|replay`. A recording is the input
observation log (hash, length, per-observation hashes), the recorded control rows, the engine seed, the configuration
hash (configuration name, the tournament values, the environment the driver sets) and the code hash (sha256 over the
files of `brain.py` and its transitive in-package imports, found with `ast`, plus the `engine_run` driver), together
with per-observation fingerprints (ledger head and length, circuit chain head and length) and, every 500 observations
and at the end, `hashes()`, ledger head, `lineage_hash()`, sha256 of the `state()` JSON, the run summary hash and the
circuit-layer digest. A replay compares the header, then each observation and checkpoint, and reports the first
divergent observation and which hash diverged.

Tested (`tests/test_engine_interventions.py`, planted world, 40 tokens, 1,497 observations): identical replay (all 8
checkpoints, re-recording gives the same recording hash); tampered observation (input divergence at the tampered index,
state divergence at or after it, checkpoint divergence); changed engine seed (seed and configuration hash, then a state
divergence and lineage hash at the next checkpoint); changed configuration (configuration hash, tournament hash);
truncated log (`log_ends_early` at the cut, the prefix identical, the missing checkpoints listed); reordered log
(divergence at the first swapped index); a different recorded code hash (reported with the differing file, behaviour
identical); changed behaviour under the same code hash (a replaced `brain.risk_gate`: no header difference, first
state divergence in the ledger head).

Cross-engine: one recording made by this tree on the E6 planted world (5,773 observations, 12 checkpoints, recording
sha256 `91ccb4b55b074b78b3b87a8f6e76da86ef496b912a2e39c96c2521e4a26f0a84`) was replayed by the private Engine: behaviour identical at every observation and checkpoint,
final `state()` sha256 `1e59fe68829babb1f4ae53a55cb65c3433094b243161b9d889a8cd4986443c6d` on both trees; the only reported difference is the code hash (common
files that differ: `degenbrain/brain.py`, `degenbrain/store.py`, `degenbrain/circuits/store.py`; 1 file only in the
public closure, 30 only in the private one), as expected for two different source trees.

## 9. E7, pre-registered engine-driven experiment (R3 item D)

Protocol: `experiments/E7_interventions/PREREGISTRATION.md`, committed on its own (commit `16c71dd`) before the run;
the results file cites that commit and the registered text's git blob (`072db3c8...`). Driver and statistics:
`experiments/E7_interventions/run_e7_engine.py`. Results: `expected_e7_engine.json` (per run, per decision, per arm),
`sample_e7_engine.txt` (complete traces of the first sampled decision per stratum, planted and null seed 1). Worlds
planted and null (E6 parameters), seeds 1-10, k = 5 decisions per stratum per run, 21 arms per decision. Flip = the
outcome class (ACCEPTED, INHIBITED, REJECTED, ABSENT) differs from the reference arm. Intervals: Wilson 95% and a 95%
seed-cluster bootstrap (2,000 resamples, seed 20261119). No deviation from the protocol. Reproduction: the stored
files were written by a CPython 3.14.0 run (587 s, 3 workers); a second full run on CPython 3.14.0 (784 s) and one on
CPython 3.9.6 (2,244 s, on a loaded machine) reproduced `expected_e7_engine.json` (sha256 `f1498e63a38cfc88...`) and
`sample_e7_engine.txt` (sha256 `e25806c85c607a0c...`) byte for byte. `reproduce.sh` re-checks the unit planted:1.

20 runs (2 worlds x 10 seeds), 350 decisions, 7350 arms. Baseline stratum sizes summed over seeds, planted: ACCEPTED 911 (sampled 50), INHIBITED/threat_veto 412 (sampled 50), INHIBITED/nogo 6,424 (sampled 50), INHIBITED/acc_conflict 0 (sampled 0), INHIBITED/risk_veto 0 (sampled 0), REJECTED 18,373 (sampled 50); null: ACCEPTED 662 (sampled 50), INHIBITED/threat_veto 0 (sampled 0), INHIBITED/nogo 3,645 (sampled 50), INHIBITED/acc_conflict 0 (sampled 0), INHIBITED/risk_veto 0 (sampled 0), REJECTED 22,152 (sampled 50). Validity: A1/A2/A3 failures 0/0/0; reverse-order re-runs 20, all identical; forward final state equal to the baseline pass in every run.

Controls: `identity_repeat` 0 flips and 0 arms with any changed field in 350 decisions; `placebo_unread_genome_key` 0 flips and 0 arms with any changed field.

**Primary outcome: cells with at least one flip** (n = sampled decisions of the stratum; directions: to ACCEPTED / to
REJECTED / other, where other is to INHIBITED or to ABSENT).

| world | intervention | stratum | flips / n | proportion | Wilson 95% | seed-bootstrap 95% | to ACCEPTED / to REJECTED / other |
|---|---|---|---|---|---|---|---|
| planted | `memory_ablate` | ACCEPTED | 1 / 50 | 0.02 | [0.004, 0.105] | [0.000, 0.060] | 0 / 0 / 1 |
| planted | `memory_ablate` | INHIBITED/nogo | 27 / 50 | 0.54 | [0.404, 0.670] | [0.340, 0.740] | 27 / 0 / 0 |
| planted | `nogo_gate_off` | INHIBITED/nogo | 50 / 50 | 1.00 | [0.929, 1.000] | [1.000, 1.000] | 50 / 0 / 0 |
| planted | `nogo_bias_zero` | INHIBITED/nogo | 35 / 50 | 0.70 | [0.562, 0.809] | [0.520, 0.860] | 35 / 0 / 0 |
| planted | `threat_veto_off` | INHIBITED/threat_veto | 30 / 50 | 0.60 | [0.462, 0.724] | [0.480, 0.700] | 0 / 30 / 0 |
| planted | `amygdala_clamp_all` | INHIBITED/threat_veto | 41 / 50 | 0.82 | [0.692, 0.902] | [0.720, 0.920] | 11 / 30 / 0 |
| planted | `amygdala_clamp_all` | INHIBITED/nogo | 15 / 50 | 0.30 | [0.191, 0.438] | [0.120, 0.520] | 15 / 0 / 0 |
| planted | `amygdala_clamp_top` | INHIBITED/threat_veto | 30 / 50 | 0.60 | [0.462, 0.724] | [0.480, 0.700] | 0 / 30 / 0 |
| planted | `amygdala_clamp_top` | INHIBITED/nogo | 13 / 50 | 0.26 | [0.159, 0.396] | [0.100, 0.460] | 13 / 0 / 0 |
| planted | `acc_edges_zero` | INHIBITED/nogo | 24 / 50 | 0.48 | [0.348, 0.615] | [0.260, 0.680] | 24 / 0 / 0 |
| planted | `go_pathway_x2` | INHIBITED/nogo | 35 / 50 | 0.70 | [0.562, 0.809] | [0.520, 0.860] | 35 / 0 / 0 |
| planted | `plasticity_reset` | INHIBITED/nogo | 20 / 50 | 0.40 | [0.276, 0.538] | [0.220, 0.580] | 20 / 0 / 0 |
| planted | `selection_swap` | ACCEPTED | 22 / 50 | 0.44 | [0.312, 0.577] | [0.280, 0.580] | 0 / 0 / 22 |
| planted | `selection_swap` | INHIBITED/threat_veto | 2 / 50 | 0.04 | [0.011, 0.135] | [0.000, 0.120] | 0 / 2 / 0 |
| planted | `selection_swap` | INHIBITED/nogo | 3 / 50 | 0.06 | [0.021, 0.162] | [0.000, 0.120] | 3 / 0 / 0 |
| planted | `quality_force_quarantine` | ACCEPTED | 36 / 50 | 0.72 | [0.583, 0.825] | [0.640, 0.840] | 0 / 0 / 36 |
| planted | `quality_force_quarantine` | INHIBITED/threat_veto | 44 / 50 | 0.88 | [0.762, 0.944] | [0.760, 1.000] | 0 / 0 / 44 |
| planted | `quality_force_quarantine` | INHIBITED/nogo | 35 / 50 | 0.70 | [0.562, 0.809] | [0.600, 0.820] | 0 / 0 / 35 |
| planted | `quality_force_quarantine` | REJECTED | 20 / 50 | 0.40 | [0.276, 0.538] | [0.280, 0.540] | 0 / 0 / 20 |
| null | `memory_ablate` | INHIBITED/nogo | 37 / 50 | 0.74 | [0.604, 0.841] | [0.640, 0.840] | 37 / 0 / 0 |
| null | `nogo_gate_off` | INHIBITED/nogo | 50 / 50 | 1.00 | [0.929, 1.000] | [1.000, 1.000] | 50 / 0 / 0 |
| null | `nogo_bias_zero` | INHIBITED/nogo | 40 / 50 | 0.80 | [0.670, 0.888] | [0.700, 0.900] | 40 / 0 / 0 |
| null | `amygdala_clamp_all` | INHIBITED/nogo | 12 / 50 | 0.24 | [0.143, 0.374] | [0.140, 0.360] | 12 / 0 / 0 |
| null | `amygdala_clamp_top` | INHIBITED/nogo | 11 / 50 | 0.22 | [0.128, 0.352] | [0.120, 0.340] | 11 / 0 / 0 |
| null | `acc_edges_zero` | INHIBITED/nogo | 33 / 50 | 0.66 | [0.522, 0.776] | [0.560, 0.760] | 33 / 0 / 0 |
| null | `go_pathway_x2` | INHIBITED/nogo | 42 / 50 | 0.84 | [0.715, 0.917] | [0.760, 0.920] | 42 / 0 / 0 |
| null | `plasticity_reset` | INHIBITED/nogo | 12 / 50 | 0.24 | [0.143, 0.374] | [0.140, 0.320] | 12 / 0 / 0 |
| null | `selection_swap` | ACCEPTED | 16 / 50 | 0.32 | [0.208, 0.458] | [0.180, 0.460] | 0 / 0 / 16 |
| null | `selection_swap` | INHIBITED/nogo | 6 / 50 | 0.12 | [0.056, 0.238] | [0.040, 0.200] | 3 / 3 / 0 |
| null | `selection_swap` | REJECTED | 1 / 50 | 0.02 | [0.004, 0.105] | [0.000, 0.060] | 0 / 0 / 1 |
| null | `quality_force_quarantine` | ACCEPTED | 34 / 50 | 0.68 | [0.542, 0.792] | [0.600, 0.760] | 0 / 0 / 34 |
| null | `quality_force_quarantine` | INHIBITED/nogo | 31 / 50 | 0.62 | [0.482, 0.741] | [0.500, 0.740] | 0 / 0 / 31 |
| null | `quality_force_quarantine` | REJECTED | 20 / 50 | 0.40 | [0.276, 0.538] | [0.280, 0.500] | 0 / 0 / 20 |

Every other non-empty cell has 0 flips of 50 (Wilson 95% upper bound 0.071). Interventions with 0 flips in every cell of both worlds: `attention_route_all`, `attention_floor_off`, `acc_veto_off`, `circuit_risk_gate_off`, `risk_gate_off`, `region_gate_off`, `selection_all_history`, `elimination_rule_off`.

**Registered hypotheses** (exact one-sided McNemar test against the placebo on the same decisions, Holm over six; the
test treats decisions as independent although they are clustered by seed):

| id | world | stratum | intervention vs placebo | pairs | b | c | p (one-sided) | p (Holm) | rejected at 0.05 |
|---|---|---|---|---|---|---|---|---|---|
| H1 | planted | INHIBITED/threat_veto | `threat_veto_off` | 50 | 30 | 0 | 9.31e-10 | 2.79e-09 | yes |
| H2 | planted | INHIBITED/threat_veto | `amygdala_clamp_all` | 50 | 41 | 0 | 4.55e-13 | 1.82e-12 | yes |
| H3 | planted | INHIBITED/nogo | `nogo_gate_off` | 50 | 50 | 0 | 8.88e-16 | 5.33e-15 | yes |
| H4 | null | INHIBITED/nogo | `nogo_gate_off` | 50 | 50 | 0 | 8.88e-16 | 5.33e-15 | yes |
| H5 | planted | INHIBITED/nogo | `memory_ablate` | 50 | 27 | 0 | 7.45e-09 | 1.49e-08 | yes |
| H6 | planted | REJECTED | `attention_route_all` | 50 | 0 | 0 | 1 | 1 | no |

**Observation-scoped (engine-level) arms**, summed over strata ("reached": the seam was called while observation k was
processed; "effective": the replacement differed from the authentic result; "engine step changed": the quality,
intake, exits, halts, entries or generation stage changed):

| world | intervention | decisions | seam reached | seam effective | engine step changed | circuit outcome flips |
|---|---|---|---|---|---|---|
| planted | `risk_gate_off` | 200 | 57 | 0 | 0 | 0 |
| planted | `region_gate_off` | 200 | 126 | 117 | 117 | 0 |
| planted | `quality_force_quarantine` | 200 | 200 | 135 | 200 | 135 |
| planted | `selection_all_history` | 200 | 16 | 11 | 11 | 0 |
| planted | `elimination_rule_off` | 200 | 16 | 0 | 15 | 0 |
| null | `risk_gate_off` | 150 | 57 | 0 | 0 | 0 |
| null | `region_gate_off` | 150 | 118 | 105 | 105 | 0 |
| null | `quality_force_quarantine` | 150 | 150 | 85 | 150 | 85 |
| null | `selection_all_history` | 150 | 19 | 15 | 15 | 0 |
| null | `elimination_rule_off` | 150 | 19 | 0 | 15 | 0 |

Reading (descriptive; synthetic worlds; how often a mechanism is pivotal, not how much it is worth):

* **No-Go inhibition is mostly marginal.** Removing the Go/No-Go gate flips every sampled No-Go-inhibited decision to
  ACCEPTED in both worlds, and several single changes upstream of the gate (memory ablation, zero tonic No-Go bias,
  doubled Go weights, zeroed ACC edges, weight reset) each flip a large share. Their first divergent stage is the
  mechanism's own stage (memory, threat or competition); the gate changes after it.
* **Threat vetoes are mostly overdetermined.** Removing the threat veto changes the outcome of 30 of 50 vetoed
  decisions, all to REJECTED (`no_plan`); the other 20 stay INHIBITED, now by the Go/No-Go rule. Silencing every
  amygdala component goes further (41 of 50; 11 to ACCEPTED), because threat also drives No-Go through its edges.
* **Accepted decisions are robust to single circuit changes** except the candidate swap (22 and 16 of 50 become
  INHIBITED) and one memory ablation in the planted world.
* **Attention, the ACC gate and the circuit risk gate never changed a sampled outcome.** The circuit risk gate was
  reached in every sampled ACCEPTED decision but never had a violation to remove.
* **Composition-level seams never reach the shadow circuits within the step.** `region_gate_off` changed the
  compositions' entries in 117 of 200 (planted) and 105 of 150 (null) steps and `risk_gate_off` was reached without a
  violation; neither changed a circuit outcome. `selection_all_history` and `elimination_rule_off` act only when a
  tournament generation happens at observation k; `elimination_rule_off` never prevented an elimination (effective 0);
  its changed generation records carry the substituted t_crit in the recorded evidence.
* **Quarantine removes the decision.** Forcing the validator verdict to invalid removes the target decision exactly
  where validator v1 is enforced (observations after the clean epoch at n//3); before it the verdict is shadow-only and
  nothing else changes.
* **Planted vs null.** No planted-minus-null difference has a bootstrap interval that excludes 0 (`planted_minus_null`
  in the results file). The null world has no threat-vetoed decisions at all (stratum size 0), which is itself the
  planted structure showing up in the baseline, not in the interventions.
* H6 (`attention_route_all` on REJECTED decisions) is a registered null: 0 flips.

## 10. Limitations of the engine mode and of E7

1. Synthetic worlds only; with the null model port every circuit decision is sensory-only, so two registered strata
   (`INHIBITED/acc_conflict`, `INHIBITED/risk_veto`) are empty and the vote-path mechanisms are not exercised.
2. Single observation, single mechanism: effects on later observations (learning, memory, evolution) are not
   propagated. The magnitudes are illustrative.
3. Ten seeds per world and 5 decisions per stratum and run; the bootstrap is over seeds, the McNemar tests ignore the
   clustering. One engine configuration (`fast`) and one engine seed.
4. The private-vs-public equivalence covers 7 decisions x 21 arms on two worlds and one replayed recording, with the
   model path disabled; it is not a proof for every input.
5. Scoped replacements of module functions are a monkeypatch technique; they are restored and tested, but they are
   not parameters of the engine.
