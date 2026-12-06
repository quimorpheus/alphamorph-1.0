"""Differential test harness: real AlphaMorph Python circuit (oracle) vs the Solidity port executed by an EVM node.

usage: python diff_test.py <rpc_url> <contract_addr> <out_dir> [--quick]
Writes <out_dir>/diff_results.json and <out_dir>/mismatches.json. Exit 1 on any mismatch.
"""
import copy
import json
import os
import random
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codec  # noqa: E402
from degenbrain.circuits import evolve  # noqa: E402
from degenbrain.circuits.learning import rpe_update  # noqa: E402
from degenbrain.circuits.memory import Episodic, vectorize, own_source, BASELINE  # noqa: E402
from degenbrain.circuits.model import default_genome, validate_genome, weights_of, PPM, ekey, GENOME_BOUNDS  # noqa: E402

SEL_EVAL = "3b8d0e39"
SEL_RETR = "c99730b0"
M = 1 << 256
HERE = os.path.dirname(os.path.abspath(__file__))


def w(v):
    return "%064x" % (v % M)


def enc_arr(xs):
    return w(len(xs)) + "".join(w(v) for v in xs)


def calldata_eval(x):
    return "0x" + SEL_EVAL + w(32) + enc_arr(x)


def calldata_retr(q, e):
    a = enc_arr(q)
    return "0x" + SEL_RETR + w(64) + w(64 + len(a) // 2) + a + enc_arr(e)


def dec_arr(hexs):
    b = hexs[2:]
    off = int(b[:64], 16) * 2
    n = int(b[off:off + 64], 16)
    out = []
    for i in range(n):
        v = int(b[off + 64 + 64 * i: off + 128 + 64 * i], 16)
        out.append(v - M if v >= (1 << 255) else v)
    return out


class RPC:
    def __init__(self, url, addr):
        self.url, self.addr, self.calls = url, addr, 0

    def batch(self, datas, method="eth_call", gas=None):
        req = []
        for i, d in enumerate(datas):
            tx = {"to": self.addr, "data": d}
            if gas:
                tx["gas"] = hex(gas)
            req.append({"jsonrpc": "2.0", "id": i, "method": method, "params": [tx, "latest"]})
        body = json.dumps(req).encode()
        r = urllib.request.Request(self.url, body, {"content-type": "application/json"})
        res = json.loads(urllib.request.urlopen(r, timeout=120).read())
        self.calls += len(datas)
        res.sort(key=lambda z: z["id"])
        return res


# ------------------------------------------------------------------ genomes
def genome_population(n_perf=24, n_research=24, seed="poc"):
    pop = [("c0-default", default_genome())]
    g = default_genome()
    for i in range(n_perf):
        g, mut = evolve.mutate(g, "%s:perf:%d" % (seed, i))
        validate_genome(g)
        pop.append(("perf%d:%s" % (i, mut["kind"]), copy.deepcopy(g)))
    base = default_genome()
    made = 0
    i = 0
    while made < n_research and i < 500:
        i += 1
        try:
            c, mut = evolve.research_mutate(base, "%s:res:%d" % (seed, i))
        except ValueError:
            continue
        pop.append(("res%d:%s" % (i, mut["kind"]), c))
        made += 1
        if made % 3 == 0:
            base = c
    return pop


def fuzz_genome(rng, base):
    g = copy.deepcopy(base)
    g["iters"] = rng.randint(1, 4)
    g["top_k"] = rng.randint(2, 5)
    g["leak_ppm"] = rng.randint(100_000, 900_000)
    g["carry_ppm"] = rng.randint(0, 800_000)
    g["regime"] = rng.choice(("any", "any", "hot_up", "hot_down", "cold_up", "cold_down"))
    for e in g["edges"]:
        e["w"] = rng.randint(0, PPM)
        e["decay"] = rng.choice((0, rng.randint(0, PPM), PPM))
    validate_genome(g)
    return g


def learned_weights(genome, rng, steps):
    w = weights_of(genome)
    pri = dict(w)
    for _ in range(steps):
        contribs = [[ekey(e["src"], e["dst"]), e["sign"], rng.randint(-PPM, PPM)] for e in genome["edges"]]
        w, _ = rpe_update(w, pri, contribs, rng.randint(-400_000, 400_000), rng.randint(-PPM, PPM),
                          genome["lr_ppm"], genome["decay_ppm"])
    return w


# ------------------------------------------------------------------ synthetic contexts
TIER_CHOICES = ("proven", "serial", "new", "unknown")


def rep_sig(rng, p_none=0.1):
    R = {"grad_progress_bps": (0, 10_000), "price_chg_20_bps": (-4000, 4000), "trades_per_100b": (0, 40),
         "creator_self_buy_bps": (0, 3000), "first_buyers_conc_bps": (1000, 10_000), "whale_bps": (0, 10_000),
         "sniper_bps": (0, 6000), "age_blocks": (0, 3000), "creator_prior_launches": (0, 12),
         "creator_prior_win_bps": (0, 10_000), "buy_flow_short_bps": (0, 10_000), "impact_small_bps": (0, 600)}
    s = {}
    for k, (lo, hi) in R.items():
        if rng.random() < p_none:
            s[k] = None
        elif k == "age_blocks" and rng.random() < 0.3:
            s[k] = rng.randint(0, 6)
        else:
            s[k] = rng.randint(lo, hi)
    s["creator_tier"] = rng.choice(TIER_CHOICES)
    return s


def votes_for(rng, mode):
    v = {"awareness": {"score": rng.randint(0, 100)}, "timing": {"score": rng.randint(0, 100)},
         "risk": {"score": rng.randint(0, 100), "veto": rng.random() < 0.15, "size_pct": rng.randint(0, 100)}}
    if mode == "all":
        return v
    if mode == "none":
        return {"awareness": None, "timing": None, "risk": None}
    drop = rng.sample(list(v), rng.randint(1, 2))
    for d in drop:
        v[d] = None
    return v


def rep_ctx(rng, genome):
    mode = rng.choices(("all", "none", "partial"), (0.6, 0.3, 0.1))[0]
    n = rng.randint(0, genome["mem_k"])
    mem = {"n": n, "mean_ret_ppm": rng.randint(-300_000, 300_000) if n else 0, "k": genome["mem_k"],
           "neff_ppm": rng.randint(0, n * PPM) if n else 0, "refs": []}
    return {"sig": rep_sig(rng), "votes": votes_for(rng, mode), "tax_bps": rng.choice((None, 0, rng.randint(0, 3000))),
            "mem": mem, "friction_ppm": rng.randint(0, 60_000), "da_ppm": rng.randint(0, PPM),
            "prev_act": {"basal_ganglia_go": rng.randint(0, PPM), "basal_ganglia_nogo": rng.randint(0, PPM)},
            "vote_thr": 55, "t": 0, "refs": [1], "queried": mode != "none"}


BIG = (1 << 62)


def adv_val(rng):
    return rng.choice((0, 1, -1, BIG, -BIG, BIG - 1, -(BIG - 1), rng.randint(-BIG, BIG), rng.randint(-10 ** 7, 10 ** 7),
                       4999, 5000, 5001, 3999, 4000, 4001, 5999, 6000, 6001, 7999, 8000, 8001, 6999, 7000, 7001,
                       299, 300, 301, 4499, 4500, 4501, 999, 1000, 1001, 5, 6, 7, 8, 9, 10, 30, 31))


def adv_ctx(rng, genome):
    s = {k: (None if rng.random() < 0.2 else adv_val(rng)) for k in codec.SIGS}
    s["creator_tier"] = rng.choice(TIER_CHOICES + (None,))
    mode = rng.choice(("all", "none", "partial"))
    v = votes_for(rng, mode)
    for r in v:   # adversarial (schema-violating) scores: outside 0..100, negatives
        if isinstance(v[r], dict) and rng.random() < 0.5:
            v[r]["score"] = rng.choice((-100, -1, 101, 10 ** 9, -(10 ** 9), 54, 55, 56, rng.randint(-10 ** 12, 10 ** 12)))
    n = rng.choice((0, 1, 2, 3, 8, 10 ** 6))
    mem = {"n": n, "mean_ret_ppm": adv_val(rng), "k": rng.choice((0, -5, 1, 5, 8, BIG)),
           "neff_ppm": rng.choice((2 * PPM - 1, 2 * PPM, 2 * PPM + 1, -BIG, BIG, rng.randint(0, 10 * PPM))), "refs": []}
    return {"sig": s, "votes": v, "tax_bps": rng.choice((None, adv_val(rng))), "mem": mem,
            "friction_ppm": adv_val(rng), "da_ppm": adv_val(rng),
            "prev_act": {"basal_ganglia_go": adv_val(rng), "basal_ganglia_nogo": adv_val(rng)},
            "vote_thr": rng.choice((55, 0, 100, -1, 101)), "t": 0, "refs": [1], "queried": rng.random() < 0.5}


def boundary_ctx(rng, genome, base):
    """Real context nudged so that a decision quantity lands exactly on (or +-1 around) a genome threshold."""
    c = copy.deepcopy(base)
    s = c["sig"]
    pick = rng.randrange(6)
    if pick == 0 and isinstance((c.get("votes") or {}).get("risk"), dict):
        sc = genome["enter_ppm"] // 10_000 + rng.choice((-1, 0, 1))
        for r in ("awareness", "timing", "risk"):
            if isinstance(c["votes"].get(r), dict):
                c["votes"][r]["score"] = sc
    elif pick == 1:
        s["age_blocks"] = rng.choice((4, 5, 6))
    elif pick == 2:
        s["grad_progress_bps"] = rng.choice((299, 300, 6999, 7000, 7001, 7999, 8000, 8001))
    elif pick == 3:
        c["mem"] = {"n": 2, "mean_ret_ppm": rng.choice((-1, 0, 1, -125_000, 125_000)), "k": genome["mem_k"],
                    "neff_ppm": rng.choice((2 * PPM - 1, 2 * PPM)), "refs": []}
    elif pick == 4:
        s["trades_per_100b"] = rng.choice((7, 8, 9, 10, 30, 31))
        s["price_chg_20_bps"] = rng.choice((-1, 0, 1))
    else:   # salience ties for thalamus tie-breaking
        s["grad_progress_bps"] = 5000
        s["price_chg_20_bps"] = 2500
        s["trades_per_100b"] = 25
        s["whale_bps"] = 0
        s["sniper_bps"] = 0
    return c


GATES = (("acc_abstain_ppm", lambda o: o[22 + 6]), ("veto_ppm", lambda o: o[4]), ("enter_ppm", lambda o: o[6]),
         ("go_floor_ppm", lambda o: o[2]), ("go_margin_ppm", lambda o: o[2] - o[3]),
         ("attn_request_ppm", lambda o: o[5]), ("req_floor_ppm", lambda o: o[5]), ("sens_enter_ppm", lambda o: o[7]))


def exact_threshold_case(rng, genome, weights, ctx):
    """Set one genome gate EXACTLY equal to the quantity it is compared against (>= vs > must agree)."""
    ref = codec.reference(genome, weights, ctx)
    key, q = GATES[rng.randrange(len(GATES))]
    lo, hi = GENOME_BOUNDS[key]
    v = q(ref) + rng.choice((0, 0, 0, -1, 1))
    if not lo <= v <= hi:
        return None
    g = copy.deepcopy(genome)
    g[key] = v
    try:
        validate_genome(g)
    except ValueError:
        return None
    return key, g


# ------------------------------------------------------------------ memory retrieval cases
def episodic_case(rng, n_eps, adversarial=False):
    mem = Episodic(cap=1024)
    cid = "c%d" % rng.randint(1, 3)
    for i in range(n_eps):
        src = rng.choice((own_source(cid), BASELINE, own_source("cX")))
        sig = rep_sig(rng, 0.15)
        sig["unique_traders"] = rng.choice((None, rng.randint(0, 80)))
        sig["drawdown_bps"] = rng.choice((None, rng.randint(0, 10_000)))
        if adversarial and rng.random() < 0.3:
            sig = {k: (None if rng.random() < 0.5 else 0) for k in sig}
        vec = vectorize(sig)
        if adversarial and mem.eps and rng.random() < 0.5:
            vec = list(rng.choice(mem.eps)["vec"])      # duplicate vectors => exact distance ties across ids
        ret = rng.randint(-600_000, 900_000) if not adversarial else adv_val(rng) // (1 << 20)
        co = rng.randint(1, 1000)
        cts = co * 10 if not adversarial else rng.randint(1, 10_010)       # timestamp independent of obs order
        mem.add("k%d" % i, "t%d" % i, vec, ret, 0, co - 1, co, cts, source=src)
    qs = rep_sig(rng, 0.15)
    qs["unique_traders"] = rng.randint(0, 80)
    qs["drawdown_bps"] = rng.randint(0, 10_000)
    qv = vectorize(qs)
    if adversarial and rng.random() < 0.5 and mem.eps:
        qv = list(rng.choice(mem.eps)["vec"])      # exact-distance ties
    q_obs = rng.randint(1, 1001)
    q_ts = q_obs * 10 + rng.choice((-10, 0, 10))
    if adversarial and mem.eps and rng.random() < 0.6:
        q_ts = rng.choice(mem.eps)["closed_ts"]          # closed_ts == query_ts boundary (visible: <=)
    k = rng.randint(1, 8)
    bw = rng.choice((0, 250_000, 500_000, 900_000))
    ref = mem.retrieve(qv, q_obs, q_ts, k, cand=cid, base_w_ppm=bw)
    flat = []
    eps = list(mem.eps)
    if adversarial:
        rng.shuffle(eps)          # a supplier may present episodes in any order
    for e in eps:
        pool = 1 if e["source"] == own_source(cid) else 0 if e["source"] == BASELINE else 2
        flat += [e["id"], pool, e["closed_obs"], e["closed_ts"], e["ret_ppm"]] + list(e["vec"])
    q = list(qv) + [q_obs, q_ts, k, bw]
    exp = [ref["n"], ref["mean_ret_ppm"], ref["neff_ppm"], ref["n_own"], ref["n_base"]] + \
          [e["id"] for e in ref["episodes"]]
    return q, flat, exp


# ------------------------------------------------------------------ run
def run(url, addr, out_dir, quick=False):
    rpc = RPC(url, addr)
    rng = random.Random(20261123)
    real = json.load(open(os.path.join(HERE, "..", "data", "real_ctx.json")))
    pop = genome_population()
    cases = []    # (suite, label, genome, weights, ctx)
    for it in real:
        cases.append(("real_replay", "c0+learned", it["genome"], it["weights"], it["ctx"]))
    sample = rng.sample(real, min(len(real), 150 if quick else 400))
    for gi, (name, g) in enumerate(pop):
        wts = learned_weights(g, random.Random(gi), rng.randint(0, 40))
        for it in sample[: (40 if quick else 400)]:
            ctx = copy.deepcopy(it["ctx"])
            ctx["mem"] = dict(ctx.get("mem") or {}, k=g["mem_k"])
            cases.append(("real_x_evolved", name, g, wts, ctx))
    for i in range(800 if quick else 6000):
        name, g = pop[rng.randrange(len(pop))]
        cases.append(("synthetic_representative", name, g, learned_weights(g, rng, rng.randint(0, 5)), rep_ctx(rng, g)))
    for i in range(800 if quick else 6000):
        name, g = pop[rng.randrange(len(pop))]
        cases.append(("adversarial_inputs", name, g, learned_weights(g, rng, rng.randint(0, 5)), adv_ctx(rng, g)))
    for i in range(400 if quick else 3000):
        name, g = pop[rng.randrange(len(pop))]
        base = rng.choice(real)["ctx"]
        cases.append(("threshold_boundaries", name, g, weights_of(g), boundary_ctx(rng, g, base)))

    made = 0
    tries = 0
    while made < (600 if quick else 4000) and tries < 200_000:
        tries += 1
        name, g = pop[rng.randrange(len(pop))]
        if rng.random() < 0.5:
            ctx = copy.deepcopy(rng.choice(real)["ctx"])
        else:
            ctx = rep_ctx(rng, g)
            ctx["votes"] = votes_for(rng, "all")
            for r in ("awareness", "timing", "risk"):
                ctx["votes"][r]["score"] = rng.choice((0, 100, rng.randint(0, 100)))
            ctx["votes"]["risk"]["veto"] = False
        wts = weights_of(g)
        r = exact_threshold_case(rng, g, wts, ctx)
        if r:
            cases.append(("exact_thresholds", "%s|%s" % (name, r[0]), r[1], wts, ctx))
            made += 1

    for i in range(800 if quick else 5000):
        name, g = pop[rng.randrange(len(pop))]
        fg = fuzz_genome(rng, g)
        ctx = copy.deepcopy(rng.choice(real)["ctx"]) if rng.random() < 0.5 else rep_ctx(rng, fg)
        if rng.random() < 0.4:      # quiet market => settle converges early (exercises early exit + iteration count)
            fg["nogo_bias_ppm"] = rng.choice((0, rng.randint(0, 20_000), rng.randint(0, 200_000)))
            fg["iters"] = 4
            ctx = rep_ctx(rng, fg)
            ctx["sig"] = {k: (None if rng.random() < 0.8 else 0) for k in ctx["sig"]}
            ctx["votes"] = votes_for(rng, "none")
            ctx["mem"] = {"n": 0, "mean_ret_ppm": 0, "k": fg["mem_k"], "neff_ppm": 0, "refs": []}
            ctx["friction_ppm"] = rng.choice((0, rng.randint(0, 2000)))
            ctx["da_ppm"] = rng.choice((0, rng.randint(0, 20_000)))
            ctx["prev_act"] = {"basal_ganglia_go": rng.choice((0, rng.randint(0, 50_000))),
                               "basal_ganglia_nogo": rng.choice((0, rng.randint(0, 50_000)))}
        cases.append(("fuzzed_genomes", name + "|fuzz", fg, learned_weights(fg, rng, rng.randint(0, 3)), ctx))

    summary = {}
    mism = []
    t0 = time.time()
    B = 200
    for i in range(0, len(cases), B):
        chunk = cases[i:i + B]
        datas, refs = [], []
        for suite, name, g, wts, ctx in chunk:
            x = codec.encode(g, wts, ctx)
            datas.append(calldata_eval(x))
            refs.append(codec.reference(g, wts, ctx))
        res = rpc.batch(datas)
        for (suite, name, g, wts, ctx), r, ref, d in zip(chunk, res, refs, datas):
            s = summary.setdefault(suite, {"n": 0, "match": 0, "mismatch": 0, "revert": 0, "enter": 0,
                                           "reasons": {}})
            s["n"] += 1
            if "error" in r:
                s["revert"] += 1
                mism.append({"suite": suite, "genome": name, "error": r["error"], "ctx": ctx})
                continue
            got = codec_out = dec_arr(r["result"])
            ok = all(got[j] == ref[j] for j in codec.CMP) and (ref[8] == 0 or got[9:11] == ref[9:11])
            if ok:
                s["match"] += 1
            else:
                s["mismatch"] += 1
                diff = {j: [ref[j], got[j]] for j in range(44) if ref[j] != got[j]}
                mism.append({"suite": suite, "genome": name, "diff": diff, "ctx": ctx})
            s["enter"] += ref[40]
            s["early_exit"] = s.get("early_exit", 0) + (1 if ref[12] < g["iters"] else 0)
            s["iters_lt4"] = s.get("iters_lt4", 0) + (1 if g["iters"] < 4 else 0)
            s["reasons"][str(ref[41])] = s["reasons"].get(str(ref[41]), 0) + 1
    # memory retrieval
    ms = {"n": 0, "match": 0, "mismatch": 0, "revert": 0}
    for i in range(60 if quick else 400):
        adv = i % 2 == 1
        q, e, exp = episodic_case(rng, rng.choice((0, 1, 5, 20, 64, 128)), adv)
        r = rpc.batch([calldata_retr(q, e)])[0]
        ms["n"] += 1
        if "error" in r:
            ms["revert"] += 1
            mism.append({"suite": "memory_retrieval", "error": r["error"], "q": q})
            continue
        got = dec_arr(r["result"])
        if got == exp:
            ms["match"] += 1
        else:
            ms["mismatch"] += 1
            mism.append({"suite": "memory_retrieval", "exp": exp, "got": got, "q": q})
    summary["memory_retrieval"] = ms
    meta = {"rpc": url, "contract": addr, "cases": len(cases) + ms["n"], "seconds": round(time.time() - t0, 1),
            "genomes": len(pop), "real_contexts": len(real), "quick": quick}
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"meta": meta, "summary": summary}, open(os.path.join(out_dir, "diff_results.json"), "w"), indent=1,
              sort_keys=True)
    json.dump(mism[:200], open(os.path.join(out_dir, "mismatches.json"), "w"), indent=1, sort_keys=True, default=str)
    print(json.dumps({"meta": meta, "summary": summary}, indent=1, sort_keys=True))
    return 0 if all(v.get("mismatch", 0) == 0 and v.get("revert", 0) == 0 for v in summary.values()) else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2], sys.argv[3], "--quick" in sys.argv))
