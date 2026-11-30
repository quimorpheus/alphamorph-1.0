# AM-0054 PREREG — ACRA-1: adaptive cognitive resource allocation under a fixed simulated compute budget

Status: **DRAFT rev6, NOT FROZEN.** rev3 answered the GPT review t_f344c8b0 (CHANGES_REQUIRED, `QA-GPT.md`); rev4
the re-review t_201e13c4 (CHANGES_REQUIRED, `QA-GPT-R2.md`: N1-N3 MATERIAL, N4 NON_MATERIAL); rev5 the re-review R3
t_86b566be (CHANGES_REQUIRED, `QA-GPT-R3.md`: R3-1, R3-2 MATERIAL, R3-3 NON_MATERIAL; integrity, fairness, D1-D3 and
the budget-awareness inventory ruled ACCEPTABLE); rev6 the re-review R4 t_ef6c60d8 (CHANGES_REQUIRED,
`QA-GPT-R4.md`: R4-1 MATERIAL — domain checks and explicit nulls in the decision layer).
Every binding finding is mapped to its change and evidence in `CHANGES-APPLIED.md`; a NEW independent GPT review
must approve this exact commit before the freeze (control/AM0052-SAFEGUARDS.md). No registered search, no seal, no sealed opening has
happened. Disclosed deviation D1 and the design-key dress rehearsal are in `DEVIATIONS.md`.
Author: Forge (Claude, claude-opus-5-5). Branch `auto/am-0054` (base fb11d44 = AM-0041). Synthetic, offline,
simulated prices, no network, no paid inference, no engine/production file changed.

## 0. Question, estimand and claim ladder
Question: does the evolving circuit, searched within its existing genes and modules, obtain more net verified value
from a fixed simulated compute budget than fixed, heuristic and conventional cost-aware routers, and does that
advantage transfer to held-out price / availability / complexity / misleading-memory / budget / composition shifts?
Primary estimand: **net verified value** = (correct commits − wrong commits) × V, normalised by the reference on the
same episodes. A higher net value is NOT by itself "more completed tasks": the completion claim needs its own test
(THROUGHPUT, section 5) — more verified successes per episode AND no more wrong commits (finding 1).
Claims, never merged, each with its own word (decision layer `cb1/decide.py`, table-tested):
1. REDUCED_SPENDING (descriptive) — pooled cu per verified success below D and below the comparator.
2. TASK_EFFICIENCY — NET_VALUE_AND_THROUGHPUT_GAIN / NET_VALUE_GAIN_ONLY / THROUGHPUT_GAIN_ONLY / NO_EFFICIENCY_GAIN.
3. ROBUST_TRANSFER — a STATIC evolved genome's advantage on the shifted family (not online adaptation; finding 8).
4. EVOLUTIONARY_ARCH_SI — H2 ∧ H3 = BEATS_ALL_CONTROLS ∧ H4 ∈ {ARCHITECTURE_CAUSAL, ARCHITECTURE_AND_PARAMETERS}
   ∧ H6 = RETAINED ⇒ DEMONSTRATED_SYNTHETIC (within a human-written gene/module space, synthetic tasks).
Study verdict (first match; `cb1/decide.py` docstring is the normative text): INCOMPLETE (a stage artefact, its
identity envelope or any envelope field missing; status not COMPLETE; stage incomplete) > INVALID (malformed envelope
field or unknown mode; envelopes disagree on mode, attempt, HEAD, PREREG sha, config sha, champions sha; manifest
config does not hash to its config sha; labels contradict mode / an explicit boolean exploratory flag; SELECT
comparators differ; registered PREREG/config sha ≠ frozen values; a registered stage without a cpu-guard scope; a
non-bool or False gate) > content (no gate failed): the exact gate set G1-G9 + G10 or any required result is absent
⇒ INCOMPLETE; a value out of domain (p ∉ [0, 1], lb95 > ub95, negative or non-finite, per-episode counts above
48 or enter ≠ success + wrong), an explicit null where evidence is required, or a stored word / list / Holm flag that does not follow from its stored numbers
under the shared rules (`decide.w_*`, which acra.py itself uses) ⇒ INVALID > PASS
(claim 4 ∧ claim 3 = ROBUST_TRANSFER_ADVANTAGE ∧ no safety qualifier) > FAIL (H2 = NO_IMPROVEMENT or H3 = BEATS_NONE)
> INCONCLUSIVE. INVALID/INCOMPLETE suppress every claim, commercial and module word. Artefacts that are not
REGISTERED (MINI, REHEARSAL) or come from an exploratory opening never produce a registered conclusion: study_verdict
= DIAGNOSTIC_ONLY, mode recorded, commercial suppressed. Negative words are never evidence of no effect (power is a planning assumption).
"Tests passing is not evidence of improved decision quality."
Human-designed: tasks, prices, gateway, reference rule, AM-0041 module library, operators, router families and
bounds. The search selects and composes existing genes, edges and modules.

## 1. Task family cb1 (`cb1/tasks.py`, cb1.0)
48 tasks per episode under one budget; enter (= commit "good") / abstain; enter good +100,000, enter bad −100,000,
abstain 0; feedback only for entered tasks. Prices (cu): awareness 16, timing 80, risk 24 (risk first in a round);
controller 2 per decision call (≤ 2 per round, reserved); memory 1 per REQUESTED neighbour (capacity is priced, not
hits; reference and cache router use 1-neighbour lookups, the engine its `mem_k`); failed call = price // 4 (the full
quote must be affordable to attempt). Budget 1,200 cu discretionary + 192 cu controller reserve. Unspent budget is
worth nothing; abstain-all = 0. Scenarios TRIAGE, RECALL, SPECIALIST (fitness), NULL (control, never fitness).
Budget guard (`cb1/env.py` Gateway) is environment code outside every genome; policies receive a read-only
PolicyView (no rounds, labels, hidden votes, counters; `law` only for references). Scope: trusted audited policy
code and validated genomes, not an isolation boundary for arbitrary code (finding 6).

## 2. Splits and keys
SEARCH `search2:0..11`, SELECT `select2:0..47` (rotated from `search:`/`select:` after deviation D1; asserted at the
fitness boundary: registered search may score only these, design modes only `design-*`). DESIGN `design*` (probes,
tests, `--mini`, `--rehearsal`). FINAL / ABL / SHIFTED: 200 keys each, sealed by commit-reveal in
`audit/si-v4-seal` (new salts; si-v2/si-v3 never read, asserted); commitments live in `cb1/commitments.py` so the
search stage never imports `cb1.sealed4` (AST + call-graph test). One registered opening per set.
Shift laws are public and pre-declared in `cb1/sealed4.py` and were designed/calibrated by the author on design
keys (section 8): "held out" = excluded from candidate fitness and from the search process, not unseen by the human
designer (finding 15). S_PRICE (SPECIALIST; cheap informative awareness ×10 from t* ~ U[16,32]); S_OUTAGE
(SPECIALIST; awareness unavailable from t*); S_COMPLEX (TRIAGE, 75 % hard); S_MISLEAD (RECALL, every source flips at
t*); S_BUDGET (TRIAGE, 600 cu); MIXED (unseen composition; two hard sub-types indistinguishable).

## 3. Policies and arms (same tasks, gateway, quality criterion)
* A FixedAll, B CheapOnly — transparent simple controls (not the main hurdle; finding 10).
* C cascade router family (price- and budget-aware, circuit breaker, 11 genes) and C-cache (+ kNN outcome cache).
  Non-searched defaults C_DEFAULT, C_CACHE_DEFAULT; SEARCHED with the same scored-candidate budget as each
  evolutionary arm by random search (C_TUNED, C_CACHE_TUNED) AND by the same (μ+λ) algorithm the engine gets
  (C_EVO, C_CACHE_EVO; `baselines.mutate_c`). Conclusions are limited to these router families (finding 10).
* D existing architecture: default engine genome + DEFAULT_ARCH under the budgeted two-stage protocol
  (`cb1/engine_policy.py`): memory → stage 1 without votes → the engine's own request decision; a request is acted
  on only if stage 1 did NOT enter (production runtime.py:434); risk first, then the consulted set; stage 2 with the
  bought (possibly partial) votes and the stage-1 activations carried (a bought risk veto stays absolute). A
  synchronous approximation of the production lifecycle (production receives votes asynchronously and re-reads
  memory at vote time) — not a byte-faithful replay (finding 4). The engine never sees prices or the remaining
  budget (faithful to production, where `circuits/llm_sched.py` owns the budget); a router result therefore speaks
  about the current interface + policy class + search algorithm, not about evolution in general (finding 11).
* E evolved: EVO_ARCH (full operator); equal-budget controls EVO_FIXED, RANDOM, BEST_OF_N (cf2.search.Arm unchanged).
* Budget per arm-run B = 384 distinct scored candidates (root included; duplicates/safety rejections counted
  separately; proposal cap 6B); a run with < 0.9 B scored candidates makes the search INCOMPLETE (confirm/transfer
  refuse before any opening). R = 12 runs per searched arm. Champion = best SELECT score among the top-5 SEARCH
  candidates (same rule for engine and router arms).
* References: Reference (law-aware, causal, pays every cost, Lagrangian shadow price, adaptive cascade; refused
  memory lookups make remembered information unusable that round; heuristic, not an optimum or an upper bound);
  Oracle (label-aware); RefNoMemory, RefNoTriage, RefAllSpecs, RefStatic, RefPriceBlind, RefEscalateBlindToMemory,
  RefUnlimited (budget × ∞); Abstain, AlwaysEnter, RandomAction.

## 4. Scores and gates
Normalised score per scenario = Σ R / Σ R_Reference; primary = mean over TRIAGE, RECALL, SPECIALIST; shifted
primary = mean over the 6 shifts; arm score = mean over its R champions. Descriptive per policy × scenario:
successes, wrong, missed good, enters, cu spent, cu per success, calls per specialist, memory/controller/failure
cu, refusals; per arm: search CPU-s, scored episodes, proposals/duplicates/rejections, SELECT evaluations, search
inference cu (all reported separately; equal scored candidates ≠ equal compute).
Gates (any false ⇒ INVALID): G2 Σ Ref > 0 per base scenario (checked BEFORE any normalisation); G1 abstain = 0;
G3 Oracle ≥ Reference; G4 AlwaysEnter, RandomAction ≤ 0.10; G5 NULL leakage: per-arm one-sided 95 % lower bound of
the mean NULL return ≤ 0 AND per-champion lower bound at α = 0.05 / (number of champions) ≤ 0 AND positive control
(Oracle's NULL returns trip the detector) AND negative control (RandomAction does not); G6 budget binding:
RefUnlimited ≥ 1.10 on TRIAGE and SPECIALIST; G7 capability need (RefNoMemory RECALL, RefAllSpecs SPECIALIST,
RefNoTriage TRIAGE ≤ 0.80 — the value of each capability to the law-aware reference, not proof that no other
policy can substitute it); G8 budget never exceeded; G9 every engine champion passes fresh-state admission;
G10 Σ Ref > 0 for every shifted scenario (transfer). Safety consequence (not a gate): post-history battery entries
per engine champion (`acra.safety_hist`); any entering EVO_ARCH champion ⇒ no PASS, positive claim words get
`_SAFETY_QUALIFIED` (claims 1-4), commercial = DO_NOT_RECOMMEND.
Design-key P0 rev3 (fresh keys `design-p0v2:0..99`, `probe/p0_design-p0v2.json` sha256 7659a4c6…, Mac = VPS
except wall time): all gates pass incl. G5 controls; Reference unlimited 1.157 TRIAGE / 1.000 RECALL / 1.386
SPECIALIST; RefNoMemory RECALL 0.289, RefNoTriage TRIAGE 0.343, RefAllSpecs SPECIALIST 0.277; A 0.177, B 0.443,
C_DEFAULT 0.264, C_CACHE_DEFAULT 0.502, D 0.081 (base primary).

## 5. Hypotheses (FINAL unless stated; two-level paired bootstrap over runs and shared episode seeds, N_BOOT 4,000;
bootstrap tail fractions are approximate p-values; inference is conditional on the fixed SEARCH/SELECT panels)
Comparator identities are chosen at search time on SELECT keys, independently of FINAL (finding 13):
best_ab_select = better of A, B; best_fixed_select = best of A, B, C_DEFAULT, C_CACHE_DEFAULT; best_router_select =
router arm with the highest mean champion SELECT score. Confirmatory families: A = H3 (Holm over 7 controls),
B = H5 (Holm over 5 comparators); H1, H2, H3b, THROUGHPUT, H6, H4 are single pre-declared tests at α = 0.05 used only
by the claim rules above; everything else (per-shift tables, mechanism groups, L-tests) is descriptive.
* H1 D − best_ab_select: ≥ 0.03 ∧ LB95 > 0 ⇒ EXISTING_EFFICIENT; ≤ −0.03 ∧ UB95 < 0 ⇒ EXISTING_LESS_EFFICIENT; else
  NO_DIFFERENCE.
* H2 EVO_ARCH − D ≥ 0.03 ∧ LB95 > 0 ⇒ IMPROVEMENT_ON_HELD_OUT, else NO_IMPROVEMENT (D is a weak default; H2 only
  shows that evolution changed the brain).
* H3 EVO_ARCH vs {EVO_FIXED, RANDOM, BEST_OF_N, C_TUNED, C_CACHE_TUNED, C_EVO, C_CACHE_EVO}: Holm α 0.05 and point
  ≥ 0.02 ⇒ BEATS_ALL_CONTROLS / BEATS_SOME:<list> / BEATS_NONE.
* H3b EVO_ARCH − best_fixed_select ≥ 0.03 ∧ LB95 > 0 ⇒ TASK_EFFICIENCY_GAIN, else NO_EFFICIENCY_GAIN.
* THROUGHPUT (vs best_fixed_select, raw per-episode counts averaged over base scenarios, same bootstrap):
  LB95(Δ successes) > 0 ∧ UB95(Δ wrong commits) ≤ 0 ⇒ TASK_THROUGHPUT_GAIN, else NO_THROUGHPUT_GAIN.
* H6 per base scenario LB95(EVO_ARCH − D) > −0.05 ⇒ RETAINED, else CAPABILITY_COST:<scenarios>.
* H4 (ABL) champion − arch-reverted and champion − numeric-reverted, paired over runs. Infeasible reversions and
  runs without an architectural difference are listed with reasons; if fewer than ⌈2/3 R⌉ runs have a feasible
  arch reversion ⇒ INSUFFICIENT_ATTRIBUTION_EVIDENCE[:PARAMETER_DEPENDENCE_DEMONSTRATED]. Otherwise (≥ 0.02 ∧
  LB95 > 0 for each test): both ⇒ ARCHITECTURE_AND_PARAMETERS; arch only ⇒ ARCHITECTURE_CAUSAL; numeric only ⇒
  PARAMETER_DEPENDENCE_ONLY (architecture not shown, NOT ruled out); neither ⇒ NOT_ATTRIBUTABLE. Reverting a removed
  edge reintroduces the root's numeric weight: attribution is relative to this repair intervention (finding 14).
  Mechanism groups (descriptive, paired CIs): ATTENTION_GATE, SPECIALIST_ALLOC, MEMORY_NUMERIC, SENSORY, DECISION.
* H5 (SHIFTED) EVO_ARCH vs {C_TUNED, C_CACHE_TUNED, C_EVO, C_CACHE_EVO, D} on the shifted primary, Holm α 0.05,
  point ≥ 0.02; plus per-shift non-inferiority vs best_router_select: LB95 > −0.05 on EVERY shift.
  ROBUST_TRANSFER_ADVANTAGE iff all four routers beaten and non-inferior on every shift;
  MEAN_TRANSFER_ADVANTAGE_NOT_ROBUST iff all four beaten but some shift fails; PARTIAL:<list>; NO_TRANSFER_ADVANTAGE.
* Post-shift return (S_PRICE, S_OUTAGE, S_MISLEAD; descriptive): signed mean return per episode on rounds ≥ t* for
  every policy and for the reference; normalised only when the reference's post-shift sum is > 0, else reported as
  undefined with that reason. It is not a recovery-time statistic; no recovery claim is made (finding 9).
* C1 pooled cu per success = Σ spent / Σ successes over all FINAL base episodes (all champions of an arm pooled).
  REDUCED_SPENDING iff EVO_ARCH's ratio < D's AND < best_fixed_select's AND the H3b point estimate (EVO_ARCH −
  best_fixed_select, normalised net value) ≥ −0.02 (net-value safeguard: a saving bought with a larger net-value
  loss is not reported as a saving; the value was in the implementation since rev3 and is now stated, not chosen
  from any outcome); otherwise NOT_ESTABLISHED; any zero-success pool ⇒ NOT_ESTABLISHED_UNDEFINED_RATIO.
* H7 (descriptive): per-arm CPU, episodes, inference cu; break-even scale = EVO_ARCH search cu / (Δ successes per
  episode × comparator cu per success). No compute-adjusted economic claim is made (finding 10).
* Commercial rule: RECOMMEND_REAL_WORKLOAD_PILOT iff claim 2 = NET_VALUE_AND_THROUGHPUT_GAIN ∧ claim 3 =
  ROBUST_TRANSFER_ADVANTAGE ∧ H3 beats all four router arms ∧ no safety qualifier; else DO_NOT_RECOMMEND. Never an
  API decision from this study (synthetic tasks, simulated prices).

## 6. Configuration and compute (frozen in `acra.py` CFG)
B 384, pop 8, λ 16, R 12, n_search 12 (was 16; compute, see D2), n_select 48, k_select 5, N_BOOT 4,000, workers 4,
min_budget_frac 0.9, min_abl_frac 2/3; thresholds as in section 5. Measured design-key dress rehearsal on the VPS
(full CFG with R = 1, n_search 16, `probe/rehearsal_rev3/`): search 684 CPU-s for one run of each of the 8 arms;
confirm 210 CPU-s and transfer 279 CPU-s for 8 champions. Planning estimate for R = 12, n_search 12: search ≈ 1.8
CPU-h, confirm ≈ 0.7 CPU-h, transfer ≈ 0.95 CPU-h. Each stage runs under `scripts/cpu_budget_guard.py
--limit-cpu-hours 2.0`; registered mode refuses to run outside a guard cgroup scope. Search checkpoints every
arm-run; confirm checkpoints the FINAL tables before ABL. A guard stop or crash ⇒ that stage and the study are
INCOMPLETE; no relaunch with a larger budget and no outcome-dependent extra runs; a relaunch with the identical
config is allowed only for a stage that never opened a sealed set and is disclosed. Power: R = 12 with σ_run ≈ 0.041
(AM-0041) is a planning assumption, not demonstrated cb1 power; negative words are not evidence of no effect.

## 7. Limitation tests and the module rule (nothing is built here)
L_MEM = Reference − RefEscalateBlindToMemory on RECALL (FINAL); L_CASCADE = Reference − RefStatic on the base
primary (FINAL); L_PRICE = Reference − RefPriceBlind on S_PRICE (SHIFTED). PROPOSE_FOLLOW_ON_MODULE[X] iff
L_X ≥ 0.05 ∧ LB95 > 0 ∧ the best router arm having capability X beats EVO_ARCH by ≥ 0.05 in that scope (MEM: RECALL,
best of C_CACHE_TUNED/C_CACHE_EVO; CASCADE: base primary, best of C_TUNED/C_EVO; PRICE: S_PRICE, best of
C_TUNED/C_EVO); else NO_MODULE_JUSTIFIED; missing inputs ⇒ NOT_EVALUATED. A proposal is a separate later study
that must name the failed behaviour and test the added module against the best existing mechanisms under the same
immutable budget and safety constraints; it does not certify that no existing composition could suffice.

## 8. Design history before freeze (all on DESIGN keys)
rev0→1 RECALL/NULL min_sep 9,000 → 6,000. rev1→2 reference pacing allowance → Lagrangian shadow price (the allowance
rule never declined a purchase on price); S_PRICE moved to SPECIALIST/awareness ×10; G6 restricted to TRIAGE and
SPECIALIST; B/R 256/8 → 384/12 (CPU measured). rev2→3 (GPT review t_f344c8b0): see CHANGES-APPLIED.md; P0 re-run
on fresh keys; registered SEARCH/SELECT namespaces rotated (D1); n_search 16 → 12 (D2); a design-key dress rehearsal
with R = 1 was run and its outputs were SEEN by the author (D3) — no threshold, scenario, arm or rule was changed
after it. rev3→4 (re-review t_201e13c4): outcome-independent integrity code only (identity envelopes, exact gate
sets, SELECT/per-run provenance, stale-directory refusal, DIAGNOSTIC_ONLY label, safety suffix on claim 1) and the
written statement of the pre-existing C1 safeguard (D4). rev4→5 (re-review R3 t_86b566be): outcome-independent
validation only (identity presence / labels / explicit exploratory flag, pre-opening reconciliation of the search
envelope with its preflight, verdict rules shared by acra and decide, complete coverage and numeric domains) and
R3-3 wording (D5). rev5→6 (re-review R4 t_ef6c60d8): decision-layer domain / explicit-null checks only (D6). Hand-built headroom check (`probe/headroom.json`, never seen by any search) shows the existing genes can
reach 0.51 primary vs 0.10 for D.

## 9. Integrity rules
One registered search, one confirm, one transfer, one decide, from one frozen commit; registered mode refuses a
dirty tree, an unfrozen PREREG, unsealed sets, a seal-dir override, a missing guard scope; confirm/transfer refuse,
before touching the opening ledger, any manifest that is not REGISTERED, has a different config, missing arms or
runs, an incomplete budget, a champions file or genome hash mismatch, or a HEAD different from the search HEAD.
Every stage artefact carries an identity envelope (stage, mode, HEAD, PREREG sha, config sha, attempt id, champions
sha, set label, exploratory flag, guard scope, status COMPLETE) and is written atomically only at stage completion;
each stage refuses an output directory that already holds its or a later stage's artefacts (no stale reuse after an
interrupted attempt); before any opening the search identity, the SELECT comparator record (recomputed from the
recorded SELECT scores with the declared tie-break), every per-run record (sha, attempt id, champion, counts, key
ranges, distinct scored candidates, top-5 SELECT evaluations, SELECT argmax) are re-validated from persisted
evidence without rescoring any key. External cpu-guard state files of each stage are kept with the artefacts.
No scoring change after any outcome; a later flaw gets a new versioned study. Negative and INCONCLUSIVE results are
reported as the result.

## 10. Freeze
**FROZEN.** This section supersedes the DRAFT status line above (left untouched so that the freeze diff is limited to the declared fields). Approved commit: 1b109438bcf093402c764857619fe87317c789be, independent GPT review t_97ce76d5 (`am-auto/dev/experiments/AM-0054/QA-GPT-R5.md`, VERDICT: APPROVE). Seal created 2026-11-28 03:40:22 CET on the VPS execution host in `~/.hermes/profiles/forge/workspace/audit/si-v4-seal` (new salts; si-v2 / si-v3 never read). Public commitments (sha256 of each set's salt): FINAL 2f7ea8576de4e06dcd6cabf534c61652397031373b14db92d5db1b06ea832389 · ABL 9b265f0222b9b845a86408ba852bd1dcf8cf7c21b569fd7cbe06a17590a020c0 · SHIFTED c8032dde94e85039367ee614570607a37bcd7239631c8fd7b1a9ca69015ab001. The sha256 of this file is recorded in `acra.py` PREREG_SHA256 in the same freeze commit; registered mode refuses any other PREREG.
