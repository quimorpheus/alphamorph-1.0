# When a brain-owned selector improves on its starting point but not on simpler baselines

*AlphaMorph Research · H-ARCH3 · Technical research note*

Published December 8, 2026. Text and aggregate results: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), AlphaMorph Research.

H-ARCH3 tested whether letting a circuit choose and retain predefined changes improves decisions enough to warrant replacing simpler selection rules. The selector improved on average over a frozen starting policy and a version with adoption disabled, but neither improvement cleared the declared margin. It performed worse on average than both conventional comparators. **The measurement was accepted; the selector was not promoted.**

## Design

The development study used 384 paired synthetic worlds across four families: stationary, reversal, shifted, and contextual. Five arms ran on each world for 256 assigned opportunities each. The endpoint was signed reward per assigned opportunity, with abstentions scored as zero. The paired world—not an individual decision—was the unit of analysis. Families were weighted equally. Opportunity schedules and observations were paired; chosen feedback and realized compute were not equalized.

## Result

| Brain selector minus | Mean | Stratified SE | Declared lower bound | Passed? |
|---|---:|---:|---:|:---:|
| Frozen starting policy | +0.017853 | 0.003129 | +0.010031 | No |
| Fixed conventional ranking | −0.030436 | 0.004389 | −0.041409 | No |
| Contextual selector | −0.031667 | 0.003088 | −0.039388 | No |
| Adoption-disabled control | +0.010488 | 0.002058 | +0.005343 | No |

The declared lower bound was the mean minus 2.5 stratified standard errors; all four bounds had to exceed +0.020. Six of 30 applicable family/window comparisons breached the −0.050 regression floor. Immediate post-change windows cleared the floor, but some later windows did not. A short recovery window alone would have missed those failures.

The selector recorded 92 adoptions: 77 passed the short retention check and 15 were reversed. This shows that the adoption and reversal process operated in the study, not that it improved long-run decisions. No veto was attempted or violated in the scored runs; the absence of violations is not evidence that the gate blocked unsafe actions.

## What the public evidence supports

A separate internal implementation checked the recorded outcomes, matching all four aggregate contrasts and the regression classifications. This was an internal cross-check, not external peer review or independent reproduction. The aggregate table accompanies this note; the selector implementation, evaluation harness, and reconstructable logs are withheld. These results apply to the tested synthetic development setting, not unseen task families, production safety, or recursive self-improvement.

The lesson is practical: compare a self-modifying selector with a strong conventional alternative, not only with its own starting point, and check whether gains survive beyond the first response to a change.
