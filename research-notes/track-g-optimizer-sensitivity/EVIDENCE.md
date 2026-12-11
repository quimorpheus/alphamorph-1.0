# Evidence dictionary — aggregate.csv

`aggregate.csv` has one row per reported contrast or quantity, 92 rows in total. Row ids are stable and are cited by CLAIMS.md. All rows are **exploratory results on development data**. The file uses UTF-8 and comma separation, with a single header row. Numbers use an ASCII minus sign.

## Columns

| Column | Meaning |
|---|---|
| `row_id` | Stable identifier. The prefix gives the study: `T1-…` = G-CTSQ-T1, `H1-…` = G-CTSQ-H1, `X1-…` = G-CTSQ-X1, `CM-…` = G-CMALES1, `P1-…` = G-PROPOSE1, `P3-…` = G-PROPOSE3. |
| `study` | Public study identifier. |
| `stage` | Study stage, e.g. confirmation, development selection, S4, stage HR. |
| `setting` | Stratum or condition: poor or near-competent targets; measurement condition C2 or C3; incumbents; budget multiplier. |
| `contrast` | What is compared. "X minus Y" means positive values favour X. |
| `declared` | Whether the contrast was declared before the data were seen (`declared`, `declared primary`), or is secondary, post hoc, descriptive, a projection, or retracted. |
| `metric` | The quantity estimated. |
| `unit` | The unit of `estimate` and of the intervals (see Units below). |
| `estimate` | Point estimate. For task-count contrasts this is the net count, i.e. wins minus losses. |
| `ci_low`, `ci_high`, `interval` | Primary interval and its type. |
| `ci2_low`, `ci2_high`, `interval2` | Secondary interval and its type, where one exists. |
| `n`, `n_unit` | Number of analysis units and what they are: lineages, paired blocks, tasks, or incumbent-task pairs. |
| `wins`, `losses` | Program-synthesis rows only. Discordant tasks solved by the first-named arm only (wins) or by the second only (losses). |
| `p_value`, `p_test` | p-value and test, where reported. |
| `per_unit` | Per-lineage or per-incumbent breakdown, or a beats-reference count. |
| `net_equal_compute` | Program-synthesis rows only. The same contrast when both arms are cut to equal compute (per incumbent, or pooled). |
| `rule_outcome` | Outcome under the study's declared decision rule, with qualifications. |
| `finding_class` | `negative`, `inconclusive`, `conditional` or `positive-scoped`, as defined in CLAIMS.md. |
| `notes` | Context needed to read the row. |

## Units and sign conventions

- **Normalized log10-gap units** (T1-, H1-, X1- and CM- rows).
  - Successor quality is measured from terminal optimality gaps on a normalized log10 scale. Smaller gaps are better, and the sign is chosen so that higher quality is better.
  - *Signed successor gain* is the successor's quality minus its target's quality.
  - Rows report **differences in signed successor gain** between two makers on the same paired blocks; positive values favour the first-named maker.
  - The `CM-COMP-*` rows instead report differences in *ordinary competence*, i.e. how well the optimizer itself optimizes, on the same scale.
  - These units belong to the same family as the December 8 Track G report, but the harness differs, so values are not directly comparable across the two reports.
- **Tasks** (P1- and P3- rows). The metric is tasks solved. A *net* contrast counts tasks solved by the first arm but not the second, minus the reverse.
  - P1 S4 rows pool 3 incumbents × 294 truth tasks, i.e. 882 incumbent-task pairs. Their interval is a 95% interval for the pooled net **per 100 incumbent-task pairs**, so it uses a different scale from `estimate`.
  - P3 rows count *validated* solves. A solution counts only if it agrees on withheld terms, and evaluation failures are never counted as validated.
- **Probability** rows give simulated power (H1-PW-*) or gate acceptance rates (P1-S4-GATE-*).
- **Budget multipliers**: "8x" means 8 times the reference maker's evaluation budget. "3x" means 3 times the base compute budget per run.

## Interval types

- **Hierarchical bootstrap 95%** (T1- rows): resamples lineages and blocks jointly, with shared block indices to preserve pairing.
- **t(3) 95%** (T1- rows): over the 4 lineage-level contrasts.
- **Block bootstrap 95%** and **t 95%** (H1-, X1- and CM- rows): over paired blocks.
- **"Confirmed"** (optimizer studies): both intervals exclude 0. T1 "directional claims" use the same two-interval rule.
- **Exact one-sided sign test** (P1- and P3- rows): on discordant tasks. "Established" in P1 S4 means a pooled p < 0.05, at least 2 of 3 incumbents positive, and none significantly negative. P3 stage HR applies Holm adjustment over 3 hypotheses.
- Rows marked **post hoc** report nominal p-values that are not adjusted for selection.

## What is withheld

The following are not published:
- maker, proposer and optimizer implementations, and their parameters;
- the program-synthesis search substrate and its configurations;
- the generated task source, together with its generation rule, filters, sizes, panels and seeds;
- evaluation harnesses and task sets;
- per-seed, per-block, per-lineage-vector and per-task records;
- search traces;
- the analysis code.

Each row is an aggregate drawn from the study records.

## Reproducibility

The results are **not independently reproducible** from this package, because the implementations, task sources and raw records listed above are withheld. The numbers were cross-checked internally: a separate internal verification pass recomputed them from the study records. This is not external peer review, human review or independent reproduction.

## Licence

`aggregate.csv`, the figures and these documents are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribution: "AlphaMorph Research".
