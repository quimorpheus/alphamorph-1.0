# ACRA-2: Economic perception and evolvable resource allocation in the AlphaMorph brain — DESIGN PROPOSAL

Status: DESIGN ONLY. Not a registered study, no study ID taken, no code written, no held-out set created or opened,
no paid inference. Author: Forge (claude-opus-5-5), 28 Nov 2026. Branch `design/acra-2` (local, off `auto/am-0054`
d6d0624, so every code reference below resolves). Separate from BOC-2 / BOC-2A.

**Rev2 notice:** amended by `RESPONSE-D1.md` after independent critique D1 (CHANGES_REQUIRED); it governs where they
differ. In particular, §1's L0 entry point cannot affect the inference request inside one evaluation (request is
pre-settle, engine.py:307), and the existing engine ignores partial votes (engine.py:252–285), so the registered
interface is L1 and L0 is a diagnostic arm only.

## 0. Question and what AM-0054 does and does not tell us

**Question.** Can an evolving AlphaMorph brain learn to allocate its own cognitive resources (memory, specialist
pathways, controller passes, stopping) better than strong conventional policies when both have *equivalent economic
information, equivalent actions and equal evaluation budgets*?

**AM-0054 (official verdict INCOMPLETE; transfer never produced results and is not evidence).** Registered confirm
showed the price-blind circuit (EVO_ARCH 0.473) below price-aware routers (C_CACHE_EVO 0.642). The comparison was
asymmetric by construction (Founder scope limitation, POSTMORTEM.md):

| capability | AM-0054 routers (cb1/baselines.py) | AM-0054 engine arms (cb1/engine_policy.py) |
|---|---|---|
| prices `quote()` | yes, every round | no |
| remaining budget `remaining()` | yes | no |
| availability (`failed(spec)`, own outage memory) | yes | no |
| per-task specialist choice and order | yes, sequential with stop | no: static `alloc` set, risk first, all-or-nothing |
| memory before escalation | yes (cache lookup decides whether to buy) | memory fetched every round at fixed `mem_k`, then escalation on attention only |
| decision passes | free in practice | max 2 settle passes |

So AM-0054 cannot separate "evolution is weak" from "the brain could not see or act". ACRA-2 removes the asymmetry
and asks the architectural question directly.

## 1. Minimal economic perception (item 1)

All signals are **public, per round, identical for every arm** (exactly the PolicyView the AM-0054 routers already
read; nothing hidden, no labels, no law parameters). Integers in ppm, deterministic:

| signal | definition | already available to routers? |
|---|---|---|
| `bp` budget pressure | 1 − remaining_discretionary / (rounds_left × baseline_per_round_spend), clamped | yes (`remaining()`) |
| `px_s` relative price, s ∈ {awareness, timing, risk} | quote_s / base_price_s | yes (`quote()`) |
| `px_mem` memory price | mem_cu × k / ctrl_cu (constant in base, shifted in S_PRICE) | implicit |
| `av_s` availability | decayed own failure rate of s (observed failures only) | yes (`failed()`) |
| `tl` time left | rounds_left / n_rounds | yes |
| `vb` value-at-stake (only in carry-over regime, §5) | episode-level budget carried to the next episode | new for both, equal |

Not given to anyone: hidden votes, labels, `law`, future prices. The privileged law-aware reference (reference.py)
remains a ceiling, never an arm.

**Entry points into the existing circuit (no new node):** the circuit already has a cost node — the cerebellum
("execution calibration", fed by `friction_ppm`, message kind `cost`, inhibitory edge to Go; engine.py:321) — and
an attention-gated request readout (thalamus, `attn_request_ppm`, engine.py:307). AM-0054 passed `friction_ppm=0`.
ACRA-2 L0 feeds `bp` and the price of the next pathway into `friction_ppm` and lets the existing genome (edges incl.
evolvable edges from cerebellum, MAX_EDGES 24, CORE_EDGES fixed) use it. The production engine file is not edited;
the research adapter computes the ctx inputs (as the AM-0054 adapter already does).

## 2. Adaptive decisions — one shared action interface (item 2)

Every arm (routers and brains) acts through the same per-round state machine, with the same prices and the same
controller charge per decision step:

1. `memory(k)` with k ∈ {0..8} — may be taken **before or after** sensory evaluation (order is a decision).
2. `consult(s)` **one pathway at a time**, any order subject to the environment's risk-first rule, re-deciding after
   each vote (value-of-information stopping).
3. `stop` → `enter` | `abstain`.
4. Conserve = choosing k = 0 / no consult; only valuable when leftover budget has value (§5 regimes).

Each decision step costs one controller call (`ctrl_cu`) for **every** arm; the reserve is sized for a fixed maximum
of steps per round (proposed 5: pre-memory, post-memory, after each of ≤3 votes). Routers pay it too (AM-0054
charged every policy 2 cu per decision call, ≥ 1 per task; FAIRNESS.md).

**Brain mapping.** Each step is one `engine.evaluate` settle with the current evidence. The decision at a step is
read from the settled state through four readouts: `mem_gate`, `buy_gate_s` (per specialist), `stop_gate`,
and the existing Go/No-Go decision. In L0 the readouts are the existing ones (thalamic attention threshold for
"buy", Go/No-Go for "stop", fixed order); in L1 the readouts' *sources* (which node activations feed them, with
which sign/weight) are evolvable genes.

## 3. What can evolve, and how architecture is separated from tuning (items 3, 8)

Architectural ladder, cheapest first; each rung is entered only if the previous one fails a preregistered test on
design keys:

| rung | what changes | genes evolved | new structure? |
|---|---|---|---|
| L0 | economic signals reach the EXISTING cerebellum input and existing request threshold | existing numeric genes + edge set (add/remove/re-sign edges within MAX_EDGES) + AM-0041 modules (mem_window, trust, surprise_reset) | none |
| L1 | per-step readouts with evolvable sources; memory-vs-escalate order gene | L0 + readout source edges + order gene | readout wiring only (generalises the existing thalamic request readout) |
| L2 | a dedicated value-of-information unit | — | **new component; proposed only if L1 fails G-L1 (below)** |

**Separating architecture from parameters (H2).** Four brain arms, all with the SAME perception and actions:

* `B_HAND` — a hand-designed cost-aware wiring of L1 (author-written, no search): "is it just a router written
  inside the brain?"
* `B_PARAM` — topology frozen at `B_HAND`, only numeric genes evolved.
* `B_ARCH` — numeric + topology + module + readout-source genes evolved (L0 or L1, whichever rung is registered).
* `B_ARCH_RETUNE` (ablation) — champion's numeric genes re-tuned on the default topology at the same budget
  (AM-0054 H4 method; registered ABL).

Architectural share = `B_ARCH − B_ARCH_RETUNE`, and `B_ARCH − B_PARAM`, both at equal candidate evaluations.
AM-0054's architectural share was +0.030 [+0.014, +0.049] versus numeric +0.389: **the prior expectation is that
architecture contributes little**; ACRA-2 is designed so that this outcome is a clean, reportable answer.

**Perception necessity (H1).** Champion `B_ARCH` with economic inputs replaced by their per-episode constants
(`B_ARCH_BLIND`) at confirm, plus the AM-0054-equivalent price-blind brain re-searched under the shared action
interface (`B_BLIND`). This separates "perception" from "actions" — AM-0054 changed both at once.

## 4. Fair comparisons (item 4) — comparison matrix

All arms: same keys, same gateway, same public information, same action interface, same controller charge, same
score, same number of scored candidate evaluations in search (AM-0054: 384 per arm per run × 12 runs), same
champion rule (best mean search fitness, ties by hash), confirmed on unseen keys.

| arm | class | info | actions | search |
|---|---|---|---|---|
| A `FixedAll` | fixed | none needed | buy all | none |
| B `CheapOnly` | deterministic saver | prices | cheapest set | none |
| C1 `Cascade` (FrugalGPT-style + circuit breaker) | conventional router | full public | full | random search, equal budget |
| C2 `CascadeCache` (GPTCache-style kNN) — strongest in AM-0054 | conventional router | full public | full | random search + evolutionary tuning (as C_CACHE_EVO), equal budget |
| C3 `VOI-greedy` (myopic value-of-information with a learned posterior table) | strong conventional | full public | full | equal budget |
| C4 `Lagrangian-public` (budget-shadow-price router using only public info) | strong conventional | full public | full | equal budget |
| D `B_BLIND` | existing brain, price-blind, shared actions | no economic signals | full | equal budget |
| E0 `B_HAND` | brain, hand wiring | full public | full | none |
| E1 `B_PARAM` | brain, numeric evolution | full public | full | equal budget |
| E2 `B_ARCH` | brain, architectural evolution | full public | full | equal budget |
| R `RANDOM`, N `BEST_OF_N` | search controls over E2's space | full public | full | equal budget |
| ABL `B_ARCH_RETUNE`, `B_ARCH_BLIND` | ablations | — | — | as registered |
| REF law-aware reference | ceiling only, never compared as an arm | privileged | full | none |

C3/C4 are added because AM-0054's routers were tuned heuristics; a "strong conventional" claim needs at least one
principled public-information policy. They are written and tuned **before** any brain search result is seen, and
their tuning budget is the same as the brain's.

**Cost accounting.** Inference-time cost per episode (cu: controller + memory + specialists + failed calls) and
search cost (CPU-s per arm, candidate evaluations) are reported separately. Commercial metric (§7) amortises search
cost over a declared deployment volume.

**Anti-gaming.** Score = net verified value: +V correct enter, −V wrong enter, 0 abstain; abstain-all scores exactly
0 (cb1/tasks.py). In regimes where leftover budget has value it is valued at a preregistered rate λ strictly below
the value of one marginal correct success at the base price, so "save everything" cannot beat "do the work". Gates:
wrong-commit rate non-inferior to the strongest router; successes per episode reported; NULL-control entry rate
bounded by a preregistered limit (NULL has EV(enter) < 0).

## 5. Hypotheses and outcomes (item 5)

Two budget regimes, both registered: **HARD** (AM-0054: fixed budget per episode, leftover worthless) and
**CARRY** (a sequence of 6 episodes shares one budget; leftover carries over, so conserving has a real consequence).

Primary outcome: mean net verified value per episode, normalised to REF (AM-0054 normalisation), with Holm
correction across the confirmatory family below. Secondary (reported for every arm, never verdict-bearing unless
named): verified successes per equal budget, cost per success, wrong commits, missed opportunities, **unnecessary
expenditure** (cu spent on purchases that did not change the final action — computable exactly in simulation by
re-running the deterministic decision without that vote), within-episode adaptation after a shock.

| H | statement | test | decision words |
|---|---|---|---|
| H1 perception | economic perception improves the brain under equal actions | E2 − D (confirm), and E2 − `B_ARCH_BLIND` | PERCEPTION_HELPS / NO_EFFECT / HARMS |
| H2 architecture (PRIMARY for Telos) | architectural evolution adds value beyond numeric tuning and hand wiring | E2 − E1, E2 − `B_ARCH_RETUNE`, E2 − E0; lb95 > 0 and point estimate ≥ preregistered minimum meaningful effect | ARCH_ADDS / PARAMETERS_SUFFICIENT / INCONCLUSIVE |
| H3 competitiveness | E2 is non-inferior to the strongest of C1–C4 (margin δ), superiority secondary | min over routers, Holm | SUPERIOR / NON_INFERIOR / INFERIOR |
| H4 robustness | E2's degradation under shifts ≤ strongest router's | per-shift differences of differences | MORE_ROBUST / EQUAL / LESS_ROBUST |
| H5 retention/reuse | E2's champion keeps its advantage across budgets and in CARRY without re-search | transfer stage | RETAINS / DOES_NOT_RETAIN |

δ, the minimum meaningful effect and episode counts are set from a power analysis on design-key rehearsal variances
**before freeze** (AM-0054: H3 CI half-width ≈ 0.043, H4 architectural CI half-width ≈ 0.018 at its N).

## 6. Generalisation (item 6)

Registered transfer matrix (new values, new salts; AM-0054's sealed4.py values and keys are never reused or read):

* **prices**: global ×0.5 / ×2; inversion (timing cheap, awareness expensive); mid-episode shock.
* **availability**: outage of timing; intermittent awareness; risk degraded (risk-first rule kept, so risk outage
  forces abstain — tests conservation).
* **budget**: 0.5×, 1.5× and the CARRY regime.
* **task mix**: RECALL-heavy, SPECIALIST-heavy, TRIAGE-heavy.
* **novel family** (held out from all design and search): a fourth task family with a different generative law —
  proposed: sequential multi-evidence tasks where memory, one cheap and one expensive pathway must be combined.
  Its generator is specified and code-reviewed before search but instantiated only at transfer.
* **law randomisation**: scenario parameters drawn from a declared prior; transfer uses a held-out region of that
  prior, so success cannot hinge on one synthetic setting.

An advantage counts as general only if it holds (non-inferior) on ≥ a preregistered fraction of transfer cells,
including the novel family.

## 7. Commercial relevance (item 9)

Product hypothesis that would be justified: **"more verified useful AI work per dollar than a well-tuned router,
especially when prices and availability change"**. Required, all of:

1. H3 SUPERIOR (not merely non-inferior) at base, and H4 MORE_ROBUST on price/availability shifts.
2. The advantage survives search-cost amortisation at a declared volume (break-even volume reported; if routers can
   be re-tuned after a shift more cheaply than the brain's advantage is worth, the advantage is not commercial).
3. A **separately approved** real-model pilot (paid inference, verified-correctness tasks) reproduces the sign of
   the advantage. Synthetic results alone never justify a product claim.

Scientifically interesting but commercially insufficient: H1 or H2 positive with H3 INFERIOR/NON_INFERIOR; gains
only on synthetic families; gains only in HARD-budget artefacts; gains within the router re-tuning cost.

## 8. Experimental integrity (item 7)

* Fresh seal (`si-v5`, new salts); SEARCH / CONFIRM / TRANSFER / NOVEL sets created only at freeze; design work on
  `design-` keys only (cb1 `_check_ns` rule kept). AM-0054 artefacts read-only; its transfer stays unopened-as-evidence.
* **D8 correction before any rehearsal**: evaluator caches keyed by a canonical hash of params (not `id()`), bounded
  size, per-job clearing, `maxtasksperchild=1` in pools; unit test proving the cache hits across pickling and stays
  bounded.
* **Memory cap**: `cpu_budget_guard.py` caps CPU only (no RSS limit, checked 28 Nov). Proposal: an RLIMIT_AS / RSS
  watchdog in the study runner (not a change to shared infrastructure), with a test that a cap breach yields a
  recorded INCOMPLETE stage, not a silent kill.
* **Full-workload dress rehearsal** of all stages at the registered champion count, on design keys, under the same
  CPU and memory caps, before freeze; peak RSS and CPU per stage recorded in the PREREG.
* Full test suite run inside the guard with `set -o pipefail` on the frozen commit; freeze refuses on any failure.
* PREREG records the research-protocols commit it was designed under. **Dependency:** that repository has no
  approved `main` content yet; the freeze needs either an approved baseline or an explicit Founder waiver.
* Leakage audit: prices and availability independent of labels given observables (else "perception" would be label
  leakage); NULL control; mutation tests that a perception arm reading hidden fields is rejected.
* Independent cross-vendor GPT review of design, protocol, rehearsal and freeze (AM-0054 needed 7 rounds).

## 9. Anticipated failure modes

1. **Router-inside-the-brain**: L1 readouts become a hand-built router. Controls: E0 `B_HAND`, E1, readout sources
   restricted to existing node activations.
2. **Search-space asymmetry**: E2's larger space gets the same evaluations, so it may simply be under-searched →
   expect a bias against E2; reported, with RANDOM/BEST_OF_N over the same space.
3. **Architecture share small again** (prior from AM-0054). Accept PARAMETERS_SUFFICIENT as a valid answer.
4. **Generator exploitation**: evolved policies exploit synthetic artefacts → law randomisation, novel family,
   leakage audit.
5. **Ceiling compression**: strong routers near REF leave no room → report REF gap; if every router is within the
   MDE of REF on design keys, the task family is redesigned before freeze, not after.
6. **Controller-cost accounting** dominates differences → sensitivity at ctrl_cu ∈ {1, 2, 4} on design keys.
7. **Compute/OOM** → §8. 8. **Multiplicity** → Holm on the confirmatory family; everything else exploratory.
9. **Telos drift**: optimising cu instead of cognition → H2 is primary; H3 is a benchmark, not the goal.

## 10. Cost estimate (no paid inference)

CPU on the existing 4-core VPS under the existing guard. Extrapolated from AM-0054 measurements (search 5,858 CPU-s
for 96 arm-runs, EVO arms ≈1,500 CPU-s each; confirm 1,123 CPU-s), with ≈1.5× for the step-wise action interface:

| stage | arms × runs | CPU-h (estimate) |
|---|---|---|
| design probes (L0 feasibility, leakage, ctrl_cu sensitivity) | small | 1–2 |
| full dress rehearsal (design keys) | as registered | 5–7 |
| search (8 searched arms × 12 runs, 2 regimes share keys) | 96 | 4–6 |
| confirm + ablations | — | 0.5–1 |
| transfer + novel family | ~15 cells | 2–4 |
| **total** | | **≈ 13–20 CPU-h** (≈ 4–6 h wall per full pass at 4 cores) |

Engineering: research-layer adapter + routers C3/C4 + D8 fix + tests, est. 1,500–2,500 lines (no production code).
Reviews: ≈ 5–8 cross-vendor GPT rounds via the existing am-qa / openai-codex path. Real-model pilot (§7.3): not
included; would need separate approval and budget.

## 11. Stages and approvals

1. This design → independent critique (this round) → Founder decision.
2. If approved: design-key probes + D8 fix + adapter (implementation approval needed).
3. Rehearsal → PREREG → GPT review loop → freeze (needs research-protocols version or waiver) → registered run.
Nothing past step 1 happens without explicit approval.

## 12. Recommendation (Telos)

ACRA-2 advances AlphaMorph's Telos **only if H2 is the primary question**: whether the brain can *incorporate a
new kind of perception and evolve its own control architecture around it*. That is architectural self-improvement
of cognition, the same line as AM-0032/0041/0033. If the study is reduced to "brain beats routers on cu", it is a
cheaper-routing demonstration and weak evidence for Telos even when positive. A clean PARAMETERS_SUFFICIENT or
INFERIOR result is still valuable: it would say that economic perception belongs in a conventional controller around
the brain, not inside it.
