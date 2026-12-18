# When Accurate Memories Become Harmful

*Experimental evidence on knowledge retention, environmental change and adaptation in artificial learners.*

AlphaMorph Research · SHIFT-X 01–04

A familiar observation can mean two very different things. Perhaps an old situation has returned, and what you learned last time is useful again. Or perhaps it only looks familiar: the same action now has a different consequence. Before you see an outcome that distinguishes them, the two cases may be impossible to tell apart.

That difference drove SHIFT-X, a series of four controlled studies at AlphaMorph Research. The inspiration came from [360°-JEPA](https://arxiv.org/abs/2612.22573v1): a rotated panorama can look different on a flat grid even when the light rays still point to the same parts of the scene. Its authors used known correspondences to adapt large pretrained visual encoders, without labels, so that their representations better survive rotation. Inspired by that idea, we asked a much narrower question: can a small correspondence-learning objective help a tiny, task-trained synthetic learner that must act, not just recognize what it sees? We did not reproduce the 360°-JEPA architecture or its panorama experiments, and our results neither confirm nor refute them.

## Training a forecast is not the same as using it

When the sensor changed but the rules stayed the same, the aligned learner in our first study gained **0.91 percentage points** in early decision accuracy (95% interval +0.35 to +1.52) over a learner trained on the same alternate views without the prediction objective. That is a positive measured increment, but below our prespecified 3-point practical target, and a conventional model adapted better in the main test. In the second study, a learner trained with an extra forecasting objective reached a successor-feature prediction loss of **0.04686** on its training batches. The comparison learner's forecasting head was never trained and stayed at its random initialization (**0.13935**). The decision policy never read either forecasting head, so this comparison does not test whether feeding better predictions into decisions would help. It shows something narrower: training the shared representation with this extra objective did not meaningfully change the decisions of the frozen policy.

Once the rules really changed, a different comparison mattered. One conventional learner, A3, kept track of competing estimates of how recently the rules might have changed. It handled abrupt changes better. Another, Multi, updated several running estimates at different speeds. Its slower estimates could still reflect old experience, even without a library of past situations. That often helped when an old rule returned, but it could delay adaptation to a genuinely new one. Neither approach won in every setting.

## What remembering changed

In the third and fourth studies, two confirmatory comparisons tested otherwise matched learners that either kept or lost access to dormant memories. On an exact return of an old environment, retaining history increased early expected reward by **3.78 points** in one study and **3.30 points** in the other. The learners made the same initial decisions. Only after receiving new outcomes could they test whether a dormant model fit those outcomes better than the current one. The erased learner could still learn from those outcomes; it just had no old snapshot to put back to work.

In an **exploratory** comparison, we left the memory slots and their retrieval scores in place and changed only the dormant probabilities. The originally learned probabilities, compared with those perturbed probabilities, gained **5.39 points** when the old rules returned (pointwise interval **+4.57 to +6.22**). They lost **4.59 points** when the setting merely looked familiar (**−5.31 to −3.88**). This is not a comparison of memory against no memory. “Accurate” means the memories were learned under the old rules, not that every estimate was perfectly calibrated. The test world changed route consequences and reversed which terminal actions paid off, then mixed those changes with fresh rules. The perturbation rearranged predicted outcomes and flipped stored reward probabilities. The two operations were different, but the altered predictions could happen to fit this particular world better. That is a limitation of the comparison, not evidence that arbitrary memory corruption helps.

![Early reward contrasts for dormant history and stored content.](figures/02-memory.svg)

## A recovery gain is not a lifetime win

We tried combining the two adaptation strategies, with a guard that temporarily gave less influence to slow estimates after evidence of an abrupt change. The guard helped relative to the same unguarded blend, but still trailed A3 in that window. Adding dormant memory helped on exact returns without improving lifetime reward across a mixture of changes. The guard cost nearly three times A3's CPU time per mixed life; memory added another 8.77% over the guard alone. The simpler probabilistic updater remains our conventional research reference, not a feature we're integrating.

The lesson is narrower, and more useful, than “memory helps” or “memory hurts.” A learner can benefit from knowledge it retained without recognizing the situation at first sight. It can also be fooled when familiar cues no longer predict familiar consequences. We tested fixed algorithms in short synthetic tasks with shared feedback. The learners did not discover their own learning rules, pass knowledge to descendants, or improve themselves recursively. All four studies are closed. The null results and the costs matter as much as the recovery gains.

[Technical report](TECHNICAL-REPORT.md) · [Frozen effects and exploratory contrasts](EFFECTS.md) · [Evidence and reproducibility](REPRODUCIBILITY.md)
