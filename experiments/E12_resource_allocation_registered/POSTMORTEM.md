# AM-0054 ACRA-1 — scientific postmortem (read-only; 28 Nov 2026)

Status: **closed research attempt, official verdict INCOMPLETE** (frozen; registered artefacts in
`research/auto/AM-0054/results/`, report `REPORT.md`, deviations D1-D8 `DEVIATIONS.md`). Nothing in this file
changes, reruns or reinterprets the registered result. Per-episode figures come from `results/registered/confirm.json`
(`desc`, `arm_per_scenario`, `H*`); champions from `results/registered/champions.json`.

## Scope limitation (Founder, 28 Nov — binding for every citation of AM-0054)
AM-0054 compared the EXISTING, price-blind AlphaMorph circuit (no price, remaining-budget or availability input;
a static consulted specialist set per genome; the escalation request decided before memory is read) against
price-aware cascade routers that choose per task which specialist to buy. It establishes that the current system,
with its current inputs and actions, is less efficient than those routers in this synthetic environment. It does
NOT establish whether architectural evolution could compete under equivalent information and action availability,
and it must not be cited as evidence that evolution in general cannot improve resource allocation.

## 1. Why EVO_ARCH lost (registered descriptive measurements)
| per episode | policy | successes | missed good | cu spent (of 1,392) | refused purchases | timing calls (80 cu) | memory cu |
|---|---|---|---|---|---|---|---|
| RECALL | EVO_ARCH | 14.4 | 9.5 | 1,362 | 22.0 | 7.2 | 119 |
| RECALL | C_CACHE_EVO | 20.6 | 3.3 | 1,281 | 8.9 | 4.9 | 45 |
| SPECIALIST | EVO_ARCH | 5.5 | 15.7 | 1,382 | 30.6 | 7.0 | 118 |
| SPECIALIST | C_CACHE_EVO | 13.5 | 7.7 | 1,291 | 6.7 | 3.7 | 45 |
| SPECIALIST | C_EVO | 12.1 | 9.1 | 1,380 | 12.2 | 0.4 | 0 |
EVO_ARCH exhausts the budget (refusals accumulate), keeps buying the expensive timing specialist, and on RECALL
pays for memory reads and specialists together; routers concentrate spend on cheap informative specialists and
answer recognised sources from cache. Scores: RECALL 0.493 vs 0.794, SPECIALIST 0.198 vs 0.371, TRIAGE 0.729 vs 0.759.

## 2. Evidence vs hypothesis
Registered (tested): all four searched routers beat EVO_ARCH by 0.142-0.168 (H3, Holm); EVO_ARCH beats
EVO_FIXED / RANDOM / BEST_OF_N; H2 +0.389 vs the existing default; H6 retained; H3b −0.024 vs the untuned cache
router (interval includes 0); THROUGHPUT −4.46 successes/episode; H4 architecture +0.030 [+0.014, +0.049], numeric
+0.389; 0 safety entries; G5 no leakage; reference capability values L_CASCADE +0.078, L_MEM +0.053.
Descriptive only: refusals, specialist mix, memory spend. Hypotheses (untested): that the interface (price-blind
inputs, static specialist set, request-before-memory) causes the gap; that the reference L-values carry over to the
engine. No shifted outcome exists.

## 3. Why the gain was mostly numerical
Reverting the SENSORY gene group costs 0.338 (largest group): all 12 champions lowered sens_enter_ppm from 450,000
to 300,000-400,000, committing on free sensory evidence instead of buying votes. Other groups: MEMORY_NUMERIC
+0.053, SPECIALIST_ALLOC +0.042, DECISION +0.029, ATTENTION_GATE +0.010. The default genome nearly abstains
(1.5 successes, 39 refusals per episode), leaving large numeric headroom. The architectural operators (one-edge
add/remove, AM-0041 modules mem_window / trust; 1-4 changes per champion) reshape decision dynamics but cannot add
an input or a per-task action. Attribution is relative to the repair intervention (a reverted edge restores the root
weight).

## 4. Implication for the current mechanisms
The evolvable cost levers (request threshold, static allocation, trust, memory breadth, sensory-only commits) did
not match a per-task, price-aware cascade in this synthetic setting, most visibly where memory confidence or
specialist choice should drive spending. Budget enforcement is outside the circuit, so scarcity reaches it only as
missing votes. Not shown: limits of evolution in general (see the scope limitation), production economics, transfer.
No API, no new circuit, and no reorientation of the research programme toward compute optimisation follows.

## 5. Engineering defect D8 (for separate triage; nothing implemented)
See `ENGINEERING-TRIAGE-D8.md`.

## Possible future direction (NOT an approved experiment)
"Economic perception and adaptive resource allocation": whether an evolving architecture given the SAME information
(quotes, remaining budget, availability) and the SAME per-task actions as the routers can match or beat them. Recorded
as an idea only. Not carded, not registered, no circuit or module designed; any study needs explicit Founder
authorisation, a new registration, independent review and a new seal. Must not be auto-carded.
