# Evidence dictionary — aggregate.csv

`aggregate.csv` has one row per reported contrast or quantity, plus one row per cell of the evidence map in Figure 1. Row ids are stable and are cited by CLAIMS.md. All rows are **exploratory results on development data**. The file uses UTF-8 and comma separation, with a single header row. Numbers use an ASCII minus sign.

## Columns

| Column | Meaning |
|---|---|
| `row_id` | Stable identifier. `PC-…` = G-PROC1 (bin packing), `EA-…` = G-EXPACQ (HPO-B, BBOB), `MAP-…` = evidence-map cell. |
| `line` | Line of study: `learned-optimizers`, `hybrid-optimizer-class`, `proposal-priors`, `search-strategies`, `improvement-procedures`, `experimentation-knowledge`. |
| `study` | Public study identifier, or `synthesis` for evidence-map rows. |
| `stage` | Study stage, e.g. S0–S3, T/T2 diagnostic, feasibility, EX1, G1, LOC, LC1, or "verification" for analyses added by the verification pass. |
| `data_class` | `dev` = development data used for design, selection or diagnostics; `fresh-dev` = development families, tasks or instances not used before that stage (never-used families, fresh target instances), but not a sealed held-out set. No row uses held-out confirmation data. |
| `contrast` | What is compared. "X minus Y" means the difference X − Y. For evidence-map rows: a short description of the cell. |
| `declared` | `declared primary`, `declared`, `declared secondary`, `post hoc`, `descriptive`, `verification analysis` (added by the verification pass), or `synthesis`. |
| `metric` | The quantity estimated. |
| `unit` | Unit and sign convention of `estimate` and the intervals (see below). |
| `estimate` | Point estimate. |
| `ci_low`, `ci_high`, `interval` | Primary interval and its type. |
| `ci2_low`, `ci2_high`, `interval2` | Secondary interval and its type, where one exists. |
| `n`, `n_unit` | Number of analysis units and what they are. |
| `p_value`, `p_test` | p-value and test, where reported. |
| `budget_basis` | The matched-budget basis of the comparison. |
| `transfer_category` | Category of Figure 1: `repair`, `configuration`, `solution-transfer`, `operator-frequency`, `within-family-knowledge`, `cross-mechanism`, `self-experience-or-recursion`, `beyond-competent-reference`, or `measurement` (calibration and reliability rows). |
| `map_status` | Evidence-map rows only: `shown`, `conditional`, `conventional` (present, but reproduced by a conventional method or fixed setting), `not-shown` (a failure to demonstrate, not evidence of equivalence or of absence of an effect), `retracted`, `not-tested`. |
| `finding_class` | `positive-scoped`, `conditional`, `inconclusive`, `negative` or `retracted`, as defined in CLAIMS.md. |
| `evidence` | Evidence-map rows only: the supporting `row_id`s, or the published Track G report the classification summarizes. |
| `notes` | Context needed to read the row. |

## Units and sign conventions

- **Bin packing (`PC-` rows)**: percentage points (pp) of bins saved relative to best fit, measured on 400 fresh instances per family that no search saw. Positive is better; "X minus Y" positive favours X. T/T2 rows use top-5 precision (share of the 5 highest-ranked edits that improve the parent) and gain@5 (best improvement among those 5 edits, in pp of bins relative to the parent).
- **HPO-B (`EA-F-`, `EA-EX1-`, `EA-G1-` rows)**: normalized regret as defined by the benchmark, averaged over the stated trials (AUC1–10, or 1–50 in the feasibility rows). **Lower is better; negative differences favour the first-named arm.**
- **BBOB (`EA-LOC-`, `EA-LC1-` rows)**: mean log10 regret over trials 1–20 (LOC) or 1–45 (LC1). Lower is better; negative differences favour the first-named arm. LOC and LC1 values are not comparable with each other (different successors, budgets and windows).
- **Counts, proportions, ratios and query savings** are labelled in `unit`.
- **Evidence-map rows** carry no estimate. They classify existing results. For the four lines published earlier they summarize [the December 8 report](https://alphamorph.si/track-g.html) and [the December 11 report](https://alphamorph.si/track-g-optimizer-sensitivity.html) without restating their numbers.

## Interval and test types

- **Bin packing S0**: t(17) 95% over 18 cells. **S1, S2**: normal 95% over paired cells (exact-t bounds differ by at most 0.01 pp). **S3**: t 95% over cells; a family-level interval is given where the cells of a family share fresh instances. Holm adjustment over the declared primaries of each stage.
- **T/T2**: bootstrap 95% clustered by parent heuristic.
- **HPO-B**: dataset-cluster bootstrap 95% (feasibility, EX1); G1 uses 97.5% crossed bootstrap intervals over datasets and collection runs, with a secondary interval that also resamples the 16 search spaces.
- **BBOB**: crossed bootstrap 95% over 24 functions and collection or knowledge replicates; secondary 5-group cluster bootstrap (coarse and anticonservative).
- Rows marked **post hoc** or **verification analysis** report nominal intervals that are not adjusted for selection.
- **Correlation** (PC-S0-RETEST): Pearson correlation of improver means between replicate 0 and the other replicates, over 16 improvers; it describes measurement reliability and is not a causal statement.

## What is withheld

- the language for improvement procedures and its implementation, the procedures themselves, and the acquired libraries and archives;
- the heuristics found, including those proposed by the language model, and the prompts;
- optimizer and learner implementations and their settings;
- task and instance generators, family lists and seeds;
- collector histories and per-run, per-task and per-instance records;
- analysis code. The figure script `figures.py`, which reads only `aggregate.csv` and draws the three figures, is included.

Each row is an aggregate drawn from the study records. Public benchmarks (HPO-B v3, BBOB/COCO) and public methods (best fit, the published FunSearch OR heuristic, GP-EI, CMA-ES) are named because they define the setting.

## Reproducibility

The results are **not independently reproducible** from this package, because the implementations, generators and raw records listed above are withheld. The numbers were recomputed internally by a separate verification pass from the study records. This is not external peer review, human review or independent reproduction. The three figures can be regenerated from `aggregate.csv` with `figures.py` (Python 3 with matplotlib).

## Licence

`aggregate.csv`, the figures and these documents are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); `figures.py` is released under the Apache License 2.0, like the repository code. Attribution: "AlphaMorph Research".
