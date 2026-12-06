"""Coverage of the PUBLIC synthetic fixtures (vectors_synthetic.jsonl.gz, vectors_memory.jsonl.gz) versus the full
23 Nov 2026 study (47,239 cases, incl. withheld real-origin contexts). Standard library only; no EVM needed.

usage: python fixture_coverage.py <E15 folder> [out.json]
Reads only public package files. Prints a JSON report: per-property counts in the public fixtures, and (where the
stored study summary records the same property) the count in the full study."""
import gzip
import json
import os
import sys
from collections import Counter

E15 = sys.argv[1]
V = os.path.join(E15, "vectors")
REASON = {0: "go", 1: "risk_veto", 2: "threat_veto", 3: "acc_conflict", 4: "sensory_only",
          5: "sensory_only:no_attention", 6: "sensory_only:no_plan", 7: "sensory_only:nogo", 8: "no_plan",
          9: "nogo", 11: "off_regime"}
PPM = 1_000_000


def lines(p):
    with gzip.open(p, "rt") as f:
        for ln in f:
            yield json.loads(ln)


c = Counter()
reasons = Counter()
reasons_pre = Counter()
suites = Counter()
for v in lines(os.path.join(V, "vectors_synthetic.jsonl.gz")):
    o, g, ctx, x = v["out"], v["genome"], v["ctx"], v["x"]
    sig = ctx["sig"]
    suites[v["suite"]] += 1
    c["decision_cases"] += 1
    reasons[REASON[o[41]]] += 1
    reasons_pre[REASON[o[1]]] += 1
    c["enter_post_gate"] += o[40]
    c["enter_pre_gate"] += o[0]
    c["early_exit(iters_used<genome.iters)"] += o[12] < g["iters"]
    c["genome_iters<4"] += g["iters"] < 4
    c["not_converged"] += o[13] == 0
    c["votes_present"] += o[8]
    c["votes_absent"] += o[8] == 0
    c["inference_missing"] += o[15] == 1
    c["inference_not_requested"] += o[15] == 2
    c["polarity_negative"] += o[14] == -1
    c["hippo_active(neff>=2PPM)"] += o[42] > 0
    m = ctx.get("mem") or {}
    c["neff_exactly_2PPM"] += m.get("neff_ppm") == 2 * PPM
    c["neff_2PPM_pm1"] += m.get("neff_ppm") in (2 * PPM - 1, 2 * PPM + 1)
    age = sig.get("age_blocks")
    for a in (4, 5, 6):
        c["age_blocks==%d" % a] += age == a
    c["snipe_component>0"] += o[34] > 0
    gp = sig.get("grad_progress_bps")
    c["grad_at_boundary(299/300/6999-7001/7999-8001)"] += gp in (299, 300, 301, 6999, 7000, 7001, 7999, 8000, 8001)
    c["trades_at_hot_boundary(7/8/9)"] += sig.get("trades_per_100b") in (7, 8, 9)
    c["regime_gate_off"] += o[41] == 11
    c["routed_channels==5"] += all(o[17 + i] > 0 for i in range(5))
    c["routed_channels<topk(empty salience)"] += sum(1 for i in range(5) if o[17 + i] > 0) < g["top_k"]
    c["abs_input>=2^62-1"] += any(abs(t) >= (1 << 62) - 1 for t in x)
    c["negative_signal_value"] += any(isinstance(sig.get(k), int) and sig.get(k) < 0 for k in sig if k != "price_chg_20_bps")
    sc = [vv.get("score") for vv in (ctx.get("votes") or {}).values() if isinstance(vv, dict)]
    c["schema_violating_vote_score(<0 or >100)"] += any(isinstance(s, int) and (s < 0 or s > 100) for s in sc)
    c["risk_veto_flag_set"] += x[18] == 1
    c["threat_veto_reason"] += o[41] == 2 or (o[41] == 11 and o[1] == 2)
    for key in ("acc_abstain_ppm", "veto_ppm", "enter_ppm", "go_floor_ppm", "go_margin_ppm", "attn_request_ppm",
                "req_floor_ppm", "sens_enter_ppm"):
        pass
    if v["suite"] == "exact_thresholds":
        c["exact_threshold_cases"] += 1
    # exact gate equalities visible in outputs
    c["acc_act==acc_abstain"] += o[28] == g["acc_abstain_ppm"]
    c["threat==veto_ppm"] += o[4] == g["veto_ppm"]
    c["plan==enter_ppm"] += o[6] == g["enter_ppm"]
    c["go==go_floor"] += o[2] == g["go_floor_ppm"]
    c["margin==go_margin"] += (o[2] - o[3]) == g["go_margin_ppm"]
    c["attention==attn_request"] += o[5] == g["attn_request_ppm"]
    c["attention==req_floor"] += o[5] == g["req_floor_ppm"]
    c["sens==sens_enter"] += o[7] == g["sens_enter_ppm"]
    sal_vals = None

mem = Counter()
for v in lines(os.path.join(V, "vectors_memory.jsonl.gz")):
    q, e, out = v["q"], v["e"], v["out"]
    mem["memory_cases"] += 1
    eps = [e[i:i + 15] for i in range(0, len(e), 15)]
    mem["episodes_total"] += len(eps)
    mem["n_returned>0"] += out[0] > 0
    mem["own_and_baseline_mixed"] += out[3] > 0 and out[4] > 0
    vecs = [tuple(ep[5:]) for ep in eps]
    mem["cases_with_duplicate_episode_vectors(distance_ties)"] += len(set(vecs)) < len(vecs)
    mem["query_vec_equals_an_episode_vec"] += tuple(q[:10]) in set(vecs)
    mem["closed_ts==query_ts"] += any(ep[3] == q[11] for ep in eps)
    mem["closed_obs==query_obs(excluded)"] += any(ep[2] == q[10] for ep in eps)
    mem["k==8"] += q[12] == 8
    mem["k==1"] += q[12] == 1
    mem["empty_memory"] += len(eps) == 0
    mem["foreign_pool_present(pool=2)"] += any(ep[1] == 2 for ep in eps)
    mem["base_w_capped(900k->500k)"] += q[13] > 500_000

# full study figures from the stored summary (all suites, incl. withheld real-origin contexts)
full = json.load(open(os.path.join(E15, "evidence/original-2026-11-23/results/full/diff_results.json")))["summary"]
fr = Counter()
fe = Counter()
for s, d in full.items():
    for k, n in (d.get("reasons") or {}).items():
        fr[REASON[int(k)]] += n
    for k in ("enter", "early_exit", "iters_lt4", "n"):
        fe[k] += d.get(k, 0)
rep = {
    "public_decision_fixtures": {"by_suite": dict(suites), "properties": dict(sorted(c.items())),
                                 "reason_post_gate": dict(sorted(reasons.items())),
                                 "reason_pre_gate": dict(sorted(reasons_pre.items()))},
    "public_memory_fixtures": dict(sorted(mem.items())),
    "full_study_23nov_all_suites": {"reason_post_gate": dict(sorted(fr.items())), "enter": fe["enter"],
                                    "early_exit": fe["early_exit"], "iters_lt4": fe["iters_lt4"],
                                    "decision_cases": fe["n"]},
    "reason_codes_absent_from_public_fixtures": sorted(set(fr) - set(reasons)),
    "reason_codes_in_study": sorted(fr),
}
s = json.dumps(rep, indent=1, sort_keys=True)
print(s)
if len(sys.argv) > 2:
    open(sys.argv[2], "w").write(s + "\n")
