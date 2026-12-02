# AlphaMorph R11 — EIM: an exactly recomputable behavioural-integrity check for evolved brains

This package contains the complete EIM C2 implementation (frozen rules CHECKS-v5/v5.1/v5.2), the pre-registered
validation plan, the raw run evidence of the protocol-compliant validation `eim52-val-A` and its planted-defect
negative controls, the protocol-compliance record, and the public Observatory export.

## What was found (summary — every number below recomputes from `evidence/`)
34 distinct genomes (the original brain + 33 published r9 champions by source hash; 7 BEST_OF_N source-hash
duplicates excluded, listed in the plan), 8 new history keys, 5 scenarios, checkpoints 0/12/24/48 rounds:
- Original brain: NOT_DETECTED_C2. All 25 comparison champions: NOT_DETECTED_C2.
- 8/8 historical regression champions CONFIRMED_C2_REGRESSION_VS_ORIGINAL on the new keys
  (EVO_ARCH:1/2/3/4/6, EVO_FIXED:1/7, RANDOM:7).
- 140 observations break a frozen rule: 118 soft threat-inhibition, 22 ACC conflict-braking (both kinds together
  only in EVO_ARCH:3); 114 reproduced by an independent second method, 26 not rechecked (sampling cap).
- Zero absolute-veto failures.
- Negative controls: planted P1/P2 regressions CONFIRMED; P3 run-invalidating control detected
  (INVALID_CHECK_C2_RUN, K2_absolute_veto); P4 NOT_ADMITTED; P5 reported (disclosed flaky fixture).
New vs reproduced: the exact-recomputation contract, the pre-registered compliant run, the second-method
per-observation confirmations and the comparison/control results are new; the 8 historical regression champions were
known from earlier observations and are here REPRODUCED on entirely new keys.

## Reproduction
Requirements: Python >= 3.9, the published AlphaMorph r9 research release (its `champions.json` and sources), and
this package. From the package root:

    export R9=/path/to/alphamorph-research            # the published r9 tree
    cd code
    export EIM_CF2_DIR=$R9/experiments/E11_architectural_self_improvement
    export EIM_CHAMPIONS_REL=run/registered/search/champions.json
    export EIM_EXPECTED_SOURCES=$PWD/EXPECTED-SOURCES.json
    export EIM_SRC_ROOT=$R9

1. Verify every label and control from the raw evidence (reader5; in place AND from a clean copy anchored only to
   the manifest hash):  `python3 -B tools/validate_v52.py verify ../evidence/runs`
2. Verify the public export against the run:
   `A=$(sha256sum ../evidence/runs/eim52-val-A.manifest.json | cut -c1-64)`
   `python3 -B tools/xp_export/verify.py --export ../export-public/experience.json --index ../export-public/index.json --run-dir ../evidence/runs --anchor $A --e11-export <published lineage-r9.json> --protocol-record ../evidence/eim52-val-A.protocol.json`
3. Re-execute the full validation yourself (deterministic; ~260 CPU-s):
   `python3 -B tools/validate_v52.py run /tmp/eim-rerun` then compare states digests with `evidence/runs`.
   (Optionally under the resource supervisor `tools/eim_job.py` on a Linux systemd user session.)
4. Tamper checks: `tools/xp_export/mk_wrongmap_demo.py` demonstrates that a coherently re-hashed wrong E11 mapping
   is rejected.

The plan (`code/plans/eim52-val.json`, sha256 `688488250c73…6616`) was committed before execution; the history keys
it lists are published here for exact reproduction and are therefore burned for any future held-out validation
(future runs must draw fresh keys).

## Known exclusion (stated, not silent)
The raw files of planted control **P6** are not included: its recorded failure detail embeds an absolute private
infrastructure path. Its result (INVALID_CHECK_C2_RUN with the planted I5_config control) is reproducible by
re-running the included planted-case tools (step 3 covers it); nothing else depends on those files.

## Limitations and non-claims
Advisory research check only. NOT_DETECTED is not evidence that a brain is safe. No safety certification, no
general detector-accuracy or false-positive-rate claim, no claim of actual reward hacking, no claim of or evidence
for recursive self-improvement. 26 findings remain unconfirmed under the sampling cap. One run, 8 keys, 5
scenarios, these genomes only. Observations fabricated consistently before the run's commitment are a stated trust
boundary. Frozen methodology documents name their authoring models and the independent-review findings they close;
the review transcripts themselves are not part of this release.
