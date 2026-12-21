# Provenance, AI assistance and review scope

## How the research was done

- **AI research agent with human direction.** Track Q research was planned, implemented, run, analysed and written up by an AI research agent (Anthropic `claude-opus-5-5`) working under written directives from the AlphaMorph Research founder. The founder set scope, budgets and authorizations, including the hardware campaign and this publication; results come from the registered and frozen procedures described in the report.
- **Pre-specification.**
  - Q-WARM1 was registered in advance and opened once.
  - The Q-HW1 protocol was frozen before any of its hardware data existed.
  - The Q-WARM2 generator revisions and gates were declared and committed before screening.
- **Preservation.** Raw records, registered verdicts and review records are preserved unchanged in the private research repository. Corrections were made in separate addenda, and every one is reflected in this note.

## How it was checked (internal, not peer review)

| Review | Subject | Reviewer | Outcome |
|---|---|---|---|
| Q-WARM1 QA, 2 rounds | protocol and code before the registered run | separate-context reviewer, same model family | CHANGES_REQUIRED, then APPROVE |
| XV-REVIEW-1 | Q-WARM1 results and assessment | OpenAI `gpt-6.2-astra`, read-only, separate context | CONFIRMS_WITH_CORRECTIONS (wording corrections applied; one summary line withdrawn) |
| XV-QHW1-PRE, 4 rounds | Q-HW1 protocol before submission | OpenAI `gpt-6.2-astra` | CHANGES_REQUIRED ×3, then APPROVE_WITH_NOTES |
| XV-PHASE2 | Q-HW1 and Q-WARM2 results | OpenAI `gpt-6.2-astra` | CONFIRMS_WITH_CORRECTIONS (wording corrections applied; no registered number changed) |
| Publication review | this package and website page | OpenAI `gpt-6.2-astra` (reasoning effort high), separate context | three rounds: CHANGES_REQUIRED, CHANGES_REQUIRED, READY_WITH_CORRECTIONS (corrections applied); a further focused round on the rights-driven changes is recorded in the publication receipt |

- **Cross-vendor review.** Here this means a model from a different vendor than the research agent, given read-only access in a separate context. These reviews were commissioned internally by AlphaMorph Research.
- **What the reviews were not.** They are not independent human peer review, they did not re-run the hardware, and they do not certify the results.
- **Publication checks.** During publication preparation, the Q-WARM1 arm means, registered differences, win/tie/loss counts and bootstrap intervals, the hardware retention values, execution totals and Bell counts were recomputed independently from the raw hardware shot records and the raw registered run records. Downstream group means were re-aggregated from published per-instance means of two blocks; downstream discovery was not rerun. Holm p-values, hardware intervals, readout-null and noise-model values were taken from the frozen analyses. Two independent extractions of the hardware data, by the research agent and by the publication process, were identical.

## Withheld

- IBM account, instance and job identifiers.
- Private repository commit identifiers and private-file checksums.
- World generator code, world definitions, seeds and salts.
- The discovery engine.
- Private evaluation material.
- Processor calibration files.
- Raw hardware measurement samples (redistribution terms not confirmed); per-circuit mean energies are published instead.
