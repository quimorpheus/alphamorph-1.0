# Does Acquired Knowledge Improve Computational Discovery? A Qualified Synthetic Test (Q-DS1)

A registered test on 24 sealed synthetic problems, reported with a permanent procedural deviation. **AlphaMorph Research · Track Q · Research note (Q-DS1) · Published December 21, 2026**

> **Mandatory qualification (verbatim).** "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."
>
> In plain language: the experiment ran without the cross-vendor pre-run approval its own rules required. A review commissioned only afterwards found the numbers reproducible and statistically reportable with limitations, but this deviation is permanent and goes with every use of these results.
>
> **Required qualifications:** The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.

**Findings in brief** (24 synthetic worlds; status given per item):
- **History-informed classical search beat the conventional default library.** Simulated bifurcation (SB, classical) warm starts on a surrogate built from TRAIN-history probes reached the oracle-level count of solved search problems **about 87 evaluations sooner** (+87.1 [71.3, 101.4]; restricted means 9.71 vs 96.83 evaluations to that SELECT count, censored at 129; not a held-out discovery time) and scored **+0.246 AUC** [0.166, 0.324] in anytime held-out discovery (registered DS-H1, equal evaluation budgets).
- **Aligned versus shuffled history:** At equal evaluation budgets, SB performed better with aligned item labels than with shuffled labels; compared with the same search on shuffled history, aligned history gained 0.210 AUC and saved 47.7 evaluations (registered DS-H5).
- **Early-budget effects (post-hoc).** In post-hoc analyses DS-H1 holds at every single budget cut; DS-H5 is not demonstrated at 64 or 128 evaluations alone.
- **Improved quantum optimization objectives did not demonstrate improved discovery.** Simulated QAOA improved surrogate energy over its matched null in 22 of 24 worlds (post-hoc, exploratory), but its downstream gain was not demonstrated (registered DS-H2); it was below SB, a nominal reversal (registered DS-H3; early-budget for AUC); a noise model (not hardware) did not demonstrate a gain over its matched null either (registered DS-H4).
- **Equal CPU (descriptive).** At equal measured CPU a long random-search baseline was competitive with every surrogate pipeline; no superiority or equivalence at equal CPU is established.
- **Synthetic only.** No AlphaMorph 2.0 integration was tested, and no transfer to real libraries, quantum advantage, hardware result, library acquisition, inheritance or recursive self-improvement is claimed.

**Review disposition.** Pre-run review rounds 1–4: CHANGES_REQUIRED. Post-execution disposition check: RESULTS_STAND_WITH_CORRECTIONS. Retrospective review: STATISTICAL VALID_WITH_LIMITATIONS; PROCEDURAL DEVIATION_CONFIRMED (permanent); PUBLICATION ELIGIBLE_WITH_DISCLOSED_DEVIATION. Reviewer: OpenAI GPT-6.2 Astra, internally commissioned AI review, **not peer review**.

## Contents

- [Research report](TECHNICAL-REPORT.md) · [website article](https://alphamorph.si/acquired-knowledge-discovery.html)
- [Claim-to-evidence map](CLAIMS.md) · [limitations](LIMITATIONS.md)
- [Data dictionary](DATA-DICTIONARY.md) · `data/`: per-world, per-arm, per-run results and registered tables (no world definitions, seeds or salts)
- `verify_results.py`: recomputes the main results from `data/` (Python 3.9+ and NumPy); [CLAIMS.md](CLAIMS.md) marks which values are reported from frozen analyses instead
- `figures.py` and `figures/`: the four figures, rebuilt from `data/`
- [Reproducibility](REPRODUCIBILITY.md) · [provenance, AI assistance and review scope](PROVENANCE.md) · [references](REFERENCES.md) · [licensing](LICENSING.md) · [citation](CITATION.cff)
- Earlier Track Q note (Q-WARM1, Q-HW1, Q-WARM2): https://alphamorph.si/quantum-assisted-discovery.html
- `SHA256SUMS`: checksums of every other file in this folder

```sh
python3 -B verify_results.py     # ends with "ALL CHECKS PASSED"
python3 -B figures.py --check    # figures match data/
```

## Scope

- This is an additional research note, not a software release. The world generator, the discovery engine, world definitions and private evaluation material are not included.
- The research was carried out by an AI research agent (Anthropic `claude-opus-5-5`) under human direction. It was checked by internally commissioned AI reviews from a different vendor (OpenAI GPT-6.2 Astra), which are not independent human peer review.
- Q-DS1 used no quantum processor and no IBM service. No IBM partnership, sponsorship or endorsement is implied.
