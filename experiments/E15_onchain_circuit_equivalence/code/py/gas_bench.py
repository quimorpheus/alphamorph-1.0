"""Gas benchmarks for the AlphaCircuit PoC.

usage: python gas_bench.py <local_rpc> <local_addr> <out_dir> [<robinhood_rpc>]
Local: eth_estimateGas on an anvil devnet (cancun). Robinhood: READ-ONLY eth_call / eth_estimateGas with a state
override that places the runtime bytecode at an unused address. Nothing is deployed or broadcast to Robinhood Chain.
"""
import copy
import json
import os
import random
import statistics
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codec  # noqa: E402
import diff_test as dt  # noqa: E402
from degenbrain.circuits.model import default_genome, validate_genome, weights_of, NODES, ekey  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SEL_EVAL_TX = "04b26faf"
SEL_COMMITTED = "72821ff0"
SEL_RETR_TX = "bd8bf3ad"
OVERRIDE_ADDR = "0x00000000000000000000000000000000a1fa0001"


def post(url, payload):
    r = urllib.request.Request(url, json.dumps(payload).encode(), {"content-type": "application/json", "user-agent": "curl/8.7.1"})
    return json.loads(urllib.request.urlopen(r, timeout=120).read())


def est(url, to, data, override=None, method="eth_estimateGas"):
    params = [{"to": to, "data": data, "from": "0x00000000000000000000000000000000000c0ffe"}, "latest"]
    if override:
        params.append(override)
    return post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})


def stats(v):
    v = sorted(v)
    return {"n": len(v), "min": v[0], "median": int(statistics.median(v)), "p95": v[int(0.95 * (len(v) - 1))],
            "max": v[-1], "mean": int(statistics.mean(v))}


def calldata_bytes(hexdata):
    b = bytes.fromhex(hexdata[2:])
    return {"bytes": len(b), "zero": b.count(0), "nonzero": len(b) - b.count(0)}


def worst_genome():
    g = default_genome()
    g["iters"] = 4
    have = {ekey(e["src"], e["dst"]) for e in g["edges"]}
    extra = []
    for s in NODES:
        for d in NODES:
            if d == "dopamine" or s == d or ekey(s, d) in have:
                continue
            extra.append({"src": s, "dst": d, "w": 900_000, "sign": 1 if len(extra) % 2 else -1, "decay": 0})
    g["edges"] = sorted(g["edges"] + extra[:24 - len(g["edges"])], key=lambda e: ekey(e["src"], e["dst"]))
    for e in g["edges"]:
        e["decay"] = 0
    validate_genome(g)
    return g


def main(local, addr, out_dir, rh=None):
    rng = random.Random(7)
    real = json.load(open(os.path.join(HERE, "..", "data", "real_ctx.json")))
    res = {}
    sample = rng.sample(real, 400)
    # 1) fully on-chain evaluation (state-changing tx, emits Decision) - real contexts, c0 + learned weights
    gas, cd = [], []
    for it in sample:
        x = codec.encode(it["genome"], it["weights"], it["ctx"])
        data = "0x" + SEL_EVAL_TX + dt.calldata_eval(x)[10:]
        r = est(local, addr, data)
        gas.append(int(r["result"], 16))
        cd.append(calldata_bytes(data))
    res["evaluateTx_real_c0"] = stats(gas)
    res["evaluateTx_calldata"] = {"bytes": cd[0]["bytes"], "nonzero_median": int(statistics.median(c["nonzero"] for c in cd))}
    # intrinsic part of the tx (21000 + calldata) so execution cost can be separated
    intr = [21000 + 4 * c["zero"] + 16 * c["nonzero"] for c in cd]
    res["evaluateTx_intrinsic_estimate"] = stats(intr)
    # 2) evolved genomes (topology mutations change edge count)
    pop = dt.genome_population()
    gas = []
    for name, g in pop:
        for it in rng.sample(real, 10):
            ctx = copy.deepcopy(it["ctx"])
            x = codec.encode(g, weights_of(g), ctx)
            gas.append(int(est(local, addr, "0x" + SEL_EVAL_TX + dt.calldata_eval(x)[10:])["result"], 16))
    res["evaluateTx_evolved_genomes"] = stats(gas)
    # 3) worst case: 24 edges, 4 non-converging iterations, all channels routed, votes present
    wg = worst_genome()
    gas = []
    for i in range(50):
        ctx = dt.rep_ctx(rng, wg)
        ctx["votes"] = dt.votes_for(rng, "all")
        x = codec.encode(wg, weights_of(wg), ctx)
        ref = codec.reference(wg, weights_of(wg), ctx)
        gas.append(int(est(local, addr, "0x" + SEL_EVAL_TX + dt.calldata_eval(x)[10:])["result"], 16))
    res["evaluateTx_worst_24edges_4iters"] = stats(gas)
    # 4) committed-genome variant: genome segment must hash to the committed value
    it = sample[0]
    x = codec.encode(it["genome"], it["weights"], it["ctx"])
    seg = b"".join((v % (1 << 256)).to_bytes(32, "big") for v in x[32:])
    h = subprocess.check_output(["cast", "keccak", "0x" + seg.hex()]).decode().strip()
    subprocess.check_output(["cast", "send", addr, "setCommit(bytes32)", h, "--rpc-url", local, "--private-key",
                             "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"])
    gas = []
    for it2 in sample[:100]:
        x2 = codec.encode(it2["genome"], it2["weights"], it2["ctx"])
        if x2[32:] != x[32:]:
            continue
        gas.append(int(est(local, addr, "0x" + SEL_COMMITTED + dt.calldata_eval(x2)[10:])["result"], 16))
    if gas:
        res["evaluateCommitted_real_c0"] = stats(gas)
    # 5) Tier-1 'view' execution cost (eth_call is free to the caller; this is the node's execution gas)
    gas = [int(est(local, addr, dt.calldata_eval(codec.encode(i["genome"], i["weights"], i["ctx"])))["result"], 16)
           for i in sample[:100]]
    res["evaluate_view_estimate"] = stats(gas)
    # 6) hippocampal retrieval vs memory size
    mem = {}
    for n in (16, 64, 256, 512, 1024):
        q, e, exp = dt.episodic_case(random.Random(n), n)
        q[12] = 5
        data = "0x" + SEL_RETR_TX + dt.calldata_retr(q, e)[10:]
        r = est(local, addr, data)
        mem[str(n)] = {"gas": int(r["result"], 16) if "result" in r else r.get("error"),
                       "calldata_bytes": calldata_bytes(data)["bytes"]}
    res["retrieveTx_by_episodes"] = mem
    out = {"local": res}
    # 7) Robinhood Chain (read-only, state override)
    if rh:
        code = subprocess.check_output(["forge", "inspect", "AlphaCircuit", "deployedBytecode"],
                                       cwd=os.path.join(HERE, "..")).decode().strip()
        ov = {OVERRIDE_ADDR: {"code": code}}
        rhres = {"chain_id": int(post(rh, {"jsonrpc": "2.0", "id": 1, "method": "eth_chainId", "params": []})["result"], 16),
                 "block": int(post(rh, {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []})["result"], 16),
                 "gas_price_wei": int(post(rh, {"jsonrpc": "2.0", "id": 1, "method": "eth_gasPrice", "params": []})["result"], 16)}
        match = 0
        tot = 0
        gas_rh = []
        gas_loc = []
        errs = []
        for it in rng.sample(real, 60):
            x = codec.encode(it["genome"], it["weights"], it["ctx"])
            ref = codec.reference(it["genome"], it["weights"], it["ctx"])
            r = est(rh, OVERRIDE_ADDR, dt.calldata_eval(x), ov, method="eth_call")
            tot += 1
            if "result" in r:
                got = dt.dec_arr(r["result"])
                match += all(got[j] == ref[j] for j in codec.CMP)
            else:
                errs.append(r.get("error"))
        for it in rng.sample(real, 15):
            x = codec.encode(it["genome"], it["weights"], it["ctx"])
            data = "0x" + SEL_EVAL_TX + dt.calldata_eval(x)[10:]
            r = est(rh, OVERRIDE_ADDR, data, ov)
            if "result" in r:
                gas_rh.append(int(r["result"], 16))
                gas_loc.append(int(est(local, addr, data)["result"], 16))
            else:
                errs.append(r.get("error"))
        rhres.update({"eth_call_outputs_match_python": "%d/%d" % (match, tot),
                      "evaluateTx_estimateGas_robinhood": stats(gas_rh) if gas_rh else None,
                      "evaluateTx_estimateGas_local_same_inputs": stats(gas_loc) if gas_loc else None,
                      "errors": errs[:5]})
        out["robinhood_readonly"] = rhres
    os.makedirs(out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(out_dir, "gas.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
