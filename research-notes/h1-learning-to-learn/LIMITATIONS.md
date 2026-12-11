# Limitations, disclosure boundary and review status

*AlphaMorph Research · H1 research report · CC BY 4.0*

## Scientific limitations

1. **Synthetic substrate.** All results come from one family of synthetic bandit-like environments with abstention, a fixed veto and selected-only feedback. Environments share strong structure by construction, which favours priors and simple mechanisms. Nothing here is evidence about markets, trading or real-world deployment.
2. **Small search budgets.** Searches used hundreds to a thousand evaluations per run and four to six runs per arm, far below the budgets of large program-search studies. No multi-fidelity evaluation was used. Larger searches could behave differently; the development and main results gave no sign of headroom that motivated running them.
3. **Budget matching.** H-RULE1, H-LEARN2 and H-INFO1 matched evaluation counts, not compute; the realized-reward objective in H-LEARN2 cost roughly three times the search compute of the prediction objective. Only H-GEN1 matched compute across search arms.
4. **One main run per study, exploratory status.** Each study froze its protocol and ran its main stage once without reruns. All six are exploratory; their verdicts are not confirmatory tests.
5. **Development-informed design (disclosed).** Before some freezes, development outcomes informed design: H-INFO1 extended tuning grids at their lower edge and added an entry-offset family; H-CORE7 added a forgetting parameter to its tuning space after inspecting one development history before the declaration; H-GEN1 replaced one primary contrast because a reference policy turned out to be identical to abstaining. In H-SIGNAL1 the development run qualified a signal that the main run did not.
6. **Grid edges.** Several tuned conventional values (posterior-sampling scales in H-INFO1 and H-GEN1, the entry offset in H-GEN1) sat at the edge of their grids, so better conventional settings may exist; this would strengthen, not weaken, the conventional baselines.
7. **Fragile or seed-dependent words.** In H-RULE1, the NEGATIVE word for one warm-related contrast held under only 3 of 6 independent bootstrap seeds. In H-LEARN2, the word for seeded evolution versus random search under the prediction objective depended on the bootstrap seed. In H-CORE7, the selected configuration cleared its matched-feedback benefit target and validation recovery bound by very small margins. No study decision changed under these sensitivities.
8. **Recorded decision labels that need reading with care.** H-LEARN2's recorded label (the reward objective improves acquisition) rests on one contrast that reflects degenerate random-search champions under the prediction objective; without it the result is no established objective effect. In H-RULE1, the verification recomputation classified one of the six seeded-evolution champions as feedback-ignoring; this report uses that classification.
9. **Post hoc diagnostic.** The H-SIGNAL1 bank-dependence result (realized reward chooses better when the H-RULE1 champions are removed) is a post hoc diagnostic from the verification pass, not a declared test.
10. **Readout dependence.** H-RULE1's finding that tuned learners decided worse than an untuned Kalman filter holds on its probe readout; on closed-loop value (H-SIGNAL1) the gap was small.
11. **Ill-conditioned fractions.** In H-INFO1's most unprofitable family the full-information learner scored below the ε-greedy baseline, so "fraction of the full-information gap" is not meaningful on the unfamiliar panel and is reported for the familiar panel only.
12. **Transfer windows.** In H-CORE7 the "after 20 observations" window is undefined in 62 of 2,560 final lifetimes with too few observations; the closed-loop readout has no early window. The benefit target was missed and the verdict is closed loop not confirmed. The bounded harm observed is specific to this substrate: a damped warm start did not prevent harm in the different task of [AM-EXT-002](https://alphamorph.si/changelog#am-ext-002).
13. **Equal search interfaces, not equal mechanisms.** The inherited learner (H-RULE1, H-LEARN2) and the conventional acquisition policies (H-INFO1, H-GEN1) were exactly expressible in the searched representations, so searches could always fall back to them; the comparisons test whether search found anything better, not whether richer representations could in principle express it.

## Disclosure boundary

This package contains text, an aggregate table (one row per reported contrast or descriptive aggregate) and figures generated from that table. Withheld: learner, policy and search implementations; the detailed search representations and champion programs; parameter settings of conventional and transfer components; environment and lifetime generators, seeds and family parameters; evaluation harnesses; raw rows, search logs and per-world, per-history or per-seed data. The aggregate values therefore cannot be independently reproduced from this package.

## Review status

Each study's results were recomputed from its raw records by a separate internal verification pass, which reproduced every reported contrast, interval and decision (all six matched, with non-material disclosures reflected above). This is an internal cross-check. It is not external peer review, human review or independent reproduction.
