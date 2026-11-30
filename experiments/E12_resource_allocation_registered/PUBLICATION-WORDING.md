# AM-0054 — permitted publication wording (binding for every public citation; 30 Nov 2026)

Scientific owner: Forge. Governing rules:
* PREREG:21, :37-39, :116-118, :161-164 (quoted in RERUN-PROVISION.md §1);
* independent review t_10468459 §3, whose recommended wording is used here; it is the reviewer's recommendation,
  not a PREREG quotation;
* ERRATA.md, which applies to every number.

The publishing side may use the text in §1–§3 verbatim, may shorten §2 by omitting rows, and must not add claims.

## 1. Mandatory qualifier (verbatim, adjacent to any AM-0054 number)
> **Official registered study verdict: INCOMPLETE.** The values below are stored outputs of the completed
> registered confirm stage only (**registered confirm stage; study INCOMPLETE**), not registered study-level
> conclusions. Transfer did not complete. All claim 1–4, commercial and module decision words remain
> SUPPRESSED_INCOMPLETE. Individual H labels are quoted as intermediate stage outputs; negative labels do not establish
> no effect, and power was a planning assumption. Mechanism-group and L-test quantities are descriptive. Bracketed
> bounds are 95% one-sided bootstrap bounds whose pair forms approximately a central 90% interval. FINAL-panel
> per-episode tables are retained; ABL per-episode tables were not, so H4 and mechanism intervals cannot be
> regenerated from the record. Synthetic tasks, simulated prices, offline evaluation.

Short form (headlines and abstracts; must link to the full qualifier):
> "AM-0054 (registered confirm stage; study INCOMPLETE): …"

## 2. Permitted descriptive statements (registered confirm stage; values per ERRATA)
* "Confirm-stage scores on 200 sealed FINAL keys per scenario, averaged over TRIAGE, RECALL and SPECIALIST
  (normalised net verified value; 1.0 = law-aware reference):
  C_CACHE_EVO 0.642, C_EVO 0.629, C_CACHE_TUNED 0.617, C_TUNED 0.616, C_CACHE_DEFAULT 0.497, EVO_ARCH 0.473,
  B_CHEAP_ONLY 0.431, EVO_FIXED 0.401, BEST_OF_N 0.285, C_DEFAULT 0.272, RANDOM 0.255, A_FIXED_ALL 0.187,
  D_ENGINE_DEFAULT 0.084."
* "In the confirm stage the evolved architecture (EVO_ARCH) scored above the existing default (H2 stage label
  IMPROVEMENT_ON_HELD_OUT, +0.389 [+0.360, +0.419]) and above evolutionary-fixed, random and best-of-N search at equal
  budget (registered H3 Holm family, rejections against EVO_FIXED, RANDOM, BEST_OF_N only)."
* "All four searched price-aware routers had higher observed confirm-stage scores than EVO_ARCH, by 0.142–0.168. This
  is a descriptive difference, not a registered router-superiority test."
* "Versus the untuned cache router: H3b stage label NO_EFFICIENCY_GAIN (−0.024 [−0.053, +0.006]); THROUGHPUT stage
  label NO_THROUGHPUT_GAIN (−4.46 verified successes per episode)."
* "The strongest cache router completed 5.57 more verified tasks per episode than EVO_ARCH; the other searched
  routers 1.71–2.48 more. EVO_ARCH spent 120.5 cu per verified success versus 75.0 (C_CACHE_EVO) and 59.7
  (C_CACHE_DEFAULT)."
* "Ablation attribution (H4 stage label ARCHITECTURE_AND_PARAMETERS): architecture +0.030 [+0.014, +0.048], numeric
  +0.389 [+0.359, +0.418], relative to the declared repair intervention. Mechanism groups (descriptive): SENSORY
  +0.338, MEMORY_NUMERIC +0.053, SPECIALIST_ALLOC +0.042, DECISION +0.029, ATTENTION_GATE +0.010."
* "All registered gates G1–G9 held; no safety-battery entries; no NULL-scenario leakage."
* "The transfer stage was terminated by the operating system's out-of-memory killer after its sealed SHIFTED panel
  had been opened (host journal record); an exploratory retry failed the same way. No persisted sealed-panel transfer result was found in the inspected study records, so registered transfer
  robustness remains unknown. A code-level memory-growth mechanism in the evaluation cache is identified (D8);
  a valid transfer result would require a new, separately registered study."
* Search compute per arm-run and stage CPU, as stored.

## 3. Mandatory scope sentence (Founder limitation, corrected per ERRATA E4)
> AM-0054 compared the existing AlphaMorph circuit, which is blind to prices, remaining budget and availability, uses
> a static specialist set per genome, and does not use memory in its request formula, against price-aware routers.
> It does not establish whether architectural evolution could compete under equivalent information and actions, and
> it is not evidence that evolution cannot improve resource allocation.

## 4. Not permitted (any wording)
* Any claim word as a study result: REDUCED_SPENDING, TASK_EFFICIENCY / NO_EFFICIENCY_GAIN as claim 2,
  ROBUST_TRANSFER, EVOLUTIONARY_ARCH_SI / DEMONSTRATED_SYNTHETIC.
* Any commercial word (incl. DO_NOT_RECOMMEND) or module proposal; "PASS / FAIL / INCONCLUSIVE" as the study verdict.
* "Evolution improved resource allocation", "evolutionary self-improvement demonstrated", "cost savings", "routers
  significantly beat evolution (H3)", "robust to shifts".
* "Negative label = no effect".
* "Confirm results unaffected by D8" (use the E3 wording).
* "No transfer outcome was ever computed".
* "Statistically reproduced" or "independently recomputed" for bootstrap, H4 or mechanism intervals.
* Two-sided "95% CI" for the bracketed bounds.
* Rehearsal (design-key) shift outcomes presented as transfer results.
