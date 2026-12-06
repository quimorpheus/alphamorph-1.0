"""Supplementary PUBLIC checks (added 6 Dec 2026 for the public package; NOT part of the 23 Nov 2026 study's 47,239
cases). They make two study properties checkable without the withheld real-replay contexts:

  1. veto-only guard: the 4,000 synthetic cases of py/veto_check.py, regenerated exactly as that script generates
     them (random.Random(99), same genome population and generators; the 3,239 real cases are skipped). Each case:
     vetoOnly(x) on the EVM must equal the Python reference veto (risk_veto=1, threat_veto=2, else 0).
  2. input-domain / overflow: py/domain_check.py's procedure (raise one input to 2^e, e = 60, 64, ..., 252, until the
     EVM's checked int256 arithmetic reverts; before that every compared output must equal Python), applied to a
     SYNTHETIC base case (default genome c0, default weights, rep_ctx from random.Random(20261206)) instead of the
     withheld real context real[0].

usage: python public_supplementary.py <rpc> <addr> [out.json]     (use a LOCAL devnet, e.g. anvil)
Exit 0 only if every veto case matches and no output mismatch occurs below the revert point.
"""
import copy
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "py"))
import codec  # noqa: E402
import diff_test as dt  # noqa: E402
from degenbrain.circuits.model import default_genome, weights_of  # noqa: E402

SEL_VETO = "63cc0b03"


def veto_synthetic(rpc):
    rng = random.Random(99)
    pop = dt.genome_population()
    cases = []
    for _ in range(4000):     # identical draw sequence to py/veto_check.py (real cases are drawn later there)
        _, g = pop[rng.randrange(len(pop))]
        cases.append((g, dt.learned_weights(g, rng, 3), dt.rep_ctx(rng, g) if rng.random() < 0.5 else dt.adv_ctx(rng, g)))
    n = match = vetoes = 0
    kinds = {0: 0, 1: 0, 2: 0}
    for i in range(0, len(cases), 200):
        chunk = cases[i:i + 200]
        datas = ["0x" + SEL_VETO + dt.calldata_eval(codec.encode(g, w, c))[10:] for g, w, c in chunk]
        for (g, w, c), r in zip(chunk, rpc.batch(datas)):
            ref = codec.reference(g, w, c)
            exp = ref[1] if ref[1] in (1, 2) else 0
            got = int(r["result"], 16) if "result" in r else None
            if got is not None and got >= (1 << 255):
                got -= 1 << 256
            n += 1
            match += got == exp
            vetoes += exp != 0
            kinds[exp] += 1
    return {"n": n, "match": match, "expected_vetoes": vetoes, "by_expected": {"none": kinds[0], "risk_veto": kinds[1],
                                                                               "threat_veto": kinds[2]}}


def domain_synthetic(rpc):
    g = default_genome()
    w = weights_of(g)
    base = dt.rep_ctx(random.Random(20261206), g)
    out = {}
    bad = []
    for s in codec.SIGS + ("friction_ppm", "da_ppm", "mean_ret_ppm", "score"):
        first = None
        for e in range(60, 256, 4):
            ctx = copy.deepcopy(base)
            v = 2 ** e
            if s in codec.SIGS:
                ctx["sig"][s] = v
            elif s == "mean_ret_ppm":
                ctx["mem"] = {"n": 3, "mean_ret_ppm": v, "k": 5, "neff_ppm": 3_000_000}
            elif s == "score":
                ctx["votes"] = {"awareness": {"score": v}, "timing": {"score": 50},
                                "risk": {"score": 50, "veto": False, "size_pct": 50}}
            else:
                ctx[s] = v
            ref = codec.reference(g, w, ctx)
            r = rpc.batch([dt.calldata_eval(codec.encode(g, w, ctx))])[0]
            if "error" in r:
                first = e
                break
            got = dt.dec_arr(r["result"])
            if not all(got[j] == ref[j] for j in codec.CMP):
                bad.append([s, e])
        out[s] = {"first_revert_at_2^": first}
    return out, bad


def main(argv):
    rpc = dt.RPC(argv[1], argv[2])
    veto = veto_synthetic(rpc)
    dom, bad = domain_synthetic(rpc)
    study = os.path.join(HERE, "..", "..", "evidence", "original-2026-11-23", "results", "domain.json")
    same = None
    if os.path.exists(study):
        st = json.load(open(study))
        same = {k: st.get(k, {}).get("first_revert_at_2^") == v["first_revert_at_2^"] for k, v in dom.items()}
    res = {"veto_synthetic": veto, "domain_synthetic_base": dom, "domain_mismatches_below_revert": bad,
           "domain_first_revert_equal_to_study_real_base": same,
           "note": "supplementary public check added 6 Dec 2026; not part of the 23 Nov 2026 study counts"}
    s = json.dumps(res, indent=1, sort_keys=True)
    print(s)
    if len(argv) > 3:
        open(argv[3], "w").write(s + "\n")
    return 0 if veto["match"] == veto["n"] == 4000 and not bad else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
