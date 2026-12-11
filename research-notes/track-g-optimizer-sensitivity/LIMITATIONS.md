# Limitations, disclosure boundary and review status

## Scientific limitations

**General**
- **Exploratory, development data, interim.** None of these studies is a confirmatory test. Every result applies to the tested substrates, conditions, budgets and scales only.
- **Small samples.** G-CTSQ-T1 has 4 lineages per arm. Blocks number 24 to 48 per contrast, and the program-synthesis effects involve a few to a few tens of discordant tasks. Effects smaller than the reported intervals remain unresolved.
- **Inconclusive is not "no difference".** No equivalence test was run anywhere, and no interval supports equivalence. Absence of confirmed headroom is limited to the methods and budgets tried; it is not a certified optimum.
- **Multiplicity.** Each study applied its own declared rule. There is no adjustment across studies. Where a single nominal result would not survive a within-study correction, it is marked in aggregate.csv (X1-C3-8V1, CM-D-SENS-NEU, P1-S4-PH-E0Cp).
- **Synthetic settings.** The optimizer studies use synthetic benchmark functions under one evaluator family. The program-synthesis studies use one search substrate.

**G-CTSQ-T1**
- The target mixture, the selection objective and the gate are specific to this study.
- The competence-selected arm used much less compute than the successor-quality arms. This was reported, not equalized.

**G-CTSQ-H1**
- Four of the six screened search configurations have development evidence only.
- The precision projection was exploratory and not frozen in advance. It rests on a between-lineage variance estimate with 3 degrees of freedom.

**G-CTSQ-X1**
- Condition C1 was screened on development blocks only.
- Only the baseline condition's scoring kernels could be bit-checked against the unchanged evaluator.
- Some calibration runs started minutes before the code was frozen, and some validation and analysis scripts were committed after they ran. The internal recomputation reproduced all affected outputs.
- A post-confirmation probe of alternative optimizer representations was exploratory and is not reported here as a finding.

**G-CMALES1**
- One calibration block ran shortly before the protocol freeze, so the protocol is development-informed.
- The outer search scale was not tuned beyond the two scales tested.
- The addendum analysis wrapper was written after its data were collected, and it added one undeclared descriptive contrast.

**G-PROPOSE1**
- Stages S0–S3 used development tasks that had already been opened. S3 "headroom" is held out within that data, not independently confirmed.
- The S4 truth tasks had not been used by Track G, but a separate internal study had opened them earlier.
- Equal-compute contrasts on single runs carry a ±1–2 task caveat.
- Against the cost-matched conventional search there is no compute break-even.
- Post-hoc contrasts carry nominal p-values only.

**G-PROPOSE3**
- Stage H rests on one check half and a tie-break decided by milliseconds. Its 3× budget diagnostic had deviations made after the runs.
- Stage HR uses development data from one independently generated task source and one inherited search configuration. Equal compute is per run: the selection cost of the earlier stage is amortized and not included.
- Data-hygiene issues in the task source were found during internal checks: limited near-duplicate screening scope, and an ordering artefact in searcher-visible files. The ordering artefact was fixed and did not affect the runs. The remaining near-relative pairs must be classified before any evaluation panel from this source is used.
- The decomposition of the stage-HR gain into a constant setting change is post hoc and descriptive.

## Retraction

An earlier internal interpretation of G-PROPOSE3 stage H is withdrawn. It claimed that 7–8% of the strongest fixed configuration's solutions on development tasks (19 of 256 at the base budget, 23 of 299 at three times the budget) were "false matches" on withheld terms. The check had counted evaluation failures as false matches; the corrected check found 0 value mismatches. The claim was never published. It is documented here because it shaped an internal decision before it was corrected.

## Disclosure boundary

This package publishes aggregate estimates, intervals, test results and study-level design descriptions. It does not publish:
- the implementations or parameters of the makers, proposers, hybrid optimizer class or acquired proposal content;
- the program-synthesis search substrate or its configurations;
- the generated task source or its construction;
- evaluation harnesses, task sets, per-seed, per-block or per-task records, search traces, or analysis code.

Arms have neutral experimental labels with functional descriptions. Conventional methods are named (CMA-ES, SimpleES). Because of this boundary, the results are not independently reproducible from this package.

## Review status

The results were cross-checked internally: a separate internal verification pass recomputed every reported number from the study records. In one case (G-PROPOSE3 stage H), that pass did not confirm the first written interpretation, and the interpretation was corrected as described above. This is not external peer review, human review or independent reproduction.
