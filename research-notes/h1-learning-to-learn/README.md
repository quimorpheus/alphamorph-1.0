# Learning to Learn: Do Acquired Learning Rules Improve Decision-Making?

*AlphaMorph Research · Research report · H-RULE1, H-SIGNAL1, H-LEARN2, H-INFO1, H-GEN1, H-CORE7*

Published December 11, 2026. Text, aggregate results and figures: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

This report covers six closed exploratory studies that asked one question from several directions: when an adaptive agent can search over **how it learns** (its update rule, its information-gathering rule, or how much it trusts past experience), does that search find something a well-tuned conventional method does not? On a synthetic decision substrate with abstention, a veto and feedback only for chosen actions, the answer was mostly no. Searched learning rules re-tuned familiar mechanisms or collapsed into rules that ignore feedback. Searched information-gathering rules learned how often to act, not when to seek information. The search signal an agent can see by itself, prediction error, ranked learners poorly against decision value. A richer action space created real headroom, but the dominant limit was missing information, not the update rule. One conventional component, a damped warm start from past lifetimes, gave a positive but below-target benefit in closed loop under stated conditions.

The results are a mix of **negative**, **inconclusive**, **conditional** and **positive-scoped** findings. These classes are used throughout and are not interchangeable: an inconclusive comparison is not evidence of equivalence and not a failure.

## How to read the results

- **Negative**: tested, and the mechanism did not help or was worse (interval excludes zero on the unfavourable side).
- **Inconclusive**: the interval includes meaningful effects in both directions. Neither superiority nor equivalence is shown.
- **Conditional**: holds only under the stated conditions (environment type, feedback regime, stage).
- **Positive-scoped**: the interval excludes zero in favour of the mechanism, within the stated scope only.

Every result number below is taken from a row of `aggregate.csv` (row ids are listed per claim in `CLAIMS.md`); the exceptions are design figures such as budgets and sample sizes, the declared H-CORE7 benefit target, and two approximate values from the study reports (noted where used). Differences are written *A − B*; a positive value favours A. Intervals are the ones each study declared (mostly bootstrap intervals with a Bonferroni adjustment over that study's contrasts; see `EVIDENCE.md`). Units differ slightly between studies and should be compared within a study, not across studies.

## The synthetic substrate

All six studies use one family of synthetic environments, designed to isolate learning from everything else:

- **Opportunities and abstention.** An agent lives for a lifetime of 256 assigned opportunities. At each one it sees features for K candidate actions (K = 2 in H-RULE1, H-SIGNAL1 and H-CORE7; K = 8 in H-LEARN2, H-INFO1 and H-GEN1) and may propose one action or abstain. Abstaining scores zero.
- **Veto semantics.** A fixed gate adjudicates every proposal and can veto it. Proposals never bypass the veto; no learning mechanism changes it.
- **Selected-only feedback.** The agent observes the outcome only of the action that was actually executed. Unchosen outcomes are never visible, so what an agent learns depends on what it chose to try.
- **Environment families.** Each action's value follows a law drawn from stationary, abrupt-change, gradual-drift or contextual families; H-GEN1 adds families that differ in overall profitability (from very poor to very rich, including declines, returns and oscillations). Labels and change times are hidden from every mechanism.
- **Lifetimes and histories.** For cross-lifetime questions, a history supplies 16 past lifetimes whose selected-only experience can be pooled into prior knowledge, followed by fresh lifetimes that are related to, partially changed from, drifting away from, irrelevant to, or inverted relative to the past.
- **Primary metric.** Expected reward per assigned opportunity in the agent's own closed loop, with abstention scored as zero (called **G1**). Some studies also use a matched-feedback readout, in which every learner sees one common logged trace so that only the learning rule differs (see `EVIDENCE.md` for each metric).

Evaluator-only quantities (true action values, unchosen outcomes, change times, an oracle and a full-information learner used as ceilings) never enter any learner or search objective. Each study tested this by scrambling them and confirming that choices and objectives did not change.

## What was searched, and how

Evolutionary search was used in four of the six studies. H-SIGNAL1 and H-CORE7 used no evolutionary search.

| Study | What could be acquired | Search methods compared | Budget per arm |
|---|---|---|---|
| H-RULE1 | Learning update rules: two small typed expression trees with per-weight state, executed by a fixed interpreter. The inherited fixed-step learner is exactly expressible. | Evolution seeded with the inherited rule (EVO-S); evolution from random rules (EVO-R); random search over the same representation (RAND); conventional hyperparameter search over standard learners (HPO: normalized LMS, Autostep, Bayesian recursive least squares) | 6 runs × 1,000 evaluations; search signal: prediction error on selected outcomes |
| H-SIGNAL1 | Nothing searched. A bank of 40 learning mechanisms (conventional, degraded, feedback-free controls and the 24 H-RULE1 champions) was used to qualify candidate search signals. | — | — |
| H-LEARN2 | The same update-rule representation, on K = 8 actions | EVO-S, RAND, HPO, each under a prediction objective and a realized-reward objective | 4 runs × 500 evaluations |
| H-INFO1 | Stage A: conventional acquisition policies (tuned by grid). Stage B: bounded information-acquisition rules scoring each action as posterior mean plus a learned bonus over 12 agent-visible features | Stage B: evolution (EVO), random rules (RAND), conventional tuning (HPO) | 4 runs × 250 evaluations |
| H-GEN1 | The same acquisition representation with 14 agent-visible features, trained on a mixed distribution of environments | EVO (seeded with the tuned conventional policies), RAND, HPO over all conventional families | 4 runs; compute-matched (300 evaluations HPO, 200 EVO and RAND) |
| H-CORE7 | Nothing searched by evolution. Trust in knowledge pooled from past lifetimes: strong transfer, a fixed damped warm start and an adaptive trust rule, selected by a declared grid rule | — | — |

Every study froze its protocol before a single main run, reported development-stage observations, and did not rerun. Where rules were searched, the inherited learner (H-RULE1, H-LEARN2) or the conventional acquisition policies (H-INFO1, H-GEN1) were exactly expressible in the searched representation, so a search could always fall back to them and a conventional setting could not count as a rule-only win.

## (a) Do acquired learning rules give a measurable benefit beyond conventional tuning?

**Not in these studies.** No acquired update rule or acquisition rule established an advantage over strong conventional tuning in any of four studies that searched for one.

- **H-RULE1, update rules (negative and inconclusive).** In cold lifetimes, evolution seeded with the inherited rule was inconclusive against conventional hyperparameter search (−.0118 [−.0454, +.0019]); unseeded evolution (−.0449 [−.0768, −.0098]) and random search over the same representation (−.0386 [−.0686, −.0113]) were worse. Seeded evolution was also worse than Autostep (−.0240 [−.0592, −.0043]). Evolution did not establish an advantage over random search on the same representation (seeded +.0268 [−.0125, +.0680], inconclusive). What the search found explains this: the seeded search mostly re-tuned the inherited rule with a smaller step, while 4 of 6 unseeded-evolution champions were constant-drift rules that ignore feedback. The study's decision was *no headroom beyond tuning* at this budget and signal.
- **H-LEARN2, update rules on 8 actions (inconclusive).** Seeded evolution versus conventional search was inconclusive under both objectives (realized-reward objective −.0051 [−.0152, +.0055]; prediction objective −.0345 [−.1120, +.0033]). The best conventional-search learner was not shown to differ from a plain Kalman filter (+.0012 [−.0071, +.0097], inconclusive). No acquired learner beat the Kalman filter.
- **H-INFO1 stage B, information-acquisition rules (inconclusive, plus a conditional negative).** Evolution versus conventional tuning was inconclusive in familiar (+.004 [−.011, +.024]) and unfamiliar environments (−.004 [−.035, +.022]). Evolved rules did beat the stage-A UCB (+.014 [+.001, +.029]) and posterior-sampling policies (+.031 [+.016, +.046]) in familiar environments, but conventional search that could also set a constant entry offset was not shown to differ from them (the inconclusive contrasts above), and the evolved rules were worse than posterior sampling in unfamiliar environments (−.043 [−.064, −.026]). In 10 of 12 searched champions the policy entered in at least 250 of 256 rounds: the search learned a high entry level, not information-seeking.
- **H-GEN1, acquisition rules trained on mixed environments (inconclusive).** All 10 declared contrasts were inconclusive on both the in-distribution and the unfamiliar panel. Evolution versus conventional search: +.002 [−.009, +.017] and +.001 [−.013, +.011]. The evolved champions were effectively constant entry offsets of about .10 to .25 (approximate range from the study's champion inspection). Mean-ablating the features they used changed G1 by at most .007 for three of the four champions; for the fourth, removing one of the two features it used *improved* unfamiliar-panel G1 by .013.

Across the four studies, evolutionary search reproduced, approximated or degraded conventional mechanisms. It did not discover a learning or acquisition principle that conventional tuning had missed. The intervals in H-LEARN2, H-INFO1 and H-GEN1 are wide enough that small advantages in either direction are not excluded; the evidence is "not established", not "no difference".

## (b) How internal prediction signals relate to decision quality

**The signal an agent can compute for itself was a poor guide to decision value on this substrate (negative for prediction error as a search signal; positive-scoped for decision-focused signals as rankers).**

- **The mismatch appeared first in H-RULE1.** Conventional search chose learners with the lowest prediction loss, yet their cold decision value on the study's probe readout was below an untuned Kalman filter (−.0105 [−.0205, −.0014]). The prediction-loss landscape was flat near "predict roughly zero", so feedback-ignoring rules scored almost as well as learning ones.
- **H-SIGNAL1 measured it directly.** The study compared how well each candidate signal ranks a bank of 40 learning mechanisms (conventional, degraded, feedback-free controls and searched champions) by their true closed-loop decision value. Each signal was computed on one set of 192 lifetimes and decision value on a separate set of 192; agreement was measured as the Spearman rank correlation across the 40 mechanisms, with a 95% percentile interval from 1,000 paired stratified resamples of lifetimes. This is a descriptive measure of how well a signal orders mechanisms; it does not show that the signal causes good or bad decisions. Prediction error on selected outcomes reached a Spearman correlation of .626 [.462, .702], and never placed the feedback-free controls below the inherited learner (0% of resamples). Realized reward per assigned opportunity in the candidate's own closed loop ranked them at .962 [.905, .969] and rejected the controls in 100% of resamples; off-policy estimates on randomized logs also ranked well (inverse propensity .937, doubly robust .919).
- **But no signal qualified as a better search signal.** The declared criterion was a better *top* choice than prediction error. Realized reward did not achieve it (regret gain −.0002 [−.0045, +.0049], not worse in only 36% of resamples), because the good candidates differed by only about .003 in G1 (an approximate value from the study report). A post hoc diagnostic from the verification pass found the tie depends on the bank: without the 24 H-RULE1 champions, realized reward did choose better (+.0026, not worse in 99.6% of resamples). This is exploratory and not a declared test. The planned follow-up, searching under realized reward, was therefore not run.
- **The H-RULE1 mismatch is partly readout-specific.** On closed-loop value, the H-RULE1 conventional-search champions were close to the Kalman filter (.0553 to .0573 versus .0580), whereas on the probe readout they were below it. The robust part of the finding is that prediction error admits degenerate learners; the size of the cost depends on the readout.
- **H-LEARN2 confirmed the mechanism of the failure.** Under the prediction objective, all 4 random-search champions were feedback-free constant-drift rules; under the realized-reward objective, none of 12 champions were. The realized-reward objective therefore rescued random search (+.0834 [+.0560, +.1099], positive-scoped). It did not improve the strong searchers: conventional search +.0013 [−.0066, +.0108] and seeded evolution +.0306 [−.0096, +.0997], both inconclusive. The study's recorded decision label says the reward objective improves acquisition; that label rests on the random-search contrast alone and should be read as "the prediction objective admits degenerate rules", not as "the reward objective acquires better learners".

## (c) Genuine robustness versus conservative inactivity

**Apparent robustness in poor environments came from acting less, not from recognising the environment (conditional).**

- **H-INFO1 stage A, conventional acquisition.** In familiar environments, UCB (+.040 [+.028, +.053]), the knowledge gradient (+.028 [+.016, +.039]) and posterior sampling (+.026 [+.015, +.039]) all improved on the inherited ε-greedy exploration (positive-scoped). In unfamiliar environments UCB (−.028 [−.040, −.016]) and the knowledge gradient (−.027 [−.038, −.016]) were worse (negative), with UCB losing .083 relative to ε-greedy in the family where most actions are unprofitable. Posterior sampling was the only one of the three not worse in unfamiliar environments (+.010 [−.001, +.021], inconclusive).
- **H-INFO1 stage B.** The searched policies, which entered almost every round, collapsed in that unprofitable family (evolution −.158, conventional search −.150, against −.057 for posterior sampling). None used the available evidence of unprofitability, a realized-reward rate, to stop entering.
- **H-GEN1, mixed-environment training.** Conservative policies won in poor environments and aggressive ones in rich environments; no mechanism did both. In the poor family a conservative retuned posterior sampler reached −.030 with 48 entries per 256 opportunities, against −.060 with 99 entries for a tuned constant entry offset; in the rich family the order reversed (+.266 with 248 entries for the offset, +.212 with 187 for the conservative policy). In the unseen very poor family, the recent-reward-adaptive policy was least bad (−.044 with 31 entries; offset −.089 with 76), and in the unseen very rich family the offset was best (.431 with 254 entries; adaptive .370 with 227). Every policy was negative in poor environments, where abstaining would have scored zero. The adaptive policy reduced unnecessary entry in poor environments but gave that back in rich ones (adaptive − best fixed: −.006 [−.022, +.008] and +.001 [−.015, +.017], inconclusive).
- **Posterior sampling versus a constant offset.** The posterior-sampling policy selected in H-INFO1 could not be distinguished from a tuned constant entry offset at this precision on either panel (−.004 [−.018, +.009] and −.001 [−.018, +.015], inconclusive). Its measured value is consistent with exploration intensity; a distinct advantage of sampling as such was not shown.

The lesson for evaluation is that a mechanism which looks robust in hostile conditions may simply be inactive. Robustness claims need to report how often the agent acted, and need environments where acting is rewarded as well as environments where it is punished (Figure 3).

## (d) A richer action space versus learned rules

**Widening the action space created headroom that learned rules did not capture; most of it was an information limit (positive-scoped for headroom; inconclusive for learned rules).**

H-LEARN2 extended the substrate from 2 to 8 actions per round, with the same families, veto semantics and selected-only feedback (at K = 2 the extended loop reproduces the original path exactly). On held-out worlds, with 95% intervals:

| Gap in G1 | K = 2 | K = 8 |
|---|---:|---:|
| Oracle − best conventional (evaluator-only ceiling) | +.110 [+.098, +.124] | +.267 [+.253, +.282] |
| Full information − selected-only Kalman filter | +.047 [+.035, +.060] | +.139 [+.126, +.153] |
| Best − worst conventional setting | +.026 [+.016, +.037] | +.084 [+.066, +.101] |
| Per-world hindsight best − best conventional (optimistic) | +.032 [+.026, +.039] | +.045 [+.037, +.054] |
| Best conventional − inherited fixed-step learner | +.011 [+.004, +.018] | +.023 [+.014, +.033] |

Conventional learning captured about 9% of the oracle gap at K = 8. The largest identifiable component is information: the same learner that also sees unchosen outcomes gains +.139, which no update rule can reach while entry and exploration are held fixed. Sharing estimates across actions hurt (−.019 [−.030, −.008]). Against this headroom, everything the rule searches added was small and inconclusive (Figure 2).

Where the headroom was reachable, it was reached by conventional information acquisition, not by learned rules. In H-INFO1, UCB recovered about 30% of the full-information gap in familiar environments. Most of that came from receiving more feedback (quantity +.030 [+.021, +.039] of a knowledge gain of +.047); allocation across actions added less (+.012 [−.001, +.023]) and timing nothing measurable (+.006 [−.006, +.018]). That gain was conditional on environments profitable enough to justify the extra entries, as section (c) shows.

## Cross-lifetime transfer: H-CORE7, and how it relates to AM-EXT-002

H-CORE7 asked whether knowledge pooled from 16 past lifetimes can be transferred reliably: keeping a benefit when the new lifetime resembles the past without unacceptable harm when it does not. Every arm used the same pooled knowledge and the same Bayesian random-walk value learner; only the trust placed in the past differed. No evolutionary search was involved.

- **Matched feedback, 64 histories (conditional).** A fixed damped warm start improved on a cold start in related lifetimes (+.0305 [+.0233, +.0377]) and gradual drift (+.0167), was inconclusive after a partial change (−.0025 [−.0116, +.0065]) and in irrelevant lifetimes (+.0046 [−.0008, +.0099]), and was worse under full inversion over the whole lifetime (−.0207 [−.0299, −.0114], negative). The inversion loss is concentrated early: −.121 at zero observations (identical for every transfer arm, since no rule can detect a shift before informative feedback) and −.046 over the first 20 observations; after more than 20 observations the difference was −.0026 [−.0092, +.0040]. Strong transfer had a larger related benefit (+.0415) but was worse after partial change (−.0229), in irrelevant lifetimes (−.0110) and under inversion (−.0607). An adaptive trust rule was better than the fixed rule only in related lifetimes (+.0266) and worse in the other four conditions, so it did not earn its complexity.
- **Closed loop, 48 histories (positive-scoped, below target).** With each arm collecting its own experience, the fixed rule improved on cold start in related lifetimes by +.0265 [+.0164, +.0367], below the declared benefit target of +.030. It was also positive after partial change (+.0088 [+.0002, +.0173]), gradual drift (+.0140) and in irrelevant lifetimes (+.0101). Under inversion it was inconclusive over the whole lifetime (−.0011 [−.0087, +.0066]) and in rounds 129–256 (+.0023 [−.0053, +.0099]), which met the declared bounded-harm and recovery criteria. Because the benefit target was missed, the registered verdict is **closed loop not confirmed**.

**Relation to AM-EXT-002 (already published, not new here).** [AM-EXT-002](https://alphamorph.si/changelog#am-ext-002) evaluated a damped warm-start rule in a different synthetic task, an economic allocation task with a cash budget, locked capital and delayed outcomes. There, transfer helped when the new situation resembled the past and hurt after a partial change or an inversion, and the damped rule did not prevent the harm. H-CORE7 evaluated damped warm starting on the bandit-like substrate described above. Read together, the two results indicate that whether damping bounds harm depends on the task and its feedback regime; the bounded harm seen in H-CORE7's closed loop is not a general safety guarantee. We do not restate AM-EXT-002's numbers here; its results are not part of the new evidence in this report.

## (e) Implications for the design of adaptive AI systems

These are implications of synthetic, exploratory evidence; they are design hypotheses, not established general laws.

1. **Compare against a strong conventional baseline, not against the starting point.** Some searched mechanisms looked useful against weaker references (for example, evolved acquisition rules against ε-greedy exploration or the stage-A policies in familiar environments). None established an advantage over tuned conventional learning or acquisition.
2. **Choose the learning signal for decision value.** Under selected-only feedback, prediction error admitted degenerate, feedback-ignoring learners. Closed-loop realized reward rejected them reliably but costs real experience, and it did not by itself make strong searchers better.
3. **Look for the information limit before searching for better rules.** On the 8-action substrate the largest gap was what the agent never got to observe. In familiar environments, changing what is observed (conventional acquisition) moved the result; changing how observations are processed (searched update rules) did not establish a gain.
4. **Separate robustness from inactivity.** Report action frequency next to reward, and test in environments that reward acting as well as ones that punish it. A policy that wins in poor environments by abstaining will lose in rich ones unless it can tell them apart, and nothing tested here could.
5. **Treat transferred knowledge as conditional.** Damping limited harm on one substrate and not on another. Keep a cold-start comparator and record whether a learner started with inherited knowledge.
6. **Read what the search produced.** Inspecting champions (re-tuned inherited rules, constant drifts, constant offsets) explained the aggregate results better than the scores did.

## What is new here and what is not

New in this report: the update-rule search results (H-RULE1, H-LEARN2), the qualification of learning signals (H-SIGNAL1), the K = 2 versus K = 8 headroom decomposition (H-LEARN2), the conventional and acquired information-acquisition results and their decomposition (H-INFO1), the generalization and conservative-inactivity analysis (H-GEN1), and H-CORE7's matched-feedback and closed-loop transfer results on this substrate. Not new: AM-EXT-002's cross-lifetime transfer and Autostep findings in the economic allocation task, which are cited above only as prior public context.

## Verification and evidence

Each study's recorded results were recomputed from the study's own raw records by a separate internal verification pass. All six matched (maximum absolute error 0 or at floating-point level), with non-material disclosures that are reflected in this report and in `LIMITATIONS.md`. This was an internal cross-check, not external peer review, human review or independent reproduction.

The public package contains this report, a short summary (`SUMMARY.md`), a claim-to-evidence map (`CLAIMS.md`), the aggregate results (`aggregate.csv`) with an evidence dictionary (`EVIDENCE.md`), limitations (`LIMITATIONS.md`) and three figures generated only from `aggregate.csv`. Implementations, search representations in detail, champion programs and parameters, environment generators, evaluation harnesses, raw records and per-world data are withheld. The results can therefore be checked against the aggregate table but cannot be independently reproduced from this package.

## Figures

- **Figure 1** (`figures/fig-1.svg`): key contrasts between acquired mechanisms and conventional baselines, with declared intervals, coloured by finding class.
- **Figure 2** (`figures/fig-2.svg`): headroom at K = 2 and K = 8 (A) next to what searched learning rules added at K = 8, on the same units (B).
- **Figure 3** (`figures/fig-3.svg`): H-GEN1 decision value and action frequency across environment families ordered by profitability.

## Main limitations

Synthetic substrate with strong shared structure; small search budgets (hundreds to a thousand evaluations per run, a few runs per arm); equal evaluation counts rather than equal compute in some studies; one main run per study; development-informed design changes before some freezes (disclosed); several tuned values at grid edges; a post hoc diagnostic in H-SIGNAL1. Full list in `LIMITATIONS.md`.
