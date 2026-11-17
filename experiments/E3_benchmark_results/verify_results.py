#!/usr/bin/env python3
"""E3: integrity check and plain summary of the four published benchmark artefacts (results/bench_run_N.json.gz). stdlib only.

    python experiments/E3_benchmark_results/verify_results.py        # prints JSON; exit 0 when every published file matches its recorded hash

What is verified: the SHA-256 of each published (redacted) artefact equals `published_body_sha256` in its meta file, i.e. the files are the ones that
were released. What is NOT verified here: the `original_result_hash_attributed` of the unredacted run (the unredacted bodies are private: aggregates of
real project trades were removed before release), and nothing here re-runs the benchmark, which needs the private observation database.
The script then prints the pre-registered verdicts and, for class B (evolving rule-based compositions), the paper-executed mean return per closed
trade with its token-clustered 95% interval.
"""
import gzip
import hashlib
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RES = os.path.join(ROOT, "results")


def body_sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def cell(body, window):
    try:
        c = body["classes"]["B"]["windows"][window]["executed"]["PAPER_EXECUTED"]
        return {"closed_trades": c["closed_trades"], "mean_return_per_trade_ppm": c["mean_return_per_trade_ppm"], "ci95_ppm": c["ci95_ppm"],
                "evidence": c["evidence"]}
    except (KeyError, TypeError):
        return None


def main():
    runs, ok = [], True
    for n in (1, 2, 3, 4):
        with gzip.open(os.path.join(RES, "bench_run_%d.json.gz" % n)) as f:
            raw = f.read()
        with open(os.path.join(RES, "bench_run_%d.meta.json" % n)) as f:
            meta = json.load(f)
        body = json.loads(raw.decode())
        good = body_sha256(raw) == meta["published_body_sha256"]
        ok = ok and good
        v = body.get("verdicts", {})
        runs.append({"run": n, "bench_version": body.get("bench_version"), "obs_id_max": body.get("inputs", {}).get("obs_id_max"),
                     "published_body_sha256": body_sha256(raw), "matches_meta": good, "original_result_hash_attributed": meta["original_result_hash_attributed"],
                     "nodes_removed_before_release": meta["redaction"]["nodes_removed"], "overall_verdict": v.get("overall"), "verdict_counts": v.get("counts"),
                     "class_B_paper_executed": {"evolution_window": cell(body, "evolution"), "test_window": cell(body, "test")}})
    print(json.dumps({"runs": runs, "all_published_files_match": ok}, indent=1, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
