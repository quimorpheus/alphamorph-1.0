"""Re-run the UNMODIFIED differential harness (py/diff_test.py::run) against a local anvil and export every case it
generated as a test vector, without changing the harness itself.

usage: python export_vectors.py <poc_py_dir> <rpc_url> <contract_addr> <out_dir> [--real <ctx.json>]

- Wraps codec.encode / diff_test.calldata_retr / diff_test.RPC.batch to record inputs and contract outputs.
- Each decision case gets origin="real" if its context came from the replayed observation set (ctx["t"] != 0)
  and origin="synthetic" otherwise (rep_ctx/adv_ctx contexts carry t == 0).
- Writes:
    vectors_synthetic.jsonl.gz  full (genome, weights, ctx, x, out) for synthetic-origin decision cases
    vectors_memory.jsonl.gz     (q, e, out) for all memory-retrieval cases (all synthetic)
    vectors_real_digest.json    count + sha256 over canonical (suite, i, x, out) lines of real-origin cases
    vectors_manifest.json       counts per suite/origin, sha256 of every file, harness/contract hashes
"""
import copy
import gzip
import hashlib
import json
import os
import sys

poc_py, rpc_url, addr, out_dir = sys.argv[1:5]
sys.path.insert(0, poc_py)
import codec  # noqa: E402
import diff_test as dt  # noqa: E402

real_override = None
if "--real" in sys.argv:
    real_override = sys.argv[sys.argv.index("--real") + 1]

rec_enc, rec_out, rec_retr, rec_retr_out = [], [], [], []
_enc = codec.encode


def enc(genome, weights, ctx):
    x = _enc(genome, weights, ctx)
    rec_enc.append((copy.deepcopy(genome), copy.deepcopy(weights), copy.deepcopy(ctx), list(x)))
    return x


codec.encode = enc
_cr = dt.calldata_retr


def cr(q, e):
    rec_retr.append((list(q), list(e)))
    return _cr(q, e)


dt.calldata_retr = cr
_batch = dt.RPC.batch


def batch(self, datas, method="eth_call", gas=None):
    res = _batch(self, datas, method, gas)
    for d, r in zip(datas, res):
        val = dt.dec_arr(r["result"]) if "result" in r else {"error": r.get("error")}
        (rec_retr_out if d[2:10] == dt.SEL_RETR else rec_out).append(val)
    return res


dt.RPC.batch = batch

if real_override:   # run the harness on an alternative (e.g. redacted) real-context file without editing it
    _load = json.load

    def load(f, *a, **k):
        if getattr(f, "name", "").endswith("real_ctx.json"):
            with open(real_override) as g:
                return _load(g, *a, **k)
        return _load(f, *a, **k)

    dt.json.load = load

rc = dt.run(rpc_url, addr, out_dir)
summ = json.load(open(os.path.join(out_dir, "diff_results.json")))["summary"]
ORDER = ["real_replay", "real_x_evolved", "synthetic_representative", "adversarial_inputs", "threshold_boundaries",
         "exact_thresholds", "fuzzed_genomes"]
labels = []
for s in ORDER:
    labels += [s] * summ.get(s, {}).get("n", 0)
assert len(labels) == len(rec_enc) == len(rec_out), (len(labels), len(rec_enc), len(rec_out))


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"))


counts = {}
real_h = hashlib.sha256()
n_real = 0
syn_path = os.path.join(out_dir, "vectors_synthetic.jsonl.gz")
with gzip.GzipFile(syn_path, "wb", mtime=0) as gz:
    for i, (s, (g, w, c, x), o) in enumerate(zip(labels, rec_enc, rec_out)):
        origin = "real" if c.get("t", 0) != 0 else "synthetic"
        counts.setdefault(s, {}).setdefault(origin, 0)
        counts[s][origin] += 1
        if origin == "real":
            real_h.update((canon({"suite": s, "i": i, "x": x, "out": o}) + "\n").encode())
            n_real += 1
        else:
            gz.write((canon({"suite": s, "i": i, "genome": g, "weights": w, "ctx": c, "x": x, "out": o}) + "\n").encode())
mem_path = os.path.join(out_dir, "vectors_memory.jsonl.gz")
assert len(rec_retr) == len(rec_retr_out)
with gzip.GzipFile(mem_path, "wb", mtime=0) as gz:
    for i, ((q, e), o) in enumerate(zip(rec_retr, rec_retr_out)):
        gz.write((canon({"suite": "memory_retrieval", "i": i, "q": q, "e": e, "out": o}) + "\n").encode())
counts["memory_retrieval"] = {"synthetic": len(rec_retr)}
json.dump({"n_real_origin_cases": n_real, "sha256_canonical_lines": real_h.hexdigest(),
           "line_format": "json.dumps({suite,i,x,out}, sort_keys=True, separators=(',',':')) + '\\n'"},
          open(os.path.join(out_dir, "vectors_real_digest.json"), "w"), indent=1)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


man = {"harness_rc": rc, "counts": counts, "total_cases": len(rec_enc) + len(rec_retr),
       "files": {os.path.basename(p): sha(p) for p in (syn_path, mem_path,
                                                       os.path.join(out_dir, "vectors_real_digest.json"),
                                                       os.path.join(out_dir, "diff_results.json"))},
       "diff_test_py_sha256": sha(os.path.join(poc_py, "diff_test.py")),
       "codec_py_sha256": sha(os.path.join(poc_py, "codec.py"))}
json.dump(man, open(os.path.join(out_dir, "vectors_manifest.json"), "w"), indent=1, sort_keys=True)
print(json.dumps(man, indent=1, sort_keys=True))
sys.exit(rc)
