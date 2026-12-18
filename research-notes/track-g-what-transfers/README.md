# What Actually Transfers in Self-Improving Systems: Evidence from Six Lines of Study

*AlphaMorph Research · Track G · Synthesis of six lines of study completed up to mid-December 2026 — exploratory results on development data*

Published December 18, 2026. Text, aggregate results and figures: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

## Abstract

Track G asked whether a system can acquire knowledge that makes its next improvement better. This synthesis classifies what transferred across six lines of study: learned optimizers, a hybrid optimizer class, proposal priors and search strategies for program synthesis, executable improvement procedures for online bin packing, and experimentation knowledge on the HPO-B and BBOB benchmarks. It reports two studies, G-PROC1 and G-EXPACQ, in full and cites the earlier four by link. Acquired knowledge transferred as solutions (archives and portfolios of good heuristics or configurations), as better fixed settings, as operator frequencies, as repair of deficient mechanisms and, on HPO-B, as task knowledge within a search space. On bin packing, an archive followed by conventional local search beat an acquired-library procedure, and neither a meta-search nor a large language model produced a procedure shown to exceed it (+0.12 and +0.06 percentage points; both intervals include 0). On BBOB, no gain was shown when knowledge from one optimizer's histories configured a different optimizer. Improvement above a competent inherited mechanism at matched cost was not established in any line. These are failures to demonstrate an advantage, not evidence of equivalence or of absence of an effect. One internal learned-repair claim is retracted.

## 1. Scope and relation to earlier Track G reports

This report synthesizes the six lines of study that Track G completed up to mid-December 2026. Track G research continues; later work is not covered here. It builds on two published reports and does not restate their numbers:

- [*Making better optimizers: what recursive feedback did and did not add*](https://alphamorph.si/track-g.html) (December 8, 2026): a working recursive loop, a narrow transfer signal for one acquired operator, and no established added value from recursive feedback.
- [*Before Recursive Self-Improvement: Does the Optimizer Actually Matter?*](https://alphamorph.si/track-g-optimizer-sensitivity.html) (December 11, 2026): optimizer sensitivity and headroom for learned optimizers and a hybrid optimizer class (G-CTSQ-T1, G-CTSQ-H1, G-CTSQ-X1, G-CMALES1), and proposal content and search configurations for program synthesis (G-PROPOSE1, G-PROPOSE3).

Two later studies are reported here for the first time:

- **G-PROC1**: executable improvement procedures for online bin packing (stages S0–S3, and two diagnostics, T and T2);
- **G-EXPACQ**: acquired experimentation knowledge on HPO-B and BBOB (a feasibility study, then stages EX1, G1, LOC and LC1).

All results are exploratory and use development data. No sealed held-out evaluation set was opened. **No recursive self-improvement, generalization beyond the tested settings, equivalence between arms, or absence of an effect is claimed.**

## 2. Four ways to "get better", and the controls that separate them

An improvement over a starting point can come from at least four sources. Only the last is the capability a self-improving system needs, and the first three can imitate it.

1. **Repair.** The starting mechanism is deficient, and the improver moves it toward competence. Repair can be large and reproducible, but a conventional rule that moves toward a known good mechanism may do the same. *Control:* a competent reference, and an unlearned "move toward the known good mechanism" rule.
2. **Optimization of a configuration or selection.** The improver finds a better fixed setting or operator. *Control:* conventional search over the same settings at matched cost, and a fixed-setting ablation.
3. **Knowledge transfer.** The improver carries something from earlier problems to related ones: complete solutions (archives, portfolios), operator frequencies, or task knowledge within a problem family. *Controls:* an archive followed by conventional local search; histories with outcomes shuffled; histories collected by random search; the same successor with and without the knowledge.
4. **Improvement beyond a competent inherited mechanism.** The acquired knowledge makes the improver better than the strongest competent reference at matched cost, on fresh problems, in a way that 1–3 do not explain.

Recursive self-improvement would additionally require that such gains feed back into making later gains. Cumulative acquisition of capability, which Track G did observe in narrow forms, is not recursive self-improvement.

## 3. Evidence map

[Figure 1](figures/fig-1.svg) classifies the evidence from all six lines by these categories. The rows for the first four lines summarize the published reports; the rows for G-PROC1 and G-EXPACQ cite contrasts in [aggregate.csv](aggregate.csv). Entries under "What was not established" are failures to demonstrate, not evidence of equivalence or of absence of an effect.

| Line of study | Studies | What transferred | What was not established |
|---|---|---|---|
| Learned optimizers | Dec 8 studies; G-CTSQ-T1, -H1, -X1 | Repair of poor optimizers | Any gain near competence; confirmed headroom at comparable budget; a recursion or feedback effect |
| Hybrid optimizer class | G-CMALES1 | — | Maker sensitivity; headroom |
| Proposal priors, program synthesis | G-PROPOSE1 | Gains over the incumbent, not shown to exceed cost-matched conventional search | Attribution to acquired knowledge |
| Search strategies, program synthesis | G-PROPOSE3 | Headroom that reduces to a better fixed configuration | No acquisition stage was run |
| Executable improvement procedures, bin packing | G-PROC1 | Whole heuristics (archive + local search); operator frequencies; mechanism-specific edit knowledge | A procedure better than archive + local search; edit knowledge for new mechanisms; learned repair (retracted) |
| Experimentation knowledge, HPO-B and BBOB | G-EXPACQ | Solution portfolios and task knowledge within a search space | A benefit specific to the improver's own experience beyond 16 fixed spaces; transfer to a different optimizer |

## 4. G-PROC1: executable improvement procedures for online bin packing

### Setting and measurement

In online bin packing, items arrive one at a time and must be placed immediately. A heuristic is a priority function that scores the open bins for each item. *Best fit* is the competent inherited heuristic. On an OR-style item distribution, the published heuristic discovered by FunSearch saves 1.95% of bins relative to best fit in our harness, so headroom above best fit exists.

An *improvement procedure* takes a heuristic and returns a successor. Procedures are written in a small typed language for improvement procedures that can be applied to itself: they combine selection, variation and acceptance steps with control flow, and some carry an acquired library of program fragments from earlier problems. Conventional improvers (hill climbing, simulated annealing, random search, iterated local search, evolutionary and genetic-programming-style search) are written in the same language.

Problem families are item-size distributions: uniform ranges at bin capacity 150, the OR-style distribution, a Weibull distribution, and in stage S3 uniform and Weibull families at capacities 100 and 200. Every run starts from best fit, has a fixed budget of fitness evaluations on 12 search instances of 500 items, and returns its best heuristic. That heuristic is then scored on 400 fresh instances per family that no search saw. **The outcome is the percentage of bins saved relative to best fit, in percentage points (pp); positive is better.** Contrasts are paired by family and replicate.

Neutral labels used below:
- **local search**: a conventional first-improvement hill climber with a compound edit operator;
- **archive + local search**: start from the best heuristic in an archive of heuristics acquired on other families, then run local search with the remaining budget;
- **acquired-library procedure**: a procedure whose library of fragments was acquired on other families.

### S0: how much do improvers differ? (development data)

288 runs compared 16 improvers on 6 families with 3 replicates at 600 evaluations per run.
- The conventional improvers were all within 0.10 pp of one another. The largest pairwise difference was −0.099 (95% interval −0.281 to +0.083), below the declared relevance threshold of 0.25 pp.
- The best improver was a short, randomly generated program: +0.403 (+0.056 to +0.750) over best fit. On 6/6 families it behaves identically to local search as defined above. Its edge over plain hill climbing, +0.291 (−0.100 to +0.682; post hoc), was not shown and is consistent with an operator choice.
- Headroom exists at the successor level: the best single successor on the OR-style family saved 1.73%. No improver reached such successors reliably.
- Measurement was noisy at this size. Of 74 runs that improved their search fitness, 32 were worse than best fit on the fresh instances. Test–retest correlation of improver means was 0.55.

**Reading:** the variation observed among executable improvers was small and consistent with conventional, operator-level differences.

### S1: an acquired library, and what it actually carried (families not used for acquisition)

A library was acquired sequentially on 20 families. Six arms were then compared on 64 paired cells (16 families not used for acquisition × 4 replicates) at 600 evaluations per run.
- The acquired-library procedure saved 2.08% of bins against 0.65% for local search: **+1.43** (+0.97 to +1.89; declared primary, Holm-adjusted one-sided p 5.3e-08). It also beat the same procedure with an empty library (+1.76) and with a random library (+1.84), and beat local search given the acquisition cost amortized over the evaluation runs (788 evaluations per run): +1.26 (+0.78 to +1.73). The declared verdict was positive.
- The declared controls could not identify the mechanism. Every library entry is itself a complete heuristic. Post hoc diagnostics on the same cells suggest what was transferred:
  - using the best archived heuristic directly, with no search (37 evaluations), already beat local search: +0.359 (+0.027 to +0.691);
  - using the library only as building blocks gave −0.032 (−0.346 to +0.282) against local search;
  - archive + local search saved 2.39% and **beat the acquired-library procedure** by 0.302 (−0.302; −0.465 to −0.140 for library minus archive).

**Reading:** these post hoc diagnostics are consistent with the gain being cross-family transfer of whole heuristics, among uniform families at one capacity; they do not isolate that mechanism. Archive + local search did better than the acquired-library procedure. This became the competent reference for the next stages.

### S2: is there a better procedure above archive + local search? (17 never-used families)

A conventional meta-search over procedures evaluated 24 programs on 8 selection families. The selected procedure was tested against archive + local search on 34 paired cells (17 never-used families × 2 replicates).
- Meta-searched procedure minus archive + local search: **+0.12** (−0.09 to +0.34; Holm-adjusted p 0.27). **No procedure-level headroom was shown;** this is not evidence of equivalence or of absence of headroom. With one small meta-search, the 80% minimum detectable effect was about 0.30 pp, so effects of that size are not excluded.
- The selected procedure's advantage on its 8 selection families (0.94) shrank to 0.15 on never-used families, consistent with a winner's curse.
- Archive + local search minus local search: **+2.33** (+1.82 to +2.83). This prospectively replicates the S1 post hoc finding on families never used before.

### S3: procedures proposed by a large language model (8 never-used families)

A large language model proposed candidate procedures in three batches, one of which included the history of earlier results, and also proposed complete heuristics. A declared rule selected among them on development cells. The selected procedures were then run **without** the model. The test used 32 paired cells: 8 never-used families (capacities 100 and 200; uniform and Weibull) × best-fit and first-fit starts × 2 replicates, at 300 evaluations per run ([Figure 2a](figures/fig-2.svg)).
- The model-written procedure from the history condition saved 1.38%, archive + local search 1.32%: **+0.06** (−0.14 to +0.25; family-level interval −0.29 to +0.40; Holm-adjusted p 0.278). **No procedure advantage was shown.** This is not an equivalence result and not evidence of absence of an effect.
- Against the model's heuristics used as an archive before local search: +0.25 (0.00 to +0.49); against a conventional procedure search: +0.43 (+0.03 to +0.82). Neither survives the Holm adjustment (p 0.053 each).
- The selected model procedures are population searches seeded from the archive, i.e. variants of archive + local search. Without the archive, the procedure never left its starting heuristic: +1.56 (+1.14 to +1.98) for with minus without.
- History did not establish a benefit: with minus without history +0.15 (−0.11 to +0.41), based on one proposal call per condition; this is not evidence that history has no effect.
- The model's complete heuristics were mostly poor alone: 14 of 16 were worse than best fit on development cells, and the best one without search scored −0.15 (−0.50 to +0.19) against local search. Used as an archive before local search, the same heuristics gave +0.81 (+0.36 to +1.26).
- Archive transfer held at new capacities and for Weibull families: archive + local search minus local search +1.00 (+0.48 to +1.53). Stratum means were 1.65 on uniform and 0.99 on Weibull families.
- The selected procedure scored 1.77 on development cells and 1.38 on test cells.

### T and T2: is there edit knowledge beyond copying whole heuristics? (development diagnostics)

These diagnostics asked whether knowledge about which small edits improve a heuristic transfers to unfamiliar heuristics ("mechanisms") and families. Edits insert at most 7 nodes, so a whole archived heuristic cannot be copied in. Units are held-out parent heuristics × 4 unfamiliar families (capacities 100 and 200, uniform and Weibull); 54 held-out parents give 216 units. The outcome is top-5 precision, the share of the 5 highest-ranked edits that improve, and gain@5, the best improvement among them ([Figure 2b](figures/fig-2.svg)).
- **Operator frequencies transfer.** Ranking edits by how often each edit rule improved during training raised top-5 precision by +0.102 (+0.057 to +0.150); an increase in the size of improvement was not shown (gain@5 +0.007 pp; −2.507 to +1.852; not evidence of no effect).
- **Conditional rule knowledge is mechanism-specific.** Conditioning on rule, site, depth and parent quality showed no advantage on new mechanisms (−0.016; −0.070 to +0.038; not evidence of equivalence), but helped for the same mechanisms on unfamiliar families (+0.120; +0.061 to +0.182).
- **At the competent frontier no model was shown to beat frequencies.** For 45 units (32 parents) no worse than best fit, an improving single edit usually exists: the best single edit gains 0.45 pp, against 0.12 pp for 5 random edits. Frequencies learned on competent parents raised precision by +0.132 (+0.066 to +0.202; post hoc). An effect-based model of what each edit does to placement preferences was not shown to beat frequencies: −0.049 (−0.100 to 0.000) in precision and −0.094 pp (−0.226 to +0.008) in gain@5. The minimum detectable gain was about 0.18 pp against about 0.33 pp of headroom, so this frontier result is "not shown": neither evidence of equivalence nor of absence of an effect.

**Retraction (exploratory, development data, never published).** An internal write-up of T2 claimed the first acquired, transferable *transformation* knowledge in Track G, with no solution copying. It rested on a secondary analysis, designed after T, of all 216 held-out units, most of them parents worse than best fit. There the effect-based model beat frequencies by +0.180 in precision (+0.121 to +0.243) and by +2.15 pp in gain@5 (+0.17 to +5.81). The verification pass found:
- 94.5% of the gain came from 5 of the 54 parents, and one parent contributed 93.8 pp; excluding the 10% of parents that contributed most leaves +0.11 pp (−0.02 to +0.23);
- an **unlearned** ranking that simply moves a heuristic toward best fit matches the model: model minus rule −0.044 in precision (−0.084 to −0.008) and +0.02 pp in gain@5 (−0.08 to +0.11);
- 28% of the model's best improving picks produced children that behave exactly like best fit, so part of the "repair" is literal reversion to a known good heuristic; without such children, the model's advantage over a within-rule shuffled control is −1.38 pp (−4.80 to +0.44).

The claim is withdrawn. What transferred to unfamiliar mechanisms was conventional operator frequencies and repair toward a known good heuristic.

## 5. G-EXPACQ: acquired experimentation knowledge on HPO-B and BBOB

### Setting and measurement

An *experimenter* is a black-box optimizer that decides which configuration to evaluate next. The question was what an experimenter can carry from earlier experiments, and whether experience it collected itself makes better successors.

**HPO-B v3** (discrete mode, official semantics): evaluations are look-ups of recorded outcomes, regret is normalized as in the benchmark, and runs start from the official initial configurations. All development used the meta-train split: 752 tasks over 97 datasets in 16 search spaces, with grouped 5-fold cross-validation by dataset, so that knowledge for a target always comes from other datasets in the same search space. The 86-task test split was never opened. An early calibration pilot opened 16 of the 90 validation tasks; they are excluded from any future confirmation, and the others remain unopened. Query savings are look-ups, not savings in real training cost. GP-EI (a Gaussian-process optimizer with expected improvement) is the competent inherited experimenter. The outcome is mean normalized regret over trials; **lower is better, so negative differences favour the first-named arm.**

**BBOB** (COCO): 24 synthetic functions in 5 dimensions. Instances randomize the location of the optimum, so raw coordinates of good solutions cannot transfer. The outcome is mean log10 regret over trials; lower is better.

### Feasibility: transfer mattered mainly at small budgets

On meta-train cross-validation (2 seeds, 50 trials):
- GP-EI beat random search by 0.035 regret averaged over the trajectory (−0.044 to −0.027).
- A portfolio of good configurations from other datasets beat GP-EI by 0.046 at trial 1 but only 0.008 at trial 25; a conditional response learner by 0.061 at trial 1 and 0.005 at trial 25.
- Conditional knowledge beyond the portfolio averaged 0.000 (−0.002 to +0.002) over 50 trials. One learner could read the outcome scale of the whole task table. With that channel removed, it beat the portfolio only at trials 1–3 (trial 1: −0.011; −0.020 to −0.002), not at trial 5 (−0.004; −0.012 to +0.004), and over 50 trials it was slightly worse (+0.003; 0.000 to +0.007).

### EX1: experimenters built from GP-EI's own histories

GP-EI collected histories of 30 queries on every meta-train task. Successors built from these histories were compared with GP-EI at matched queries: identical initial configurations, then 25 trials. The declared primary outcome was mean regret over trials 1–10 (AUC1–10), on which GP-EI itself scores 0.0864 ([Figure 3a](figures/fig-3.svg)).
- A conditional learner beat GP-EI by **0.0309** (−0.0365 to −0.0257) and a reuse-past-best portfolio by **0.0248** (−0.0306 to −0.0189); both p < 0.001 after Holm adjustment. GP-EI would need about 5.6 and 4.0 more queries, respectively, to match them at query 5.
- **Response content matters.** With outcomes shuffled within each history, the gain disappears (conditional learner −0.0467 for real minus shuffled), and shuffled conditional knowledge is worse than none (+0.0158 against GP-EI).
- **Most of it is not specific to the experimenter's own experience.** Learners built from random-search histories already obtain 88% (conditional) and 70% (portfolio) of the advantage (−0.0271 and −0.0173 against GP-EI). Thirty GP-EI queries per task showed no advantage over 100 random table rows (+0.0006; −0.0030 to +0.0043); this is not evidence that the two are equivalent.
- The conditional learner beat the portfolio by 0.0062 (−0.0111 to −0.0017), a secondary, descriptive contrast.

**Retraction (exploratory, development data, never published).** An internal secondary reading held that histories from the better collector (GP-EI) are better learning data than random-search histories at matched amount (portfolio −0.0075, conditional −0.0038). The verification pass traced the portfolio effect to 2 of the 16 search spaces, where some random-search histories had constant outcomes; excluding the affected cells gives −0.0009 (−0.0040 to +0.0022). The reading is withdrawn.

### G1: does the collector matter? (collector-quality gate)

Eight independent collection runs gave 6,016 units (752 tasks × 8 runs). Successors were built from GP-EI-collected or random-search histories of matched count and length, with a declared meaningful size of 0.005.
- Portfolio successors: −0.0080 (97.5% interval −0.0134 to −0.0032); conditional successors: −0.0042 (−0.0082 to −0.0004). The declared gate was positive.
- **These intervals hold only for the 16 search spaces studied.** When search spaces are also resampled, the intervals become −0.0222 to +0.0009 and −0.0126 to +0.0026: inconclusive.
- The portfolio effect depends on two plateau-heavy spaces; without them it is −0.0025 (−0.0061 to +0.0009). Choosing the steadier-improving of two random histories showed no advantage (−0.0018; −0.0046 to +0.0010; not evidence of equivalence).
- GP-EI histories contained more top-decile configurations (0.262 against 0.086 for random search). This is an association, not an established mechanism.

**Reading:** a small collector effect within a fixed set of 16 spaces. This is a prerequisite for a recursion test, not a recursion test.

### LOC: which histories help a successor? (BBOB probe)

Four collectors (random, space-filling, GP-EI, and a variance-maximizing collector aimed at learning the response surface) each gathered 30 evaluations on source instances. The successor was GP-EI with a kernel prior learned from the histories, run on 10 separate target instances per function ([Figure 3b](figures/fig-3.svg)).
- Prior from GP-EI histories minus plain GP-EI: −0.037 (−0.077 to +0.001); from random histories +0.048 (−0.008 to +0.123).
- Prior from GP-EI histories minus from random histories: −0.085 (−0.165 to −0.025); space-filling minus GP-EI histories +0.068 (+0.014 to +0.126). The differences are concentrated in a few functions.
- A raw-coordinate portfolio failed, as BBOB intends: +0.123 (+0.043 to +0.216) against GP-EI.

**Reading:** the most useful histories were collected by the successor's own algorithm. This is consistent with on-policy calibration, which the probe does not isolate, and it is not evidence that optimization-oriented collection generally beats learning-oriented collection. No advantage was shown for generic information-oriented collectors; this is not evidence that they cannot help.

### LC1: does knowledge transfer to a different optimizer? (fresh BBOB instances)

The successor was CMA-ES. The acquired knowledge was its initial step size and population size, chosen offline by simulating CMA-ES on surrogate models of each source history. The primary comparison was the **same CMA-ES with and without** this knowledge, from identical starting points with identical budgets (45 evaluations after 5 initial points) on fresh target instances of the 24 functions.
- Knowledge from GP-EI histories minus none: **+0.0015** (−0.039 to +0.041). **No advantage was shown**; an advantage larger than about 0.04 is ruled out for these functions, but no equivalence test was declared, and smaller effects in either direction are not excluded.
- Space-filling histories helped (−0.043; −0.083 to −0.011), but content-free shuffled histories gave a similar estimate (−0.039; −0.079 to +0.006), so dependence on history content was not shown. One fixed generic configuration everywhere did better than any history-derived arm: −0.081 (−0.130 to −0.040) against the default, and −0.038 (−0.082 to −0.004) against the space-filling arm (post hoc).
- An idealized per-function configuration differed from the best single global configuration by only −0.026 (−0.066 to +0.011; post hoc), which suggests that this representation left little room for family-specific knowledge.
- The default CMA-ES was much weaker than plain GP-EI at this budget (+0.303; +0.200 to +0.424).

**Reading:** no acquired-knowledge benefit across optimizers was shown; this is not evidence of equivalence or of absence of an effect. The result was plausibly limited by the knowledge representation. That GP-EI histories best suit a GP-EI successor is a suggested explanation, not an isolated cause.

## 6. What transferred, in summary

- **Solutions.** Archives of complete heuristics and portfolios of good configurations transferred reliably to related problems: large on bin packing (archive + local search over local search +2.33 on never-used families); on HPO-B, a portfolio alone obtained most of the conditional learner's gain over GP-EI (−0.0248 against −0.0309).
- **Fixed settings and operators.** Several apparent improvements were not shown to exceed a better fixed configuration or operator choice that conventional search reaches: the best bin-packing improver (it behaves identically to local search with a compound operator), the G-PROPOSE3 headroom, and the only CMA-ES benefit in LC1 (a fixed generic configuration did better).
- **Operator frequencies.** Which edit rules tend to improve transferred to unfamiliar heuristics and families, and helped choose improving edits; help in choosing larger ones was not shown.
- **Repair.** Deficient mechanisms were repaired reproducibly (G-CTSQ-T1). The one learned repair claim on bin packing is retracted because the learned model did not outperform an unlearned move toward the known good heuristic.
- **Task knowledge within a family.** On HPO-B, experimenters built from earlier histories beat GP-EI at matched queries. Most of this gain was also obtained from random-search histories of the same search space.

## 7. What was not established, and why that is neither equivalence nor absence of effect

In no line was acquired knowledge shown to make an improver better than a competent inherited mechanism at matched cost in a way that repair, configuration or solution transfer would not explain. This is a failure to demonstrate an advantage; it is not evidence that the arms are equivalent or that no such effect exists. The specific results are limited by precision and scope:
- S2 and S3 each used one small selection process, and their intervals reach about +0.3 pp; effects of that size are not excluded.
- The competent-frontier diagnostic could detect only advantages of about half the available headroom, with one learned model.
- The collector effect in G1 is resolved only for 16 fixed search spaces, and LC1 used one knowledge representation with little family-specific room.
- Everything uses development data. No sealed held-out confirmation was run, and the HPO-B test split was not used.

A recurring pattern is nevertheless suggestive, although no study tested it directly. Where competent mechanisms had improvable structure, the useful signal we observed was specific to the mechanism and was found by evaluating that mechanism, which is what conventional local search does. Prior improvement knowledge would need a setting where competent mechanisms share improvable structure that can be predicted before evaluation, or where evaluations are expensive enough that fewer of them is the goal.

## 8. Distinctions this report keeps

- **Fresh development data is not held-out confirmation.** Never-used families and fresh instances were used, but no sealed evaluation set was opened.
- **Failure to demonstrate is neither equivalence nor absence of effect.** Where intervals include zero, effects in either direction are not excluded, and no equivalence test was declared.
- **Matched-cost conventional search is not acquired knowledge.** Archive + local search, a fixed default and cost-matched search are conventional references, and a gain counts toward acquired improvement only if it exceeds them.
- **Repair is not improvement beyond a competent mechanism.** Moving a deficient mechanism toward a known good one is valuable, but an unlearned rule can do it.
- **Cumulative capability acquisition is not recursive self-improvement.** Track G observed narrow forms of the former. It did not demonstrate the latter.

## Evidence and verification

The aggregate results are in [aggregate.csv](aggregate.csv), with one row per reported contrast or quantity and one row per cell of the evidence map. Their meaning is documented in [EVIDENCE.md](EVIDENCE.md), and claims map to rows in [CLAIMS.md](CLAIMS.md). Limitations are in [LIMITATIONS.md](LIMITATIONS.md). The three figures are generated from aggregate.csv alone by [figures.py](figures.py). Each stage's protocol was frozen before its outcome data, with the exceptions listed in LIMITATIONS.md.

**Verification status.** The results were recomputed internally by a separate verification pass from the study records. This is not external peer review, human review, or independent reproduction. Procedure and optimizer implementations, task generators, histories and per-task records are withheld, so the results are not independently reproducible from this package.
