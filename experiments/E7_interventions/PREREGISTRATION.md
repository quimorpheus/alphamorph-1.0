# E7 (engine-driven): pre-registration

Status: written and committed BEFORE the experiment below was run at any scale. This file is the registered protocol.
Any later change is appended to section 12 as a dated deviation; the registered text above section 12 is not edited.
The results file cites the git commit that added this file and the git blob sha of the registered text.

Synthetic data only (label `SYNTHETIC_TEST`). Nothing in this experiment is evidence about profitability, real markets,
or whether any mechanism is beneficial.

## 1. Question

For single decisions of the shadow circuit layer, made inside the AUTHENTIC exported engine (`degenbrain/brain.py`
`Engine`, null model port `inference=None`, shadow circuits on), how often does changing exactly one internal mechanism
for exactly one observation change the decision's outcome class, per mechanism and per baseline outcome stratum?

## 2. What was known before registration (disclosed)

* The R3 part B pilot (`run_e7.py`, fixture host, 6 rule-picked decisions of one world, 13 interventions;
  `docs/INTERVENTIONS.md` section 4). It informed the intervention list.
* Development runs of the engine harness on small worlds (planted seed 1, 60 tokens; planted seed 3, 160 tokens; one
  or two decisions per stratum) to check that it works and to time it. Their flip counts were seen for those few
  decisions only.
* Baseline stratum sizes of the engine-driven circuit decisions for the planted and null worlds, seeds 1 and 2
  (160 tokens) and planted seed 3: `INHIBITED/acc_conflict` and `INHIBITED/risk_veto` were empty in all of them;
  `INHIBITED/threat_veto` was empty in the null worlds. With the null model port the engine records no specialist
  votes, so every circuit decision is sensory-only and a risk veto cannot occur. These strata are kept in the protocol
  and reported as empty if they are empty.

## 3. Design

* **Engine and driver.** `degenbrain/braincore/engine_intervene.py` (committed right after this file), driving
  `brain.Engine` through `braincore/engine_run.py` with configuration `fast` (FAST tournament overrides, in-memory
  store, `DEGEN_CIRCUITS=shadow` with the fast research-generation settings, mode `synthetic`) and its fixed control
  schedule (entries blocked/allowed, clean evaluation epoch at n//3, paper simulator v2 epoch at n//2, kill/resume at
  2n//3). Engine configuration seed: the default (1337) for every run.
* **Worlds.** `braincore.feed.make_world(world, seed, n_tokens=160, fee_bps=25, tax_bps=0)` for world in
  {`planted`, `null`}: exactly the E6 world parameters. The null world (no planted structure) is the control for
  planted structure. The 2% fee arm of E6 is NOT run (runtime; it is not needed for any registered hypothesis).
* **Seeds.** World seeds 1-10 for each world (20 runs). Justification: a development timing on this machine gave about
  6-12 s for the baseline pass, 7-12 s for the forward pass and about 1.5 s per decision for all arms, so 20 runs with
  up to 20 decisions each take roughly 15-20 minutes serially, inside the ~30 minute budget, and 10 seed clusters per
  world allow a seed-cluster bootstrap.
* **Decision sampling.** For each (world, seed): the baseline pass records every circuit decision of the run with its
  R2 trace. Stratum = outcome class, with INHIBITED split by reason: `ACCEPTED`, `INHIBITED/threat_veto`,
  `INHIBITED/nogo`, `INHIBITED/acc_conflict`, `INHIBITED/risk_veto`, `REJECTED` (REJECTED pools no_plan,
  no_attention, off_regime and the execution reasons). Decisions of every candidate (frozen c0 and evolved) are
  eligible. Per stratum, `random.Random("E7:<world>:<seed>:<stratum>").sample` draws k = 5 decisions (all of them if
  fewer than 5) out of the stratum's decisions in chain order (the function `engine_intervene.sample`, key
  `E7:<world>:<seed>`). An empty stratum is recorded with size 0. Stratum sizes are reported for every run.
* **Interventions** (one per arm; each arm starts from a fresh deep copy of the same engine state just before the
  decision's observation; `engine_intervene.INTERVENTIONS`, in this order):
  1. `identity_repeat` (control): no change.
  2. `placebo_unread_genome_key` (control): genome key `r3_placebo_unread` := 1 for the target call (never read).
  3. `attention_route_all`: genome `top_k` := 5 (all channels routed).
  4. `attention_floor_off`: `evaluate(relax={'attention'})`.
  5. `memory_ablate`: memory retrieval with k = 0.
  6. `nogo_gate_off`: `evaluate(relax={'margin'})`.
  7. `nogo_bias_zero`: genome `nogo_bias_ppm` := 0.
  8. `threat_veto_off`: `evaluate(relax={'threat'})`.
  9. `amygdala_clamp_all`: every routed threat component := 0.
  10. `amygdala_clamp_top`: the largest routed threat component := 0.
  11. `acc_veto_off`: `evaluate(relax={'acc'})`.
  12. `acc_edges_zero`: learned weights acc->Go and acc->No-Go := 0.
  13. `go_pathway_x2`: learned excitatory weights into Go x2 (clipped).
  14. `plasticity_reset`: learned weights := the genome's initial weights.
  15. `selection_swap`: genome and weights of another circuit candidate (c0 <-> newest alive evolved).
  16. `circuit_risk_gate_off`: `circuits.runtime.risk_gate` returns no violations for the target call.
  17. `risk_gate_off`: `brain.risk_gate` returns no violations while observation k is processed (compositions).
  18. `region_gate_off`: `brain.region_ok` returns True while observation k is processed (compositions).
  19. `quality_force_quarantine`: the quality verdict returned to `Engine.process` is forced invalid.
  20. `selection_all_history`: `epoch.selection_epoch` returns None while observation k is processed.
  21. `elimination_rule_off`: `evolution.judge_elimination` with t_crit = +inf while observation k is processed.
  Arms 1-16 act only inside the target candidate's decision call; arms 17-21 act on the processing of the whole
  observation. The seam of each arm is documented in `engine_intervene.py` and `docs/INTERVENTIONS.md`.

## 4. Outcomes

* **Primary.** Verdict-flip proportion per (world, intervention, stratum): flip = the target decision's outcome class
  differs from the reference arm's, the classes being ACCEPTED, INHIBITED, REJECTED and ABSENT (the target decision is
  not made at all, e.g. the observation was quarantined). Direction of each flip: `to_ACCEPTED`, `to_REJECTED`, other
  (`to_INHIBITED`, `to_ABSENT`), reported separately.
* **Secondary.** (a) Distribution of the first divergent stage (engine stages quality, intake, exits, halts, entries,
  the circuit decision's R2 stages signals ... verdict, other circuit decisions, generation, ledger, state) over arms
  with any change, per (world, intervention, stratum). (b) Change of the Go/No-Go margin (intervened minus reference,
  ppm) where both are defined: median, minimum, maximum. (c) Reason changes within the same outcome class. (d) For the
  observation-scoped arms 17-21: proportion of arms whose engine step changed (quality, intake, exits, halts, entries
  or generation stage) and how often the seam was reached / effective. (e) Planted minus null difference of the flip
  proportion with a bootstrap CI, for every (intervention, stratum) present in both worlds (descriptive, no test).

## 5. Controls and validity checks (all must hold; failures are reported, not hidden)

* `identity_repeat`: zero changed fields in every decision (hence zero flips).
* `placebo_unread_genome_key`: zero flips, and zero changed fields, in every decision.
* Per decision: A1 the reference arm reproduces the baseline trace and the post-observation engine state hashes of the
  unmodified forward engine; A2 the source state is unchanged after all arms, and for the first decision of every run
  the arms re-run in reverse order give byte-identical results; A3 every arm leaves every stage before its seam's entry
  stage unchanged, target-scoped arms leave the other circuit decisions of the step unchanged, and the applied input
  change is exactly the declared one.
* The final engine state of the forward pass equals the baseline pass (same hashes).

## 6. Statistics

* Wilson 95% interval (z = 1.959963984540054) for every proportion.
* Seed-cluster bootstrap 95% interval: within a world, resample the 10 seeds with replacement (cluster = seed),
  pool the flips and decisions of the resampled seeds, 2,000 resamples, percentile interval (2.5%, 97.5%),
  `random.Random(20261119)` re-initialised for every cell; resamples with no decision in the cell are skipped and
  their number is reported.
* Registered one-sided hypotheses (exact McNemar test on decisions paired across the two arms, discordant pairs
  b = intervention flips & placebo does not, c = the reverse; p = P(Binom(b + c, 1/2) >= b); p = 1 when b + c = 0),
  Holm correction over the six, family-wise alpha 0.05:
  * H1 planted, INHIBITED/threat_veto: `threat_veto_off` flips more than the placebo.
  * H2 planted, INHIBITED/threat_veto: `amygdala_clamp_all` flips more than the placebo.
  * H3 planted, INHIBITED/nogo: `nogo_gate_off` flips more than the placebo.
  * H4 null, INHIBITED/nogo: `nogo_gate_off` flips more than the placebo.
  * H5 planted, INHIBITED/nogo: `memory_ablate` flips more than the placebo.
  * H6 planted, REJECTED: `attention_route_all` flips more than the placebo.
  The McNemar test treats decisions as independent; decisions are clustered by seed. The bootstrap intervals are the
  cluster-aware summary; the tests are reported with that caveat. No other test is run.

## 7. Reported regardless of outcome

Every (world, intervention, stratum) cell with n, flips, both intervals and the direction counts, including cells
with zero flips and empty strata; all six hypothesis results (raw and Holm-adjusted p); the control and validity-check
outcomes; stratum sizes per run; the interpreters and the run time; the commit of this file and of the code.

## 8. Files

`experiments/E7_interventions/run_e7_engine.py` (driver and statistics), results `expected_e7_engine.json` (compact:
per run, per decision, per arm: verdict, flip, direction, first divergent stage, changed stages, margin change, seam
counts, checks; plus the aggregate tables), a human-readable sample of complete traces `sample_e7_engine.txt`.
`reproduce.sh` re-runs one (world, seed) unit and compares it byte for byte with the stored unit; the full run is a
documented command and is run at least once on CPython 3.14 and once on CPython 3.9.

## 9. Interpretation limits (fixed in advance)

The interventions are single and local; effects on later observations are not propagated. Magnitudes (x2, clamp to
0, top_k 5, t_crit +inf) are illustrative. The engine runs synthetic worlds only, and its circuit decisions are
sensory-only (null model port). A flip proportion describes how often a mechanism is pivotal for decisions of a stratum
in these worlds; it is not an effect size of the mechanism on performance.

## 10. Analysis code freeze

The statistics above are implemented in `run_e7_engine.py` before the full run. If an implementation bug is found
after the run, the fix and its effect are reported as a deviation.

## 11. Stopping rule

One full run (20 units). It is not repeated with other seeds or settings to obtain a different result; reproductions
must give byte-identical files.

## 12. Deviations

(none at registration)
