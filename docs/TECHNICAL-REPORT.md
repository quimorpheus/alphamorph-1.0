# Evaluation integrity for rule-based paper-trading research: six reproducible checks and a negative result

**AlphaMorph Research. Technical report accompanying Research Release 1 (r1).** Unsigned release; verify it with the hashes published on both distribution channels (`RELEASE-KEYS.md`). Developed with extensive AI assistance (`AI_ASSISTANCE.md`). This report has not been peer reviewed.

## Abstract
Paper-trading studies can report gains that come from the evaluation pipeline rather than from the strategy. Examples are a ledger that can be edited after the fact, prices taken from market states that cannot be traded, and a strategy search that promotes whatever happens to pay on validation data. This release provides small, deterministic, standard-library-only tools and six experiments (E0–E5) that test each of these failure modes. They run on synthetic data or on already-published artefacts.

- A hash-chained ledger detects every tamper tested (E0).
- An unvalidated post-graduation reserve state turns a 20,000-micro paper position into a 1,680,000-micro close; a validator with capped pricing removes it (E1).
- Over 50 seeds, the lab's strategy search promoted nothing in a true-null synthetic world (0/50; 95% upper bound 7.1%) and found a planted edge in 42/50 seeds (E2, E4).
- Given the same number of evaluated genomes, evolutionary search was **not** significantly better than random search. Champions with a positive holdout lower bound: 31/50 vs 23/50, McNemar exact p = 0.18; paired holdout comparisons: 21 vs 14, sign test p = 0.31 (E4).
- The search also promoted a mechanical artefact of the data generator in about half the seeds (E4).
- Four archived benchmark runs record no improvement over the baseline, and most model-following policy cells carry too little evidence to compare (E3, E5).

No result in this release shows profitable trading, successful evolutionary learning or the behaviour of the private system.

## 1. Scope
The tools were extracted from a larger private project that studies rule-based and model-assisted paper trading on a token launchpad. The private engine, its data and its infrastructure are not part of this release. Every number below can be reproduced from this repository (`bash reproduce.sh`; `FULL_E4=1` for all 50 E4 seeds), except where it is marked as copied from an archived artefact.

## 2. Experiments
**E0 Ledger integrity.** A synthetic 200-entry ledger chained as `hash = sha256(prev + canonical(entry))` verifies read-only. Three tampers are each detected at the first offending sequence number: a flipped body byte (seq 117), swapped content (seq 40) and a deleted row (seq 150). The head is identical on CPython 3.9, 3.12 and 3.14.

**E1 Phantom pricing.** On a fully synthetic graduation-shaped history, a close priced on the end-of-block state after graduation (vToken = 0) pays the whole virtual quote reserve under legacy pricing. That is 1,680,000 micro on a 20,000-micro position, a profit of +1,626,380, about 81 times the cost. Capped pricing pays 0, and the validator flags exactly the five phantom-shaped rows. This shows the mechanism only; whether it occurred in real data is not reproduced here (CLAIMS C5).

**E2 Strategy-lab self-check (seed 1).** In a planted-edge world the lab promotes 3 genomes, and the champion's held-out value per opportunity is +12.1 micro-ETH (95% CI 2.3 to 21.9). In a true-null world it promotes nothing.

**E4 Many-seed search controls.** Seeds 1–50 were run in three synthetic worlds:
- *planted*: some tokens have a predictive buy-share pattern;
- *null*: iid trades with creator inventory, so no rule can beat the fees;
- *losing*: iid trades, but sells are capped by the inventory bought so far, which produces an upward drift for very young tokens.

Each seed and world was searched two ways:
- **Evolution:** the E2 search (population 24, 6 generations).
- **Random search:** evaluates exactly as many distinct genomes as evolution evaluated for that seed and world (mean about 111), with the same ranking key, eligibility floor and promotion rule (validation 95% lower bound > 0, at least 20 distinct tokens, concentration limit); the holdout is never used for selection.

Each method's champion is scored once on an untouched holdout window.

| World | Method | Seeds with a promotion | Champions with holdout 95% LCB > 0 | Median champion holdout (micro-ETH/opportunity) |
|---|---|---|---|---|
| null | evolution | 0/50 (95% CI 0–7.1%) | 0/50 | – |
| null | random | 0/50 (95% CI 0–7.1%) | 0/50 | – |
| planted | evolution | 42/50 (95% CI 71.5–91.7%) | 31/50 (95% CI 48.2–74.1%) | +12.9 |
| planted | random | 42/50 (95% CI 71.5–91.7%) | 23/50 (95% CI 33.0–59.6%) | +6.2 |
| losing | evolution | 27/50 (95% CI 40.4–67.0%) | 18/50 (95% CI 24.1–49.9%) | – |
| losing | random | 21/50 (95% CI 29.4–55.8%) | 12/50 (95% CI 14.3–37.4%) | – |

The intervals are Wilson 95% intervals over seeds.

*Paired comparisons (planted world, same seeds):*
- Champions with LCB > 0: evolution only 18, random only 10, both 13; McNemar exact p = 0.18.
- Where both methods promoted (35 seeds), evolution's champion had the higher holdout mean in 21 and random's in 14; sign test p = 0.31.

Point estimates favour evolution, but neither test is significant at 50 seeds. We therefore do not claim that evolution beats random search (CLAIMS C16: Negative).

*The generator artefact:* in the 'losing' world, inventory-capped sells create a real, exploitable drift in the simulated prices, and both methods promote rules that exploit it. Relative to the simulator this is not an error of the search: the search finds what pays. It does show that any structural artefact of a data source will be promoted, and will survive a holdout drawn from the same source. Data-validity checks such as E1 must therefore come before the search, not after it.

**E3 Benchmark artefact integrity.** Four archived benchmark runs match their recorded hashes. Every run's overall verdict is `NO_IMPROVEMENT`. Class-B (evolving rule) paper-executed mean return per closed trade is negative, with the 95% interval below zero, in every run and window. The benchmark was not re-run; its input database is private.

**E5 Benchmark tables.** `docs/BENCHMARK-TABLES.md` copies the TEST-window figures of all 885 policy rows across the four runs, with the benchmark's own evidence labels. Of the 98 cells for class C (policies that follow a named model inside AlphaMorph's own prompt, inputs and risk and exit rules), 5 have enough paper-executed trades for the label `OK`, and 19 have an `OK` counterfactual. The rows evaluate AlphaMorph policies, not models, providers or hosts, and no ranking is implied.

## 3. Reproduction
Everything is standard-library Python ≥ 3.9 with no network access. The unit tests, `reproduce.sh` and `tools/claim_check.py` have passed on CPython 3.9.6, 3.12.3 and 3.14.0 on macOS arm64. They also passed in a Linux virtual machine (Alpine 3.24, aarch64, CPython 3.14.10/musl), where they were run on the R0 files downloaded from both public channels. The Linux run of this exact release is recorded in `REPRODUCING.md`. These are the project's own runs, not independent reproductions.

## 4. Limitations
1. Synthetic worlds and synthetic cost parameters (E1, E2, E4). One search budget, and one holdout window per seed.
2. The benchmark (E3, E5) covers about five days of a falling market on one launchpad. Its artefacts are redacted, and its input data is private.
3. 50 seeds give limited power. The evolution-vs-random difference could be real but small; it is not established.
4. The private engine and the model-following policies are not included, and none of their behaviour is reproduced here. (From R2 the circuit components are included and run on synthetic data, see docs/BRAIN-CORE.md and E6. The benchmark's circuit policies in E3/E5 were not re-run. From R3 the engine itself, `degenbrain/brain.py`, is included behind a null model port and runs on synthetic data only, see docs/INTERVENTIONS.md and E7; the model-following policies remain private.)
5. The model identifiers in the artefacts are strings recorded at run time. They do not fix the snapshot, variant or host.

## 5. What would change these conclusions
More seeds and search budgets (E4). A replay of the full engine with the E1 validator applied. Evolution against random search on real, validated data. Replication on another regime or venue.

## 6. Licences and attribution
Code is Apache-2.0. Documentation and results are CC-BY-4.0, attributed to "AlphaMorph Research". Synthetic fixtures are CC0-1.0. See `NOTICE` and `DATA.md`.
