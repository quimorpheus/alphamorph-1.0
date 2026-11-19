# AlphaMorph Research: Evaluation Integrity & Reproducibility Toolkit

> **Research Release 3 (r3), published by AlphaMorph Research: Reproducible Brain Interventions.** Adds the authentic engine `degenbrain/brain.py` behind a null model port, a private-vs-public engine acceptance check, single-decision counterfactual interventions on the exported Engine with a private-vs-public equivalence check, a deterministic full-engine replay with mismatch detection, and a pre-registered experiment E7 ([docs/INTERVENTIONS.md](docs/INTERVENTIONS.md), [PREREGISTRATION](experiments/E7_interventions/PREREGISTRATION.md)). Builds on r2 (Open Brain Core: brain-core circuits, E6, [docs/BRAIN-CORE.md](docs/BRAIN-CORE.md)), r1 (E4, E5, [technical report](docs/TECHNICAL-REPORT.md)) and r0. Code: Apache-2.0; documentation and results: CC-BY-4.0; synthetic fixtures: CC0 (see [NOTICE](NOTICE) and [DATA.md](DATA.md)).

Small, deterministic, standard-library-only tools for **checking the evaluation pipeline of rule-based paper-trading studies**, extracted from a larger private project. They address eight questions an outside reader should be able to test:

1. Can a replay ledger be shown to be intact, and is tampering detected? (E0)
2. How can an unvalidated market state produce phantom profit in a paper book, and how does a validator plus capped pricing stop it? (E1)
3. Does a strategy-search harness find an edge that was planted, and reject a world with none? (E2)
4. Are the published benchmark artefacts the ones that were produced, and what did they conclude? (E3)
5. Over many seeds, how often does the search promote something in a null world, find a planted edge, or promote a generator artefact, and does evolution beat random search at an equal budget? (E4)
6. What do the published artefacts record per class and per policy? (E5, `docs/BENCHMARK-TABLES.md`)
7. How do attention, memory, inhibition, Go/No-Go, conflict and threat, evolution and evidence-based selection interact in the brain-core circuits, and why was each decision accepted, inhibited or rejected? (E6, `tools/decision_trace.py`)
8. For one recorded decision of the exported engine, which single internal mechanism, when changed, changes the outcome, and does the exported engine behave like the private one? (E7, `tools/intervene.py`, `tools/engine_replay.py`)

**This release does not demonstrate profitable trading, successful evolutionary learning, or the project's full architecture.** The only performance numbers it contains are stored benchmark results in which no strategy beat its reference after costs.

## What each experiment shows and does not show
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

## Reproduce (Python >= 3.9, standard library only, no network, no credentials)
```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'        # unit tests (329), about 10-40 minutes (REPRODUCING.md)
bash reproduce.sh                                                  # E0-E7 against the stored expected outputs (E4: seeds 1-3; FULL_E4=1 for 50)
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py # imports and claims consistency
```
Details, interpreters and timings: [REPRODUCING.md](REPRODUCING.md). Claims and their evidence: [CLAIMS.md](CLAIMS.md). Methods and limits per experiment: [EXPERIMENTS.md](EXPERIMENTS.md).

## Layout
`degenbrain/` library (store and ledger, paper book, validator, cost model, `lab/`) · `tools/` (ledger verifier, checks, synthetic-parameter generator, release verifier) · `experiments/` E0-E7 · `docs/` (technical report, benchmark tables, brain-core guide, interventions guide) · `degenbrain/circuits/`, `degenbrain/braincore/` brain core and its synthetic harness · `fixtures/phantom/` synthetic token history · `results/` published benchmark artefacts · `tests/` · `hf/` artefact-card drafts.

## Provenance, AI assistance, security
[PROVENANCE.md](PROVENANCE.md) · [AI_ASSISTANCE.md](AI_ASSISTANCE.md) (the code and documents were produced with extensive AI assistance; that file states what has and has not been reviewed) · [DATA.md](DATA.md) · [SECURITY.md](SECURITY.md) · [CITATION.cff](CITATION.cff).

Not financial advice. Nothing here recommends buying or selling any asset.
