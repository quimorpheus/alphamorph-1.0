# Summary: From Discovery to Capability: Reusing Programs to Solve New Problems

**Evidence from integer-sequence program synthesis**

*AlphaMorph Research · Executive summary · H-CONF1, H-TRANS3, H-ENDO1, H-ENDO2, H-ENDO3 · Published December 15, 2026*

**The question.** Can a computational system turn what it discovers into reusable capability? We studied this in program synthesis for integer sequences: the system must find a short program that reproduces a sequence, using public OEIS sequences and an independently generated synthetic task source. On the never-opened panels a program counts only if it also reproduces terms the search never saw (a confirmed solve); on development data it must reproduce all available terms of a sequence, with no block withheld (a development solve). The search procedure itself was fixed throughout.

**Confirmed on never-opened data.**

- On a synthetic panel no study had opened before, a compositional version of the search, which builds candidates from smaller programs it has already found, solved 358 of 420 tasks against 218 for the strongest direct search (+141 / −1).
- On a fresh panel of 3,240 OEIS sequences, reusing programs inherited from an external corpus as building blocks beat a larger set of conventionally generated building blocks by +130 / −49 tasks at equal search cost, including on sequences unrelated to the inherited programs.

**Supplementary result on a different population.** Repeating the H-TRANS3 contrast on 3,840 later OEIS entries, not restricted to sequences the external system had solved, was inconclusive: 18 confirmed solves with inherited building blocks against 16 for the conventional set, a difference of +0.052 percentage points (95% interval −0.029 to +0.133), far below the +3-point practical threshold. Both arms solved under 0.5% of these tasks, so the test had little power. It does not invalidate H-TRANS3 or show that inherited knowledge is ineffective in general; it shows the advantage has not been demonstrated beyond H-TRANS3's population.

**Found on development data.** When first-round discoveries were made available as building blocks, a second search round solved 33 targets that the identical schedule without them missed, and lost none. Making each discovery available immediately inside one search added a net 32 targets; 10 of its 35 additional development solves came through chains, in which a reused discovery had itself been found with the help of an earlier reused discovery. This is multi-step reuse within one run, not compounding capability over generations and not recursive self-improvement. These targets had been examined in earlier work, so the results are positive within scope, not confirmed.

**Not established.**

- That reusing its own discoveries beats **spending the same compute on a longer search** (inconclusive).
- That its own discoveries beat **conventionally generated building blocks** matched in number and timing: a small exploratory estimate (+15 net at equal time) below the pre-declared meaningful size and not significant after adjustment across the H-ENDO tests, so not established; inconclusive at equal evaluations; and confounded by timing, program size and speed.
- That knowledge carries over to **unfamiliar problem templates** (inconclusive).
- **Recursive self-improvement.** The system never changed its own search procedure. What was shown is cumulative capability acquisition: the material a fixed search can build with grows, and this changes what it finds.

**Why it matters.** The results separate reusing knowledge produced elsewhere (confirmed, at equal search cost but not equal total cost), accumulating one's own reusable knowledge (shown on development data) and improving the improver (not tested). The open test is whether a system's own accumulation outpaces conventional alternatives on a never-opened panel, with matched conventional building blocks, at equal time and equal evaluations.

**Caveats.** The external system that produced the inherited programs was trained on the whole OEIS, and the OEIS panel was restricted to sequences it had solved. Results were recomputed internally by a separate verification pass; this is not external peer review, human review or independent reproduction.
