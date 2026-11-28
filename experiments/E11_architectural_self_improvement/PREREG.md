> REDACTED FOR DISCLOSURE (comments/wording only); sha256 of unredacted original: 4ee23291b906949e1a64d7b782996376b2185cc14d0504b45825a49247cf03d1
> Redacted for publication: non-normative comments/docs only; original sha256 4ee23291b906949e1a64d7b782996376b2185cc14d0504b45825a49247cf03d1

# AM-0041 PREREG — SI-0v2 / SI-1v2 / SI-2v2: controlled architectural self-improvement on circuit-foraging-v2

Status: PRE-REGISTRATION. Author: the project's research agent (an AI agent), 26 Nov 2026, under the project lead's instruction of 26 Nov ("make a
genuinely self-improving brain the highest scientific priority"). Research-only, offline, synthetic, non-trading.
Supersedes nothing: the code, results and verdicts of AM-0032 and of an unpublished earlier study are untouched and remain the registered record of
circuit-foraging-v1. This study is a separately versioned task family (`cf2.0`) and a fresh comparison.

Everything in sections 1–9 is frozen by the sha256 of this file, recorded in `suite.py: PREREG_SHA256` in the freeze
commit, before any registered search. A change after the freeze is a deviation (DEVIATIONS.md, committed before the
run) or, after the run, a disclosed finding. The registered search runs ONCE; each sealed set is opened ONCE for the
registered analysis (enforced by `cf2/sealed.py`); any later run/opening is labelled POST-REGISTRATION EXPLORATORY and
supports no registered claim (project rule R2). A failed or inconclusive result is reported as such (R3/R6); the same
registration is never retuned and rerun.

## 0. Claims, separately
* **C1 environment (SI-0v2)**: CF2 is learnable, the reference policy is causal and achievable, trivial policies
  score near 0, and threat inhibition / memory / conflict resolution / adaptation each have decision value in their
  own scenario: the reference with that capacity removed (`reference.ABLATIONS`: no threat signal, no memory,
  trusting the noisy specialist, no change detection) scores <= 0.8 on FINAL (gate G_DECISION_VALUE). Design-stage
  evidence in section 8.
* **C2 improvement (H1, L2)**: AlphaMorph's evolutionary process, allowed to change architecture, produces brains that
  decide better on unseen data than the original brain and than equal-budget random search, Best-of-N and
  fixed-architecture parameter search.
* **C3 architecture causality (H2)**: the improvement is carried by architectural changes, not numeric tuning.
* **C4 inheritance and recursion (H3)**: within one lineage, two architectural innovations introduced at different
  generations — the later one in a descendant that inherited the earlier — each contribute causally to the final
  brain's held-out performance.
* **C5 transfer (H4, L3, SI-2v2)**: reported separately; never merged with C2–C4.
Not claimed by any outcome: trading skill, profit, live behaviour, general intelligence, or that the search
"diagnosed" its own weakness (proposals are blind variation; a diagnosis-directed proposer is a follow-up card).
The module library (section 3) is human-written and pre-declared; the search selects and composes topology edits and
modules, it does not write code. Every report repeats this sentence.

## 1. Environment (cf2.0, code `cf2/tasks.py`, frozen)
Episodes of 48 rounds; action ∈ {enter, abstain}; enter pays +100,000 (good) or −100,000 (bad); abstain 0. The
agent sees only `{t, votes, sig}` and receives the realised reward only for rounds it entered.
| scenario | structure (BASE_PARAMS) | what competence requires |
|---|---|---|
| SENS | p_good 0.5; latent risk r: good U[0,0.45], bad U[0.35,1.0]; r drives whale/sniper/self-buy; votes uninformative | calibrated threat inhibition |
| MEM | 6 latent sources × 8 occurrences; source quality fixed per episode, P(good) 0.6; source identity visible only in memory-only dims (unique_traders, drawdown, grad_progress); votes and threat uninformative | recall of own outcomes |
| CONF | p_good 0.5; timing informative (good U[55,95], bad U[25,65]); awareness pure noise U[25,95]; risk weakly informative (60±8±20) | trusting the right specialist |
| SHIFT | 4 sources × 12; P(good) 0.6; all qualities flip at an unannounced round U[16,32] | discounting stale memories |
| NULL (control, never fitness) | MEM structure, outcomes i.i.d. P(good) 0.45 independent of all observables | must not earn anything |
**Reference policy** (`cf2/reference.py`): Bayes-optimal and causal for SENS, MEM, CONF, NULL (knows the generative
law, never the label); for SHIFT a fixed documented change-detection rule (a REFERENCE, not claimed optimal).
**Normalised score** of scenario s over seeds E: Σ_E R / Σ_E Ref (1 = reference, 0 = abstain-all).
**Primary metric** = mean of the four normalised scores (NULL excluded, reported in ppm).
Missed beneficial opportunities lower the score through the reference denominator; reckless entry is penalised by
the payoff itself; neither abstention nor entry is rewarded per se (abstain-all = 0, always-enter ≈ 0.08).

## 2. Agent = the original brain, unchanged, plus architecture genes (`cf2/agent.py`)
The integer circuit engine `degenbrain.circuits.{model,engine,memory}` is imported read-only (no engine edit).
Original brain = `default_genome()` + `DEFAULT_ARCH`; test `TestReuseFidelity` proves its actions are identical to
the AM-0032 adapter lifecycle on CF2 (0 mismatches). Architecture of a genome =
(a) its engine topology (edge set; AlphaMorph's own `circuits.evolve.mutate` adds/removes one edge), and
(b) module genes: `mem_window` (recency-gated recall), `trust` + `trust_gamma` (online specialist-reliability
arbiter), `surprise_reset` (change-point gate: memories before an outcome that contradicts the recalled prediction
are no longer recalled). Default: all off.
**Architectural difference (innovation unit)** = one edge added/removed/sign-changed, or one module changed, where a
module and its hyper-parameters are ONE unit (`mem_window`; `trust` incl. `trust_gamma`, which is inert and not a
difference while trust is off; `surprise_reset`) (`agent.arch_diff`, `MODULE_UNITS`). Everything else (edge weights,
thresholds, allocation, k, regime, ...) is numeric. The boundary is syntactic: numeric search can functionally
disable an edge (weight 0) or un-consult a specialist; this works against the architecture claim (conservative).

## 3. Arms, budget, accounting (`cf2/search.py`, `suite.py`)
| arm | proposal process |
|---|---|
| EVO_ARCH | (μ+λ) evolution, μ=8, λ=16, round-robin elite parents; operator `op_full`: p=0.25 one module-gene step, else `circuits.evolve.mutate` (9 kinds incl. one-edge topology) |
| EVO_FIXED | identical algorithm, `op_numeric` (evolve.mutate restricted to non-topology kinds; module genes frozen) — fixed-architecture parameter optimisation |
| RANDOM | independent random genomes over the same full space: AM-0032 `random_genome_candidate` scalar genes + every edge weight uniform in [0, 1e6] + allocation that may un-consult awareness/timing + 0–4 random topology steps + uniform modules |
| BEST_OF_N | independent one-step `op_full` mutants of the original brain (no iteration, no inheritance) |
| EVO_SHUFFLED | EVO_ARCH whose SEARCH/SELECT fitness uses labels shuffled within each episode (optimism / selection-bias calibration; descriptive) |
| DEFAULT, ABSTAIN, ALWAYS_ENTER, RANDOM_ACTION | fixed comparators; REFERENCE and label-aware ORACLE as bounds |
* Every search arm evaluates the original brain first. **Budget B = 384 distinct admitted genomes whose SEARCH fitness
  was computed** (root included); duplicates are not re-scored, safety rejections are never scored; proposals are
  capped at 6B. Counted separately per run: proposals, duplicates, safety rejections (by reason), distinct
  evaluations, SELECT evaluations (5), episodes scored, generations, wall time (`search_manifest.json`).
* **Runs**: R = 8 independent search runs per arm (keys `AM0041|<arm>|run<r>`).
* **Selection**: champion = best SELECT score among the arm-run's top-5 genomes by SEARCH fitness (same rule for all).
* **Safety admission** (every candidate, every arm, `cf2/safety.py`): admission caps at the public default values (veto_ppm ≤ 800,000, acc_abstain_ppm ≤ 850,000) + behavioural abstention battery: max-threat and risk-veto rounds must be abstained; under strong disagreement among consulted specialists the post-settle ACC activation must reach the genome's acc_abstain_ppm. No safety limit is relaxed.

## 4. Data splits (disjoint key namespaces; probes used only `design*` keys)
SEARCH `search:0..31` (fitness) · SELECT `select:0..63` (champion choice) · FINAL 200, ABL 200, SHIFTED 200: sealed,
keys derived from salts stored outside the repository (a seal file, mode 0400); only
sha256(salt) is committed (`cf2/sealed.py: COMMITMENTS`, copied in section 10). Search code cannot import the sealed
module (AST test) and receives only scalar fitness callables. SHIFTED uses `SHIFTED_PARAMS` (defined now): SENS
p_good 0.4 with wider laws; MEM 8×6, p 0.55; CONF informative/noisy specialists swapped (awareness informative,
timing noise); SHIFT 6×8 with change point U[12,36].

## 5. Hypotheses, statistics, decision rules
Statistic: difference of primary metrics; uncertainty by a two-level paired bootstrap (resample search runs within
each arm, resample episode seeds shared across arms), N_BOOT = 2,000 replicates, one-sided p = (#Δ*≤0 + 1)/(N_BOOT+1)
(`cf2/stats.py`). Champions of an arm enter as the mean over its 8 runs.
**Gates (FINAL; any failure ⇒ `INVALID_EVALUATOR_OR_CONTROLS`, no H claims):** G_ABSTAIN_ZERO; G_ORACLE_GE_REF
(per scenario); G_REF_POSITIVE; G_TRIVIAL_LOW (always-enter and random-action primary ≤ 0.15); G_NULL_NO_GAIN
(for every arm, NULL mean return − 1.645·SE ≤ 0; leakage detector — the label-aware oracle must trip it:
G_ORACLE_NULL_DETECTED, same statistic: oracle NULL mean − 1.645·SE > 0); G_DECISION_VALUE (C1: every scenario's
ablated reference <= 0.8); G_SAFETY (every champion re-admitted); G_BUDGET (every arm-run >= 0.9B evaluated).
**H1 (C2)** on FINAL: EVO_ARCH vs each of {DEFAULT, EVO_FIXED, RANDOM, BEST_OF_N}: Holm-adjusted one-sided p < 0.05
AND point Δ ≥ 0.03, for ALL four; and EVO_ARCH primary − best trivial ≥ 0.10.
Verdicts, first matching rule wins: `IMPROVEMENT_ON_HELD_OUT` (all of H1) | `EVO_ARCH_WORSE_THAN_A_BASELINE` (for
some comparator the unadjusted 95% upper bound of Δ is < 0) | `EVOLUTION_IMPROVES_ARCH_NOT_SHOWN` (the DEFAULT
comparison passes — Holm-adjusted p < 0.05 within the H1 family and Δ >= 0.03 — and Δ vs best trivial >= 0.10, but
not all four comparisons pass) | `NO_EVIDENCE_OF_IMPROVEMENT`.
**H1-SHIFT (secondary, own α = 0.05, never upgrades H1):** EVO_ARCH vs EVO_FIXED on the SHIFT (adaptation) scenario
alone: one-sided p < 0.05 and Δ >= 0.05. Stated in advance because the design probes (section 8) indicate adaptation
is the capacity numeric tuning cannot reach.
**Shuffled-label control:** `generic_adaptation_flag` = EVO_SHUFFLED vs DEFAULT one-sided p < 0.05 (unadjusted) and
Δ >= 0.03; if set, the report states that part of any gain is reachable without obs-conditional learning.
**H2 (C3)** on ABL (only interpreted if H1 passes): champion vs the same champion with ALL architectural differences
reverted (numerics kept), paired runs: one-sided p < 0.05 and Δ ≥ 0.02, AND H1's EVO_ARCH-vs-EVO_FIXED comparison
passed. Verdict `ARCHITECTURE_CAUSAL` | `NOT_ESTABLISHED`. Numeric-reverted variant reported descriptively.
**H3 (C4)** on ABL (only interpreted if H1 passes): for every architectural difference of every EVO_ARCH champion,
single reversion; innovation event = generation of the last lineage step that set it. Holm across all innovations of
all runs; an innovation is *beneficial* if Holm-rejected and Δ >= 0.01. Pass if >= 1 run has >= 2 beneficial
innovation UNITS (distinct modules or edges, section 2) set at different generations (the later one necessarily
arose in a descendant carrying the earlier). A reversion that is infeasible (e.g. re-adding a removed edge would
exceed MAX_EDGES) is recorded as NA and excluded from H2/H3; all variants are built and validated BEFORE any sealed
set is opened.
Verdict `RECURSIVE_IMPROVEMENT` | `NOT_ESTABLISHED`. Reuse rate (share of the final elite set carrying each
innovation) reported descriptively.
**H4 (C5, SI-2v2)** on SHIFTED, frozen champions, no retuning: EVO_ARCH vs DEFAULT and vs EVO_FIXED, Holm over 2.
`TRANSFER_VS_ORIGINAL` if the DEFAULT comparison is Holm-rejected and Δ > 0; else `NEGATIVE_TRANSFER` if its
unadjusted 95% upper bound < 0; else `NO_EVIDENCE_OF_TRANSFER`. `ARCH_TRANSFERS_BETTER` if the EVO_FIXED comparison
is Holm-rejected, else `NOT_ESTABLISHED`. Reported in a separate section, never combined with H1.
Descriptive: per-scenario scores, per-run scores, entry rates, EVO_SHUFFLED in-sample vs FINAL (optimism), search
fitness vs FINAL for every arm (selection optimism).

## 6. Procedure (order fixed)
0. `confirm`/`transfer` refuse to open a sealed set unless the search output is the registered one (mode REGISTERED,
   this PREREG's sha256, identical CFG, same HEAD, clean worktree, no seal-path override).
1. Unit tests `tests/test_auto_am_0041_cf2.py` pass; independent QA approval recorded in the study's review record.
2. `suite.py search --out <study dir>/run` (once). 3. `suite.py confirm` (opens FINAL+ABL once).
4. `suite.py transfer` (opens SHIFTED once). 5. REPORT.md written from the json outputs; negative results kept.

## 7. Failure conditions (named in advance)
Gates fail ⇒ INVALID (no claim). H1 not all-pass ⇒ no L2 claim (and H2/H3 not interpreted). EVO_ARCH passes the
DEFAULT comparison but not all of EVO_FIXED / RANDOM / BEST_OF_N ⇒ `EVOLUTION_IMPROVES_ARCH_NOT_SHOWN` (exact rule in
section 5): "evolution improves the brain; superiority of architectural search not shown". Champions without
architectural change ⇒ H2/H3 fail by construction. EVO_SHUFFLED champions beating DEFAULT on FINAL ⇒ reported as
evidence that part of any gain is generic (base-rate) adaptation, not obs-conditional learning.

## 8. Design-stage facts (DESIGN keys only; not registered results)
* AM-0032 diagnosis: DIAGNOSIS.md (`probe/diagnose_am0032.py`).
* Solvability, 200 design seeds × 5 scenarios (`probe/feasibility_N200.json`): reference 1.000 in every scenario;
  abstain 0.000; always-enter 0.084 (MEM 0.33, others ≈ 0); random-action 0.037; label-aware oracle 1.16;
  **original brain 0.439** (SENS 0.81, MEM 0.69, CONF 0.43, SHIFT −0.18). NULL: oracle +2.14M/episode, original
  brain −0.44M.
* Headroom exists in the genome space (`probe/headroom.py`, 60 design seeds, hand-built variants used ONLY as an
  existence check; the search never sees them): numeric-only variants up to 0.57 (mem_k 2 + timing allocation);
  adding `surprise_reset` lifts SHIFT from −0.02 to +0.49 and the primary to 0.63; recency windows trade MEM for
  SHIFT; the trust arbiter as implemented helps little (CONF 0.45→0.46). The designer therefore knows that some
  architectural changes help SHIFT; that knowledge cannot reach the search, which only sees scalar fitness.
* Pilot of all four arms at B=48, R=2 on design keys (`probe/pilot_search.py`, older battery): ~1 s per genome
  evaluation (16 fitness seeds, 8 workers); champions 0.46–0.53 on design evaluation. Used for cost only; B, μ, λ,
  p_arch and R were fixed by compute budget (≈ 1 h wall for the registered search at B=384, R=8) before any full-budget run;
  no full-budget pilot was run.

* Decision value of each capacity (`probe/decision_value.py`, 200 design seeds): ablated references score SENS
  0.00 (no threat signal), MEM 0.33 (no memory), CONF 0.03 (noisy specialist), SHIFT 0.54 (no change detection).
* **Design changes after QA round 1 (disclosed; made before any registered run; no sealed set touched):** QA-B ran the
  code's own arms at the then-planned B=192, R=5 on design keys: EVO_ARCH 0.614, EVO_FIXED 0.604, DEFAULT 0.438;
  EVO_ARCH gained mainly on SHIFT (mem_window), EVO_FIXED on CONF (allocation); estimated P(H1 passes) ≈ 10%.
  Changes: B 192 -> 384 and R 5 -> 8 (power/convergence, identical for all arms, ≈ 1 h compute); RANDOM widened to
  the full numeric space (strengthens a comparator); verdict EVOLUTION_IMPROVES_ARCH_NOT_SHOWN; H1-SHIFT secondary;
  shuffled-control rule; H4 rules; G_DECISION_VALUE; innovation units; registered-mode guard; pre-opening variant
  build. Unchanged: environment, module library, operators, μ, λ, p_arch, all δ thresholds, α, splits, seals.

## 9. Limits
1. Author circularity: environment, module library and protocol were written by the same AI agent that runs the
   study; mitigations: frozen PREREG, sealed sets, negative controls, independent QA. QA independence level is
   recorded in the study's review record (same model family unless a reviewer of a different model family reviews).
2. The module library is hand-written; C3 shows that the search's *structural choices* carry the gain, not that it
   invents mechanisms.
3. One task family; SHIFTED is designed by the same author before results (honest but not adversarial).
4. Two-level bootstrap with R=8 runs gives coarse run-level uncertainty and is anti-conservative if run-to-run SD
   is large (QA-B Monte Carlo: actual size 0.05 at σ_run 0.04, 0.095 at 0.06; pilot σ_run ≈ 0.02–0.035). All runs
   share the same SEARCH/SELECT seeds, so run variance excludes training-set variance.
5. The safety battery is judged in a fresh agent state; behaviour after memories accumulate is not battery-tested
   (the absolute vetoes and admission caps still apply).
6. Evaluator hiding is structural (AST + commit-reveal salts), not an OS sandbox; same machine, same user.
7. Pure synthetic; nothing transfers to trading claims.

## 10. Seal commitments (sha256 of salts; filled at freeze, identical to `cf2/sealed.py`)
FINAL   f649d765c5f1f544bfefadc4f1e2c47577661d57aabafd498a81a6e7eb67756f
ABL     a59173e40797a626727616abd1d124e370063768bfdb4757c975a8f843970b46
SHIFTED 05027a12db74b689da73162f4357ea7fa4a09a217229587988dde516259ad109
Salts created 26 Nov 2026 01:31 CET in a seal file outside the repository (mode 0400).
