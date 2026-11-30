# E13: Economic perception in an evolving circuit brain: exploratory power pilot and information adequacy (ACRA-2)

> **Evidence class: EXPLORATORY — INCONCLUSIVE. Never registered.** No protocol was frozen, no seal was created and
> no held-out panel exists. Every number in this folder comes from design-pilot keys. Nothing here is registered
> evidence, and nothing here is evidence against architectural evolution. It is published so that the
> follow-on question to E12 (AM-0054), and the reasons it was stopped, can be inspected.

**Study:** ACRA-2, the follow-on to E12. The design was reviewed (D1-D3), then implemented and reviewed (I1-I5). A
power pilot and an information-adequacy pilot ran under a pre-declaration (`design/PILOT-DECLARATION.md`). The pilot
results were reviewed (P1, P2). The study was then stopped, and the stop was classified as **EXPLORATORY —
INCONCLUSIVE** (`design/CLOSURE-AND-FEASIBILITY.md`, section "Closure").

## Question
E12's existing circuit is blind to prices, remaining budget and availability. If the brain is given that economic
information (perception) and the same actions as the routers, does architectural evolution of its internal circuits
add value over evolving only an outer router? Two questions came first, and the pilot addressed them:
- **(a) Power:** could the decisive contrasts be resolved within the compute envelope?
- **(b) Adequacy:** does the environment reward economic information at all?

## What was found (design-pilot keys; non-registered)
- **Power: NOT_FEASIBLE under the declared rule.**
  - Runs per arm needed for the architecture contrasts: 42-90 at the point variance estimates, and 186-400 at the
    declared 80% upper-confidence variance.
  - Minimum detectable effect at 12 runs: 0.056-0.082 at point variance.
  - Source: `design/PILOT-RESULTS.md` section 1; `data/ACRA-2-PREREG/pilot-1/analysis-declared.json`, field `power`.
  - Limits:
    - R = 3 runs per arm, normal approximation.
    - The declared superiority rule is capped at about 50% success at the boundary effect. This is a disclosed
      defect of the declaration.
- **Economic-information adequacy: UNDETERMINED (borderline).**
  - Only one of 27 declared cells met the relevance rule: S2 price inversion, HARD, TRIAGE, value of the full
    economic information 0.157 [0.133, 0.181].
  - In the S6 budget-halving RECALL cell the lower bound is 0.023, below the 0.03 threshold.
  - Base cells are at most 0.018 (pointwise).
  - The reference policy is mis-specified for intermittent availability.
  - Ablation values are effects of heuristic modifications of the reference, not optimal information values.
  - The pooled-versus-declared cell deviation is disclosed (D-P1, `design/PILOT-RESULTS.md`).
- **Brain use of information: NOT_INTERPRETED**, because the environment was not RELEVANT.
- **Design-key observations** (one run per arm, `design/IMPLEMENTATION.md` section 5, `data/ACRA-2-IMPL/rehearsal-2/`):
  - every brain arm scored below the best router;
  - E2 was not above E1;
  - the price-blind arm was not below the perceiving arms.
- **Engineering validation:**
  - 60 deterministic tests: information parity, action and cost contract, partial votes, no budget bypass, no leakage,
    the unchanged E12 engine as a diagnostic, and the E12 D8 cache defect fixed in this package's evaluator by
    canonical-hash keys.
  - Tests passing is not evidence of decision quality.
  - The policies are trusted in-process code, not a sandbox.

**Not reproducible from this release:** the paired-variance ratios, common-random-number correlations and run counts
in `design/CLOSURE-AND-FEASIBILITY.md` section 2. They were computed by an inline script that was not preserved.
Treat them as **unverified**.

**Ordering evidence:** the pre-declaration was committed before the pilot launch, per the git timestamps and the
pilot `run.log`. That ordering is author-side evidence only.

## Files
- **`acra2/`**
  - `cb2/`: environment, brain, routers, reference, evaluator, supervisor;
  - `tools/`: `pilot.py`, `probes.py`, `rehearse.py`;
  - `tests/test_cb2.py`: 60 tests.

  The test file and the three tools carry the R10 path-only adapter (repository `PROVENANCE.md`, r10).
- **`design/`:** the design proposal, the three review responses and their review records D1-D3, the
  implementation notes, the pilot declaration, the pilot results (revision 3) and the closure and feasibility
  assessment. Byte-identical to the project's research branch at `cd5e3d7`.
- **`data/`:**
  - raw design-key outputs of the five implementation rehearsals and of the pilot, including guard records with CPU
    accounting;
  - the design documents as stored with the run data.

  Byte-identical to the copies on the machine that produced them. Per-file sha256 is in `releases/r10/EXPORT-MANIFEST.json`.
  `data/ACRA-2-PREREG/pilot-1/analysis.json` is the superseded revision-1 analysis; the current code regenerates
  `analysis-declared.json` only.

## Reproduce (repository root; CPython >= 3.9, standard library only)
```bash
# Unit tests. PREREQUISITE: the repository must not be inside a system temporary directory (/tmp, /var/folders):
# one isolation-guard test treats those directories as permitted locations and fails there (REPRODUCING.md).
PYTHONPATH=experiments/E13_economic_perception_exploratory/acra2:. python3 -m unittest experiments/E13_economic_perception_exploratory/acra2/tests/test_cb2.py   # 60 tests, ~20 s
# Pilot analysis re-derivation (no prerequisite). Compared within a relative tolerance of 1e-12, not byte for byte:
# on some Linux x86_64 CPython builds a few values differ in the last digit (REPRODUCING.md).
S=$(mktemp -d) && cp -R experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/. "$S" && rm "$S/analysis-declared.json" \
  && python3 experiments/E13_economic_perception_exploratory/acra2/tools/pilot.py analyze "$S" >/dev/null \
  && python3 tools/compare_json.py "$S/analysis-declared.json" experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/analysis-declared.json --rtol 1e-12
```
The pilot search itself can be re-run from the code; its keys are derived from code, so no seal is involved. It costs
about 2.35 CPU-hours (`acra2/tools/pilot.py search|confirm|adequacy|use`). The project did not re-run it for this
release.

## Must not be read as
- Evolutionary resource-allocation superiority, or the absence of it.
- Reduced spending or cost savings.
- Robust transfer.
- Registered evidence of any kind.
