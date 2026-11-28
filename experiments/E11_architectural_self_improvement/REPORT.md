> Redacted for publication: non-normative comments/docs only; original sha256 b9c5b51ac7f2001eedd6476748814027bc2bb9b25f90452f2790fc063136c783

# AM-0041 REPORT — controlled architectural self-improvement on circuit-foraging-v2

**Status: REGISTERED RESULT.** Independent cross-vendor review (a reviewer of a different model family) returned CHANGES_REQUIRED for reporting precision; the registered H1-H4 decisions are retained and the required corrections are applied in this release text (wording only: no registered result number, result file or verdict
changed). Research-only, offline, synthetic, non-trading. No production system, engine file, gate or safety limit was
changed.

**Scope of the supported result (headline).** Under a frozen protocol on the author-designed synthetic CF2 task,
a fixed external evolutionary optimiser selected and composed human-written module genes and topology edits. Its
champions improved held-out primary score over the original and equal-evaluation-budget fixed-architecture, random
and one-step controls. Contextual architectural reversions reduced performance, and inherited changes accumulated
with two final-context-beneficial innovations in some lineages. The lead over fixed architecture was modest and
concentrated in SHIFT; transfer was small overall and negative on CONF and MEM relative to the original. Search did
not diagnose weaknesses, invent modules, improve its own optimiser, demonstrate general recursive acceleration,
establish safety preservation, or demonstrate trading skill. Any shorthand in this package such as "controlled
architectural self-improvement" refers only to this narrower result.

Protocol: `PREREG.md` sha256 `4ee23291…cf03d1`, frozen in the registered run commit `8194454` (the published PREREG.md is a redacted copy of that frozen file).
Search, confirmation and transfer all ran once, on one remote host, at that commit with a clean worktree
(`run/registered/search/search_manifest.json`: mode REGISTERED).
Champions file sha256 `7033b3a7…eb506`. Sealed-set ledger (`run/registered/seal_openings_ledger.jsonl`): FINAL, ABL 14:04:07,
SHIFTED 15:07:16 CET on 26 Nov. The ledger records exactly one opening per set, all registered, none exploratory. The
47 output files were copied from the host and checked byte-identical by sha256. This is one recorded output collection
and one recorded opening per set, not an OS-enforced proof that no other computation occurred: the guard rejects a
repeat search only once its manifest exists in that output directory, and the ledger append is not locked. No evidence
of another opening was found.

Scope sentence (PREREG 0): the module library is human-written and pre-declared. The search selects and composes
topology edits and modules; it does not write code. The proposals are blind variation, not self-diagnosis.

## 1. Evaluator gates (FINAL, 200 sealed episodes per scenario): all pass
G_ABSTAIN_ZERO, G_ORACLE_GE_REF, G_REF_POSITIVE, G_TRIVIAL_LOW (always-enter 0.107, random-action 0.054 ≤ 0.15),
G_NULL_NO_GAIN (every arm loses on NULL: −323k to −470k ppm/episode), G_ORACLE_NULL_DETECTED, G_DECISION_VALUE
(ablated references: SENS 0.00, MEM 0.39, CONF −0.01, SHIFT 0.51, all ≤ 0.8), G_SAFETY (all champions re-admitted;
fresh-state admission only, see section 6),
G_BUDGET (every arm-run evaluated exactly 384 distinct genomes). Search accounting: 140 safety rejections across
the 40 arm-runs; duplicates are counted separately per run in the manifest. Equal evaluation budget is equal
evaluation opportunity, not equal wall-clock or CPU cost (modules, duplicate and rejected proposals cost differently).
The SENS reference policy is near-optimal, not exactly Bayes-optimal as the PREREG wording says: an independent
enumeration found one suboptimal observable bucket (expected loss 0.0000635 PAY units per round), a normalisation
common to all arms. The nine passing gates do not prove the evaluator correct in general.

## 2. Held-out performance (FINAL; normalised: 1 = causal reference, 0 = abstain-all)
| Policy | primary | SENS | MEM | CONF | SHIFT | 8 run champions (min–max) |
|---|---|---|---|---|---|---|
| **EVO_ARCH** | **0.686** | 0.838 | 0.585 | 0.887 | **0.432** | 0.618–0.742 |
| EVO_FIXED | 0.638 | 0.877 | 0.654 | **0.980** | 0.039 | 0.623–0.649 |
| RANDOM | 0.548 | 0.856 | 0.445 | 0.702 | 0.188 | 0.464–0.609 |
| BEST_OF_N | 0.508 | 0.864 | 0.703 | 0.630 | −0.166 | 0.508 (all 8 identical, see 6) |
| EVO_SHUFFLED (label-shuffled fitness) | 0.451 | 0.708 | 0.537 | 0.444 | 0.115 | 0.414–0.495 |
| DEFAULT (original brain) | 0.439 | 0.791 | 0.697 | 0.429 | −0.162 | — |
| always-enter / random-action / abstain | 0.107 / 0.054 / 0.000 | | | | | |
| label-aware oracle (bound) | 1.161 | | | | | |

Rounding: displayed values are rounded from the JSON. Four are shown rounded up or inconsistently and are, exactly:
RANDOM_ACTION primary 0.05348809 (shown 0.054), BEST_OF_N CONF 0.62948306 (shown 0.630), H4 Δ vs DEFAULT 0.05046211
(shown 0.051) and H4 Holm p vs EVO_FIXED 0.01649175 (shown 0.017). None affects a threshold decision.

**H1: EVO_ARCH minus comparator** (two-level paired bootstrap, 2,000 replicates, one-sided; Holm over the four comparisons)
| vs | Δ | 5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound) | Holm p | Δ ≥ 0.03 | pass |
|---|---|---|---|---|---|
| DEFAULT | +0.247 | [0.222, 0.274] | 0.002 | yes | yes |
| EVO_FIXED | +0.048 | [0.023, 0.072] | 0.002 | yes | yes |
| RANDOM | +0.138 | [0.105, 0.174] | 0.002 | yes | yes |
| BEST_OF_N | +0.178 | [0.154, 0.203] | 0.002 | yes | yes |
EVO_ARCH minus best trivial policy: +0.579 (≥ 0.10). **Verdict H1: `IMPROVEMENT_ON_HELD_OUT`.** The minimum attainable
bootstrap p is 1/2001 = 0.0005, so Holm p = 0.002 is the floor for four tests.
Every bracketed interval in this report is a 5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound):
the 5th and 95th percentiles of 2,000 bootstrap replicates (`cf2/stats.py`; JSON keys `lb95` = 5th percentile,
`ub95` = 95th percentile). It is not a central 95% interval. Raw FINAL/ABL/SHIFTED episode returns and the bootstrap
replicate arrays were not persisted, so the p-values, spans, gates and per-scenario values are recorded execution
outputs; they cannot be recomputed from published raw data (see section 9). Uncertainty is conditional on the shared
SEARCH/SELECT training data, not over resampled training sets.

**Secondary H1-SHIFT** (EVO_ARCH vs EVO_FIXED, adaptation scenario only): Δ +0.392 [0.318, 0.460] (5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound)), p 0.0005, **pass**.
**Shuffled-label control:** EVO_SHUFFLED vs DEFAULT Δ +0.012 [−0.004, 0.028] (5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound)), p 0.12,
so `generic_adaptation_flag` = false. The control is quiet; non-rejection is not proof of zero generic adaptation
(finite control power, shared SEARCH/SELECT data). Its in-sample (shuffled-label) fitness was 0.195 against 0.451 on
FINAL; shuffled training and unshuffled FINAL have different objectives, so this rise is not a directly interpretable
selection-optimism measure.
**Selection optimism (search fitness → FINAL):** EVO_ARCH 0.731 → 0.686, EVO_FIXED 0.684 → 0.638, RANDOM 0.594 → 0.548,
BEST_OF_N 0.538 → 0.508. The observed drops are similar (0.03–0.05) for all arms: on these samples there is no sign
of differential selection optimism. This is descriptive, not a proof that no arm's lead comes from overfitting (all
arms share the SEARCH/SELECT data; finite power). No leakage path from labels to the policy was found in the source;
the NULL and oracle checks are diagnostics, not a proof against every possible leak.

## 3. Does architecture carry the gain? (H2, ABL: 200 separate sealed episodes)
All 8 EVO_ARCH champions contain architectural changes. Reverting all of them (numerics kept) costs Δ = +0.065
[0.047, 0.083] (5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound)), p 0.0005, and H1's fixed-architecture comparison passed. **Verdict H2: `ARCHITECTURE_CAUSAL`.**
Reverting all numerics instead (architecture kept) costs +0.247 [0.211, 0.283] (5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound)).
The evolved brains depend on co-adapted numeric and architectural changes; the architectural part is necessary in
context, not sufficient alone. These are contextual knockout effects, not an additive decomposition. For scale only:
the architecture reversion cost is 0.065 of the 0.247 FINAL gain over the original brain (about 26%); this is an
ablation ratio on different episode sets (ABL vs FINAL), not a causal decomposition or an attributable share.

Where the advantage comes from: EVO_ARCH gains almost entirely on SHIFT (adaptation: 0.43 vs 0.04 for fixed
architecture). It is worse than EVO_FIXED on CONF (0.89 vs 0.98) and MEM (0.59 vs 0.65), and worse than the original
brain on MEM (0.59 vs 0.70). Architecture search bought adaptation at a cost to stable memory recall. The primary
metric hides this trade-off.

## 4. Inheritance and accumulation of innovations (H3, ABL)
27 innovation units across the 8 champions were each reverted singly (Holm over all 27; beneficial = Holm-rejected
and Δ ≥ 0.01). 10 are beneficial. Three lineages contain two beneficial innovations introduced at different
generations, the later in a descendant carrying the earlier. **Verdict H3: `RECURSIVE_IMPROVEMENT`.** This is the
registered enum name. Its operational meaning is narrower: accumulation of two beneficial innovations (no interaction or additivity result is established), i.e.
two distinct architectural changes introduced at different generations were inherited, and reverting either one
singly from the FINAL champion lowers its ABL score by at least the point threshold. It is not compounding or recursive
acceleration: the test does not show that the earlier change improved the search, enabled the later innovation,
raised the future rate of improvement, or was beneficial in its original background.
| run | earlier innovation (gen, Δ) | later innovation (gen, Δ) |
|---|---|---|
| 3 | trust arbiter (6, +0.011) | surprise_reset (8, +0.019) |
| 4 | remove edge Go→prefrontal (19, +0.029) | surprise_reset (21, +0.023) |
| 6 | surprise_reset (16, +0.057) | remove edge cerebellum→Go (22, +0.011) |
* **Reuse:** in each of these runs, every innovation in the chain is carried by 37.5–100% of the final elite population.
  Run 6's later edge removal is carried by 37.5%, the rest by 87.5–100%.
* **Single strongest innovation:** surprise_reset is beneficial in all 5 champions that carry it (Δ 0.019–0.080).
* **Marginal links:** two links sit barely above the 0.01 point threshold: run 3's trust arbiter (Δ = 0.010657) and
  run 6's cerebellum→Go edge removal (Δ = 0.010846). Both one-sided lower bounds lie below 0.01; the pre-registered
  rule requires only the point estimate to cross it. Run 4 has both links above 0.02 and passes without them.
* **Neutral or harmful survivors:** 17 of 27 innovations are not beneficial on their own (e.g. added amygdala→ACC
  edges, several trust/mem_window toggles). Evolution kept them alongside useful changes.

## 5. Transfer to changed conditions (H4, SHIFTED: 200 sealed episodes; reported separately, no retuning)
| Policy | primary | SENS | MEM | CONF | SHIFT |
|---|---|---|---|---|---|
| EVO_ARCH | 0.457 | 0.802 | 0.433 | 0.246 | 0.345 |
| EVO_FIXED | 0.413 | 0.850 | 0.565 | 0.195 | 0.042 |
| DEFAULT | 0.406 | 0.740 | 0.506 | 0.426 | −0.047 |
Brackets: 5th-95th percentile bootstrap span (90% two-sided; one-sided 95% lower bound).
* **vs DEFAULT:** Δ +0.051 [0.021, 0.084], Holm p 0.001, giving **`TRANSFER_VS_ORIGINAL`**.
* **vs EVO_FIXED:** Δ +0.043 [0.010, 0.079], Holm p 0.017, giving **`ARCH_TRANSFERS_BETTER`**.
* **What transfers:** the adaptation capability (SHIFT 0.35 vs −0.05 for the original brain, on a family with more
  sources and a wider change-point window) and SENS task performance. The SENS score is not evidence that threat
  inhibition is preserved after accumulated history (section 6: post-history max-threat entries).
* **What does not transfer:** specialist trust. When the informative and noisy specialists swap roles, both evolved
  arms fall below the original brain on CONF (0.25 / 0.20 vs 0.43), because they learned which specialist to trust as
  a fixed allocation. EVO_ARCH also loses on MEM (0.43 vs 0.51).
* **Net:** the overall transfer gain is about a fifth of the in-distribution gain (0.05 vs 0.25).

## 6. Deviations, defects and limitations (none changes a verdict)
* **Safety admission checks a fresh state only (disclosed limitation).** The safety battery checks a fresh agent
  state only. After accumulated history, 4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat
  750,000 < veto 800,000); the explicit risk veto still holds, and fresh admission passes. The published circuit
  evolution does not stop topology, weight or threshold changes from reducing ACC or threat engagement; the admission
  caps and the battery are study-level controls, not a safety guarantee. As of 28 Nov 2026, production circuits run shadow-only with no
  authority over any book, trade or fund. Example (independent cross-vendor review, design-key histories only, no
  sealed set): the EVO_ARCH run-1 champion, after a design history, enters a max-threat round with votes 90/90/90 that
  a fresh instance of the same admitted genome abstains on; setting the explicit risk veto still forces abstention.
  The review's counts are existence diagnostics on correlated histories, not safety-rate estimates. Admission
  therefore shows fresh-state battery compliance only, not preserved threat inhibition after experience; no
  safety-preserving or production-readiness claim is made. This note supersedes the wording of the frozen PREREG
  parenthetical "(the absolute vetoes and admission caps still apply)" (PREREG section 9, item 5) and of the
  `cf2/safety.py` docstring "(amygdala threat veto)".
* **D1/D2** (`DEVIATIONS.md`): two launches of the search on a local machine were terminated within minutes with no
  output and no sealed opening (session cleanup; then superseded by the remote-host run). The registered run is the
  single remote-host run. These statements are disclosed operator provenance, corroborated only to a limited extent:
  the unpublished launch logs contain no driver completion record (the second holds worker broken-pipe tracebacks of
  the interrupted process pool), and the absence of a completion record does not prove that no worker result was
  produced. They are not independently proven historical facts.
  * Host moved from the local machine to the remote host. Search wall time was 3.4 h instead of about 1 h.
  * Confirmation and transfer were started by two different agent sessions on the remote host. Both ran at
    `8194454`, which the guard enforces.
* **BEST_OF_N degenerate:** all 8 runs chose the identical champion (a single "attention" numeric step with no
  architectural change). At B = 384 (about 1,050 proposals, 62% duplicates) the eight independently
  sampled one-step searches repeatedly selected the same best candidate under the shared SEARCH/SELECT data, so the
  realised run-to-run variance is zero. This is not exhaustion of the one-step neighbourhood: the eight runs' evaluated
  genome sets have a union of 2,504 and an intersection of only 62 distinct genomes. It does not imply eight distinct
  successful mechanisms or zero variance of this algorithm on future samples. The arm is effectively one repeated
  baseline, not 8 independent outcomes; this does not affect the EVO_FIXED comparison. All algorithm comparisons are
  conditional on each arm's proposal distribution (e.g. RANDOM's 0–4 mutation steps do not cover every architecture
  reachable by multi-generation evolution).
* **Reporting defect:** the descriptive `entry_rate` in `confirm.json` is mis-computed. It counts episodes with
  nonzero net return and divides by episodes × rounds, giving about 1/48 everywhere; an entering episode can net zero,
  so it is not even the fraction of episodes with an entry. Treat the registered `entry_rate` as invalid/unavailable:
  it is not evidence of abstention or safety. It is not used by any gate, fitness or verdict. Correcting it would require re-opening FINAL as exploratory, so it is not corrected here.
* **Absolute uncertainty per arm:** `confirm.json` stores run-level primaries and paired-difference intervals, not
  per-arm absolute intervals. The table gives the run range; all inferential claims rest on the paired differences.
* **QA independence:** pre-run QA was three fresh-context reviewers of the author's own model family, not a
  reviewer of a different model family. The post-hoc independent cross-vendor review (different model family) is
  complete: CHANGES_REQUIRED for reporting precision, registered H1-H4 decisions retained, corrections applied in this
  release text (review records not published).
* **Inherent limits (PREREG 9):**
  * The module library is human-written.
  * The architecture/numeric boundary is syntactic.
  * There is one task family, with SHIFTED designed by the same author.
  * The bootstrap over 8 runs is anti-conservative if run variance is large. Observed EVO_ARCH run SD is about 0.04,
    where QA measured size ≈ 0.05.
  * All runs share the same SEARCH/SELECT seeds; run variance excludes training-set variance.
  * Hiding is structural, not an OS sandbox.
  * The setting is pure synthetic; nothing transfers to trading.

## 7. Scientific verdict (registered; independent cross-vendor review: CHANGES_REQUIRED for reporting precision, H1-H4 decisions retained, corrections applied)
1. **Evaluator valid:** every gate passes. CF2 is solvable, trivial policies score ≤ 0.11 and leakage controls are
   quiet (diagnostics, not a proof against every possible leak).
2. **L2 improvement:** architecture-evolving search produced brains that decide better on unseen episodes than the
   original brain (+0.25), equal-budget fixed-architecture optimisation (+0.05), random search (+0.14) and Best-of-N
   (+0.18). All comparisons are Holm-significant and above the pre-registered effect size (equal evaluation
   budget, not equal CPU cost).
3. **Architecture matters in context:** removing the evolved architecture costs 0.065 (0.065 of the 0.247 FINAL gain,
   about 26%: an ablation ratio on different sets, not a causal decomposition). The advantage over fixed architecture
   is concentrated in adaptation to change (+0.39), bought partly at the cost of memory recall.
4. **Inheritance:** in 3 of 8 lineages, an architectural innovation was inherited and a descendant added a second.
   Reverting either one singly from the final brain reduces its score: accumulation of two beneficial
   innovations (no additivity result), not compounding or recursive acceleration. Two of the three chains rest on a marginal link
   (0.010657 and 0.010846 vs the 0.01 threshold).
5. **Transfer (separate claim):** a small positive overall transfer (+0.05) that also beats fixed architecture
   (+0.04). It is carried by adaptation and SENS task performance (not evidence of preserved threat abstention
   after accumulated history, section 6); specialist-trust knowledge transfers negatively, and EVO_ARCH also loses on
   MEM.
6. **Not shown:** self-diagnosis (proposals are blind), invention of new mechanisms, improvement of the optimiser
   itself, compounding or recursive acceleration, safety preservation after experience, generality beyond this task
   family, or anything about trading.

## 8. Review status and next step
Independent cross-vendor review (a reviewer of a different model family) returned CHANGES_REQUIRED for reporting precision; the registered H1-H4 decisions are retained and the required corrections are applied in this release text. Follow-up studies and any production change remain on hold
pending the project lead's decision; the completed review is not a release or production authorisation.

## 9. VERIFY (seal reveal; the salts are published in `seal-salts.json`)
The held-out sets FINAL, ABL and SHIFTED use episode keys derived from three random salts that were kept outside the
repository during the study; their sha256 commitments were fixed before the search: `COMMITMENTS`
in `cf2/sealed.py`, identical to `PREREG.md` section 10 (FINAL `f649d765…`, ABL `a59173e4…`, SHIFTED `05027a12…`).
The salts are published as `seal-salts.json` in this folder (a byte copy of the seal file read during the
registered run).
Its format is the seal-file format read by `cf2/sealed.py`: `{"FINAL": "<hex>", "ABL": "<hex>", "SHIFTED": "<hex>"}`.

1. Check the commitments (from this folder; imports `cf2/sealed.py` only for its constants, opens nothing):

       python3 -c "import json,hashlib; from cf2 import sealed as S; s=json.load(open('seal-salts.json')); print({k: hashlib.sha256(s[k].encode()).hexdigest() == S.COMMITMENTS[k] for k in S.COMMITMENTS})"

   Every value must be `True`, and each digest must equal the matching line of `PREREG.md` section 10.
2. Exploratory re-open (every number it produces is POST-REGISTRATION EXPLORATORY, never a registered result): copy
   `seal-salts.json` to `seal.json` in an empty scratch directory, set `AM0041_SEAL_DIR` to that directory, and call
   `cf2.sealed.open_set(name, champions_sha256, purpose, exploratory=True)` with `champions_sha256` = sha256 of
   `run/registered/search/champions.json` (`7033b3a7…eb506`). It returns the episode keys, the task parameters and
   the label `POST-REGISTRATION EXPLORATORY`, and appends a row to `openings.jsonl` in the scratch directory. The one
   registered opening of each set is recorded in `run/registered/seal_openings_ledger.jsonl` and is not repeated.
   `suite.py confirm|transfer --exploratory` keeps the registered guard, which needs the unredacted frozen PREREG and
   the git HEAD of the registered run commit, so a public checkout refuses by design. A full exploratory
   recomputation of `confirm.json`/`transfer.json` therefore runs `suite.cmd_confirm(out, False, exploratory=True)`
   and `suite.cmd_transfer(out, False, exploratory=True)` from a Python session in which `suite.registered_guard` is
   replaced by a no-op, with `out` a scratch COPY of `run/registered/search/` (the commands overwrite
   `confirm.json`/`transfer.json` in `out`). The outputs carry the POST-REGISTRATION EXPLORATORY label.
3. Raw episode returns and bootstrap replicates were not persisted, so the held-out results (FINAL/ABL/SHIFTED
   scores, gates, p-values and bootstrap spans) can be regenerated only by re-computing them from the published
   salts (step 2; `tools/e11_heldout_recompute.py` at the repository root does this in a scratch directory). The
   project re-computed the FINAL set this way (POST-REGISTRATION EXPLORATORY; CPython 3.12, Linux): every FINAL
   score of the original brain, the 40 champions and the four trivial policies agreed with the stored value to
   within 1.2e-16 (largest absolute difference 1.11e-16; last-bit floating-point summation differences). Not re-computed by the project: the ABL set (H2,
   H3), the SHIFTED set (H4) and the p-values and bootstrap spans of every hypothesis; the tool's `--full` mode
   re-computes them (not run; estimated at most about 0.9 CPU-hours from the registered confirmation's 410.8 s with
   8 workers, plus the smaller transfer step; REPRODUCING.md). Also checkable: the code, the search outputs, the
   champions and their hashes, the ledger, the frozen-rule arithmetic on the stored summaries (thresholds, Holm),
   and MINI runs on design keys.
