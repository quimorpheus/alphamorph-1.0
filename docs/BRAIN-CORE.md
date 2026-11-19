# Open Brain Core (R2): architecture, module map, E6 and decision traces

This release adds the project's decision "brain core": attention, memory, inhibition, go/no-go competition, conflict
and threat monitoring, plasticity, mutation, promotion and lineage. It also adds the evidence-based selection rules. The
mechanisms are the project's own code, copied **verbatim at their original paths** from the release the project audited
for publication. Two docstring lines were changed (listed below). A small new harness, `degenbrain/braincore/`, runs
them on **synthetic data only**.

What this release does **not** show: profitability of anything, an edge on real markets, or that evolution improves
out-of-sample performance. C9, C10 and C11 in `CLAIMS.md` stay *Not claimed*. E4 already found no significant
evolution-vs-random advantage on synthetic worlds.

## 1. Data flow of one decision

```
synthetic observation (created / trade / graduated, label SYNTHETIC_TEST)
  -> braincore.host.ObservationHost      token state, reserves, creator table; signals.ingest (as brain.Engine.process)
  -> circuits.runtime.CircuitLayer.on_obs  reserves, exits of every shadow book (TP 6% / SL 4% / max hold 200 blocks),
                                           daily risk, research-generation counters
  -> signals.signals_for                  flow, momentum, curve, provenance, sniper/whale share, token fees
  -> CircuitLayer.sense (sensory path)    every eligible token, with or without votes
     CircuitLayer.on_votes (vote path)    deterministic stand-in specialists (fixture_votes) + ensemble.combine replica
  -> for each live candidate genome:
       memory.Episodic.retrieve           hippocampus: own closed episodes first, baseline episodes as a weaker prior,
                                          strictly no look-ahead
       circuits.engine.evaluate           pure, integer-only:
         sensory_proposal / plan          prefrontal plan (votes blended with the sensory proposal)
         salience + route                 thalamus: top-k routing of evidence channels; attention level
         threat                           amygdala: noisy-or of the routed threat components
         hippo_drive                      memory drive; a bad memory inhibits Go (negative polarity)
         ACC conflict, cerebellum cost    vote spread / split, negative memory vs plan; friction
         settle                           Go/No-Go competition with shunting mutual inhibition, <= 4 iterations
         vetoes and thresholds            risk_veto, threat_veto, acc_conflict (absolute), no_attention, no_plan,
                                          nogo (margin or Go floor)
       regime check, execution stage      off_regime; paper caps, min size, paper.risk_gate, Book.buy
  -> circuit hash chain record ('decision'), structured messages, inference request queue (read-only)
on every close: learning.rpe_update (dopamine RPE plasticity), memory episode insert, counterfactual accounting
generations: performance (evolve.mutate from the best live parent), research (evolve.research_mutate from the frozen
control c0), retirement, evolve.promotion_check (Welch t vs the ensemble replica and c0, multiple-testing
correction, CI lower bound); a research generation never promotes.
```

The selection stage (E6 step 3) gives every recorded decision of every candidate a walk-forward outcome with
`research_eval.evaluate_decision`. This is the project's evaluator, run unchanged on an in-memory `Store`. The outcomes
then go through `selection.evaluate` (the baseline-anchored LCB promotion rule) and `evidence_rule.assess` (the
minimum-evidence rule).

## 2. Module map

| Path | Status | Mechanisms |
|---|---|---|
| `degenbrain/circuits/model.py` | verbatim | node catalogue, default edges (GO<->NOGO mutual inhibition), genome bounds and hash, message contract, decision stages |
| `degenbrain/circuits/engine.py` | verbatim | salience/route (thalamus), threat (amygdala), hippocampal drive, sensory proposal, settle, `evaluate` |
| `degenbrain/circuits/memory.py` | verbatim | episodic memory, no-look-ahead retrieval, own-vs-baseline sources |
| `degenbrain/circuits/learning.py` | verbatim | dopamine RPE weight updates, cerebellar friction, counterfactual statistics |
| `degenbrain/circuits/evolve.py` | verbatim | bounded mutation, research mutation families, candidates, exact Welch / CI promotion check |
| `degenbrain/circuits/runtime.py` | verbatim | `CircuitLayer`: the shadow runtime, hash chain, generations, retirement, promotion |
| `degenbrain/circuits/research.py` | verbatim | research-generation bounds |
| `degenbrain/circuits/store.py` | overlay edit (1 docstring line) | additive `circuit_*` tables, reversible migration, hash chain persistence |
| `degenbrain/circuits/api.py`, `hook.py`, `__init__.py` | verbatim | read-only views; engine glue (`hook.attach` needs an engine and is not used here) |
| `degenbrain/ensemble.py`, `evolution.py` | verbatim | specialist vote validation and aggregation with risk veto; Stat, Welch t, seeded mutation |
| `degenbrain/selection.py`, `evidence_rule.py`, `epoch.py`, `bench_stats.py` | verbatim | LCB selection vs frozen baselines, minimum-evidence rule, clean epoch, statistics |
| `degenbrain/research_eval.py` | overlay edit (1 docstring line) | walk-forward hypothetical outcomes, cluster-robust intervals |
| `degenbrain/league/model.py`, `league/__init__.py`, `keccak.py` | verbatim | lineage read model (parent links only) and its keccak id |
| `degenbrain/braincore/` | new | synthetic feeds, Engine-free host, shadow-run driver, evaluate recorder, traces, selection stage, E6 |
| `experiments/E6_brain_core/` | new | `run_e6.py`, `expected_e6.json`, `sample_traces.txt`, `acceptance_private_vs_public.json` |
| `tools/decision_trace.py` | new | prints the trace of any E6 decision |

The public files `store.py`, `signals.py`, `paper.py`, `quality.py` and `config.py` already in the tree are used
unchanged. `signals.py`, `paper.py` and `quality.py` are identical to the source release. The tree's `store.py` is a
superset: the R1 ledger-verification code was added, and `canon`, `sha`, `GENESIS_PREV` and `Store`, which the brain core uses, are unchanged. The tree's `config.py`
is the reduced R0 version. None of the exported modules reads a configuration name that is missing from it.

## 3. Running E6 and reading a trace

```
python experiments/E6_brain_core/run_e6.py --check        # about 15-20 s; compares with the stored JSON and traces
python tools/decision_trace.py --outcome INHIBITED --reason threat_veto --limit 1
python tools/decision_trace.py --arm null --summary
python tools/decision_trace.py --seq 3                     # any decision by chain sequence number
```

A trace first re-runs the pure `circuits.engine.evaluate` on the recorded inputs. It refuses (`TraceMismatch`) unless
the re-run reproduces the Go, No-Go, threat, attention, plan, routing and decision stored in the hash chain. Fields:

* **outcome**: `ACCEPTED` (entered); `INHIBITED` (an absolute veto blocked it: `risk_veto`, `threat_veto`,
  `acc_conflict`; or the basal-ganglia competition was lost to No-Go: `nogo`); `REJECTED` (no inhibition was needed:
  `no_plan`, `no_attention`, `off_regime`, or an execution-stage refusal). `stage` is the source's own closed vocabulary
  (`circuits.model.stage_of`). The three outcome classes are a reading aid on top of it.
* **signals**: raw signal values, the sensory channels that fired, salience per channel and the routed channels.
* **votes**: the stand-in specialist scores, if the decision came through the vote path.
* **memory**: episodes retrieved (id, token, distance, return, own or baseline, weight), mean return, hippocampal drive
  and polarity.
* **threat / conflict**: amygdala threat and its components against the veto threshold; ACC activation against the
  abstain threshold; cerebellar cost; No-Go bias.
* **inputs to Go / No-Go**: the signed contribution of every incoming edge (learned weight x source activation).
* **go/no-go**: Go, No-Go, margin against the required margin and the Go floor; plan against its threshold.
* **why**: one sentence with the numbers that decided it.

`experiments/E6_brain_core/sample_traces.txt` holds one trace of each kind from the planted arm.

## 4. Acceptance check (why `brain.py` is not included)

> **r3 update.** `degenbrain/brain.py` is now exported behind a null model port (`degenbrain/modelport.py`), and the private and public Engines were compared directly: see PROVENANCE.md, section 'Research Release 3', and `experiments/E7_interventions/`. Single-mechanism interventions now also run on the exported Engine itself, with a deterministic full-engine replay and a pre-registered E7: see `docs/INTERVENTIONS.md` sections 6-10. The text below describes r2.

The source's `degenbrain/brain.py` (the trading engine) imports the hosted-inference client, the live-execution bridge,
the hosted-model arm and private configuration names. It also mixes the circuit glue with paper strategy books, model
books and a live hook. Its hash-equality decoupling is planned for a later release. The circuit layer reads only the
token state, reserves and creator table from the engine. `braincore.host.ObservationHost` maintains these with the same
statements as `brain.Engine.process`. `braincore.fixture.run_fixture` is the source's `circuits/benchmark.run_fixture`,
with the engine replaced by this host.

To check the replacement, the source's own `benchmark.run_fixture` (with the source's `brain.Engine`) and the public
driver were run offline on the same synthetic observations, with network sockets disabled. There were nine inputs:
the source's `SyntheticFeed` in three modes, four `make_world` worlds, and exactly the E6 planted and null arms. Each
input was run both without a store and with a `CircuitStore` and fast research generations. The two outputs are
byte-identical (`acceptance_private_vs_public.json`). Every circuit hash-chain head, chain length and lineage agrees.
The E6 planted and null chain heads equal those of the engine-driven runs. `tests/test_braincore_provenance.py` re-runs
the public side for the fast inputs.

## 5. What was cut, and why

| Not included | Why |
|---|---|
| `degenbrain/brain.py` (engine) | imports the hosted-inference client, live bridge, hosted-model arm and private config; see section 4 |
| `degenbrain/circuits/benchmark.py`, `diagnose.py` | import the engine, a chain-RPC module and private config; replaced by `braincore.fixture` (benchmark) and not ported (diagnose) |
| `degenbrain/circuits/llm_sched.py`, `llmcirc.py` | hosted-model scheduling |
| `tournament.py`, `evolution_ai.py`, `model_lifecycle.py` | hosted-model arm (planned for a later release) |
| league product code (`league/service.py`, `auth.py`, `chain.py`, ...) | NFT / sign-in product; only the pure lineage read model is shipped |
| `fixtures/recorded_obol.jsonl` (used by the private circuit tests) | contains real chain addresses and an RPC host name; replaced by `braincore.feed` |
| `degenbrain/fairness.py` | research branch, not deployed; not included |
| two docstring lines | `circuits/store.py`: a hosted-inference gateway's name; `research_eval.py`: a count of production rows |

Private tests were ported where the test needs only the exported modules. Their bodies and assertions are verbatim;
only the harness changed (`tests/test_braincore_ported_*.py`, 146 tests). Tests that need the engine, hosted
inference, the HTTP server, the diagnose tool, the private chain fixture or private documentation were not ported.

## 6. Limitations

1. Synthetic data only. The worlds are simple. The planted structure (hot / cold / rug tokens) is deliberately strong.
2. The specialist votes are deterministic stand-ins (a fixed function of the signals), not model output.
3. The shadow paper books charge the immutable 2% per side of `risk.json`, and the exit rule is take-profit 6% /
   stop-loss 4%. Round-trip fees alone come close to the stop. In every E6 arm, every circuit candidate's closed shadow
   trades lose on average, so the circuits' own promotion check never promotes.
4. E6 uses one seed per arm. The tests repeat the controls for seed 2. The oracle control uses the hidden token type,
   so it is a check of the selection machinery, not a strategy.
5. Walk-forward outcomes use the research size (what the paper gate would allow at the decision quote), not the
   shadow books' fills.

**Note on `degenbrain/league/`.** Only the lineage model (`league/model.py`) and the package's `__init__.py` are released, both verbatim. The `__init__.py` docstring refers to `docs/LEAGUE.md` and to the Model Lineage League service; that service, its documentation and its access control are not part of this repository.
