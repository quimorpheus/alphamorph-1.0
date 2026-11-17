# AlphaMorph Research: Evaluation Integrity & Reproducibility Toolkit

> **Research Release 0 (r0), published by AlphaMorph Research.** Code: Apache-2.0; documentation and results: CC-BY-4.0; synthetic fixtures: CC0 (see [NOTICE](NOTICE) and [DATA.md](DATA.md)).

Small, deterministic, standard-library-only tools for **checking the evaluation pipeline of rule-based paper-trading studies**, extracted from a larger private project. They address four questions an outside reader should be able to test:

1. Can a replay ledger be shown to be intact, and is tampering detected? (E0)
2. How can an unvalidated market state produce phantom profit in a paper book, and how does a validator plus capped pricing stop it? (E1)
3. Does a strategy-search harness find an edge that was planted, and reject a world with none? (E2)
4. Are the published benchmark artefacts the ones that were produced, and what did they conclude? (E3)

**This release does not demonstrate profitable trading, successful evolutionary learning, or the project's full architecture.** The only performance numbers it contains are stored benchmark results in which no strategy beat its reference after costs.

## What each experiment shows and does not show
| ID | Shows | Does **not** show |
|---|---|---|
| E0 ledger integrity | A synthetic 200-entry hash chain verifies read-only; a byte flip, swapped content or a deleted row is detected at the first bad sequence number. Same head on CPython 3.9, 3.12, 3.14. | Anything about a production ledger. |
| E1 phantom pricing | On a **fully synthetic** graduation-shaped token history, legacy pricing pays the whole virtual quote reserve (1,680,000 micro on a 20,000-micro position, +1,626,380) and capped pricing pays nothing; the validator flags the five phantom-shaped rows. | That the artefact occurred in real data, or any real-data figure (withheld: CLAIMS C5). |
| E2 synthetic controls | The lab promotes 3 genomes with a positive held-out interval in a planted-edge world and none in a null world (seed 1). | A market edge, or a false-positive rate (one seed only). |
| E3 artefact integrity | The four published benchmark artefacts match their recorded hashes; every run's overall verdict is `NO_IMPROVEMENT`. | A rerun of the benchmark (needs a private database), or the integrity of the unredacted originals. |

## Reproduce (Python >= 3.9, standard library only, no network, no credentials)
```bash
python3 -m unittest discover -s tests -t . -p 'test_*.py'        # unit tests, about 2 minutes
bash reproduce.sh                                                  # E0-E3 against the stored expected outputs
python3 tools/check_stdlib_only.py && python3 tools/claim_check.py # imports and claims consistency
```
Details, interpreters and timings: [REPRODUCING.md](REPRODUCING.md). Claims and their evidence: [CLAIMS.md](CLAIMS.md). Methods and limits per experiment: [EXPERIMENTS.md](EXPERIMENTS.md).

## Layout
`degenbrain/` library (store and ledger, paper book, validator, cost model, `lab/`) · `tools/` (ledger verifier, checks, synthetic-parameter generator, release verifier) · `experiments/` E0-E3 · `fixtures/phantom/` synthetic token history · `results/` published benchmark artefacts · `tests/` · `hf/` artefact-card drafts.

## Provenance, AI assistance, security
[PROVENANCE.md](PROVENANCE.md) · [AI_ASSISTANCE.md](AI_ASSISTANCE.md) (the code and documents were produced with extensive AI assistance; that file states what has and has not been reviewed) · [DATA.md](DATA.md) · [SECURITY.md](SECURITY.md) · [CITATION.cff](CITATION.cff).

Not financial advice. Nothing here recommends buying or selling any asset.
