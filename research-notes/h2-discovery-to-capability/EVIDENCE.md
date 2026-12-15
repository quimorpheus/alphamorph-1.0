# Evidence dictionary: From Discovery to Capability: Reusing Programs to Solve New Problems

`aggregate.csv` has one row per reported contrast, plus arm-level count rows (`level: …`) and diagnostic rows used in the text and figures. All values were copied from the study records by a script; no value was typed by hand. Licence: CC BY 4.0, AlphaMorph Research. The included `figures.py` is released under the Apache License 2.0, like the repository code.

## Columns

| Column | Meaning |
|---|---|
| `id` | Row identifier, cited in `CLAIMS.md` and the report. |
| `study` | H-CONF1, H-TRANS3, H-TRANS3-S (supplementary repeat of the H-TRANS3 primary contrast on later OEIS entries), H-ENDO1, H-ENDO2 or H-ENDO3. |
| `stage` | Part of the study: confirmation, supplementary confirmation, secondary, robustness, retention, acquisition, replicate, downstream, mechanism, matching diagnostic, arm level, structure (tasks that do or do not share a coarse program shape with the external program corpus), programme-wide adjustment. |
| `data_class` | `held-out`: a panel never opened by any study before this one and opened once for a pre-declared test (H-CONF1 synthetic panel; H-TRANS3 OEIS panel; H-TRANS3-S later-entry OEIS panel). `dev`: previously opened development data, including the H-TRANS3 panel when it was reused after opening. |
| `solve_standard` | Outcome standard behind the row's counts (see Outcome definitions): `confirmed` (visible and withheld terms reproduced), `development` (all available terms of an opened development sequence reproduced; no separately withheld block), `n/a` (the row does not count solves, for example correctness, panel or throughput rows). |
| `panel` | Plain description of the task set. |
| `contrast` | `ARM vs REF`; a positive net favours ARM. Arm labels are defined in the report, section 2. |
| `n`, `unit` | Denominator and its unit: tasks (default), families (H-TRANS3-S: one task per family), task-history pairs, task-corpus pairs, accepted programs, visible-term solves, gained tasks, second-round discoveries, targets beyond OFF, scheduled admissions. Pooled H-ENDO rows use 1,763 targets (two histories). |
| `n_families` | Number of related-task families used by the clustered test (generator templates for synthetic tasks; predefined related-sequence families for OEIS). |
| `arm_count`, `ref_count` | Tasks solved by each arm under the row's `solve_standard`, or the count named in `contrast`. Empty when the study reported only the paired counts. |
| `gained`, `lost`, `net` | Tasks solved by ARM and not REF; by REF and not ARM; `net` = gained − lost. |
| `ci_low`, `ci_high` | 95% interval of `net` (see `interval`). Empty if none was reported. |
| `interval` | `CT95` (H-TRANS3-S): pre-declared 95% t interval (7 degrees of freedom) of the paired difference in confirmed-solve proportion over eight matched chunks, multiplied by the number of families to express it on the `net` scale; the report gives it in percentage points. `FB95`: family (cluster) bootstrap 95% percentile interval of the net, as declared by each study (2,000 resamples where the study states the number). `FB95r`: the same interval as recomputed by the verification pass (H-ENDO3; endpoints of approximate bootstrap intervals can differ by one between computations). `none`: no interval. |
| `test` | `CSF2` (H-TRANS3-S): exact two-sided sign-flip test over the eight chunk nets. `FSF1-H3`: exact one-sided family-clustered sign-flip permutation test of per-family nets in the claimed direction, Holm-adjusted over three primary hypotheses (H-CONF1; for the contradicted hypothesis the reverse-direction p is shown). `FSF1`: the same test, one-sided, unadjusted. `FSF2-H2` / `FSF2-H4`: exact two-sided family sign-flip test, Holm-adjusted over two / four tests. `FSF2`: exact two-sided family sign-flip, unadjusted. `ST1`: exact one-sided task-level sign test on discordant tasks. `Holm5`: Holm adjustment across the five H-ENDO primary tests, re-derived for this report from the reported exact p-values. `none`: descriptive. |
| `p_value` | p-value of `test` (adjusted where the code says so), rounded to four significant digits (three below 0.001). |
| `threshold_net` | Minimum meaningful net frozen before the data were opened. H-CONF1 also required a solve ratio of at least 1.05. |
| `frozen_rule` | Whether the pre-declared decision rule was met: `met`, `met (small)` (significant before any programme-wide adjustment, positive, below the meaningful threshold; classed inconclusive in this report as a small exploratory estimate), `not met`, `reverse` (significant in the opposite direction), `n/a`. |
| `budget_basis` | What was held equal between the arms: equal processor time per run (default), equal evaluations, or a stated exception. |
| `finding_class` | Class used in this report: `confirmed`, `contradicted`, `positive-scoped`, `inconclusive`, `descriptive`. |
| `note` | Context needed to read the row. |

## Outcome definitions

- **Confirmed solve** (`solve_standard` = `confirmed`; H-CONF1 and H-TRANS3 panels, and the H-ENDO1 downstream runs on the reopened H-TRANS3 panel): the program reproduces every visible term and every withheld term.
- **Development solve** (`solve_standard` = `development`; H-ENDO1–3 acquisition targets, including the H-ENDO1 calibration replicate): the program reproduces every available term of the development sequence; these sequences have no separate withheld block, so this standard is weaker than a confirmed solve.
- **Accepted program** (row CONF1-13): a program accepted during a run because it reproduced every visible term; counted once per run, so the same task can be counted in several runs and arms. Evaluation failures are inside this denominator.
- **Incorrect withheld value**: a computable withheld term differs (a false discovery). Never counted as a solve.
- **Evaluation failure**: the program matches every computable term but cannot be evaluated to the last withheld term. Never counted as a solve.

## Sign conventions and units

Positive `net` favours the first-named arm. Counts are tasks unless `unit` says otherwise. Percentages in Figure 3 are `net / n × 100`. Throughput rows (`ENDO3-E*`) give evaluated programs per processor-second; size rows (`ENDO3-S*`) give median program size in the program language's node units.

## Withheld items

Search implementation, building-block construction and admission rules, search guidance and its fitting, validation settings, the synthetic task generator and its release structure, the inherited corpus and its source files, panel contents and identifiers, the list of solved sequences, per-task and per-program records, run configurations and seeds.

## Reproducibility

The aggregate table, figures and text are reproducible from each other (the figures are generated only from `aggregate.csv` by the included `figures.py`). The experiments themselves are **not independently reproducible** from these materials, because the implementations, panels and records listed above are withheld.
