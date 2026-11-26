# Architecture

```
fixtures/phantom/synthetic_graduation.json -> quality.Tracker (validator) --+
                                              paper.Book (paper pricing) ---+--> experiments/E1
degenbrain.store.Ledger (hash chain) -> store.verify_ledger / tools/ledger/verify_ledger.py -> experiments/E0
degenbrain.lab: synth -> features -> evaluate -> folds -> stats -> evolve -> `python -m degenbrain.lab synth-check` (E2)
results/bench_run_N.json.gz + .meta.json -> experiments/E3
```
| Module | Role |
|---|---|
| `degenbrain/store.py` | SQLite store; `Ledger` (append-only, `hash = sha256(prev + canonical(entry))`); `verify_ledger` (read-only; first bad seq and field) |
| `degenbrain/paper.py` | Paper book and bonding-curve pricing, including the capped sell used when a validator supplies `quote_floor` |
| `degenbrain/quality.py` | Observation validator (`Tracker`): rejects reserve states that cannot have been traded against |
| `degenbrain/execmodel.py` | Gas and latency model (synthetic parameters in this release) |
| `degenbrain/lab/` | Offline strategy lab: genomes, point-in-time features with a leakage guard, evaluator, purged walk-forward folds, token-clustered statistics, population search, synthetic worlds |
| `degenbrain/seeds.py` | The seed strategies used as baselines |
| `degenbrain/config.py`, `risk.json` | Hash-pinned paper risk limits (reduced from the project's full configuration) |

From R2 the brain core is included: `degenbrain/circuits/`, `ensemble.py`, `evolution.py`, `selection.py`, `evidence_rule.py`, `research_eval.py`, `epoch.py`, `bench_stats.py`, the lineage read model, and the synthetic harness `degenbrain/braincore/` (docs/BRAIN-CORE.md). From R3 the engine (`brain.py`) is included behind a null model port (`degenbrain/modelport.py`, docs/INTERVENTIONS.md). Not in this release: the hosted-model path behind that port, the tournament module, the HTTP service, and every live-execution, signing, wallet and treasury component. Nothing here opens a network connection or handles a key (`tools/check_stdlib_only.py`). No module uses the wall clock or unseeded randomness for results.
