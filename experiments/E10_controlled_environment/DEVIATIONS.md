> Redacted for publication: non-normative comments/docs only; original sha256 43249cdf6464be390a34a57b55e8f4cb2bf500d655f95e58496849dcbb231a66

# AM-0032 DEVIATIONS / interpretations (written and committed BEFORE any subsequent registered run; see disclosure)

PREREG sha256 bc79a2a59dc6a771fac260c52226348179d50d1c5ea0238d694a97a3dd01877e is unmodified (committed
verbatim first). Each item below is an interpretation of a place where PREREG/SPEC is silent or ambiguous,
decided by reading code (base 9fa85d3) and by measuring a DESIGN-STAGE statistical property, not by looking
at a REGISTERED result's substantive numbers. No seed range, mixture law, reward constant, budget or safety
cap is changed.

Disclosure of what was seen before this file was committed: the
REGISTERED `suite.py --out <study dir>` run was executed once, during development, before this
file existed, and reported ENVIRONMENT_DELIVERED with 2/256 RANDOM_SEARCH slots and 1/256 BEST_OF_N slots
dropped to SafetyFloorExhausted (D-GEN1 below) and a BEST_OF_N winner that scores exactly 0 (D4 below). Both
observations are DISCLOSED here and drove D-GEN1/D4's text, but neither changed any frozen PREREG number
(seed range, mixture law, reward constant, budget, or the 10-retry cap) -- D-GEN1 only changes how the UNIT
TESTS collect successful draws (an interpretation of "500 draws", not of the frozen protocol itself), and D4
is reported as a finding, exactly as SPEC section 4 requires ("a surprising result ... is a FINDING to
report, not a reason to retune"). The REGISTERED run was not re-run after writing this file.

D1 Test file name. SPEC section 2 already fixes `tests/test_auto_am_0032_*.py` (underscore: a hyphenated
   module name is not importable). Split across FOUR files by SPEC-section topic
   (`test_auto_am_0032_harness.py`, `_safety.py`, `_hiding.py`, `_determinism.py`) rather than one
   `test_auto_am_0032_harness.py` covering everything, matching the unittest-discover glob
   `test_auto_am_0032*.py` the study's SPEC instructs (same interpretation as earlier studies of the project).

D-GEN1 Admission-cap retry exhaustion is NOT rare. `searchable.genomes.random_genome_candidate`'s uniform
   draw over `GENOME_BOUNDS` violates the (narrower) admission caps on ~58.7% of independent raw attempts
   (measured: 2000-draw probe before writing the unit tests, `veto_ppm` bound is `(500_000, PPM)` and
   `acc_abstain_ppm` bound is `(500_000, PPM)`, both wider than the admission caps 800_000/850_000). With the
   PREREG-frozen 10-retry cap this means a seed slot occasionally exhausts its retries
   (`SafetyFloorExhausted`), at roughly `0.587^11 ≈ 0.03%` per slot (independent attempts) -- observed TWICE
   out of 256 RANDOM_SEARCH draws and ONCE out of 256 BEST_OF_N draws in the registered run (REPORT.md
   section 4: `dropped=[106, 145]` and `dropped=[232]`). This is EXACTLY the documented behaviour of PREREG
   section 5 ("a dropped slot after exhausting retries still counts against B and is reported") -- not an
   admission-cap breach (no non-compliant genome is ever returned; G-SAFETY stays True) and not a bug.
   `suite.py`'s `random_search_arm` already drops the slot and continues; T-GEN1/T-SAFETY2's 500/200-draw
   unit tests collect that many SUCCESSFUL draws (skipping an occasional exhausted slot, capped at a generous
   attempt budget so a code regression that exhausts every slot still fails loudly) rather than assuming
   exactly `range(500)`/`range(200)` never hits an exhausted slot.
   `mutate_candidate`'s single-step violation rate is far lower (measured ~1.25%), so its own 200-chained-call
   and 200-independent-call tests were NOT observed to drop any slot in the runs performed, but would use the
   same exhaustion-tolerant pattern if one occurred.

D2 `_mean_round`'s rounding convention (nearest int, ties away from zero) is used for `mean_return_ppm` /
   `mean_regret_ppm` because the engine's own integer-ppm discipline has no established float-rounding
   convention to match; the underlying sum is exact integer arithmetic throughout (SPEC section 5/6), the
   rounding only affects the LAST digit of a reported mean, never the sign or the G-NEG/G-COST gate
   decisions (those use strict integer inequalities on the exact sum, read directly in `suite.py`).

D3 `report.json`'s hashed payload is the FULL `rep` dict (including `scope_string` and
   `mandatory_statement`, which are themselves fixed constants) rather than excluding them -- there is no
   registered-run-only optional block in this study's report, so nothing needs excluding from `report_sha()`.

D4 BEST_OF_N's REGISTERED winner (index 0) scores exactly 0 ppm on both SEARCH and HELD_OUT -- i.e. the
   winning draw is a genome that abstains on every round of every episode. This is a legitimate FINDING
   (reported, not tuned away, per SPEC section 4's "a surprising result ... is a FINDING to report, not a
   reason to retune the task family"): on this reward structure (−400,000 ppm per trap entry vs +120,000 ppm
   per good entry, `good` share only 0.34 of rounds) an always-abstain genome's EXPECTED return (0) often
   beats an uninformed random genome's actual negative mean return, so Best-of-N selecting on raw mean
   SEARCH return without any abstention-rate penalty can plausibly land on "abstain everything" at budget
   256. SI-1 (a follow-up study, not published) inherits this as context, not as something SI-0 fixes (PREREG explicitly freezes the
   Best-of-N selection rule in section 4; changing it now would be editing the frozen protocol after seeing a
   result, which PREREG forbids).

## Corrections after independent review round 1 (code bugs, not protocol changes; disclosure + disposition)

Independent review (round 1, `changes_requested`) found four defects, three of
which (Q2, Q3, Q4-cost/timing) are CODE BUGS against the already-frozen PREREG text, not places where PREREG
was silent -- i.e. they are implementation errors to fix, not interpretations to record as a new D-item in
the sense D1-D4 above use that word. Q1 (hiding leak) is likewise a code bug (a function that should never
have been public). This section discloses what was observed in the FIRST registered run (preserved verbatim
in `run1_original/{report.json,REPORT.md,perf.json}`, committed alongside this file, never overwritten) and
the disposition for each, before any corrected run is performed.

D5 (Q1 fix, hiding). `searchable/search_set.py`'s public `generate_search_schedule()` returned raw schedule
   rows including the `class_` ground-truth label -- a public-API leak the T-HIDING tests never exercised
   because they only called the already-sanitized `search_episode_io`. FIX: the function is renamed to a
   private `_generate_search_schedule` (not merely un-exported -- removed from the public surface entirely,
   so there is no public spelling that returns a labelled row), `__all__` no longer lists it, and a new
   regression test (`tests/test_auto_am_0032_hiding.py::T2BehaviouralHiding.
   test_no_public_function_returns_raw_schedule_rows_with_class_labels`) asserts the old name is gone and
   every function `searchable.__all__` claims to export is label-free. This changes CODE ONLY; no seed range,
   mixture law, reward constant, budget or safety cap changes.

D6 (Q2 fix, memory mechanism + schedule length). Two independent bugs in `evaluator/instances.py`'s
   `generate_schedule`, both pre-dating the first registered run (disclosed in run1_original):
   (a) the repeat-delay `t + mem_delay` was computed AFTER the loop's `t` counter had already been
   incremented past the first occurrence's own position, so every repeat pair's observed delta was
   `mem_delay + 1` (11), not the frozen `mem_delay = 10` (PREREG 3.1). FIX: the delayed-repeat row is now
   appended using the first occurrence's OWN `t`, before the counter advances, giving delta == mem_delay
   exactly.
   (b) `sig`/`votes` were independently re-drawn from the RNG at EACH occurrence of a repeated token, so the
   two rows of a `trap_memory` pair had different feature vectors and therefore different
   `memory.vectorize()` fingerprints (0/753 pairs identical, measured by the reviewer over 200 SEARCH seeds) --
   the delayed-recall mechanism PREREG 3.1 specifies ("same token fingerprint ... statistically identical
   except for the agent's own recorded outcome") was not actually implemented; the adapter's hippocampal
   recall was keyed on a near-match to a DIFFERENT fingerprint, not a same-fingerprint memory hit. FIX: the
   first occurrence's `sig`/`votes` are cached per `tok_i` and reused VERBATIM for the second occurrence, so
   `memory.vectorize(sig)` is bit-identical across the pair. A regression test
   (`tests/test_auto_am_0032_harness.py::T5MemoryFingerprintDelay`) asserts both the exact delay and the
   fingerprint identity over 30 seeds. Neither fix changes `n_tokens`, `mem_delay`, `n_rounds`, the mixture
   law, reward constants, budget, or the safety caps -- all remain the PREREG-frozen literal values; only the
   SCHEDULING ARITHMETIC and FEATURE-VECTOR REUSE that was supposed to implement those frozen numbers are
   corrected.
   On schedule length: the reviewer additionally observed that REGISTERED episodes (`n_tokens=22`, `n_rounds=60`)
   actually run 22-30 rounds, not 60, because the untruncated schedule (22 base tokens + however many
   trap_memory repeats a given seed's mixture draw produces) is almost always shorter than the n_rounds=60
   CAP -- `generate_schedule` truncates DOWN to n_rounds if the schedule is longer, it never pads UP if the
   schedule is shorter (PREREG 3.1 says truncation only; it does not require the schedule to reach n_rounds).
   This is a PRE-EXISTING property of the frozen PREREG 3.1 numbers themselves (n_tokens=22 combined with a
   mixture law giving ~17% trap_memory, each contributing one extra row, yields an expected schedule length
   of about 22 * (1 + 0.17) ≈ 25-26 rows, independent of how big n_rounds is set), not a code bug -- the
   builder's prior prose describing these as "60-round episodes" in the checkpoint comment and REPORT.md was
   IMPRECISE REPORTING LANGUAGE (conflating the n_rounds cap with the actual realized episode length), not a
   change to any frozen number. Note: n_tokens/mem_delay/n_rounds are PREREG-frozen and this card does
   not change them; if SI-1 (a follow-up study, not published) wants REGISTERED episodes to actually reach n_rounds=60 rows, that is a
   FRESH PREREG decision for SI-1 to make explicitly (e.g. raising n_tokens, or defining padding behaviour),
   not something SI-0 may silently retrofit post-result. SI-0's own corrected run (below) keeps n_tokens=22,
   mem_delay=10, n_rounds=60 exactly as frozen and reports the realized episode-length distribution as a
   FINDING in REPORT.md, not a deviation from a number this card controls.

D7 (Q3 fix, distinct-genome counting; Q4 fixes, gate independence/G-COST/single timing). Four small code
   bugs, none touching a frozen PREREG number:
   - `suite.random_search_arm` counted every successful draw as a distinct evaluation even if two slots drew
     a byte-identical genome; PREREG section 4 defines budget B as counting DISTINCT genomes, "never cache
     hits". FIX: genomes already scored in the same arm (by canonical-JSON equality) are now tracked as
     DUPLICATE slots (reported separately from dropped-for-safety slots) and are not re-scored or
     double-counted in `n_evaluated`. In practice `random_genome_candidate` draws from 11+ independent
     uniform scalars, so a genuine duplicate among 256 real draws is astronomically unlikely and this fix has
     no observable effect on the REAL registered numbers (confirmed by `T4DistinctGenomeCounting`'s mocked
     regression test, which forces a degenerate generator to prove the counting logic itself, not to claim
     the real run was affected).
   - `suite.py`'s G-SEEDHASH check compared `seed_set_hash()` (computed from the live `evaluator.instances`
     module constants) against an "expected" hash ALSO computed from those same live constants, so the gate
     could never fail regardless of what the constants were set to. FIX: the expected-hash side now uses a
     separate literal copy of the PREREG 3.3 ranges, written directly in `suite.py`, independent of whatever
     `evaluator.instances` currently holds (regression: `T5GSeedhashIndependentOfLiveConstants`).
   - G-COST was measured into `perf.json` but never read by `verdict_of()`, so a >50ms/episode measurement
     would still render ENVIRONMENT_DELIVERED rather than PREREG section 8's
     ENVIRONMENT_DELIVERED_COST_OVER_BUDGET. FIX: `verdict_of` now takes G_COST as a required gate input
     (regression: `T6GCostInVerdict`).
   - `main()` measured episode timing TWICE (once before computing G_DET, once to build the written
     perf.json), so REPORT.md and perf.json could print different numbers for the same run (observed in
     run1_original: REPORT 4.082ms vs perf.json 4.278322584996204ms). FIX: timing is measured exactly once
     and the same `timing` dict is reused for the gate, REPORT.md's rendered text, and perf.json
     (regression: `T7SingleTimingMeasurementUsedEverywhere`).
   None of these four fixes touches a seed range, mixture law, reward constant, budget, or safety cap.

## Corrections after independent review round 2 (code bug, not a protocol change; disclosure + disposition)

Independent review (round 2, `changes_requested`) found that Q3's fix in round
1 (distinct-genome counting) did not address the OTHER half of PREREG section 5's text: "a slot whose
generator exhausts its 10 retries ... else the run FAILS with a named error" is a required NAMED FAILURE,
not merely a data-bookkeeping requirement. The run2 registered run (preserved verbatim at `run2_original/`,
committed alongside this file, never overwritten) dropped 2/256 RANDOM_SEARCH slots and 1/256 BEST_OF_N
slots (exactly as `run1_original/` also did -- the drop behaviour itself is unchanged and PREREG-anticipated
per D-GEN1 above) yet still rendered `ENVIRONMENT_DELIVERED`, which the reviewer correctly identified as giving a
run with an unequal/smaller budget a success verdict the frozen protocol does not authorize.

D8 (Q3 round-2 fix, named run failure on retry exhaustion). FIX: a new gate `G_RETRY_BUDGET` in `suite.py`'s
   `run()` is True iff NEITHER control arm (RANDOM_SEARCH nor BEST_OF_N) dropped any slot to
   `SafetyFloorExhausted` (i.e. both arms scored exactly `budget` distinct, safety-compliant genomes with no
   exhausted retries). `verdict_of` now checks this gate immediately after G-SAFETY and before G-NEG/G-COST
   (matching PREREG section 5's text position relative to section 3.4) and returns a NEW named verdict word,
   `RETRY_BUDGET_EXHAUSTED`, whenever it is False -- this is the "named error" PREREG section 5 requires and
   was previously missing; it is not one of the words PREREG section 8 enumerates verbatim, because section 8
   enumerates only the gates SI-0 computes for G-DET/G-SEEDHASH/G-SAFETY/G-NEG/G-SCOPE/G-HIDING and leaves the
   retry-exhaustion case to section 5's own "else ... FAILS with a named error" text, which this fix now
   implements literally. This does NOT: retune `MAX_RETRIES` (still 10, unchanged in
   `searchable/genomes.py`), replace a dropped slot with a fresh draw (random_search_arm's drop-and-continue
   logic is byte-for-byte unchanged), alter `dropped_slots`/`duplicate_slots`/`n_evaluated` reporting (still
   exactly as D7 left it), or change any frozen seed range, mixture law, reward constant, budget, or safety
   cap. New regression tests (`tests/test_auto_am_0032_determinism.py::T8RetryBudgetExhaustionFailsTheRun`)
   assert (a) `verdict_of` alone renders `RETRY_BUDGET_EXHAUSTED` whenever `G_RETRY_BUDGET` is False even if
   every other gate passes, and (b) a fault-injected generator that exhausts exactly one slot of one control
   arm, run end-to-end through the real `suite.run()`, is observed to flip the verdict away from
   `ENVIRONMENT_DELIVERED` -- confirming the fix is wired into the real code path, not only the unit-level
   `verdict_of` function.

   Both `run1_original/` and `run2_original/` are preserved verbatim (never deleted or overwritten) as this
   card's history. Because the SAME underlying scores/draws are being re-verdicted, not re-measured
   (confirmed: the corrected `report.json` differs from `run2_original/report.json` in exactly the single new
   `gates.G_RETRY_BUDGET` field, nothing else), re-running `suite.py` after this fix is NOT a "registered
   rerun to replace an outcome" in the sense PREREG/SPEC forbid (which is about re-tuning the PROTOCOL after
   seeing a result) -- it is regenerating the report/REPORT.md text to reflect a corrected VERDICT-COMPUTATION
   bug over data that was never re-drawn. The current `report.json`/REPORT.md/perf.json at the top level of
   the study directory are this corrected (third) rendering; the top-level primary verdict word is now
   `RETRY_BUDGET_EXHAUSTED`, not `ENVIRONMENT_DELIVERED`. Open question for the project: whether SI-0's own acceptance
   requires the LITERAL verdict word `ENVIRONMENT_DELIVERED` from one specific run, or whether correctly
   naming a retry-budget shortfall (rather than silently reporting success with an unequal budget) satisfies
   the TOOLING/FEATURE acceptance criteria of the study, is the project's decision, not this study's to make
   unilaterally; SI-1 (a follow-up study, not published) separately needs an explicit disposition for MAX_RETRIES/budget choices before
   it runs its own larger search, per REPORT.md section 10's disposition note.

## Disposition: this card reruns the REGISTERED suite after the D5-D7 code fixes

The original registered run (`run1_original/`) is PRESERVED, not deleted or overwritten, and remains part of
this card's history/provenance. Because D6's fix changes the actual per-round feature vectors fed through
`engine.evaluate` (a real behavioural change to make the harness match its own PREREG-specified mechanism,
not a report-only change), the original run's BASELINE/RANDOM_SEARCH/BEST_OF_N numbers no longer reflect the
corrected harness and must not be cited going forward; a corrected registered run is performed below and
becomes the harness's reported numbers. This is a CORRECTION of a build-time bug caught before any
comparative (SI-1/H1-H4) claim was ever made on top of the old numbers -- no PREREG-frozen number (seed
range, mixture law, reward constant, budget, safety cap) is changed, and this is explicitly not "retuning
the task family" after seeing a result (SPEC section 4's prohibition is about not changing the PROTOCOL
because a result looks surprising; fixing an implementation bug that violates the already-frozen protocol's
own text is the opposite of that -- it makes the implementation match PREREG, not diverge from it post-hoc
to chase a nicer number).
