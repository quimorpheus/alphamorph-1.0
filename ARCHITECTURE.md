# Architecture

This repository is a curated public export of selected modules from a larger private project (PROVENANCE.md). This page has three parts: what the public code contains, how the experiments use it, and what is deliberately absent.

## Layers
```
evaluation-integrity layer (r0-r1)
  fixtures/phantom/synthetic_graduation.json -> quality.Tracker (validator) --+
                                                paper.Book (paper pricing) ---+--> experiments/E1
  degenbrain.store.Ledger (hash chain) -> store.verify_ledger / tools/ledger/verify_ledger.py -> experiments/E0
  degenbrain.lab: synth -> features -> evaluate -> folds -> stats -> evolve -> `python -m degenbrain.lab synth-check` (E2, E4)
  results/bench_run_N.json.gz + .meta.json -> experiments/E3, E5

brain core (r2) and engine (r3)
  degenbrain.circuits (genome model, integer engine, memory, learning, evolution) + selection / evidence_rule / research_eval
      -> degenbrain.braincore (synthetic feed and harness, traces, interventions) -> experiments/E6, E7
  degenbrain.brain.Engine (deterministic engine) <- degenbrain.modelport (null model port: no hosted model)
      -> tools/engine_replay.py, tools/intervene.py -> experiments/E7

studies on the published code (r8-r10)
  E8  memory study re-run through published modules only (public_boot.py verifies 66 pinned files)
  E9  evaluator-contract battery (synthetic clustered nulls, contract-breaking mutants)
  E10 controlled task environment (evaluator/ hidden from searchable/) driving the circuit engine read-only
  E11 cf2/ task family, agent, search arms, safety admission, sealed held-out sets (commit-reveal), statistics
  E12 acra.py driver + cb1/ (task family, budget guard, reference and baseline policies, decision layer, sealed held-out shifts)
  E13 acra2/ (exploratory economic-perception agent, isolation guard, pilot tools)
```

## Library modules
| Module | Role |
|---|---|
| `degenbrain/store.py` | SQLite store; `Ledger` (append-only, `hash = sha256(prev + canonical(entry))`); `verify_ledger` (read-only; first bad seq and field) |
| `degenbrain/paper.py` | Paper book and bonding-curve pricing, including the capped sell used when a validator supplies `quote_floor` |
| `degenbrain/quality.py` | Observation validator (`Tracker`): rejects reserve states that cannot have been traded against |
| `degenbrain/execmodel.py` | Gas and latency model (synthetic parameters in this release) |
| `degenbrain/lab/` | Offline strategy lab: genomes, point-in-time features with a leakage guard, evaluator, purged walk-forward folds, token-clustered statistics, population search, synthetic worlds |
| `degenbrain/seeds.py` | The seed strategies used as baselines |
| `degenbrain/config.py`, `risk.json` | Hash-pinned paper risk limits (reduced from the project's full configuration) |
| `degenbrain/circuits/` | Circuit brain core: genome model, deterministic integer engine (attention, inhibition, Go/No-Go, conflict and threat), memory, learning, bounded evolution, shadow hook (docs/BRAIN-CORE.md) |
| `ensemble.py`, `evolution.py`, `selection.py`, `evidence_rule.py`, `research_eval.py`, `epoch.py`, `bench_stats.py`, `league/model.py` | Ensemble voting, rule-genome evolution, evidence-based selection, evaluation helpers, epoch bookkeeping, benchmark statistics, lineage read model |
| `degenbrain/brain.py`, `modelport.py` | The engine (from r3) behind a null model port: no hosted model is called (docs/INTERVENTIONS.md) |
| `degenbrain/braincore/` | Synthetic harness: feed, fixture, host, experiment runner, decision traces, interventions, engine record and replay |

The experiment folders hold study-specific code (for example E10 `evaluator/` and `searchable/`, E11 `cf2/`, E12 `cb1/`, E13 `acra2/`). Those folders import from `degenbrain/` but never the reverse.

## Properties the tests and release checks cover
- Only standard-library imports (`tools/check_stdlib_only.py`, `tests/test_stdlib_only.py`).
- Results are deterministic. No module uses the wall clock or unseeded randomness for results. Stored outputs are compared byte for byte or within a stated tolerance (`reproduce.sh`).
- Hidden information stays hidden. E10 searchable code cannot import evaluator internals, and E11 search code cannot import the sealed sets (AST tests).
- Where files are written (a description of the code, not a security boundary). The tests, E0 and `reproduce.sh` write only under the system temporary directory. The documented commands of E8, E9, E10, E11, `tools/e11_heldout_recompute.py` and `tools/e12_archival_reproduction.py` write to the output or scratch directory you pass; other scripts have other defaults, among them E12 `acra.py` (`--out` defaults to `run/` inside the checkout; `seal` and the registered stages use the seal directory outside it), E12 `probe/p0_validity.py` (writes next to itself) and E13 `acra2/tools/pilot.py` (its required output argument), listed in REPRODUCING.md; the re-computation tool creates a new temporary directory if none is given and refuses one inside the repository. Nothing is written into the checkout: a clean clone stays unchanged after the full unit suite and `reproduce.sh`. This was verified for r10.1 by the project's runs on three interpreters, recorded with the release record; the unit tests do not check it.
- E11 `cf2/sealed.py` has no default seal directory since r10.1 (it had one in r9 and r10). `tests/test_r10_1_maintenance.py` checks this on a copy of `cf2/` inside a temporary sandbox. With `AM0041_SEAL_DIR` unset, the module has no seal path, `create_seal`, the salt loader and `open_set` raise, and `openings()` returns an empty list. Before calling any seal function, the test checks that every seal path resolves inside the sandbox, and a Python audit hook refuses ordinary path-based writes outside it. These tests detect regressions involving misdirected seal paths and ordinary path-based writes. Their instrumentation is not a security boundary against arbitrary code running in the same process, including native extensions, directory-handle operations or deliberate interference with the guard (see that file's docstring).
- E12 `cb1/sealed4.py` is registered code and is unchanged: its default seal directory lies five directories above the file, outside the checkout (PROVENANCE.md, Research Release 10). Its seal functions are not called by the tests, `reproduce.sh` or `tools/e12_archival_reproduction.py`; set `AM0054_SEAL_DIR` before calling them by hand. The registered stages of `acra.py` refuse that variable, and the module's check against earlier seal names is an `assert`, skipped under `python -O` (REPRODUCING.md).

## Deliberately absent
The following are not in this repository and are not described here beyond their absence:
- the hosted-model path behind the model port;
- the tournament and model-lifecycle modules;
- the HTTP service and its control API;
- every live-execution, signing, wallet, treasury and receipt component;
- deployment and operations material;
- the fitted execution parameters and every real-trade aggregate.

The engine's optional hook attributes (`live_hook`, `model_worker` in `degenbrain/brain.py`) are unset by default, and nothing in this repository sets or implements them.
