# Limitations

## Data and confirmation

- **Development data only.** Every result uses development data. Never-used bin-packing families (S2, S3) and fresh BBOB target instances (LC1) were new to the question, but they are not a sealed held-out confirmation set. No pre-declared confirmation on sealed data was run, so no result is classed as confirmed.
- **HPO-B splits.** All HPO-B work used meta-train cross-validation. The 86-task test split was never opened. An early calibration pilot opened 16 of the 90 validation tasks; these are excluded from any future confirmation, and the other validation tasks remain unopened. With 16 search spaces, conclusions about collectors do not extend beyond these spaces.
- **Synthetic and tabular settings.** Bin-packing families are synthetic item-size distributions. HPO-B evaluations are look-ups of recorded outcomes, so query savings are not savings in real training cost. BBOB functions are synthetic.
- **Reuse of development families.** In bin packing, the S2 selection families were chosen using S1 outcomes on those families; the S2 test families were unaffected. Short smoke runs before some protocol freezes touched one S1 evaluation family and three S3 reserve families in separate key spaces; no outcomes from them were analysed for decisions.

## Precision

- **Small selection processes.** S2 used one meta-search of 24 programs; S3 used one proposal call per condition. Effects of about 0.3 pp in favour of a better procedure are not excluded.
- **Clustering.** In S3 the four cells of a family share fresh instances; family-level intervals are about twice as wide as cell-level ones.
- **Competent frontier.** The T2 frontier test could detect only advantages of about 0.18 pp against about 0.33 pp of headroom, with one learned model trained mostly on deficient heuristics.
- **BBOB resolution.** With 24 functions (about 15–18 distinct landscapes), only large collector differences are resolvable, and the resolved ones are concentrated in a few functions.
- **Failure to demonstrate is neither equivalence nor absence of effect.** No equivalence test was declared or passed; intervals that include zero do not exclude effects in either direction.

## Design and attribution

- **Post hoc mechanism analyses.** The bin-packing S1 mechanism reading (transfer of whole heuristics) was suggested post hoc on the same cells and is not isolated; the archive effect was later replicated prospectively, but the comparison between the acquired-library procedure and archive + local search was not.
- **Conventional reference chosen post hoc.** The operator of the local-search reference was chosen after S0 from S0 outcomes. This strengthens the reference, so it cannot inflate the acquired arms.
- **Language model.** The model was told the classes of the problem families. Its procedures were selected on 8 development cells and run without the model. Whether a different model, prompt or more calls would change the result was not tested.
- **One representation per question.** LC1 transferred knowledge only as a CMA-ES step size and population size; a post hoc estimate suggests that this representation left little room for family-specific knowledge. G-EXPACQ's learners are one family of conditional and portfolio learners; the strongest published HPO-B transfer methods were not compared under the same protocol.
- **Receiver dependence.** The observation that GP-EI histories best suit a GP-EI successor is confounded with knowledge representation, budget and target set; algorithm matching is a suggested explanation, not an isolated cause.
- **Deviations.** One bin-packing meta-search was restarted after a memory failure caused by a cache; the restart reproduced the first values exactly. One analysis script was corrected for an import path after the data existed, without a logic change. A post-freeze fix for very small HPO-B task pools did not change any result row. A test threshold in LC1 was relaxed after freezing; the measured code was unchanged. In the G1 gate on HPO-B, portfolio construction for the portfolio successor broke ties between equally ranked candidates deterministically (the first-listed candidate was chosen), although the frozen protocol required every tie to be broken uniformly at random. With random tie-breaking in portfolio construction, the portfolio-successor contrast (GP-EI-collected minus random-search-collected histories) is −0.0077 (97.5% interval −0.0131 to −0.0031), against the frozen −0.0080 (−0.0134 to −0.0032). Negative values favour GP-EI-collected histories (lower normalized regret), so the contrast is still classified positive under the declared rule, for these 16 search spaces.

## Scope of conclusions

- The synthesis classifies the earlier four lines from their published reports; their numbers are not restated here.
- "Not established" means not shown at the available precision. It is not evidence of equivalence or of absence of an effect, and it does not show that improvement beyond competent inherited mechanisms is impossible.
- Cumulative capability acquisition was observed in narrow forms. Recursive self-improvement was not demonstrated.

## Disclosure boundary

Published: aggregate contrasts, intervals and counts; neutral functional descriptions of arms; public benchmark and method names. Withheld: the language for improvement procedures and its implementation; procedures, archives, libraries and heuristics; optimizer and learner implementations and settings; task and instance generators; histories; per-run and per-task records; analysis code (the published figures.py only plots aggregate.csv); prompts and the identity of the language model.

## Verification status

The results were recomputed internally by a separate verification pass from the study records. This is not external peer review, human review, or independent reproduction.
