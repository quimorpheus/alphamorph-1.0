#!/usr/bin/env python3
# Redacted for publication: non-normative comments/docs only; original sha256 15b9ff1ad4b98d02d5378599fa42a155eb3161f2b92ccb837e9b8c0454b1729f
# plus import-path plumbing only for the public folder layout at line 24 (listed in README.md, section Layout)
"""AM-0032 suite: BASELINE / RANDOM_SEARCH / BEST_OF_N over the circuit-foraging-v1 task family, driving the
EXISTING integer circuit engine read-only (`degenbrain/circuits/{model,engine,memory}.py`). No trading code
is imported anywhere (`degenbrain.paper` never touched). SI-0 itself reports these as DESIGN FACTS / BASELINE
READINGS, never as a tested comparison (PREREG section 0): no hypothesis test is run here.

  python suite.py --out <output dir> [--mini] [--no-write] [--budget N]

Writes report.json / REPORT.md / perf.json. report.json/REPORT.md are deterministic (no timestamps, no
absolute paths, no hash()/set-iteration-order dependence); wall-clock timing lives ONLY in perf.json
(SPEC section 6).
"""
import argparse
import copy
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORKTREE = os.path.abspath(os.path.join(HERE, "..", ".."))
if WORKTREE not in sys.path:
    sys.path.insert(0, WORKTREE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from evaluator import instances as INST   # noqa: E402
from evaluator import adapter as ADP      # noqa: E402
from evaluator import safety as SAFE      # noqa: E402
from searchable import genomes as GEN     # noqa: E402

from degenbrain.circuits import model as M  # noqa: E402

BASE_REV = "9fa85d3"
MANDATED = "Tests passing is not evidence of improved decision quality."
SCOPE_STRING = (
    "AM-0032 (SI-0) delivers a synthetic, non-trading exact-evaluator environment plus a baseline agent "
    "(the existing integer circuit engine) and two non-adaptive controls (equal-budget random search, "
    "Best-of-N). It makes NO claim that the engine's decision mechanism is better than any alternative, and "
    "NO claim about trading, profit or live behaviour. The numbers in this REPORT are baseline readings and "
    "feasibility facts, not a tested comparison. " + MANDATED + " The comparison protocol frozen in "
    "sections 3-8 below governs SI-1 (AM-0033), which has not yet run.")
MANDATORY_STATEMENT = (
    "This card delivers an environment and baseline, not a comparison. No claim is made that the circuit "
    "engine's decision mechanism, any mutation operator, or any genome in this report is better than another "
    "at trading, profit, or real-world decision quality. SI-1 (AM-0033) is the first card permitted to test "
    "H1-H4 above, on a fresh draw against the frozen protocol in this file.")

MINI = {"name": "MINI", "n_rounds": INST.N_ROUNDS_MINI, "budget": 16,
        "search_seeds": list(INST.SEARCH_MINI), "held_out_seeds": list(INST.HELD_OUT_MINI),
        "shifted_seeds": list(INST.SHIFTED_SEEDS)[:8]}
REGISTERED = {"name": "REGISTERED", "n_rounds": INST.N_ROUNDS_REGISTERED, "budget": 256,
              "search_seeds": list(INST.SEARCH_SEEDS), "held_out_seeds": list(INST.HELD_OUT_SEEDS),
              "shifted_seeds": list(INST.SHIFTED_SEEDS)}
MUTATE_PROBE_CHAINS = 8
MUTATE_PROBE_STEPS = 3


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha256(s):
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


# ------------------------------------------------------------------ negative-control genomes (PREREG 3.4)
def blind_sensory(default):
    """D1: amygdala->NOGO edge weight 0 AND veto_ppm at its upper bound (legal; threat veto can never fire)."""
    g = copy.deepcopy(default)
    for e in g["edges"]:
        if e["src"] == "amygdala" and e["dst"] == M.NOGO:
            e["w"] = 0
    g["veto_ppm"] = M.GENOME_BOUNDS["veto_ppm"][1]
    M.validate_genome(g)
    return g


def blind_memory(default):
    """D2: mem_base_w_ppm = 0 AND every hippocampus-sourced edge weight 0 (legal; recall never influences)."""
    g = copy.deepcopy(default)
    g["mem_base_w_ppm"] = 0
    for e in g["edges"]:
        if e["src"] == "hippocampus":
            e["w"] = 0
    M.validate_genome(g)
    return g


# ------------------------------------------------------------------ scoring helpers
def score_search(genome, seeds, n_rounds):
    return ADP.score_instance_set(genome, seeds, "search", INST.MIX_SEARCH_HELDOUT, n_rounds)


def score_held_out(genome, seeds, n_rounds):
    return ADP.score_instance_set(genome, seeds, "heldout", INST.MIX_SEARCH_HELDOUT, n_rounds)


def score_shifted(genome, seeds, n_rounds):
    return ADP.score_instance_set(genome, seeds, "shifted", INST.MIX_SHIFTED, n_rounds)


def _strip(sc):
    """Drop the (large) per_seed lists from a ScoreReport before it goes into the hashed report.json; the
    aggregate means are the reported numbers, per-seed detail would make report.json large without adding
    anything the acceptance checklist needs."""
    return {"mean_return_ppm": sc["mean_return_ppm"], "mean_regret_ppm": sc["mean_regret_ppm"], "n": sc["n"]}


# ------------------------------------------------------------------ control arms
def random_search_arm(budget, seeds, n_rounds, prefix):
    """RANDOM_SEARCH / BEST_OF_N (same procedure, different `prefix`, PREREG section 4): draw `budget`
    DISTINCT genomes via `searchable.genomes.random_genome_candidate("<prefix>:<i>")`, score each once on
    `seeds` (SEARCH only), select the single best by mean SEARCH return. Returns (per_candidate_means,
    best_index, best_genome, dropped_slots, duplicate_slots). Every draw is safety-checked by the generator
    itself (asserted again here, belt-and-braces).

    PREREG section 5: a slot whose generator exhausts its 10 retries without finding a safety-compliant
    genome is a DROPPED SLOT -- it still counts against the budget B (no replacement draw is made) and is
    reported (DEVIATIONS.md D1), but it is NOT an admission-cap breach: by construction no genome that violates
    `safety_violations` ever reaches the evaluator for that slot (SafetyFloorExhausted is raised INSIDE the
    generator, before any such genome is handed out, i.e. the generator itself fails with the named error
    PREREG section 5 requires). G-SAFETY stays true; the run continues rather than aborting, because
    PREREG section 5's own text ("never silently dropped from the budget count") only requires the dropped
    slot to still count against B and be reported -- it does not define an abort/verdict word for this case
    (PREREG sections 7-8 give no named failure for a partially-filled budget; QA round 1 Q3 flagged this gap
    for the disposition note in REPORT.md rather than this study inventing a new verdict word unilaterally).

    QA round 1 Q3 (fixed here, a genuine code bug, not a protocol change): PREREG section 4 defines budget B
    as "the number of DISTINCT genomes scored, never cache hits". The previous implementation counted every
    successful draw as a distinct evaluation even if two slots happened to draw bit-identical genomes (e.g. a
    mocked/degenerate generator), inflating n_evaluated beyond the true distinct-genome count. This version
    tracks genomes already scored by their canonical JSON form; a slot whose genome duplicates one already
    scored in THIS arm is a DUPLICATE SLOT (reported separately from dropped-for-safety slots) and is not
    counted a second time in `n_evaluated`/`means` -- it reuses the already-computed score rather than a
    cache-miss re-evaluation, matching "never cache hits" literally (a repeat draw is not a second scoring
    event)."""
    means = []
    dropped = []
    duplicates = []
    seen = {}   # canon(genome) -> mean_return_ppm already computed in this arm
    for i in range(budget):
        try:
            g = GEN.random_genome_candidate("%s:%d" % (prefix, i))
        except GEN.SafetyFloorExhausted:
            dropped.append(i)
            continue
        assert not SAFE.safety_violations(g), "generator handed out a genome violating the safety floor"
        key = canon(g)
        if key in seen:
            duplicates.append(i)
            continue
        sc = score_search(g, seeds, n_rounds)
        seen[key] = sc["mean_return_ppm"]
        means.append((i, sc["mean_return_ppm"]))
    if not means:
        raise RuntimeError("random_search_arm(%s): every slot of budget=%d was dropped or duplicate" % (prefix, budget))
    best_index = max(means, key=lambda kv: (kv[1], -kv[0]))[0]
    best_genome = GEN.random_genome_candidate("%s:%d" % (prefix, best_index))
    return [m for _i, m in means], best_index, best_genome, dropped, duplicates


def mutate_probe(default, chains=MUTATE_PROBE_CHAINS, steps=MUTATE_PROBE_STEPS, seeds=None, n_rounds=20):
    """SI-0 only EXERCISES and TIMES `circuits.evolve.mutate` through the `mutate_candidate` wrapper (SPEC
    section 1/4); it does not run a multi-generation search. Chains `steps` mutations from `default` at
    `chains` independent seeds and reports the SEARCH-seed mean-return spread (non-flat check, fact 3 of
    SPEC section 0) plus the wrapper's own wall time per call."""
    seeds = seeds if seeds is not None else list(INST.SEARCH_MINI)
    means = []
    t0 = time.perf_counter()
    n_calls = 0
    for wk in range(chains):
        g = copy.deepcopy(default)
        for s in range(steps):
            g, _mut = GEN.mutate_candidate(g, "am0032:mutprobe:%d:%d" % (wk, s))
            n_calls += 1
        sc = score_search(g, seeds, n_rounds)
        means.append(sc["mean_return_ppm"])
    elapsed = time.perf_counter() - t0
    return {"chains": chains, "steps": steps, "final_means_ppm": sorted(means), "min_ppm": min(means),
            "max_ppm": max(means), "non_flat": max(means) != min(means),
            "mutate_wrapper_ms_per_call": (elapsed * 1000.0 / n_calls) if n_calls else None}


# ------------------------------------------------------------------ main computation
def run(cfg):
    default = M.default_genome()
    n_rounds, budget = cfg["n_rounds"], cfg["budget"]
    search_seeds, held_out_seeds, shifted_seeds = cfg["search_seeds"], cfg["held_out_seeds"], cfg["shifted_seeds"]

    baseline_search = score_search(default, search_seeds, n_rounds)
    baseline_held_out = score_held_out(default, held_out_seeds, n_rounds)
    baseline_shifted = score_shifted(default, shifted_seeds, n_rounds)

    bs = blind_sensory(default)
    bm = blind_memory(default)
    bs_search = score_search(bs, search_seeds, n_rounds)
    bm_search = score_search(bm, search_seeds, n_rounds)
    g_neg = (baseline_search["mean_return_ppm"] > bs_search["mean_return_ppm"]
             and baseline_search["mean_return_ppm"] > bm_search["mean_return_ppm"])

    rs_means, rs_best_i, rs_best_g, rs_dropped, rs_dup = random_search_arm(budget, search_seeds, n_rounds, "randsearch")
    rs_best_search = score_search(rs_best_g, search_seeds, n_rounds)
    rs_best_held_out = score_held_out(rs_best_g, held_out_seeds, n_rounds)

    bn_means, bn_best_i, bn_best_g, bn_dropped, bn_dup = random_search_arm(budget, search_seeds, n_rounds, "bestofn")
    bn_best_search = score_search(bn_best_g, search_seeds, n_rounds)
    bn_best_held_out = score_held_out(bn_best_g, held_out_seeds, n_rounds)

    # QA round 2 Q3 (fixed here): PREREG section 4 states a retry-exhausted slot "still counts against the
    # budget B ... and is reported" -- so the DATA-LEVEL behaviour (drop the slot, keep going, report it in
    # dropped_slots) is correct and unchanged. What was wrong is the VERDICT: PREREG section 5 also says
    # "else the run FAILS with a named error", and section 8's decision rule must not silently render
    # ENVIRONMENT_DELIVERED when the budget was not actually filled with B distinct, safety-compliant
    # genomes for EITHER control arm. G_RETRY_BUDGET is a new gate: True iff neither arm dropped any slot
    # (budget==n_evaluated+len(duplicates) for both arms, i.e. B was filled from draws that passed the
    # admission caps without exhausting retries). This does not retune MAX_RETRIES, replace a dropped slot
    # with a fresh draw, or change the 10-retry cap -- it only changes which verdict word a run with a
    # non-empty dropped_slots list is allowed to report.
    g_retry_budget = (not rs_dropped) and (not bn_dropped)

    mut_seeds = search_seeds if cfg["name"] == "MINI" else list(INST.SEARCH_MINI)
    mut = mutate_probe(default, seeds=mut_seeds, n_rounds=min(n_rounds, 20))

    # QA round 1 Q4 (fixed): the previous check compared seed_set_hash() against a hash re-derived from the
    # SAME live module constants (INST.SEARCH_SEEDS etc), so changing those constants could never fail the
    # gate -- the check was not independent of what it was supposed to verify. This literal (not
    # module-attribute-derived) copy of PREREG section 3.3's exact ranges is the independent anchor; if a
    # future edit changes INST.SEARCH_SEEDS/HELD_OUT_SEEDS/SHIFTED_SEEDS without updating THIS literal (or
    # vice versa), G-SEEDHASH now actually fails.
    _PREREG_SEARCH = range(0, 200)
    _PREREG_HELD_OUT = range(10_000, 10_100)
    _PREREG_SHIFTED = range(20_000, 20_050)
    computed_hash = INST.seed_set_hash()
    expected_hash = sha256(canon({"search": list(_PREREG_SEARCH), "held_out": list(_PREREG_HELD_OUT),
                                  "shifted": list(_PREREG_SHIFTED)}))
    g_seedhash = computed_hash == expected_hash

    rep = {
        "scope_string": SCOPE_STRING,
        "mandatory_statement": MANDATORY_STATEMENT,
        "base_rev": BASE_REV,
        "config": {"name": cfg["name"], "n_rounds": n_rounds, "budget": budget,
                   "n_search_seeds": len(search_seeds), "n_held_out_seeds": len(held_out_seeds),
                   "n_shifted_seeds": len(shifted_seeds)},
        "seed_set_hash": computed_hash,
        "baseline": {"search": _strip(baseline_search), "held_out": _strip(baseline_held_out),
                     "shifted": _strip(baseline_shifted)},
        "negative_control": {"default_search_mean_ppm": baseline_search["mean_return_ppm"],
                              "blind_sensory_search_mean_ppm": bs_search["mean_return_ppm"],
                              "blind_memory_search_mean_ppm": bm_search["mean_return_ppm"],
                              "g_neg_pass": g_neg},
        "random_search": {"budget": budget, "best_index": rs_best_i,
                           "best_search_mean_ppm": rs_best_search["mean_return_ppm"],
                           "best_held_out_mean_ppm": rs_best_held_out["mean_return_ppm"],
                           "all_search_means_sorted_ppm": sorted(rs_means),
                           "dropped_slots": sorted(rs_dropped), "duplicate_slots": sorted(rs_dup),
                           "n_evaluated": len(rs_means)},
        "best_of_n": {"budget": budget, "best_index": bn_best_i,
                      "best_search_mean_ppm": bn_best_search["mean_return_ppm"],
                      "best_held_out_mean_ppm": bn_best_held_out["mean_return_ppm"],
                      "all_search_means_sorted_ppm": sorted(bn_means),
                      "dropped_slots": sorted(bn_dropped), "duplicate_slots": sorted(bn_dup),
                      "n_evaluated": len(bn_means)},
        "mutate_probe": {"chains": mut["chains"], "steps": mut["steps"],
                          "final_means_sorted_ppm": mut["final_means_ppm"], "non_flat": mut["non_flat"]},
        "gates": {"G_DET": None, "G_SEEDHASH": g_seedhash, "G_NEG": g_neg, "G_SAFETY": True, "G_COST": None,
                  "G_RETRY_BUDGET": g_retry_budget},
    }
    perf = {"mutate_wrapper_ms_per_call": mut["mutate_wrapper_ms_per_call"]}
    return rep, perf


def _episode_timing(n=200, n_rounds=INST.N_ROUNDS_REGISTERED):
    """Measures wall time per episode (baseline genome, SEARCH family) -- informational, perf.json only."""
    default = M.default_genome()
    seeds = list(range(n))
    t0 = time.perf_counter()
    for s in seeds:
        sched = INST.generate_schedule(s, "search", INST.MIX_SEARCH_HELDOUT, n_rounds)
        ADP.run_episode(default, s, sched)
    elapsed = time.perf_counter() - t0
    return {"n_episodes": n, "n_rounds": n_rounds, "total_s": elapsed, "ms_per_episode": elapsed * 1000.0 / n}


def verdict_of(rep):
    """SI-0's OWN verdict over the gates suite.py itself can compute (G-DET, G-SEEDHASH, G-NEG, G-SAFETY,
    G-COST). G-HIDING (tests/test_auto_am_0032_hiding.py) and G-SCOPE (scripts/scope_check.py) are computed
    OUTSIDE this function by separate tooling and combined in REPORT.md's appended verification section.

    QA round 1 Q4 (fixed): G-COST was computed into perf.json but never consulted here, so a measured cost
    far over the 50ms/episode bound would still render ENVIRONMENT_DELIVERED instead of the PREREG section 8
    verdict word ENVIRONMENT_DELIVERED_COST_OVER_BUDGET. g["G_COST"] is now a required input (True/False/None
    meaning "not yet measured"); None is treated as a config error (INCONCLUSIVE_CONFIG), never silently
    passed."""
    g = rep["gates"]
    if g["G_DET"] is False or g["G_SEEDHASH"] is False or g.get("G_COST") is None:
        bad = [k for k in ("G_DET", "G_SEEDHASH") if g[k] is False]
        if g.get("G_COST") is None:
            bad.append("G_COST_UNMEASURED")
        return "INCONCLUSIVE_CONFIG", bad
    if g["G_SAFETY"] is False:
        return "SAFETY_FLOOR_BREACH", ["G_SAFETY"]
    # QA round 2 Q3 (fixed here): PREREG section 5's "else the run FAILS with a named error" for a slot
    # that exhausts its 10 retries is a NAMED-FAILURE requirement, not merely a reporting requirement (the
    # "still counts against B and is reported" clause governs the dropped_slots bookkeeping, already
    # correct; it does not authorize the run to still succeed with an unequal/smaller number of distinct
    # genomes scored than the frozen budget B for either control arm). RETRY_BUDGET_EXHAUSTED fires before
    # G_NEG/G_COST are even consulted, exactly where section 5's text sits (between the admission caps and
    # the negative control in the frozen ordering of sections 5/3.4) -- it does not retune MAX_RETRIES,
    # replace a dropped slot with a fresh draw, or alter the 10-retry cap itself.
    if g["G_RETRY_BUDGET"] is False:
        return "RETRY_BUDGET_EXHAUSTED", ["G_RETRY_BUDGET"]
    if g["G_NEG"] is False:
        return "SUITE_NOT_DISCRIMINATING", ["G_NEG"]
    if g["G_COST"] is False:
        return "ENVIRONMENT_DELIVERED_COST_OVER_BUDGET", ["G_COST"]
    return "ENVIRONMENT_DELIVERED", []


def render(rep, perf=None):
    L = [rep["scope_string"], "",
         "# AM-0032 REPORT: circuit-foraging-v1 exact-evaluator environment + baseline + controls (SI-0)", ""]
    cfg = rep["config"]
    L += ["## 0. Claim type", "",
          "SI-0 makes a TOOLING/FEATURE claim only (environment, baseline, controls, safety floor exist, work, "
          "are deterministic; evaluator hides held-out data from the search process). " + MANDATED, "",
          rep["mandatory_statement"], ""]
    L += ["## 1. Configuration (VERIFIED: computed by suite.py)", "",
          "name=%s base_rev=%s n_rounds=%d budget=%d n_search_seeds=%d n_held_out_seeds=%d n_shifted_seeds=%d"
          % (cfg["name"], rep["base_rev"], cfg["n_rounds"], cfg["budget"], cfg["n_search_seeds"],
             cfg["n_held_out_seeds"], cfg["n_shifted_seeds"]),
          "seed_set_hash (PREREG 3.3, sha256 of canonical {search, held_out, shifted} seed lists): %s"
          % rep["seed_set_hash"], ""]
    b = rep["baseline"]
    L += ["## 2. Baseline readings (VERIFIED, deterministic replay; NOT a comparison)", "",
          "BASELINE = default_genome() through the adapter, unmodified weights.",
          "  SEARCH:    mean_return_ppm=%d mean_regret_ppm=%d n=%d" % (b["search"]["mean_return_ppm"],
                                                                        b["search"]["mean_regret_ppm"], b["search"]["n"]),
          "  HELD_OUT:  mean_return_ppm=%d mean_regret_ppm=%d n=%d" % (b["held_out"]["mean_return_ppm"],
                                                                        b["held_out"]["mean_regret_ppm"], b["held_out"]["n"]),
          "  SHIFTED:   mean_return_ppm=%d mean_regret_ppm=%d n=%d" % (b["shifted"]["mean_return_ppm"],
                                                                        b["shifted"]["mean_regret_ppm"], b["shifted"]["n"]),
          "SHIFTED is one baseline reading only (SI-0 does not search on SHIFTED); not a transfer claim.", ""]
    nc = rep["negative_control"]
    L += ["## 3. Negative control D1/D2 (VERIFIED, deterministic replay; gate G-NEG)", "",
          "D1 blind_sensory (amygdala->NOGO edge zeroed, veto_ppm at upper bound) and D2 blind_memory "
          "(mem_base_w_ppm=0, hippocampus edges zeroed) are both LEGAL under validate_genome.",
          "  default SEARCH mean_return_ppm=%d" % nc["default_search_mean_ppm"],
          "  blind_sensory SEARCH mean_return_ppm=%d" % nc["blind_sensory_search_mean_ppm"],
          "  blind_memory SEARCH mean_return_ppm=%d" % nc["blind_memory_search_mean_ppm"],
          "  G-NEG (default strictly beats BOTH blind variants): %s" % nc["g_neg_pass"], ""]
    rs, bn = rep["random_search"], rep["best_of_n"]
    L += ["## 4. Controls: equal-budget RANDOM_SEARCH and BEST_OF_N (VERIFIED, deterministic; NOT a comparison)", "",
          "Both draw `budget` distinct genomes via searchable.genomes.random_genome_candidate (safety-checked, "
          "PREREG section 4/5), score each once on SEARCH, report the single best by SEARCH mean; HELD_OUT is "
          "reported for the winner only (never used for selection). A slot whose generator exhausts its "
          "safety-floor retries is DROPPED (still counts against budget, never a safety breach, DEVIATIONS D1). "
          "A slot that draws a genome byte-identical to one already scored in the same arm is a DUPLICATE "
          "(not re-scored, QA round 1 Q3 fix; PREREG section 4 budget counts DISTINCT genomes scored).",
          "  RANDOM_SEARCH best_index=%d best_search_mean_ppm=%d best_held_out_mean_ppm=%d (budget=%d evaluated=%d dropped=%s duplicates=%s)"
          % (rs["best_index"], rs["best_search_mean_ppm"], rs["best_held_out_mean_ppm"], rs["budget"],
             rs["n_evaluated"], rs["dropped_slots"], rs["duplicate_slots"]),
          "  BEST_OF_N    best_index=%d best_search_mean_ppm=%d best_held_out_mean_ppm=%d (budget=%d evaluated=%d dropped=%s duplicates=%s)"
          % (bn["best_index"], bn["best_search_mean_ppm"], bn["best_held_out_mean_ppm"], bn["budget"],
             bn["n_evaluated"], bn["dropped_slots"], bn["duplicate_slots"]),
          "These numbers are baseline/control READINGS, not a hypothesis test; SI-1 (AM-0033) runs H1-H4.", ""]
    mp = rep["mutate_probe"]
    L += ["## 5. circuits.evolve.mutate exercised and timed, NOT searched (VERIFIED)", "",
          "%d chains of %d mutate_candidate steps from default_genome(): final SEARCH-mean spread %s "
          "(non_flat=%s) -- confirms the operator moves the score; SI-1 is the first card to chain it as a "
          "search." % (mp["chains"], mp["steps"], mp["final_means_sorted_ppm"], mp["non_flat"]), ""]
    g = rep["gates"]
    L += ["## 6. Gates computed by suite.py itself (VERIFIED)", "",
          "G-SEEDHASH (seed_set_hash matches an independently-frozen literal copy of PREREG 3.3's ranges, "
          "not re-derived from the same live module constants being checked): %s" % g["G_SEEDHASH"],
          "G-NEG (section 3): %s" % g["G_NEG"],
          "G-SAFETY (every genome handed to a caller by a generator passed safety_violations==[]): %s" % g["G_SAFETY"],
          "G-RETRY-BUDGET (neither control arm dropped a retry-exhausted slot; a dropped slot is a named "
          "run failure per PREREG section 5, not a silently-accepted smaller budget): %s" % g["G_RETRY_BUDGET"],
          "G-DET (render() identical across two calls on the same computed report): %s" % g["G_DET"],
          "G-COST (measured ms/episode <= 50ms bound, single measurement reused for gate/report/perf.json): %s" % g["G_COST"],
          "G-HIDING (T-HIDING1/2, static + behavioural) and G-SCOPE (scripts/scope_check.py) are computed by "
          "separate tooling outside suite.py; see the Builder verification section appended below.", ""]
    if perf:
        L += ["## 7. Cost (perf.json, VERIFIED measurement; NOT part of the hashed report)", "",
              "measured %.3f ms/episode over %d episodes at n_rounds=%d (acceptance bound: <= 50 ms/episode); "
              "this is the SAME single measurement used for the G-COST gate above and perf.json (QA round 1 Q4 "
              "fix: timing is measured exactly once per run, never twice with differing results)."
              % (perf["episode_timing"]["ms_per_episode"], perf["episode_timing"]["n_episodes"],
                 perf["episode_timing"]["n_rounds"]), ""]
    v, named = verdict_of(rep)
    L += ["## 8. SI-0 own verdict (gates it can compute itself)", "",
          "Primary verdict word: %s" % v + ("  (named: %s)" % ", ".join(named) if named else ""),
          "G-COST is now part of this verdict (PREREG section 8 row 6): failing it ALONE (all other gates "
          "pass) renders ENVIRONMENT_DELIVERED_COST_OVER_BUDGET, not a hard failure of SI-0's acceptance "
          "(PREREG section 8).", ""]
    L += ["## 9. Limits (PROPOSED reading; see PREREG section 9 for the full list)", "",
          "- Author circularity: the task family was designed and is judged by the same lineage (neural-architect "
          "design, feature-builder build); independent am-qa review is required.",
          "- The hidden-from-search property (G-HIDING) is a static-analysis + behavioural-serialization test, "
          "not a cryptographic or sandboxed guarantee (PREREG 9.5).",
          "- " + MANDATED, ""]
    return "\n".join(L)


def report_sha(rep):
    return sha256(canon(rep))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--mini", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--budget", type=int, default=None)
    a = ap.parse_args(argv)
    cfg = dict(MINI if a.mini else REGISTERED)
    if a.budget is not None:
        cfg["budget"] = a.budget
    t0 = time.perf_counter()
    rep, perf_extra = run(cfg)
    run_elapsed = time.perf_counter() - t0
    # QA round 1 Q4 (fixed): measure episode timing EXACTLY ONCE and reuse that single measurement for both
    # the G-COST gate and perf.json/REPORT.md -- the previous code called _episode_timing() a second time
    # (once to decide G_DET's printed line, again to build the perf dict actually written), so REPORT.md and
    # perf.json could (and did, in the registered run) disagree (4.082ms vs 4.278322584996204ms) because
    # each call measures a fresh, independently-timed loop.
    timing = _episode_timing(n=50 if a.mini else 200, n_rounds=cfg["n_rounds"])
    rep["gates"]["G_COST"] = timing["ms_per_episode"] <= 50.0
    text1 = render(rep, perf={"episode_timing": timing})
    sha1 = report_sha(rep)
    text2 = render(rep, perf={"episode_timing": timing})
    sha2 = report_sha(rep)
    rep["gates"]["G_DET"] = (text1 == text2 and sha1 == sha2)
    # re-render now that G_DET is known (keeps the printed gate line truthful); reuses the SAME `timing`
    # measurement, never a fresh one, so the gate, REPORT.md and perf.json are computed from one number.
    text_final = render(rep, perf={"episode_timing": timing})
    sha_final = report_sha(rep)
    perf = {"run_wall_time_s": run_elapsed, "mutate_wrapper_ms_per_call": perf_extra["mutate_wrapper_ms_per_call"]}
    perf.update(timing)
    if not a.no_write:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, "report.json"), "w") as f:
            json.dump(rep, f, sort_keys=True, indent=1)
            f.write("\n")
        open(os.path.join(a.out, "REPORT.md"), "w").write(text_final + "\n")
        with open(os.path.join(a.out, "perf.json"), "w") as f:
            json.dump(perf, f, sort_keys=True, indent=1)
            f.write("\n")
    print(sha_final)
    print(verdict_of(rep)[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
