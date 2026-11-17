"""EXP-TI-1 TEST runner analysis (frozen code path; see docs/EXP-TI-1-PROTOCOL.md).

`run_test(db, manifest, t0, t1, log_path, deviation=None)`:
  1. verifies the manifest (integrity hash; every genome hashes to its key; roles present: B0..B3 + 1..3 candidates C*);
  2. REFUSES unless the code's cost model hash and validator version equal the manifest's (no silent model change);
  2b. REFUSES a window [t0, t1) different from the manifest's pre-registered test_window (when frozen with one);
  3. REFUSES unless the snapshot extends at least `gap_s` (max horizon + max latency + 30 min) past t1 (every TEST
     position can close inside the recorded data);
  4. registers the one-shot run in the append-only TestRunLog (a second run of the same manifest is refused unless
     labelled as a deviation);
  5. evaluates every manifest genome on the TEST opportunities [t0, t1) (folds.guard refuses any genome outside the
     manifest), and computes the pre-registered verdict (`verdict`).

Verdict per candidate C (one-sided tests; Holm over n_C x 4 paired comparisons C - B_j at alpha 0.05):
  success = all of
    (a) paired C - B_best has token-clustered LCB95 > 0, where B_best = the baseline with the highest TEST mean value
        per opportunity, AND the Holm-adjusted test of C - B_j rejects for every j (C beats every baseline);
    (b) C's absolute value per opportunity has LCB95 > 0 (beating no-trade = making money after costs);
    (c) both halves of the TEST window (split at the median entry time) have a positive mean entry PnL;
    (d) >= 30 distinct tokens traded and no token > 20% of PnL (stats.concentration);
    (e) (a) and (b) still hold under the gas -50%, gas +50% and latency +50% cost variants.
  IMPROVEMENT_SUPPORTED if any candidate succeeds; otherwise NO_EDGE if the TEST was adequately powered (the realised
  one-sided MDE of C - B_best per opportunity, Holm worst case, power 0.8, is <= the pre-registered effect `mde_target`
  for every candidate) or the point estimate is <= 0 with the upper CI bound below the target; else
  INSUFFICIENT_EVIDENCE."""
import json

from . import baselines as B  # noqa: F401  (manifest genomes are self-contained; kept for symmetry with devrun)
from . import costs as C
from . import data as D
from . import evaluate as E
from . import features as F
from . import folds as FO
from . import genome as G
from . import stats as S
from .validity import default as default_validity

BASELINE_ROLES = ("B0", "B1", "B2", "B3")
SENS_VARIANTS = ("gas_minus50", "gas_plus50", "latency_plus50")
MAX_HORIZON_S = 1800


def check_roles(manifest):
    roles = manifest.get("roles")
    if not isinstance(roles, dict):
        raise FO.RefusedError("manifest has no roles map (B0..B3 + candidates)")
    inv = {}
    for h, r in roles.items():
        if h not in manifest["genome_hashes"]:
            raise FO.RefusedError("role %s refers to a genome outside the manifest" % r)
        inv[r] = h
    missing = [r for r in BASELINE_ROLES if r not in inv]
    cands = sorted(r for r in inv if r.startswith("C"))
    if missing or not 1 <= len(cands) <= 3:
        raise FO.RefusedError("manifest roles must contain B0..B3 and 1..3 candidates C* (missing %s, %d candidates)"
                              % (missing, len(cands)))
    return inv, cands


def check_models(manifest, cost, validator_version):
    if manifest.get("cost_model_hash") != cost.hash():
        raise FO.RefusedError("cost model hash %s != manifest %s" % (cost.hash()[:16],
                                                                    str(manifest.get("cost_model_hash"))[:16]))
    if manifest.get("validator_version") != validator_version:
        raise FO.RefusedError("validator %s != manifest %s" % (validator_version, manifest.get("validator_version")))


def _rows(r):
    return [(x[0], x[1], x[6] / 1e18) for x in r.rows]


def _one_sided_p(d):
    t = d["t"]
    if t != t:
        return 1.0
    if abs(t) == float("inf"):
        return 0.0 if t > 0 else 1.0
    return S.norm_sf(t)


def verdict(results, cands, mde_target_micro_eth, min_tokens=30, alpha=0.05, power=0.8):
    """results: {role: {"main": Result, variant: Result, ...}}. Returns the verdict dict (pure)."""
    base_means = {b: S.clustered(results[b]["main"].values_eth())["mean"] for b in BASELINE_ROLES}
    b_best = max(BASELINE_ROLES, key=lambda b: (base_means[b], b))
    pv, per = {}, {}
    n_tests = len(cands) * len(BASELINE_ROLES)
    for c in cands:
        rc = results[c]["main"]
        pairs = {b: S.paired(_rows(rc), _rows(results[b]["main"])) for b in BASELINE_ROLES}
        for b, d in pairs.items():
            pv["%s-%s" % (c, b)] = _one_sided_p(d)
        absval = S.clustered(rc.values_eth())
        ent = [(x[2], x[1], x[6] / 1e18) for x in rc.entries()]
        hs = S.half_split(ent)
        conc = S.concentration([(t, v) for _, t, v in ent])
        sens_ok = {}
        for v in SENS_VARIANTS:
            rv = results[c].get(v)
            bv = results[b_best].get(v)
            if rv is None or bv is None:
                sens_ok[v] = None
                continue
            dv = S.paired(_rows(rv), _rows(bv))
            av = S.clustered(rv.values_eth())
            sens_ok[v] = bool(dv["lcb95"] > 0 and av["lcb95"] > 0)
        d_best = pairs[b_best]
        mde = S.mde(d_best["se"], alpha, power, n_tests)
        per[c] = {"paired_vs": {b: {"mean_micro_eth": d["mean"] * 1e6, "lcb95_micro_eth": d["lcb95"] * 1e6,
                                    "ci95_micro_eth": [x * 1e6 for x in d["ci95"]]} for b, d in pairs.items()},
                  "value_per_opp": {"mean_micro_eth": absval["mean"] * 1e6, "lcb95_micro_eth": absval["lcb95"] * 1e6,
                                    "ci95_micro_eth": [x * 1e6 for x in absval["ci95"]], "tokens": absval["k"]},
                  "tokens_traded": len({t for _, t, _ in ent}), "entries": len(ent),
                  "half_split_both_positive": bool(hs and hs["both_positive"]),
                  "concentration_ok": bool(conc and conc["ok"]),
                  "sensitivity_ok": sens_ok,
                  "realised_mde_vs_best_micro_eth": mde * 1e6,
                  "crit_a_lcb_vs_best_gt_0": d_best["lcb95"] > 0,
                  "crit_b_value_lcb_gt_0": absval["lcb95"] > 0}
    holm = S.holm(pv, alpha)
    out = {"b_best": b_best, "baseline_means_micro_eth": {b: m * 1e6 for b, m in base_means.items()},
           "holm_one_sided": holm, "candidates": per, "mde_target_micro_eth": mde_target_micro_eth}
    success = []
    for c, r in per.items():
        r["crit_a_holm_all_baselines"] = all(holm["%s-%s" % (c, b)]["reject"] for b in BASELINE_ROLES)
        r["crit_c_d"] = r["half_split_both_positive"] and r["tokens_traded"] >= min_tokens and r["concentration_ok"]
        r["crit_e"] = all(x is True for x in r["sensitivity_ok"].values())
        r["success"] = bool(r["crit_a_lcb_vs_best_gt_0"] and r["crit_a_holm_all_baselines"] and
                            r["crit_b_value_lcb_gt_0"] and r["crit_c_d"] and r["crit_e"])
        if r["success"]:
            success.append(c)
    if success:
        out["verdict"] = "IMPROVEMENT_SUPPORTED"
    else:
        powered = all(r["realised_mde_vs_best_micro_eth"] <= mde_target_micro_eth or
                      r["paired_vs"][b_best]["ci95_micro_eth"][1] < mde_target_micro_eth for r in per.values())
        out["verdict"] = "NO_EDGE" if powered else "INSUFFICIENT_EVIDENCE"
    out["successful_candidates"] = success
    return out


def run_test(db_path, manifest, t0, t1, log_path, deviation=None, mde_target_micro_eth=None):
    FO.verify_manifest(manifest)
    inv, cands = check_roles(manifest)
    cost = C.default()
    check_models(manifest, cost, default_validity().version)
    if mde_target_micro_eth is None:
        mde_target_micro_eth = manifest.get("mde_target_micro_eth")
    if mde_target_micro_eth is None:
        raise FO.RefusedError("manifest carries no pre-registered mde_target_micro_eth")
    tw = manifest.get("test_window")
    if tw is not None and (tw.get("t0") != t0 or tw.get("t1") != t1):
        raise FO.RefusedError("window [%s, %s) differs from the frozen test_window %s" % (t0, t1, tw))
    stream = D.load_db(db_path)
    ds = F.build(stream, role="TEST")
    variants = C.calibrated_variants()
    gap = FO.required_gap_s(MAX_HORIZON_S, max(C.max_latency_s(v) for v in variants.values()))
    if ds.end_ts is None or ds.end_ts < t1 + gap:
        raise FO.RefusedError("snapshot ends at %s < t1 + %d s: TEST positions could not close inside the data"
                              % (ds.end_ts, gap))
    idx = ds.subset_idx(t0, t1)
    w = FO.Window("TEST", t0, t1, idx)
    rec = FO.TestRunLog(log_path).begin(manifest, ds.meta["stream_hash"], deviation=deviation)
    results = {}
    evs = {"main": E.Evaluator(ds, cost, manifest=manifest)}
    for v in SENS_VARIANTS:
        evs[v] = E.Evaluator(ds, variants[v], manifest=manifest)
    for role, h in sorted(inv.items()):
        g = manifest["genomes"][h]
        results[role] = {k: ev.evaluate(g, idx, window=w) for k, ev in evs.items()}
    out = {"label": "TEST (EXP-TI-1, one-shot)", "run": rec, "manifest_hash": manifest["manifest_hash"],
           "window": w.to_dict(), "data": {k: ds.meta[k] for k in ("stream_hash", "first_ts", "last_ts", "n_obs",
                                                                    "n_opps", "validity_version", "marks_policy")},
           "cost_model_hash": cost.hash(), "cost_model_version": cost.version,
           "result_hashes": {r: results[r]["main"].result_hash() for r in results},
           "summaries": {r: results[r]["main"].summary() for r in results},
           "verdict": verdict(results, cands, mde_target_micro_eth)}
    return out


def dumps(out):
    return json.dumps(out, indent=1, sort_keys=True, default=str)


def genome_roles(cands, baselines):
    """Helper for freezing: {hash: role} from {role: genome} dicts."""
    roles = {}
    for r, g in list(baselines.items()) + list(cands.items()):
        roles[G.genome_hash(g)] = r
    return roles
