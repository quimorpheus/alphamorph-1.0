"""Derive the load-binned latency calibration (degenbrain/lab/latency_load_calib.json) from the P1 reconciliation.

Inputs (read-only): tools/p1exec/out/recon-trips.json (written by degenbrain/execrecon.py) and the paper DB degen.db
(sqlite mode=ro). For every paper-causal entry (n=40) and mirrored exit (n=37) -- exactly the trips behind the
execmodel-params.json latency samples -- the load covariate is computed with the LAB's definition (features.build:
recorded observations of the lab kinds with id <= the decision observation id and block >= decision block - 600), so
the bins are comparable with opp['load600b'] at evaluation time.

    python -m degenbrain.lab.latency_calib --db degen.db [--trips tools/p1exec/out/recon-trips.json]
"""
import argparse
import hashlib
import json
import os
import sqlite3

from .costs import LOAD_CALIB_PATH, PARAMS_PATH
from .features import LOAD_WINDOW_BLOCKS

KINDS = ("created", "trade", "mark", "graduated")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load_count(db, dec):
    q = ("SELECT count(*) FROM observations WHERE id <= ? AND block >= ? AND kind IN (%s)" % ",".join("?" * len(KINDS)))
    return db.execute(q, (dec["id"], dec["block"] - LOAD_WINDOW_BLOCKS) + KINDS).fetchone()[0]


def derive(db_path, trips_path):
    with open(trips_path) as f:
        trips = json.load(f)
    db = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    try:
        ent = [(load_count(db, r["dec_entry"]), r["entry_delay_s"]) for r in trips if r["entry_class"] == "paper_causal"]
        ext = [(load_count(db, r["dec_exit"]), r["exit_delay_s"]) for r in trips if r["exit_class"] == "mirrored"]
    finally:
        db.close()
    with open(PARAMS_PATH) as f:
        p = json.load(f)
    lm = p["latency_model"]
    if sorted(x for _, x in ent) != sorted(lm["entry_s"]["samples"]) or \
            sorted(x for _, x in ext) != sorted(lm["exit_s"]["samples"]):
        raise ValueError("recon trips do not reproduce the execmodel-params latency samples")
    with open(trips_path, "rb") as f:
        th = hashlib.sha256(f.read()).hexdigest()
    return {"schema": "lab.latency_load_calib/1",
            "covariate": "recorded observations (lab kinds) with id <= decision obs id and block >= decision block - %d"
                         % LOAD_WINDOW_BLOCKS,
            "entry": sorted(ent), "exit": sorted(ext),
            "provenance": {"recon_trips_sha256": th, "params": "docs/execmodel-params.json",
                           "generator": "degenbrain/lab/latency_calib.py"}}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m degenbrain.lab.latency_calib")
    ap.add_argument("--db", required=True)
    ap.add_argument("--trips", default=os.path.join(ROOT, "tools", "p1exec", "out", "recon-trips.json"))
    ap.add_argument("--out", default=LOAD_CALIB_PATH)
    a = ap.parse_args(argv)
    res = derive(a.db, a.trips)
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    print(json.dumps({"out": a.out, "n_entry": len(res["entry"]), "n_exit": len(res["exit"])}))


if __name__ == "__main__":
    main()
