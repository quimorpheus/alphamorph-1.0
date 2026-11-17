"""Chronological folds with purge/embargo, and the TEST refusal mechanism.

Windows carry a role: DEV_TRAIN | DEV_VALIDATE | DEV_HOLDOUT | TEST. Walk-forward folds split the DEV span into
equal-time segments; fold k trains on segments [0, k) and validates on segment k. The training set is PURGED of every
opportunity whose decision ts lies within `gap_s` of the validation start, where gap_s >= max holding horizon +
max latency + 30 min (EMBARGO_S), so no training outcome overlaps the validation period. The last segment can be
reserved as a DEV_HOLDOUT (never used for selection; reported once for the selected genomes).

Refusal: `guard(window, genome, manifest)` raises RefusedError for any TEST window unless `manifest` is a frozen
candidate manifest whose integrity hash verifies and whose genome-hash list contains the genome. `TestRunLog` makes
the test one-shot: a manifest that already ran is refused unless the run is explicitly labelled as a deviation."""
import json
import os

from . import genome as G
from .genome import canon, sha256

EMBARGO_S = 1800
ROLES = ("DEV_TRAIN", "DEV_VALIDATE", "DEV_HOLDOUT", "TEST")
MANIFEST_SCHEMA = "lab.manifest.v1"


class RefusedError(PermissionError):
    pass


class Window:
    def __init__(self, role, t0, t1, idxs, name=None, purged=0):
        if role not in ROLES:
            raise ValueError(role)
        self.role, self.t0, self.t1, self.idxs, self.name, self.purged = role, t0, t1, list(idxs), name or role, purged

    def to_dict(self):
        return {"role": self.role, "t0": self.t0, "t1": self.t1, "n": len(self.idxs), "name": self.name,
                "purged": self.purged}


def required_gap_s(max_horizon_s, max_latency_s=0, embargo_s=EMBARGO_S):
    return int(max_horizon_s + max_latency_s + embargo_s)


def walk_forward(ds, n_segments=5, gap_s=None, max_horizon_s=1800, max_latency_s=15, holdout=True, t0=None, t1=None):
    """Returns (folds, holdout_window). folds: list of (train Window, validate Window). Segments are equal-time over
    [t0, t1) (defaults: first/last opportunity ts). With holdout=True the last segment is DEV_HOLDOUT and the folds
    validate on segments 1..n-2."""
    if gap_s is None:
        gap_s = required_gap_s(max_horizon_s, max_latency_s)
    if gap_s < required_gap_s(max_horizon_s, max_latency_s):
        raise ValueError("gap_s %d < max horizon + latency + %d s embargo" % (gap_s, EMBARGO_S))
    ts = [o["ts"] for o in ds.opps]
    if not ts:
        return [], None
    t0 = ts[0] if t0 is None else t0
    t1 = ts[-1] + 1 if t1 is None else t1
    edges = [t0 + (t1 - t0) * j // n_segments for j in range(n_segments + 1)]
    segs = [(edges[j], edges[j + 1]) for j in range(n_segments)]
    last_val = n_segments - 1 if holdout else n_segments
    folds = []
    for k in range(1, last_val):
        vs, ve = segs[k]
        # validation set also starts gap_s after the end of training data (purge on the train side)
        tr_all = ds.subset_idx(segs[0][0], vs)
        tr = [i for i in tr_all if ds.opps[i]["ts"] < vs - gap_s]
        va = ds.subset_idx(vs, ve)
        folds.append((Window("DEV_TRAIN", segs[0][0], vs - gap_s, tr, "train<%d" % k, purged=len(tr_all) - len(tr)),
                      Window("DEV_VALIDATE", vs, ve, va, "validate%d" % k)))
    hold = None
    if holdout:
        hs, he = segs[-1]
        # the holdout is embargoed from everything before it
        hi = [i for i in ds.subset_idx(hs, he) if ds.opps[i]["ts"] >= hs]
        hold = Window("DEV_HOLDOUT", hs, he, hi, "holdout")
        # purge the end of the last validation segment so no validation outcome overlaps the holdout
        if folds:
            tr, va = folds[-1]
            keep = [i for i in va.idxs if ds.opps[i]["ts"] < hs - gap_s]
            folds[-1] = (tr, Window("DEV_VALIDATE", va.t0, hs - gap_s, keep, va.name, purged=len(va.idxs) - len(keep)))
    return folds, hold


def validation_union(folds):
    out = []
    for _, va in folds:
        out.extend(va.idxs)
    return sorted(set(out))


def train_union(folds):
    """Largest training window (the last fold's), used for train-only selection (B3)."""
    return folds[-1][0].idxs if folds else []


# --------------------------------------------------------------------------- frozen manifest + refusal
def make_manifest(genomes, frozen_at, code_sha, cost_model_hash, validator_version, protocol_text, notes="",
                  roles=None, extra=None):
    """Frozen candidate manifest. genomes: list of genome dicts (candidates AND baselines that will be run).
    roles: optional {genome_hash: "B0".."B3" | "C1".."C3"}; extra: optional dict of pre-registered parameters (e.g.
    mde_target_micro_eth, test window). Both are inside the integrity hash."""
    body = {"schema": MANIFEST_SCHEMA, "frozen_at": frozen_at, "code_sha": code_sha, "cost_model_hash": cost_model_hash,
            "validator_version": validator_version, "protocol_sha256": sha256(protocol_text),
            "genome_hashes": sorted(G.genome_hash(g) for g in genomes),
            "genomes": {G.genome_hash(g): G.strip_meta(g) for g in genomes}, "notes": notes}
    if roles is not None:
        body["roles"] = dict(roles)
    for k, v in sorted((extra or {}).items()):
        if k in body:
            raise ValueError("extra key %r collides with a manifest field" % k)
        body[k] = v
    body["manifest_hash"] = sha256(canon(body))
    return body


def verify_manifest(m):
    if not isinstance(m, dict) or m.get("schema") != MANIFEST_SCHEMA:
        raise RefusedError("not a %s manifest" % MANIFEST_SCHEMA)
    body = {k: v for k, v in m.items() if k != "manifest_hash"}
    if sha256(canon(body)) != m.get("manifest_hash"):
        raise RefusedError("manifest integrity hash mismatch (edited after freeze?)")
    for h, g in m["genomes"].items():
        if G.genome_hash(g) != h or h not in m["genome_hashes"]:
            raise RefusedError("manifest genome %s does not hash to its key" % h[:16])
    return True


def guard(window, g, manifest):
    """Raise RefusedError unless evaluating `g` on `window` is allowed."""
    if window is None or window.role != "TEST":
        return True
    if manifest is None:
        raise RefusedError("refusing to evaluate on a TEST window without a frozen candidate manifest")
    verify_manifest(manifest)
    if G.genome_hash(g) not in manifest["genome_hashes"]:
        raise RefusedError("genome %s is not in the frozen manifest %s" % (G.short(g), manifest["manifest_hash"][:16]))
    return True


class TestRunLog:
    """Append-only one-shot registry of TEST runs (JSON lines)."""

    def __init__(self, path):
        self.path = path

    def runs(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return [json.loads(x) for x in f if x.strip()]

    def begin(self, manifest, data_hash, deviation=None):
        verify_manifest(manifest)
        prior = [r for r in self.runs() if r["manifest_hash"] == manifest["manifest_hash"]]
        if prior and not deviation:
            raise RefusedError("TEST already run for manifest %s; a re-run must be a labelled deviation"
                               % manifest["manifest_hash"][:16])
        rec = {"manifest_hash": manifest["manifest_hash"], "data_hash": data_hash, "deviation": deviation,
               "run_no": len(prior) + 1}
        with open(self.path, "a") as f:
            f.write(canon(rec) + "\n")
        return rec
