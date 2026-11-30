# AM-0054 capability inventory: what already exists for adaptive cognitive resource allocation

Read-only inspection, 28 Nov 2026. Production engine = `degenbrain/` at feedfix-rc1 `9fa85d3` (byte-identical in
AM-0041's base `8194454`, which this branch builds on). Labels: EXISTS (cited code), PARTIAL, ABSENT.

| Required capability | Status | Where (file:line @9fa85d3) | What it does / what is missing |
|---|---|---|---|
| Attention allocation | EXISTS | `circuits/engine.py:135-153` (`salience`, `route`), `:292-298` | Thalamic salience per channel, top-k routing; attention_ppm = mean salience of routed channels. Genome genes `top_k`, edge weights. |
| Selective escalation to inference | EXISTS | `engine.py:305-312` | Votes absent: request inference iff attention >= `attn_request_ppm`, threat < `veto_ppm`, no risk veto; else decide on sensory evidence (`sensory_proposal`, `:203-221`, gene `sens_enter_ppm`). `req_floor_ppm` abstains on low attention. Decided BEFORE and independently of memory (hippocampus read at `:313-315`). |
| Specialist consultation / selection | EXISTS | `circuits/model.py:14,98-101,132-135`; `engine.py:245-262` | 3 specialists; `alloc` weights; alloc < MIN_ALLOC_PPM (50,000) = not consulted and not paid; risk must stay consulted. Static per genome: no per-task choice, no cascade. |
| Online specialist reliability | EXISTS (research layer) | AM-0041 `cf2/agent.py:60-119` (`trust` module) | Re-weights allocation by own realised agreement; can drop a specialist below 50,000 (stops paying). |
| Memory retrieval | EXISTS | `circuits/memory.py:52-126`; `engine.py:186-200` | Own-first episodic kNN, `mem_k`, `mem_base_w_ppm`; AM-0041 modules `mem_window`, `surprise_reset` (stale-memory handling). |
| Decision under uncertainty | EXISTS | `engine.py:313-385` | Settle dynamics, ACC conflict, absolute vetoes, go/no-go margin. |
| Cost-aware fitness | EXISTS (two forms, neither inside the circuit's decision) | `circuits/evolve.py:24,335-339,438-439`; `evolution_ai.py:38,519-535` | Circuit evolution: `cost_budget_micro` = HARD promotion gate on inference cost per decision (150 micro) + abstention-pathology gate (`max_abstain_ppm`). Ensemble-policy evolution: LINEAR value-per-cost fitness `score − cost_penalty_ppm_per_micro × cost_per_decision`. |
| Inference cost accounting + reservations | EXISTS (outside the circuit) | `inference.py:46,438-469,543-555`; `llm_sched.py:107-111`; `evolution_ai.py:554-563` | Every call reserves a worst case before it runs (`est + max(10, est // 4)`, bounded by the cap, 150 when no estimate) against per-call, daily, total and concurrency limits; billed vs reserved recorded; cost anomaly halts. |
| Budget guards | EXISTS (outside the circuit) | `circuits/llm_sched.py:7-20,248-265,300-330`; `inference.py:543`; `ops.py:251` | Per-request micro-budget + daily circuit sub-budget carved out of the adapter cap; `budget_skipped` status; alerts. The circuit never sees prices or remaining budget. |
| Price / availability observation by the brain | ABSENT | (none) | No genome gene or engine input reads prices, remaining budget or provider health. `provider_health.py` exists for routes, not for the circuit. |
| Memory-gated escalation | ABSENT | `engine.py:305-312` vs `:313` | The request decision cannot condition on memory confidence. |
| Sequential cascade (cheap first, escalate if unsure) | ABSENT in the circuit | `engine.py:245` | One static consulted set per genome; `llm_sched` fans out the whole set. |
| Evolution / search machinery | EXISTS | `circuits/evolve.py:57-168` (mutate, 9 kinds incl. one-edge topology); AM-0041 `cf2/search.py` (EVO_ARCH, EVO_FIXED, RANDOM, BEST_OF_N, equal budget, lineage) | Reused unchanged by import. |
| Safety admission | EXISTS (research layer) | AM-0032 `evaluator/safety.py` caps + AM-0041 `cf2/safety.py` battery | Reused unchanged; post-history battery added as a reported gate (AM-0041 GPT review finding 6). |
| Commit-reveal held-out sets, paired bootstrap, Holm | EXISTS | AM-0041 `cf2/sealed.py`, `cf2/stats.py` | Pattern reused; NEW seal dir `audit/si-v4-seal` (si-v2/si-v3 never read). |

Consequence for the design (not a module proposal): every resource-allocation knob the evolving brain needs for
the base scenarios already exists as a genome gene or module. The study therefore tests the EXISTING architecture
first. The three ABSENT capabilities are not built; they are quantified by pre-declared limitation tests
(PREREG 7, L_MEM / L_PRICE / L_CASCADE) using law-aware references with and without the capability, and a new
module may only be proposed (in a separate, later study) if a test passes the pre-declared rule.

## Budget awareness: what exists, what the AM-0054 decision architecture lacks (clarification, 28 Nov rev4)
"The engine lacks budget or price awareness" was too coarse. AlphaMorph HAS cost accounting, reservations, spending
guards and cost-aware fitness. All of them sit in the SYSTEM AROUND the circuit (adapter, scheduler, promotion /
selection). The evolving decision circuit's per-decision computation `engine.evaluate()` takes none of them as input.
Precisely, at 9fa85d3:

| Capability | In production | In the circuit's per-decision path (`engine.evaluate`, what E evolves) | In AM-0054 |
|---|---|---|---|
| Cost accounting / reservation / hard caps | YES (`inference.py:438-469`, `llm_sched.py:300-330`) | no (enforced outside) | abstracted by `cb1/env.Gateway` as an affordability / accounting rule (a call is attempted only if its full quote fits the remaining budget, refused otherwise, every charge recorded); it does NOT model DB reservation / settlement, the worst-case padding or daily caps; immutable, outside every genome |
| Cost-aware selection | YES (`evolve.py:438` hard gate; `evolution_ai.py:533-535` linear penalty) | no (acts at selection, not per decision) | fitness = net verified value under a HARD budget; cost enters through budget exhaustion (missed opportunities), not as a penalty term, because a penalty rewards mere saving; search cost reported separately |
| Per-decision price input | no | **missing**: request rule at `engine.py:305-312` uses attention, threat and veto only | engine still price-blind (faithful); routers/references see quotes |
| Remaining-budget / pacing input | partial: `llm_sched` refuses, `budget_skipped` | **missing**: a refusal reaches the circuit only as "votes missing"; it cannot anticipate scarcity | same: refused purchases leave the engine with partial or no votes |
| Specialist availability / health input | `provider_health.py` (routes) | **missing** | outage shift S_OUTAGE tests the consequence |
| Per-task choice of which specialists to buy / cheap-first cascade | `llm_sched` fans out the whole set | **missing**: consulted set is static per genome (`alloc`); the request is all-or-nothing | the routers have a cascade; RefStatic measures its value |
| Memory-gated escalation | — | **missing** (request decided before memory is read) | RefEscalateBlindToMemory measures its value |
| Cost levers the circuit DOES have | — | attention threshold `attn_request_ppm`, `req_floor_ppm`, static `alloc` (do not pay low-alloc specialists), AM-0041 `trust` (stops paying unreliable ones), sensory-only decisions (no specialist-inference cost; in AM-0054 controller and memory are still charged) | these are exactly what E may evolve |
Nothing in this list is re-implemented as a brain mechanism. The Gateway exists only because the real
adapter / scheduler bill real money through a DB-backed adapter; it is the offline, simulated-price environment, not a
new decision component. Whether the missing inputs matter is a pre-declared, falsifiable question (PREREG 7 L-tests);
no module is built in AM-0054.
