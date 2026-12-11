# Summary — Learning to Learn: Do Acquired Learning Rules Improve Decision-Making?

*AlphaMorph Research · Executive summary of six closed exploratory studies (H-RULE1, H-SIGNAL1, H-LEARN2, H-INFO1, H-GEN1, H-CORE7)*

Published December 11, 2026. CC BY 4.0, AlphaMorph Research.

An adaptive system can be allowed to change not only its decisions but the way it learns from them. We tested whether letting a search procedure, mostly evolutionary search, design those learning rules beats carefully tuning standard methods. All tests ran in a synthetic environment where an agent repeatedly takes an opportunity or declines, a fixed safety gate can veto its choices, and it sees only how the option it took turned out.

**What we found**

- **Searched learning rules did not beat tuned standard methods.** The searches re-tuned a familiar rule, collapsed into rules that ignore feedback, or settled on "act at a fixed rate". Several comparisons were inconclusive: small effects either way were not ruled out, but no advantage was shown.
- **The agent's own sense of being right was a poor guide.** Prediction error, which an agent can compute by itself, ranked learning rules poorly by decision quality and could not tell learning rules from rules that ignore feedback. Measuring actual reward ranked them much better, but did not by itself pick a better winner.
- **Looking robust can mean doing nothing.** Policies that held up in unprofitable environments mostly did so by acting less, and paid for it in profitable ones. Nothing tested could tell the two apart well enough to switch.
- **More choices created room to improve, but the limit was missing information.** With eight options instead of two, a learner that could also see the outcomes of options it did not take would have done much better. Standard information-gathering methods recovered part of that gap in familiar conditions; searched rules established no further gain.
- **Reusing past experience helped, under conditions.** A damped rule for starting from past lifetimes helped when the new situation resembled the past and stayed within its declared harm limits in this environment, but lost ground early after a full reversal and missed its declared benefit target. The already published [AM-EXT-002](https://alphamorph.si/changelog#am-ext-002) found that a damped rule did not prevent harm in a different task.

**Why it matters.** Claims that a system "learns to learn" should be tested against strong standard methods, with learning signals chosen for decision quality, information limits measured first, and action frequency reported next to reward.

**Status and limits.** Synthetic environments only; small search budgets; one main run per study. Results were cross-checked internally by a separate verification pass, not by external peer review or independent reproduction.
