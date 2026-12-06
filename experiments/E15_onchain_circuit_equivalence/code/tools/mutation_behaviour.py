"""Behavioural part of the E15 mutation control (code/scripts/mutation_control.sh).

For one named mutation (code/tools/mutations.json) it builds TARGETED inputs that reach the mutated code, computes
the Python reference (public degenbrain/circuits via py/codec.py or memory.Episodic via py/diff_test.episodic_case),
and executes the same inputs on the ORIGINAL contract and on the MUTANT contract (both on a LOCAL devnet).

usage: python mutation_behaviour.py <vectors_dir> <mutation_name> <rpc> <orig_addr> <mutant_addr>
Prints JSON: n targeted, n that reach the mutated comparison/branch (Python-side predicate), original-vs-Python
matches, mutant-vs-Python divergences (mismatch or revert), and a verdict:
  DIVERGES        original matches Python on all targeted inputs AND the mutant diverges on >= 1
  NO_DIVERGENCE   original matches Python on all, mutant matches too (expected only for EQUIVALENT mutants)
  ORIGINAL_FAILS  original disagrees with Python on some targeted input (would be a port defect or a harness error)
  NOT_REACHED     no targeted input reaches the mutated code
Exit 0 iff the original matches Python on every targeted input and at least one input reaches the mutated code.
"""
import copy
import gzip
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "py"))
import codec  # noqa: E402
import diff_test as dt  # noqa: E402

PPM = 1_000_000
N_BASE = 400       # first N public synthetic decision vectors (file order) are the bases for decision mutations
N_MEM = 300        # adversarial episodic cases for memory mutations


def bases(vdir):
    out = []
    with gzip.open(os.path.join(vdir, "vectors_synthetic.jsonl.gz"), "rt") as f:
        for ln in f:
            v = json.loads(ln)
            out.append((v["genome"], v["weights"], v["ctx"]))
            if len(out) >= N_BASE:
                break
    return out


def valid(g):
    try:
        dt.validate_genome(g)
        return True
    except ValueError:
        return False


# each transform: (genome, weights, ctx) -> (genome, weights, ctx) or None; reach: Python-side predicate
def t_age_eq_5(g, w, c):
    c = copy.deepcopy(c)
    c["sig"]["age_blocks"] = 5
    return g, w, c


def r_age_eq_5(g, w, c, ref):
    return c["sig"].get("age_blocks") == 5          # the `<= 5` comparison is evaluated with x[S_AGE] == 5


def t_acc(g, w, c):
    ref = codec.reference(g, w, c)
    v = ref[22 + 6]                                  # ACC activation after settle
    lo, hi = dt.GENOME_BOUNDS["acc_abstain_ppm"]
    if not lo <= v <= hi:
        return None
    g = copy.deepcopy(g)
    g["acc_abstain_ppm"] = v
    return (g, w, c) if valid(g) else None


def r_acc(g, w, c, ref):                             # gate reached only if risk/threat vetoes did not fire first
    return ref[22 + 6] == g["acc_abstain_ppm"] and ref[1] not in (1, 2)


def t_neff(g, w, c):
    c = copy.deepcopy(c)
    c["mem"] = {"n": 2, "mean_ret_ppm": random.Random(str(c.get("da_ppm"))).choice((-125_000, 125_000, 1, -1)),
                "k": g["mem_k"], "neff_ppm": 2 * PPM, "refs": []}
    return g, w, c


def r_neff(g, w, c, ref):
    return (c.get("mem") or {}).get("neff_ppm") == 2 * PPM


def t_iters1(g, w, c):
    g = copy.deepcopy(g)
    g["iters"] = 1
    return (g, w, c) if valid(g) else None


def r_iters1(g, w, c, ref):
    return g["iters"] == 1


def t_ties(g, w, c):
    c = copy.deepcopy(c)
    s = c["sig"]
    s.update({"grad_progress_bps": 5000, "price_chg_20_bps": 2500, "trades_per_100b": 25, "whale_bps": 0,
              "sniper_bps": 0})
    return g, w, c


def r_ties(g, w, c, ref):
    return True                                      # curve, flow and momentum salience all equal 500,000


def t_ident(g, w, c):
    return g, w, c


def r_multi(g, w, c, ref):
    return sum(1 for i in range(8) if ref[31 + i] > 0) >= 2


def t_negsens(g, w, c):
    c = copy.deepcopy(c)
    c["sig"]["trades_per_100b"] = -random.Random(str(c.get("da_ppm"))).randint(1, 10_000)
    return g, w, c


def r_negsens(g, w, c, ref):
    return True                                      # negative trade velocity => negative pre-clamp sensory sum possible


DEC = {"age_eq_5": (t_age_eq_5, r_age_eq_5), "acc_abstain_eq_acc_act": (t_acc, r_acc),
       "neff_eq_2ppm": (t_neff, r_neff), "iters_eq_1": (t_iters1, r_iters1), "salience_ties": (t_ties, r_ties),
       "multi_threat_components": (t_ident, r_multi), "negative_sensory_sum": (t_negsens, r_negsens)}


def cmp_dec(got, ref):
    return all(got[j] == ref[j] for j in codec.CMP) and (ref[8] == 0 or got[9:11] == ref[9:11])


def run_decisions(vdir, target, ro, rm):
    tf, reach = DEC[target]
    cases = []
    for g, w, c in bases(vdir):
        r = tf(g, w, c)
        if r:
            cases.append(r)
    res = {"n": 0, "reach": 0, "orig_match": 0, "mut_diverge": 0, "mut_diverge_reached": 0}
    for i in range(0, len(cases), 200):
        chunk = cases[i:i + 200]
        refs = [codec.reference(g, w, c) for g, w, c in chunk]
        datas = [dt.calldata_eval(codec.encode(g, w, c)) for g, w, c in chunk]
        oo, mm = ro.batch(datas), rm.batch(datas)
        for (g, w, c), ref, a, b in zip(chunk, refs, oo, mm):
            res["n"] += 1
            rc = bool(reach(g, w, c, ref))
            res["reach"] += rc
            res["orig_match"] += "result" in a and cmp_dec(dt.dec_arr(a["result"]), ref)
            div = not ("result" in b and cmp_dec(dt.dec_arr(b["result"]), ref))
            res["mut_diverge"] += div
            res["mut_diverge_reached"] += div and rc
    return res


def run_memory(target, ro, rm):
    rng = random.Random(20261206)
    res = {"n": 0, "reach": 0, "orig_match": 0, "mut_diverge": 0, "mut_diverge_reached": 0}
    for _ in range(N_MEM):
        q, e, exp = dt.episodic_case(rng, rng.choice((5, 20, 64)), True)
        eps = [e[i:i + 15] for i in range(0, len(e), 15)]
        if target == "memory_closed_ts_eq_query_ts":
            rc = any(ep[3] == q[11] for ep in eps)
        else:
            vecs = [tuple(ep[5:]) for ep in eps]
            rc = len(set(vecs)) < len(vecs) or tuple(q[:10]) in set(vecs)
        d = dt.calldata_retr(q, e)
        a, b = ro.batch([d])[0], rm.batch([d])[0]
        res["n"] += 1
        res["reach"] += rc
        res["orig_match"] += "result" in a and dt.dec_arr(a["result"]) == exp
        div = not ("result" in b and dt.dec_arr(b["result"]) == exp)
        res["mut_diverge"] += div
        res["mut_diverge_reached"] += div and rc
    return res


def main(argv):
    vdir, name, rpc, oa, ma = argv[1:6]
    muts = {m["name"]: m for m in json.load(open(os.path.join(HERE, "mutations.json")))["mutations"]}
    m = muts[name]
    ro, rm = dt.RPC(rpc, oa), dt.RPC(rpc, ma)
    if m["target"].startswith("memory_"):
        res = run_memory(m["target"], ro, rm)
    else:
        res = run_decisions(vdir, m["target"], ro, rm)
    if res["reach"] == 0:
        verdict = "NOT_REACHED"
    elif res["orig_match"] != res["n"]:
        verdict = "ORIGINAL_FAILS"
    elif res["mut_diverge"] > 0:
        verdict = "DIVERGES"
    else:
        verdict = "NO_DIVERGENCE"
    res.update({"mutation": name, "target": m["target"], "expect": m["expect"], "behaviour_verdict": verdict,
                "as_expected": (verdict == "DIVERGES") == (m["expect"] == "DIVERGE") and verdict in
                ("DIVERGES", "NO_DIVERGENCE")})
    print(json.dumps(res, sort_keys=True))
    return 0 if verdict in ("DIVERGES", "NO_DIVERGENCE") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
