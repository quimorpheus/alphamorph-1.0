# Evidence dictionary for `aggregate.csv`

*AlphaMorph Research · H1 research report · Licence: CC BY 4.0, attribution "AlphaMorph Research"*

`aggregate.csv` holds one row per reported contrast or descriptive aggregate. It contains no per-world, per-history, per-seed or per-run records. Row ids are referenced by `CLAIMS.md`. Values are copied from each study's recorded result files (or, where marked in `note`, from its internal verification receipt); rows marked *derived* in `note` are a simple difference of two recorded aggregate means.

## Columns

| Column | Meaning |
|---|---|
| `id` | Stable row identifier (study prefix + row code). |
| `study` | Study identifier. |
| `stage` | Study stage (for example `main`, `headroom`, `acquire`, `A (conventional)`, `B (acquired)`, `final (matched feedback)`, `closed loop`). |
| `panel` | Evaluation panel or condition (for example `cold`, `warm-related`, `familiar`, `unfamiliar`, `in-distribution`, `K=8`, an environment family, or a transfer condition and window). |
| `contrast` | What is compared, written *A − B* (ASCII hyphen in the file), or the name of a descriptive quantity. |
| `estimate` | Point estimate (mean over the evaluation units, or a count, rate or correlation as stated in `metric`). |
| `ci_low`, `ci_high` | Interval bounds of the type given in `interval`; empty when no interval was declared. For `interval = range`, `ci_low` and `ci_high` are the minimum and maximum of a set, not an interval. |
| `interval` | Interval type (codes below). |
| `metric` | Outcome measure (codes below). |
| `n_units` | Number of evaluation units behind the estimate. |
| `unit` | Unit of analysis (lifetime, world, history, search run, resample). |
| `study_word` | The study's own declared word for the contrast (POSITIVE, NEGATIVE, INCONCLUSIVE); empty for descriptive rows. |
| `finding_class` | Class used in this report: `positive-scoped`, `negative`, `inconclusive`, or `descriptive` (no hypothesis test). A declared POSITIVE maps to positive-scoped, NEGATIVE to negative, INCONCLUSIVE to inconclusive. Conditional findings are identified at claim level in `CLAIMS.md`. |
| `note` | Scope notes, provenance notes (verification pass, derived, post hoc) and fragility flags. |

## Sign convention

A positive difference favours the first-named arm (A). For a gap between a ceiling and a learner (headroom rows), a positive value is the amount the learner falls short.

## Metrics

| Code | Definition |
|---|---|
| `G1` | Expected reward per assigned opportunity in the agent's own closed loop, abstention scored as 0, including the cost of exploration. Expected (not sampled) reward of the executed action is used, so outcome noise does not enter. |
| `G1 component` | Additive decomposition of a policy's knowledge gain into feedback quantity, timing and allocation (H-INFO1); the components sum to the knowledge gain. |
| `PDV` | Probe decision value (H-RULE1): expected reward per decision of the learner's choices, evaluated at probe points along one common matched-feedback trace per lifetime (an evaluator readout, not the agent's own closed loop). |
| `MF-ER` | Matched-feedback expected reward per decision (H-CORE7): every learner sees one common logged trace; entry, exploration and veto fixed. |
| `CL-ER` | Closed-loop expected reward of the executed action per round (H-CORE7): each arm collects its own experience. |
| `Spearman rho` | Rank correlation between a signal (computed on one set of lifetimes) and G1 (computed on a separate set). |
| `G1 regret gain` | Reduction in top-choice regret (G1 of the best mechanism minus G1 of the mechanism a signal ranks first) relative to prediction error; positive is better. |
| `rate`, `fraction`, `count of N`, `entries per 256 opportunities` | As named. `fraction` of a gap is (learner − baseline) / (ceiling − baseline). |

Values of different metrics are not directly comparable. Within a metric, values from different studies come from different environment draws and are not paired across studies.

## Interval types

| Code | Definition |
|---|---|
| `B2L-Bonf16`, `B2L-Bonf8`, `B2L-Bonf6` | Two-level bootstrap (over search runs and evaluation units), Bonferroni-adjusted over 16, 8 or 6 contrasts. |
| `Boot-Bonf7`, `Boot-Bonf10` | Bootstrap as declared by the study (H-INFO1 stage A over worlds; H-GEN1 over worlds and, for searched arms, as declared for search runs), Bonferroni-adjusted over 7 or 10 contrasts. |
| `Boot95` | Bootstrap 95% interval (no multiplicity adjustment). |
| `Perc95-1000` | 95% percentile interval from 1,000 paired stratified resamples. For rank correlations the interval can sit partly below the point estimate, because resampling noise lowers rank agreement. |
| `Norm-Bonf23`, `Norm-Bonf7` | Normal-approximation interval over histories, Bonferroni-adjusted over 23 or 7 contrasts. |
| `Verif-B2L` | Interval computed in the internal verification pass with the study's bootstrap procedure. |
| `range` | Minimum and maximum of a set (not an interval). |
| `none` | No interval declared; descriptive. |

Bootstrap bounds are Monte-Carlo estimates. In the verification pass, independent bootstrap seeds moved some bounds by up to about .008 at Bonferroni tails; rows whose word depends on the seed are flagged in `note`.

## Arm codes

| Code | Meaning |
|---|---|
| EVO-S | Evolutionary search seeded with the inherited learning rule. |
| EVO-R | Evolutionary search started from random rules. |
| EVO | Evolutionary search over acquisition rules (H-INFO1, H-GEN1; in H-GEN1 seeded with the tuned conventional policies). |
| RAND | Random search over the same representation. |
| HPO | Conventional search over the parameters of standard learners or acquisition policies. |
| PS | Posterior sampling. "Reference PS" is the posterior-sampling policy selected in H-INFO1 and used as the reference in H-GEN1. |
| `pred_base`, `pred_neutral`, `reward_closed`, `ips`, `dr` | H-SIGNAL1 signals: prediction error on selected outcomes; prediction error under a randomized logger; realized reward in the candidate's own closed loop; inverse-propensity and doubly robust estimates on randomized logs. |
| `evo`, `hpo`, `ts_A`, `eps8` (H-INFO1 scarce rows) | Evolved rules, conventional search, stage-A posterior sampling, inherited ε-greedy exploration. |

## Evaluation units

| Study | Units per estimate |
|---|---|
| H-RULE1 | 192 cold lifetimes; 96 warm-related and 96 warm-inversion lifetimes (48 histories × 2). Arm values average 6 search-run champions. |
| H-SIGNAL1 | Two separate sets of 192 lifetimes (signals on one, G1 truth on the other); 40 mechanisms. |
| H-LEARN2 | Headroom: 64 held-out worlds per K. Acquisition: 192 lifetimes, 4 champions per arm. |
| H-INFO1 | Stage A: 256 familiar and 128 unfamiliar worlds. Stage B: 192 familiar and 96 unfamiliar worlds, 4 champions per arm. |
| H-GEN1 | 160 worlds per panel (32 per family). |
| H-CORE7 | Matched feedback: 64 histories (8 fresh lifetimes per condition each). Closed loop: 48 histories. |

## What is withheld

Learner, policy and search implementations; the exact search representations (operator sets, input lists, size limits); champion programs and fitted parameters; settings of the conventional and transfer components; environment and lifetime generators, seeds and family parameters; evaluation harnesses; raw rows, search logs and per-world, per-history or per-seed data.

## What is not independently reproducible

The aggregate values cannot be regenerated from this package, because code and raw records are withheld. They were recomputed from raw records by a separate internal verification pass for each study (all six matched, with non-material disclosures). This is an internal cross-check, not external peer review, human review or independent reproduction. The figures can be regenerated exactly from `aggregate.csv`.

## Licence

Text, `aggregate.csv` and figures: Creative Commons Attribution 4.0 International (CC BY 4.0). Attribution: "AlphaMorph Research".
