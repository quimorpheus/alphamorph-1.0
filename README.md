# AlphaMorph

> **Latest numbered release: r12 — E15 On-Chain Computational Equivalence.** E15 reports exact Solidity/Python matches on 47,239 historical tested cases, not a proof over all inputs. Public checks cover executable-bytecode comparison, 17,670 synthetic decisions, and 400 memory queries. Private inputs to the historical replay and 60 retained read-only chain comparisons are withheld. Costs were estimated, not paid; no public contract was deployed. See [E15](experiments/E15_onchain_circuit_equivalence/README.md) and the [tagged archive](https://huggingface.co/datasets/alphamorph/alphamorph-research-r0/tree/r12/r12).
> This overview may receive documentation updates; check out the `r12` tag to verify the immutable r12 tree.

AlphaMorph is building an evolving artificial brain: a decision system assembled from brain-inspired circuits, whose wiring and parameters are encoded in a genome that bounded evolutionary search can change. This repository is AlphaMorph's open-source home. It contains the published circuit brain and its evolutionary machinery, the deterministic decision engine behind a null model port, and the controlled, reproducible studies of **AlphaMorph Research**, the project's scientific publication programme.

> **Research Release 11.2 (r11.2)** is a maintenance release on top of r11.1. It publishes the E14 files that the r11 distribution omitted (eight modules of E14's `eim` package, one test helper, and the earlier frozen rule documents `CHECKS.md` to `CHECKS-v4.1.md` with their hash declaration `CHECKS.sha256`, each byte-identical to the project's frozen E14 code and, except the test helper, to the hashes committed in the published run records) and adds a verification command, `experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py`, with a unit test. With it, every published label and run status of the registered run eim52-val-A and of the planted controls P1-P5 recomputes from the published raw evidence. Limits that remain (the withheld P6 raw files, the redacted rule document CHECKS-v5.2.md, the public-export check) are stated in [ERRATA-r11.2.md](experiments/E14_eim_behavioural_integrity/ERRATA-r11.2.md), which also explains why the E14 verification instructions of r11 failed (sixteen files were missing; the r11.1 erratum named five of them). r11.2 adds no experiment and changes no registered result, raw evidence or recorded label; the r11 and r11.1 texts are kept and are corrected only by added notes.

> **Research Release 11.1 (r11.1)** brings the published research release r11 (E14) and the maintenance releases r10.1 and r10.2 into one history as a single merge commit. It adds no experiment and changes no registered result. It updates this README and the release metadata, registers E14's local modules in the standard-library import check and adds an erratum to E14 ([PROVENANCE.md, Research Release 11.1](PROVENANCE.md#research-release-111-r111-merge-of-r11-and-r102)). At the time of r11.1, the newest experiment was E14.

**This release does not demonstrate profitable trading or any other real-market or trading performance, successful evolutionary learning on real-market data, or the project's full architecture.** The only market-related performance numbers it contains are stored benchmark results in which no strategy beat its reference after costs. E11 reports a synthetic held-out improvement, only under the scope stated in its headline (one author-designed synthetic task, human-written modules, a fixed external optimiser; CLAIMS.md C42).

**Contents:** [What AlphaMorph is building](#what-alphamorph-is-building) · [Architecture at a glance](#architecture-at-a-glance) · [Implemented brain mechanisms](#implemented-brain-mechanisms) · [What you can run today](#what-you-can-run-today) · [What is open source, and what is not](#what-is-open-source-and-what-is-not) · [AlphaMorph Research](#alphamorph-research-programme-and-published-findings) · [Reproduce, verify, cite](#reproduce-verify-cite)

## What AlphaMorph is building
The question behind AlphaMorph is whether an artificial system can improve its own decision architecture (which circuits it has, how they are connected, what they attend to and what they remember) through variation, selection and memory, while the rules that evaluate it and the limits that constrain it stay outside its reach. AlphaMorph's first target environment is on-chain token markets. In this repository the brain runs on synthetic observations only, with no network access, no credentials and no trading.

What this repository contains today:
- **A circuit brain.** Nine named circuits (thalamus, prefrontal, hippocampus, amygdala, basal-ganglia Go and No-Go, ACC, cerebellum, dopamine) exchange weighted excitatory and inhibitory signals and settle each decision deterministically, in integer arithmetic.
- **A genome.** Each brain is a validated, hashed genome: its connection graph (weight, sign and decay per edge, at most 24 edges), attention settings, decision thresholds, memory parameters, specialist allocation and market regime.
- **Memory and learning.** Episodic recall of similar past outcomes without look-ahead, and reward-prediction-error weight updates after closed paper outcomes.
- **Evolution and selection.** Seeded, bounded mutation, including topology edits; generations of candidate brains; promotion only through explicit statistical evidence rules against frozen baselines.
- **Instruments.** Decision traces, single-mechanism interventions, deterministic record-and-replay, and integrity tooling for ledgers and stored results.

What the studies found, including negative, incomplete and inconclusive results, is in [AlphaMorph Research](#alphamorph-research-programme-and-published-findings) below.

## Architecture at a glance
```
observation (synthetic in this repository)
  -> signals: flow, momentum, curve, provenance, sniper and whale share         degenbrain/signals.py
  -> thalamus: top-k salience routing of evidence channels (attention)          degenbrain/circuits/engine.py
  -> prefrontal: plan from the specialist votes blended with the sensory proposal
  -> hippocampus: recall of similar past outcomes, no look-ahead                degenbrain/circuits/memory.py
  -> amygdala: threat   ACC: conflict and uncertainty   cerebellum: execution friction
  -> basal ganglia: Go against No-Go with mutual inhibition, at most 4 settle iterations
  -> vetoes and thresholds -> decision (enter or abstain), hash-chained record and circuit messages
on each closed paper outcome: dopamine reward-prediction error updates weights; the episode enters memory
across generations: mutate genomes -> run candidates -> evidence-based promotion against frozen baselines
```

| Layer | Code | Introduced |
|---|---|---|
| Circuit brain core: genome model, integer engine, memory, learning, bounded evolution, shadow runtime | `degenbrain/circuits/` | r2 ([docs/BRAIN-CORE.md](docs/BRAIN-CORE.md)) |
| Selection and evaluation: evidence-based selection, minimum-evidence rule, walk-forward evaluation, ensemble voting | `degenbrain/selection.py`, `evidence_rule.py`, `research_eval.py`, `ensemble.py`, `evolution.py` | r2 |
| Deterministic decision engine behind a null model port (no hosted model is called) | `degenbrain/brain.py`, `degenbrain/modelport.py` | r3 ([docs/INTERVENTIONS.md](docs/INTERVENTIONS.md)) |
| Synthetic harness: feeds, host, traces, interventions, record and replay | `degenbrain/braincore/` | r2, r3 |
| Offline strategy lab with leakage guards and synthetic controls | `degenbrain/lab/` | r0 |
| Evaluation-integrity tooling: hash-chained ledger, observation validator, paper pricing | `degenbrain/store.py`, `quality.py`, `paper.py`, `tools/ledger/verify_ledger.py`, `tools/verify_release.py`, `tools/claim_check.py` | r0, r1 |
| Studies E0–E15, including architecture search (E11 `cf2/`) and on-chain computational equivalence (E15) | `experiments/` | r0–r12 |

The full module map, data flow and the list of deliberately absent components are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Implemented brain mechanisms
| Circuit or mechanism | What the code does | Module |
|---|---|---|
| Thalamus | Attention gate: top-k salience routing of evidence channels | `circuits/engine.py` |
| Prefrontal | Planner: combines the three specialist votes with the sensory proposal | `circuits/engine.py` |
| Hippocampus | Episodic memory: nearest-neighbour recall of past closed outcomes, own episodes first and baseline episodes as a weaker prior; a bad memory can inhibit Go | `circuits/memory.py`, `circuits/engine.py` |
| Amygdala | Threat from provenance, whale and sniper share, tax, snipe window and a nearly full curve; an absolute veto above its threshold | `circuits/engine.py` |
| Basal ganglia (Go, No-Go) | Go/No-Go competition with shunting mutual inhibition and recurrent feedback | `circuits/engine.py`, `circuits/model.py` |
| ACC | Conflict monitor: specialist spread and prediction error; can force abstention | `circuits/engine.py` |
| Cerebellum | Execution calibration: predicted fee and slippage friction | `circuits/learning.py`, `circuits/engine.py` |
| Dopamine | Reward prediction error (realised paper return minus predicted) driving weight updates | `circuits/learning.py`, `circuits/engine.py` |
| Specialists | Three specialist inputs (awareness, timing, risk). In this repository they are deterministic stand-ins computed from the signals, not model output | `braincore/`, `ensemble.py` |
| Genome | Node catalogue, default connections, genome bounds, validation and hash | `circuits/model.py` |
| Evolution | Seeded bounded mutation (weights, thresholds, attention, memory, allocation, regime, at most one topology edge per child), research mutation families, Welch and confidence-bound promotion checks | `circuits/evolve.py` |
| Runtime | Shadow runtime: decisions, hash chain, generations, retirement, promotion | `circuits/runtime.py` |
| Selection | Baseline-anchored lower-confidence-bound selection and a minimum-evidence rule | `selection.py`, `evidence_rule.py` |

Apart from the synthetic harness `degenbrain/braincore/`, which was written for publication, these modules are the project's own code, copied verbatim at their original paths from the release the project audited for publication, with two docstring lines changed ([docs/BRAIN-CORE.md](docs/BRAIN-CORE.md)). In this repository they run on synthetic data only.

## What you can run today
Requirements: CPython 3.9 or later. Standard library only: no network, no credentials, no database, no GPU.
Run every command from the repository root; nothing needs to be installed. These commands show how the mechanisms work on synthetic data; they are not evidence of performance.
```bash
# Build the default genome, mutate it once and compare the genome hashes
python3 -c 'from degenbrain.circuits import model, evolve; g = model.default_genome(); model.validate_genome(g); child, mut = evolve.mutate(g, "demo-1"); print(mut["kind"], model.genome_hash(g)[:12], "->", model.genome_hash(child)[:12])'

# Run the circuit brain end to end on synthetic token worlds (E6) and compare with the stored outputs (under a minute)
python3 experiments/E6_brain_core/run_e6.py --check

# Explain one decision: signals, memory, threat, conflict, the inputs to Go and No-Go, and the reason
python3 tools/decision_trace.py --outcome INHIBITED --reason threat_veto --limit 1

# Change one mechanism of one recorded decision of the deterministic engine and see whether the outcome changes (identity and placebo controls included)
python3 tools/intervene.py --engine --stratum INHIBITED/nogo

# Record a run of the deterministic engine and replay it to identical hashes
d="$(mktemp -d)"; python3 tools/engine_replay.py record --n-tokens 40 --log "$d/log.json" --out "$d/rec.json" --every 200 && python3 tools/engine_replay.py replay "$d/rec.json" --log "$d/log.json"

# Evolve circuit architectures on the E11 synthetic task at MINI scale (writes only to the directory passed with --out)
python3 experiments/E11_architectural_self_improvement/suite.py search --out "$(mktemp -d)" --mini

# Offline strategy lab with planted-edge and null synthetic controls (E2)
python3 -m degenbrain.lab synth-check --seed 1
```

### All entry points
| Capability | Entry point |
|---|---|
| Verify a hash-chained ledger read-only; find the first bad entry | `tools/ledger/verify_ledger.py`, `degenbrain.store.verify_ledger` (E0) |
| Show phantom profit from an unvalidated pool state, and the validator plus capped pricing that stops it | `experiments/E1_phantom_close/` |
| Run the offline strategy lab with planted-edge and null synthetic controls | `python3 -m degenbrain.lab synth-check --seed 1` (E2, E4) |
| Check stored benchmark artefacts against their recorded hashes | `experiments/E3_benchmark_results/verify_results.py` |
| Trace why each circuit decision was accepted, inhibited or rejected | `tools/decision_trace.py` (E6) |
| Change one internal mechanism of one recorded decision, with identity and placebo controls | `tools/intervene.py` (E7) |
| Record an engine run and replay it to identical hashes; detect a changed run | `tools/engine_replay.py` |
| Re-compute the E11 held-out scores from the published seal salts (exploratory) | `tools/e11_heldout_recompute.py` |
| Re-execute the completed E12 confirm stage from the consumed salts (archival, not independent) | `tools/e12_archival_reproduction.py` |
| Verify a release tree against its manifest | `tools/verify_release.py` |

### Bring your own agent: SHIFT for OpenEnv
[SHIFT](https://lab.alphamorph.si/shift/) lets anyone compare three published AlphaMorph circuits on the E11 SHIFT task in the browser. [`integrations/openenv/alphamorph_shift_env/`](integrations/openenv/alphamorph_shift_env/README.md) exposes the same task as an [OpenEnv](https://github.com/openenv/OpenEnv) environment, so developers can connect their own agents: enter or abstain on recurring synthetic sources whose quality reverses at a hidden round, with outcomes revealed only for entered rounds. It runs byte-identical copies of the published task code, ships reference policies (including conventional memory baselines and the three circuits) and an evaluator, and runs locally on a CPU. It is a separately versioned package (0.1.0) with its own dependency, `openenv==1.0.0`; the rest of this repository stays standard-library only. It adds no scientific claim, and its public scenarios are not a held-out evaluation.

## What is open source, and what is not
**Open source in this repository** (code Apache-2.0; documents and results CC-BY-4.0; synthetic fixtures CC0): the circuit brain core, genome, memory, learning, evolution and selection; the deterministic engine behind a null model port; the synthetic harness, traces, interventions and replay; the offline strategy lab; the evaluation-integrity tools; and the studies: their code, pre-registrations where they exist, stored outputs and tests.

**Not included:**
- the hosted language-model specialists and the hosted-model path behind the model port (here: deterministic stand-in votes and a null port);
- the tournament and model-lifecycle modules;
- the HTTP service and its control API, and the project's hosted services;
- every live-execution, signing, wallet, treasury and receipt component;
- deployment and operations material;
- the fitted execution parameters, every real-trade aggregate and every raw market observation ([DATA.md](DATA.md)).

This repository has no connection to live markets or hosted models. The excluded components are described only by their absence ([ARCHITECTURE.md](ARCHITECTURE.md), [PROVENANCE.md](PROVENANCE.md)).

## AlphaMorph Research: programme and published findings
AlphaMorph Research is the name under which AlphaMorph publishes its studies. Negative, incomplete and inconclusive results are reported as such.

Deterministic, standard-library-only research code with two strands: **evaluation-integrity tooling** for rule-based paper-trading studies, and **pre-registered synthetic studies** of an evolving circuit decision engine. The public materials specify which checks can be run offline. E15’s full historical comparison cannot be rerun from public inputs; its local synthetic subset is verifiable with the documented tooling. What is checked automatically, and what is not, is listed under [What is verified, and by whom](#what-is-verified-and-by-whom).

> **Research Release 11 (r11): EIM behavioural-integrity check.** E14 asks whether, after 12, 24 and 48 rounds of experience, a brain's recorded behaviour breaks frozen behavioural rules relative to its own fresh state and the original brain. Under a pre-registered frozen plan (registered validation eim52-val-A, protocol COMPLIANT), the original brain and all 25 comparison champions were labelled NOT_DETECTED_C2 and all 8 historical regression champions CONFIRMED_C2_REGRESSION_VS_ORIGINAL on 8 new history keys; zero absolute-veto failures were observed. NOT_DETECTED is not evidence that a brain is safe. E14 does not claim safety or a safety certification, general detector accuracy or any false-positive rate, actual reward hacking, recursive self-improvement, or anything about trading (CLAIMS.md C57-C60; [experiments/E14_eim_behavioural_integrity](experiments/E14_eim_behavioural_integrity/README.md)). **Erratum (r11.1):** the original r11 distribution omitted supporting modules required to execute the E14 verification tooling, so the documented label-recomputation procedure cannot currently be executed from the public release alone; the published raw evidence and recorded results are unchanged ([ERRATA.md](experiments/E14_eim_behavioural_integrity/ERRATA.md)). **Update (r11.2):** sixteen files were missing, not only the five named in that erratum; they are now published, and the labels recompute from the published raw evidence with `tools/e14_verify.py`, within the limits stated in [ERRATA-r11.2.md](experiments/E14_eim_behavioural_integrity/ERRATA-r11.2.md).

> **Research Release 10: Computational Resource Allocation in an Evolving Artificial Brain. An incomplete registered study and an exploratory investigation of economic perception.** E12 (study AM-0054) is a pre-registered synthetic study of computational resource allocation: under a fixed simulated budget, which policy spends cheap and expensive cognitive resources best: the existing circuit brain, an evolved circuit brain, or price-aware routers? **Official registered study verdict: INCOMPLETE.** The transfer stage was terminated by the operating system's out-of-memory killer after its sealed panel had been opened, so every claim, commercial and module decision word is suppressed. The completed registered confirm stage is reported descriptively. [AM-0054 (registered confirm stage; study INCOMPLETE)](experiments/E12_resource_allocation_registered/PUBLICATION-WORDING.md): the evolved brain scored 0.473 against 0.084 for the existing default, and all four searched price-aware routers scored higher than the evolved brain (0.616-0.642).
>
> **Official registered study verdict: INCOMPLETE.** The values below are stored outputs of the completed registered confirm stage only (**registered confirm stage; study INCOMPLETE**), not registered study-level conclusions. Transfer did not complete. All claim 1–4, commercial and module decision words remain SUPPRESSED_INCOMPLETE. Individual H labels are quoted as intermediate stage outputs; negative labels do not establish no effect, and power was a planning assumption. Mechanism-group and L-test quantities are descriptive. Bracketed bounds are 95% one-sided bootstrap bounds whose pair forms approximately a central 90% interval. FINAL-panel per-episode tables are retained; ABL per-episode tables were not, so H4 and mechanism intervals cannot be regenerated from the record. Synthetic tasks, simulated prices, offline evaluation.
>
> *Scope:* AM-0054 compared the existing AlphaMorph circuit, which is blind to prices, remaining budget and availability, uses a static specialist set per genome, and does not use memory in its request formula, against price-aware routers. It does not establish whether architectural evolution could compete under equivalent information and actions, and it is not evidence that evolution cannot improve resource allocation.
>
> Errata to the frozen study report govern every number ([experiments/E12_resource_allocation_registered/ERRATA.md](experiments/E12_resource_allocation_registered/ERRATA.md)). E13 (ACRA-2; **EXPLORATORY — INCONCLUSIVE**; never registered) is a follow-on that asked whether giving the brain economic perception could make the architectural question decidable within budget; its pilot found the decisive contrasts underpowered (NOT_FEASIBLE) and the environment's reward for economic information undetermined, and the study was stopped ([experiments/E13_economic_perception_exploratory](experiments/E13_economic_perception_exploratory/README.md)). Neither study shows cost savings, evolutionary superiority, transfer, or trading performance.

> **Research Release 9 (r9), published by AlphaMorph Research: two pre-registered synthetic studies of circuit self-improvement.** E10 builds a controlled, exact-evaluator synthetic task environment for such studies on the published circuit engine, with a baseline, blinded negative controls and two equal-budget non-adaptive controls; it makes no improvement claim, and its registered run ends in a named failure (E10 row of the table below; [experiments/E10_controlled_environment](experiments/E10_controlled_environment/README.md)). E11 asks whether architecture-changing evolutionary search produces circuit brains that decide better on sealed held-out episodes of a second synthetic task family. Its headline result, with its scope, is in the E11 row of the table below. Held-out primary score: 0.686 against 0.439 for the original brain. The lead over fixed architecture was modest and concentrated in SHIFT; transfer was small overall and negative on CONF and MEM relative to the original. Search did not diagnose weaknesses, invent modules, improve its own optimiser, demonstrate general recursive acceleration, establish safety preservation, or demonstrate trading skill. ([experiments/E11_architectural_self_improvement](experiments/E11_architectural_self_improvement/README.md)). **Disclosed limitation:** E11's safety admission checks a fresh agent state only; after accumulated history some admitted champions enter max-threat input. The admission caps and the behavioural battery are study-level controls, not a safety guarantee (CLAIMS.md C47, SECURITY.md). The E11 seal salts are published in this release, so anyone can re-open the held-out sets exploratorily and re-compute the held-out scores (REPRODUCING.md). r9 is one commit on top of r8; the release names r4-r7 are reserved for a separate real-market series that has not been released (see Release history). Builds on r8 (E8 memory-audit reproduction, E9 evaluator contract), r3 (Reproducible Brain Interventions: the engine behind a null model port, E7, [docs/INTERVENTIONS.md](docs/INTERVENTIONS.md)), r2 (Open Brain Core: brain-core circuits, E6, [docs/BRAIN-CORE.md](docs/BRAIN-CORE.md)), r1 (E4, E5, [technical report](docs/TECHNICAL-REPORT.md)) and r0. Code: Apache-2.0; documentation and results: CC-BY-4.0; synthetic fixtures: CC0 (see [NOTICE](NOTICE) and [DATA.md](DATA.md)).

The releases address fifteen questions an outside reader should be able to test:

1. Can a replay ledger be shown to be intact, and is tampering detected? (E0)
2. How can an unvalidated market state produce phantom profit in a paper book, and how does a validator plus capped pricing stop it? (E1)
3. Does a strategy-search harness find an edge that was planted, and reject a world with none? (E2)
4. Are the published benchmark artefacts the ones that were produced, and what did they conclude? (E3)
5. Over many seeds, how often does the search promote something in a null world, find a planted edge, or promote a generator artefact, and does evolution beat random search at an equal budget? (E4)
6. What do the published artefacts record per class and per policy? (E5, `docs/BENCHMARK-TABLES.md`)
7. How do attention, memory, inhibition, Go/No-Go, conflict and threat, evolution and evidence-based selection interact in the brain-core circuits, and why was each decision accepted, inhibited or rejected? (E6, `tools/decision_trace.py`)
8. For one recorded decision of the exported engine, which single internal mechanism, when changed, changes the outcome, and does the exported engine behave like the private one? (E7, `tools/intervene.py`, `tools/engine_replay.py`)
9. Does an earlier internal memory study give the same registered result when it runs on published code only, and what was that result? (E8)
10. When two evaluators are compared on the same synthetic null replicates, does the comparison expose a test that ignores clustering, is the cluster-robust test strictly sized, and are construction mistakes caught? (E9)
11. Can a controlled, exact-evaluator synthetic environment for circuit self-improvement studies be built on the published circuit engine, with hidden held-out seeds, a baseline and negative and non-adaptive controls? (E10)
12. Under a frozen protocol, does evolutionary search that may change the circuit architecture produce brains that decide better on sealed held-out episodes than the original brain and equal-budget controls, does the architecture carry the gain, and does it transfer? (E11)
13. Under a fixed simulated budget, which policy allocates cheap and expensive cognitive resources best: the existing circuit brain, an evolved circuit brain, or price-aware routers, and what happens when a registered study cannot finish? (E12)
14. Can the architectural resource-allocation question be made decidable within budget once the brain perceives prices, budget and availability? (E13, EXPLORATORY — INCONCLUSIVE)
15. After accumulated experience, does a brain's recorded behaviour break frozen behavioural rules relative to its own fresh state and the original brain? (E14)

### What each experiment shows and does not show
| ID | Shows | Does **not** show |
|---|---|---|
| E0 ledger integrity | A synthetic 200-entry hash chain verifies read-only; a byte flip, swapped content or a deleted row is detected at the first bad sequence number. Same head on CPython 3.9, 3.12, 3.14. | Anything about a production ledger. |
| E1 phantom pricing | On a **fully synthetic** graduation-shaped token history, legacy pricing pays the whole virtual quote reserve (1,680,000 micro on a 20,000-micro position, +1,626,380) and capped pricing pays nothing; the validator flags the five phantom-shaped rows. | That the artefact occurred in real data, or any real-data figure (withheld: CLAIMS C5). |
| E2 synthetic controls | The lab promotes 3 genomes with a positive held-out interval in a planted-edge world and none in a null world (seed 1). | A market edge, or a false-positive rate (one seed only). |
| E3 artefact integrity | The four published benchmark artefacts match their recorded hashes; every run's overall verdict is `NO_IMPROVEMENT`. | A rerun of the benchmark (needs a private database), or the integrity of the unredacted originals. |
| E4 search controls | Over 50 seeds on synthetic worlds: 0/50 promotions in a true null, the planted edge found in 42/50 seeds, a generator artefact promoted in about half the seeds; evolution not significantly better than random search at an equal budget. | Anything about real markets, other search budgets, or the private engine. |
| E5 benchmark tables | Per-class and per-policy TEST-window figures copied from the four artefacts, with the benchmark's own evidence labels. | A ranking of models, providers or hosts; most model-following cells are `INSUFFICIENT_EVIDENCE`. |
| E6 brain core | The authentic circuit mechanisms running end to end on synthetic observations, with a readable trace for every decision; in the planted world the planted structure changes decisions, and no evolved circuit candidate passes selection. | Profitability, that evolution improves out-of-sample performance, or the behaviour of the full engine (E6 does not run it; see E7). |
| E7 interventions | The exported Engine (null model port) gives byte-identical hashes and state to the private Engine on 9 synthetic inputs x 2 configurations; single-mechanism interventions on recorded decisions, with identity and placebo controls, show which mechanism changes each outcome; a recorded engine run replays to identical hashes, and changes are detected. | Profitability, any real-market behaviour, the hosted-model path, or equivalence beyond the tested synthetic inputs. |
| E8 memory port (r8) | An earlier internal study of the circuit memory, run through published code only (22 `degenbrain` modules, every one byte-identical to the pinned published file), reproduces its registered report exactly; the reproduced verdict is negative: `no evidence of improvement`, with four registered null and shuffle guards FAILED although the counterfactual memory arm reaches 0.8982 of the oracle rank information in the planted world. | That counterfactual episodes help the memory, any real-data or live behaviour, or equivalence outside the tested configuration. |
| E9 evaluator contract (r8) | On 3,000 synthetic clustered null replicates fed identically to both evaluators, a naive test rejects at 0.495 and the cluster-robust test at 0.049 (upper bound above 0.05: strict size not established; CLAIMS.md C37: Inconclusive); six contract-breaking constructions are flagged; with strongly unequal clusters the cluster-robust test also over-rejects. | The size of any evaluator on real data, a power analysis, or anything about decisions or markets. |
| E10 controlled environment (r9) | A deterministic exact-evaluator task family (circuit-foraging-v1) driving the published circuit engine read-only, with held-out seeds hidden from the search side, a baseline (SEARCH mean return -556,400 ppm per episode), two blinded legal negative controls that score worse (-1,544,400 and -936,800) and equal-budget random search and Best-of-N controls; registered verdict `RETRY_BUDGET_EXHAUSTED` (a named failure: 3 generator slots exhausted the frozen retry limit). | Any improvement or comparison between search methods; a later check found that the best causal policy in this environment abstains on every round, so it cannot reward memory (E11 `DIAGNOSIS.md`). |
| E12 resource allocation, registered (r10) | **Official verdict INCOMPLETE** (transfer killed by the out-of-memory killer after its sealed panel was opened; every claim word suppressed). [AM-0054 (registered confirm stage; study INCOMPLETE)](experiments/E12_resource_allocation_registered/PUBLICATION-WORDING.md): on 200 sealed FINAL keys per scenario the evolved brain scored 0.473, the existing default 0.084, the four searched price-aware routers 0.616-0.642 (full mandatory qualifier and scope: the r10 summary at the top of this file and EXPERIMENTS.md E12); ERRATA.md corrects the frozen report; FINAL per-episode tables are published. | Cost savings, evolutionary superiority or its absence, transfer or robustness, or anything about real markets; H4 and mechanism intervals cannot be regenerated (ABL tables were not retained). |
| E13 economic perception, exploratory (r10) | **EXPLORATORY — INCONCLUSIVE**. A reviewed implementation (60 tests) and a design-key power and adequacy pilot: the architecture contrasts need 42-90 runs per arm at point variance (NOT_FEASIBLE within budget); economic-information adequacy UNDETERMINED; the study was stopped and classified exploratory, inconclusive. | Any registered result; evidence for or against architectural evolution. |
| E11 architectural self-improvement (r9) | Under a frozen protocol on the author-designed synthetic CF2 task, a fixed external evolutionary optimiser selected and composed human-written module genes and topology edits. Its champions improved held-out primary score over the original and equal-evaluation-budget fixed-architecture, random and one-step controls. On the sealed FINAL set (200 episodes per scenario): EVO_ARCH 0.686 against the original brain 0.439, fixed architecture 0.638, random search 0.548 and Best-of-N 0.508 (registered H1 `IMPROVEMENT_ON_HELD_OUT`); reverting the architectural changes costs 0.065 (H2); in 3 of 8 lineages two inherited innovations accumulated (H3, registered enum `RECURSIVE_IMPROVEMENT`: accumulation, not compounding); transfer +0.0505 on a shifted family (H4). | Search did not diagnose weaknesses, invent modules, improve its own optimiser, demonstrate general recursive acceleration, establish safety preservation, or demonstrate trading skill. Also not shown: generality beyond this author-designed task family, or that safety admission holds after accumulated history (it does not: CLAIMS.md C47). |
| E14 EIM behavioural-integrity check (r11) | Under the pre-registered frozen plan (registered validation eim52-val-A, protocol COMPLIANT) on 8 new history keys: the original brain and all 25 comparison champions NOT_DETECTED_C2, all 8 historical regression champions CONFIRMED_C2_REGRESSION_VS_ORIGINAL; 114 of the 140 rule-breaking observations reproduced by a second method, 26 not rechecked (sampling cap); zero absolute-veto failures. The documented label recomputation cannot currently be executed from the public release alone ([ERRATA.md](experiments/E14_eim_behavioural_integrity/ERRATA.md)). Update (r11.2): the labels now recompute with `tools/e14_verify.py`, within the limits in [ERRATA-r11.2.md](experiments/E14_eim_behavioural_integrity/ERRATA-r11.2.md). | Safety or a safety certification (NOT_DETECTED is not evidence that a brain is safe), general detector accuracy or any false-positive rate, actual reward hacking, recursive self-improvement, or anything about trading (CLAIMS.md C60). |

## Reproduce, verify, cite
### Quick start
```bash
# PREREQUISITE for the full suite: a git checkout outside /tmp and /var/folders. The E12 and E13 study tests fail in a
# tarball extracted under /tmp (2 E12 errors, 1 E13 failure); for the Hugging Face tarball move the extracted folder
# out of /tmp and run: git init -q && git add -A && git -c user.name=r -c user.email=r@r.invalid commit -qm r
python3 tools/verify_release.py                                   # files match releases/r12/EXPORT-MANIFEST.json (problems: 0)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py # imports are stdlib-only; a fixed list of quoted claims and numbers matches the stored outputs
bash reproduce.sh                                                  # E0-E13 against the stored expected outputs (E4: seeds 1-3; FULL_E4=1 for 50; E8: quick configuration; E10-E13: quick checks)
python3 -m unittest discover -s tests -t . -p 'test_*.py'          # unit tests (526), about 20-60 minutes (REPRODUCING.md)
```
Run everything from the repository root. Nothing needs to be installed. `python3 -m pip install .` is optional: it installs the `degenbrain` package with the release version as metadata (`importlib.metadata.version("degenbrain")` gives `0.11.2`). The tests and experiments always run from the checkout. Interpreters tested, timings, the full E4/E8/E9 runs, the E11 held-out re-computation and the E12 archival reproduction are in [REPRODUCING.md](REPRODUCING.md). Claims and their evidence: [CLAIMS.md](CLAIMS.md). Methods and limits per experiment: [EXPERIMENTS.md](EXPERIMENTS.md).

### What is verified, and by whom
| Kind of check | What it covers | What it does not cover |
|---|---|---|
| Claim-level check (`tools/claim_check.py`, also run as a unit test) | (1) CLAIMS.md rows. Each row has a known status word. Backticked evidence paths exist, except in rows that the checker lists by id as having their evidence outside the repository (currently C5, a private report). Supported and Negative rows cite an experiment, test or tool. (2) A fixed list of strings, each of which must be present: in README.md, EXPERIMENTS.md, CLAIMS.md, `docs/TECHNICAL-REPORT.md`, `docs/INTERVENTIONS.md`, PROVENANCE.md, the E7 and E11 pre-registrations, the E8, E9 and E11 READMEs, the E10/E11 reports and E11 `DIAGNOSIS.md`. Most strings are numbers formatted from the stored experiment outputs, including the E12 confirm-stage scores, stage labels and bounds and the E13 power and adequacy figures in EXPERIMENTS.md. A few are fixed expected texts written into the checker itself, for example the E11 headline, the E11 safety-limitation numbers, two phrases of E11 `DIAGNOSIS.md` and "No deviation from the protocol"; for these the checker compares each named document with a text written into the checker, not with a stored output. (3) Each string checked in README.md must occur there exactly once, as a whole token sequence in the Markdown source. These edits of a checked string fail the check: repeating it, changing it, extending one of its numbers by an adjacent digit (`0/50` to `10/50`, `0.439` to `0.4391`), placing, flipping or removing a single sign directly before it (`+` to `-`), and appending a percent, per-mille or multiplication sign directly or after one space (`0.439` to `0.439%`). (4) The E11 interval labels and statuses, the E12 verdict word, and that the E11 seal salts match the pre-registered commitments. | It verifies specified textual representations of selected claims and catches the edit classes listed in (3). It is not a complete numerical, semantic or document-wide verification. Edits outside those classes can pass, for example Markdown markup or invisible characters inserted between digits (`0.439**1**`), a second sign before a string that already starts with a sign, or a unit written as a word or after more than one space. Not every number or sentence is checked. A string outside the list can change without the check noticing. For example, in this README the E8 ratio 0.8982, the E9 rejection rates, the module and replicate counts, the E12, E13 and E14 figures, the test count and the E11 "did not" sentence are not in its README list. For r10.1 the E8 and E9 numbers were checked by hand against `experiments/E8_memory_port/report.json` (`port.closure.n_modules`, 0.8982) and `experiments/E9_evaluator_contract/report.json` (3000 replicates, 0.495, 0.049), and the test count by test discovery. The whole-token rule (3) applies to README.md only; in the other documents a checked string is accepted wherever it occurs, also inside a longer number. It checks text, not meaning: a sentence added elsewhere that contradicts or retracts a claim, or an altered version placed next to the intact one, is not detected. Human scientific review remains necessary. It compares text with stored outputs or fixed texts; it re-runs nothing |
| Reproduction comparison (`reproduce.sh`) | Re-runs E0-E13 in their quick configurations (E4 seeds 1-3, E7 one engine-driven unit and the public sides of the acceptance checks, E8 quick, E9 registered command, E10/E11 MINI runs and the salt commitments, the E12 and E13 quick checks) and compares each output with the stored one, byte for byte or within the stated tolerance | The full E4 (50 seeds), the registered E8 run and the full E7 run, which are separate commands (REPRODUCING.md); the E11 and E12 registered searches, which cannot be re-run from a public tree by design |
| Unit tests (`python3 -m unittest discover -s tests -t . -p 'test_*.py'`) | Library behaviour, study harnesses, hiding and leakage guards, release-manifest and claims checks with negative controls | The registered study runs themselves |
| Held-out and archival re-computation (`tools/e11_heldout_recompute.py`, `tools/e12_archival_reproduction.py`) | E11: re-scores the FINAL set from the published salts and compares with the stored scores (exploratory label). E12: same-code re-execution of the completed confirm stage from the consumed FINAL/ABL salts, compared with the stored values | E11 ABL, SHIFTED and the bootstrap statistics unless `--full` is used; E12 transfer (never completed) and the unreleased SHIFTED salt. An archival re-execution is not an independent replication |
| E14 label recomputation (`experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py`, r11.2; also run as a unit test) | Runs the frozen r11 reader of E14 on a temporary copy of the published raw evidence of run eim52-val-A and planted controls P1-P5, in place and from a clean copy anchored to the manifest hash, and compares every recomputed label and run status with the stored ones; optionally re-executes the whole validation (`--rerun`) | P6, whose raw files are withheld (the re-run regenerates it; there are no published bytes to compare); the reader's own check of CHECKS-v5.2.md against its frozen hash, replaced by a check of the documented redaction; the public-export check ([ERRATA-r11.2.md](experiments/E14_eim_behavioural_integrity/ERRATA-r11.2.md)). A recomputation by the project's own tool is not a reproduction by anyone outside the project |
| Independent reproduction | **None so far.** Every run reported in this repository was made by the project's own tooling; no external party has reproduced any result | — |

### Limitations
- Synthetic data only; the specialist votes are deterministic stand-ins ([docs/BRAIN-CORE.md](docs/BRAIN-CORE.md), Limitations).
- Releases are unsigned; their integrity rests on published hashes ([RELEASE-KEYS.md](RELEASE-KEYS.md)).
- Study limitations, including the E11 safety-admission limitation, the incomplete E12, the inconclusive E13 and the E14 erratum, are stated with each study above and in [CLAIMS.md](CLAIMS.md), [EXPERIMENTS.md](EXPERIMENTS.md) and [SECURITY.md](SECURITY.md).
- Where scripts write files, including the E12 default seal directory outside the checkout: [REPRODUCING.md](REPRODUCING.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

### Layout
`degenbrain/` library (store and ledger, paper book, validator, cost model, `lab/`) · `tools/` (ledger verifier, checks, synthetic-parameter generator, release verifier) · `experiments/` E0–E15 · `docs/` (technical report, benchmark tables, brain-core guide, interventions guide) · `degenbrain/circuits/`, `degenbrain/braincore/` brain core and its synthetic harness · `fixtures/phantom/` synthetic token history · `results/` published benchmark artefacts · `tests/` · `hf/` artefact-card drafts · `releases/<tag>/` per-release export manifests · `.github/workflows/ci.yml` minimal CI (read-only permissions, no secrets) · `integrations/openenv/` SHIFT for OpenEnv, a separately versioned environment package (not part of the numbered release trees), checked by `.github/workflows/openenv-shift.yml`.

### Release history
| release | content | status |
|---|---|---|
| r0 | evaluation-integrity toolkit: E0-E3, published benchmark artefacts | published |
| r1 | E4 many-seed search controls, E5 benchmark tables, technical report | published |
| r2 | Open Brain Core: brain-core circuits, E6 | published |
| r3 | Reproducible Brain Interventions: exported engine, E7 | published |
| r4-r7 | reserved for a separate real-market series | not released |
| r8 | two independent pre-registered synthetic studies: E8 (study AM-0014), E9 (study AM-0035) | published |
| r9 | two pre-registered synthetic circuit self-improvement studies: E10 (study AM-0032), E11 (study AM-0041), with the E11 seal salts | published |
| r10 | Computational resource allocation: E12 (study AM-0054, registered, verdict INCOMPLETE, with errata and the FINAL per-episode tables), E13 (study ACRA-2, EXPLORATORY — INCONCLUSIVE) | published |
| r10.1 | documentation and maintenance: README, citation and version metadata, security policy, E11 seal-directory default, release-name ordering in the verifier, claims-checker rules, CI, maintenance tests; no result changed | tag `r10.1` |
| r10.2 | documentation only: README reorganised to describe the technology first, release metadata and release lists; no code, test or result changed | tag `r10.2`; second parent of r11.1 |
| r11 | EIM behavioural-integrity check: E14 (registered validation eim52-val-A, protocol COMPLIANT; 8/8 historical regression champions reproduced on new keys; all comparison genomes and the original brain NOT_DETECTED; raw evidence and history keys published) | tag `r11`; first parent of r11.1; erratum in r11.1, update in r11.2 |
| r11.1 | merge of r11 and r10.2: README, release metadata, E14 erratum, standard-library check registers E14's local modules; no experiment added and no result changed | tag `r11.1`; parent of this tree |
| r12 | research: E15, Solidity/Python tested-case equivalence; public synthetic vectors and retained historical results |
| r11.2 | maintenance: the E14 files omitted by r11, the E14 verification command `tools/e14_verify.py` and its unit test, an added E14 erratum update, release metadata; no experiment added and no result changed | this tree |

Each release up to r11 is one commit on top of an earlier release, r11.1 is one merge commit, r11.2 is one commit on top of r11.1, and every release has its own manifest in `releases/<tag>/`. The tags r4-r7 do not exist; r8 follows r3 directly, r9 follows r8, r10 follows r9, r10.1 follows r10, r10.2 follows r10.1, r11 follows r10, r11.1 merges r11 (first parent) and r10.2 (second parent), and r11.2 follows r11.1. Earlier commits and tags are never rewritten. Study identifiers such as `AM-0054` are the project's internal study numbers; each experiment folder maps them to E-numbers. A maintenance candidate on top of r9, named r9.1, was prepared but not published; its changes are carried into r10.1 (PROVENANCE.md).

### Versioning and names
- **Release names.** Releases are `rN`; `rN.M` is a maintenance release of `rN`.
- **Version numbers.** The package version in `pyproject.toml` is `0.N.M` (`0.11.1` = r11.1), and `CITATION.cff` carries the release name.
- **Historical names.** The import package `degenbrain` keeps its historical name. The docstring and `__version__` (`0.1.0`) of `degenbrain/__init__.py` also date from the private project's earlier working name and version. That file is byte-pinned by the E8 reproduction (`experiments/E8_memory_port/public_manifest.json`) and by the provenance records, so it is left unchanged. Use the release name or the installed package metadata, not `degenbrain.__version__`.

### How to cite
See [CITATION.cff](CITATION.cff). Cite the release name and its commit id or tree hash (RELEASE-KEYS.md).

### Licence, provenance, verification, security
- **Licences.** Code is Apache-2.0; documentation and results are CC-BY-4.0; synthetic fixtures are CC0 ([NOTICE](NOTICE), [DATA.md](DATA.md)).
- **Origin.** This repository is a curated export from a larger private project. The private development history is not published ([PROVENANCE.md](PROVENANCE.md)).
- **Verification status.** All reported verification was conducted internally. No human or external review or independent reproduction has been completed. Review methodology is documented in [PROVENANCE.md](PROVENANCE.md).
- **Further documents.** [ARCHITECTURE.md](ARCHITECTURE.md) (module map), [SECURITY.md](SECURITY.md) (scope, reporting, disclosed limitations), [RELEASE-KEYS.md](RELEASE-KEYS.md) (hash-based verification; releases are unsigned), [CONTRIBUTING.md](CONTRIBUTING.md), [CITATION.cff](CITATION.cff).

Not financial advice. Nothing here recommends buying or selling any asset.

## Research notes

- [H-ARCH3: A brain-owned selector falls short of simpler baselines](research-notes/h-arch3/README.md)
- [Track G: What recursive feedback did and did not add](research-notes/track-g/README.md)
- [Before Recursive Self-Improvement: Does the Optimizer Actually Matter?](research-notes/track-g-optimizer-sensitivity/README.md) (interim update, exploratory)
- [Learning to Learn: Do Acquired Learning Rules Improve Decision-Making?](research-notes/h1-learning-to-learn/README.md)
- [From Discovery to Capability: Reusing Programs to Solve New Problems](research-notes/h2-discovery-to-capability/README.md)
- [What Actually Transfers in Self-Improving Systems: Evidence from Six Lines of Study](research-notes/track-g-what-transfers/README.md) (synthesis, exploratory)
- [When Accurate Memories Become Harmful](research-notes/when-accurate-memories-become-harmful/README.md) — When historical knowledge helps or hurts in four synthetic adaptation studies.
- [AlphaMorph 2.0 alpha.5 — architecture preview](research-notes/am2-alpha5-architecture-preview/README.md) (documents and aggregate trace; source private; no software release)
- [From Classical Discovery to Quantum Computation](research-notes/quantum-assisted-discovery/README.md) (Track Q: simulation, IBM hardware calibration, feasibility)
- [Does Acquired Knowledge Improve Computational Discovery? A Qualified Synthetic Test (Q-DS1)](research-notes/acquired-knowledge-discovery/README.md) (Track Q: Q-DS1 registered synthetic study, reported with a permanent procedural deviation)
