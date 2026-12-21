# Provenance, AI assistance and review scope

> **Mandatory qualification (verbatim).** "Q-DS1's single confirmatory run was frozen, sealed and executed after round 4 returned CHANGES_REQUIRED, without the formal pre-run approval required by protocol, on the experimenter agent's own judgement that the four findings were non-material; a cross-vendor review authorised by the Founder only after execution found the registered results reproducible from the committed records and statistically reportable with the stated limitations, but did not and cannot remedy the permanent procedural deviation, which must accompany every use of these results."
>
> **Required qualifications:** The results were reproducible from the committed records. Sealed problem generation was not independently re-verified: the salt reveal was not repeated, the sealed originals were checked only through committed copies and hashes, and the worlds were not regenerated. At equal evaluation budgets, DS-H1 and DS-H5 are anytime, early-budget effects; DS-H5 was not demonstrated at the final budget, and the DS-H1 AUC effect was not demonstrated in F3-large alone. Against SB only, DS-H3 was a nominal, early-budget reversal on AUC; its TTD reversal persisted except in F1-compose alone. Gains over the matched null were not demonstrated for DS-H2 or DS-H4. DS-H2 was borderline positive post hoc in F2-decoy alone on AUC and at TTD horizon 8. DS-H4 AUC was borderline positive without adjustment, without F3-large, and in F2-decoy alone. There was no multiplicity control across variants; none changes a registered verdict. Equal-CPU comparisons are measured, cheap-regime and descriptive. The expensive regime is a projection, not a measurement. E_hwmodel is a noise model, not hardware.

## How the research was done

- **AI research agent with human direction.** Q-DS1 was planned, implemented, run, analysed and written up by an AI research agent (Anthropic `claude-opus-5-5`) working under written directives from the AlphaMorph Research founder. The founder set scope, budgets and authorizations. "The experimenter agent" in the qualification above is this AI research agent.
- **Pre-specification.** The hypotheses, practical thresholds, endpoints, bootstrap size and Holm family were committed before the first development pilot; an earlier smoke run was inspected for structure and CPU only. Development outcomes then influenced implementation, including a disclosed relaxation of strict budget completion (the stopped policy). The protocol was frozen and the worlds sealed before the single opening.
- **The deviation.** The protocol required a formal pre-run approval from the cross-vendor reviewer. Four pre-run rounds returned CHANGES_REQUIRED, and the run proceeded on the research agent's own judgement that the round-4 findings were non-material. **Q-DS1 did not have pre-run approval.** The governance record classifies this as a permanent procedural deviation; research agents may not override an explicit approval requirement.
- **Preservation.** Raw records, registered verdicts and review records are preserved unchanged in the private research repository. Corrections were made in separate addenda and are all reflected in this note.

## How it was checked (internal, not peer review)

| Review | When | Subject | Reviewer | Outcome |
|---|---|---|---|---|
| Pre-run review, rounds 1–3 | before the freeze | protocol and code | OpenAI GPT-6.2 Astra, read-only, separate context | CHANGES_REQUIRED, three times; the study was first recorded as not run |
| Pre-run review, round 4 (founder-authorised) | before the freeze | fixes to the verdict layer | same | **CHANGES_REQUIRED** (four findings); not resolved by an approval |
| Post-execution disposition check | after the run | the four round-4 findings against the actual records | same | **RESULTS_STAND_WITH_CORRECTIONS**; none affected this run; wording corrections applied |
| Retrospective review (founder-authorised) | after the run | deviation, reproduction, sensitivity, timeline | same | **STATISTICAL: VALID_WITH_LIMITATIONS**; **PROCEDURAL: DEVIATION_CONFIRMED** (permanent); **PUBLICATION: ELIGIBLE_WITH_DISCLOSED_DEVIATION** |
| Publication review | before publication | this package and the website page | OpenAI GPT-6.2 Astra, separate context | recorded in the publication record |

- **Cross-vendor review** here means a model from a different vendor than the research agent, given read-only access in a separate context. All of these reviews were commissioned internally by AlphaMorph Research.
- **What the reviews were not.** They are not independent human peer review, they did not re-run the experiment, and they do not certify the results. The retrospective review replayed the frozen analysis on the committed records; it did not repeat the salt reveal or regenerate the worlds.
- **Publication checks.** During publication preparation, the registered endpoints, tests, Holm adjustment, verdicts, composites, annotation counts and the compared descriptive, equal-CPU, projection and contrast values were recomputed independently from the raw per-world run records, without the frozen analysis code: 928 registered-stream quantities (test statistics, intervals, p-values, Holm values, verdicts, counts, annotations, composites, and the compared descriptive, equal-CPU, projection and contrast values) matched the frozen verdict exactly or within 10⁻⁹; 42 independent-stream checks passed within their stated tolerances; every verdict and composite was unchanged with an independent stream; all 280 post-hoc verdict cells matched, including both entries in each rank/sign cell. The comparison also found display-rounding errors in internal summary tables, corrected here; no frozen value or verdict was affected.

## Withheld

- World generator code, world definitions, item composition, seeds and salts.
- The discovery engine and the experiment code.
- Private evaluation material, sealed provenance records, private repository commit identifiers and private-file checksums.
