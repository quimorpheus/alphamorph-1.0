"""Check the minimal veto-only guard against the real engine, and measure its gas.
usage: python veto_check.py <rpc> <addr> <out_dir>"""
import json
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import codec  # noqa: E402
import diff_test as dt  # noqa: E402
import gas_bench as gb  # noqa: E402

SEL_VETO = "63cc0b03"
SEL_VETO_TX = "a45d0993"
HERE = os.path.dirname(os.path.abspath(__file__))


def main(rpc_url, addr, out_dir):
    rpc = dt.RPC(rpc_url, addr)
    rng = random.Random(99)
    real = json.load(open(os.path.join(HERE, "..", "data", "real_ctx.json")))
    pop = dt.genome_population()
    cases = [(it["genome"], it["weights"], it["ctx"]) for it in real]
    for _ in range(4000):
        _, g = pop[rng.randrange(len(pop))]
        cases.append((g, dt.learned_weights(g, rng, 3), dt.rep_ctx(rng, g) if rng.random() < 0.5 else dt.adv_ctx(rng, g)))
    match = n = vetoes = 0
    for i in range(0, len(cases), 200):
        chunk = cases[i:i + 200]
        datas = ["0x" + SEL_VETO + dt.calldata_eval(codec.encode(g, w, c))[10:] for g, w, c in chunk]
        for (g, w, c), r in zip(chunk, rpc.batch(datas)):
            ref = codec.reference(g, w, c)
            exp = ref[1] if ref[1] in (1, 2) else 0
            got = int(r["result"], 16)
            got = got - (1 << 256) if got >= (1 << 255) else got
            n += 1
            match += got == exp
            vetoes += exp != 0
    gas = []
    for it in rng.sample(real, 200):
        data = "0x" + SEL_VETO_TX + dt.calldata_eval(codec.encode(it["genome"], it["weights"], it["ctx"]))[10:]
        gas.append(int(gb.est(rpc_url, addr, data)["result"], 16))
    out = {"n": n, "match": match, "expected_vetoes": vetoes, "vetoOnlyTx_gas_real_c0": gb.stats(gas)}
    os.makedirs(out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(out_dir, "veto.json"), "w"), indent=1)
    print(json.dumps(out))
    return 0 if match == n else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
