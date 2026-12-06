"""Input-domain check: Python ints are unbounded, EVM int256 arithmetic is checked (reverts on overflow).
Find the magnitude at which the port stops being total, per signal. Writes results/domain.json."""
import json, os, sys, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codec, diff_test as dt
from degenbrain.circuits.model import default_genome, weights_of
HERE = os.path.dirname(os.path.abspath(__file__))
rpc = dt.RPC(sys.argv[1], sys.argv[2])
real = json.load(open(os.path.join(HERE, "..", "data", "real_ctx.json")))
base = real[0]
g, w = base["genome"], base["weights"]
out = {}
for s in codec.SIGS + ("friction_ppm", "da_ppm", "mean_ret_ppm", "score"):
    first_bad = None
    for e in range(60, 256, 4):
        ctx = copy.deepcopy(base["ctx"])
        v = 2 ** e
        if s in codec.SIGS: ctx["sig"][s] = v
        elif s == "mean_ret_ppm": ctx["mem"] = {"n": 3, "mean_ret_ppm": v, "k": 5, "neff_ppm": 3_000_000}
        elif s == "score": ctx["votes"] = {"awareness": {"score": v}, "timing": {"score": 50}, "risk": {"score": 50, "veto": False, "size_pct": 50}}
        else: ctx[s] = v
        ref = codec.reference(g, w, ctx)          # Python never fails
        r = rpc.batch([dt.calldata_eval(codec.encode(g, w, ctx))])[0]
        if "error" in r:
            first_bad = e; break
        got = dt.dec_arr(r["result"])
        assert all(got[j] == ref[j] for j in codec.CMP), (s, e)
    out[s] = {"first_revert_at_2^": first_bad}
os.makedirs(os.path.join(HERE, "..", "results"), exist_ok=True)
json.dump(out, open(os.path.join(HERE, "..", "results", "domain.json"), "w"), indent=1)
print(json.dumps(out))
