"""ACRA-2 evaluator helpers (evaluator side). D8 remediation (AM-0054 OOM): caches are keyed by a CANONICAL HASH of
the params (never id()), bounded (LRU) and cleared per job by the drivers; pools use maxtasksperchild=1.

DESIGN MODE ONLY: every scored key must lie in a `design-` namespace (asserted at the fitness boundary). No
registered mode, sealed set or held-out opening exists in this code base yet.
"""
import hashlib
import json
from collections import OrderedDict

from . import env as ENV
from . import reference as REF
from . import tasks as T

CACHE_MAX = 2048
SCEN = T.SCENARIOS


class LRU:
    def __init__(self, maxsize):
        self.maxsize = maxsize
        self.d = OrderedDict()
        self.hits = self.misses = 0

    def get(self, k):
        if k in self.d:
            self.d.move_to_end(k)
            self.hits += 1
            return self.d[k]
        self.misses += 1
        return None

    def put(self, k, v):
        self.d[k] = v
        self.d.move_to_end(k)
        while len(self.d) > self.maxsize:
            self.d.popitem(last=False)

    def clear(self):
        self.d.clear()
        self.hits = self.misses = 0

    def __len__(self):
        return len(self.d)


_EP, _REF = LRU(CACHE_MAX), LRU(CACHE_MAX)


def phash(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, separators=(",", ":"), default=list).encode()).hexdigest()


def clear_caches():
    _EP.clear()
    _REF.clear()


def check_design_keys(keys):
    bad = [k for k in keys if not str(k).startswith("design-")]
    if bad:
        raise RuntimeError("design mode: non-design key(s) refused at the fitness boundary: %r" % bad[:3])


def episode_of(scenario, key, params=None):
    p = params if params is not None else T.BASE_PARAMS[scenario]
    ck = (scenario, key, phash(p))
    ep = _EP.get(ck)
    if ep is None:
        ep = T.generate(scenario, key, p)
        _EP.put(ck, ep)
    return ep


def _post(ep):
    m = ep["meta"]
    if m.get("t_shock") is not None:
        return m["t_shock"]
    if m.get("t_outage") is not None:
        return m["t_outage"]
    for rd in ep["rounds"]:
        if rd["label"]["aux"].get("flipped"):
            return rd["obs"]["t"]
    return None


def block_keys(key):
    return ["%s|e%d" % (key, i) for i in range(ENV.BLOCK)]


def run_unit(make_policy, scenario, key, regime, params=None):
    """One scored unit: an episode (HARD) or a block of BLOCK episodes (CARRY)."""
    if regime == "HARD":
        ep = episode_of(scenario, key, params)
        return ENV.run_episode(make_policy(), scenario, ep, post_from=_post(ep))
    if regime == "CARRY":
        eps = [episode_of(scenario, k, params) for k in block_keys(key)]
        return ENV.run_block(make_policy(), scenario, eps)
    raise ValueError(regime)


def reference_unit(scenario, key, regime, params=None, ref_cls=REF.Reference):
    p = params if params is not None else T.BASE_PARAMS[scenario]
    ck = (scenario, key, regime, phash(p), ref_cls.__name__)
    r = _REF.get(ck)
    if r is None:
        r = run_unit(ref_cls, scenario, key, regime, p)
        r = {"R": r["R"], "spent": r["spent"], "success": r["success"], "wrong": r["wrong"]}
        _REF.put(ck, r)
    return r


def evaluate(make_policy, keys, regime, scenarios=SCEN, params_of=None, design=True):
    """{scenario: {"R": [...], "Ref": [...], "m": [metrics...]}} in key order (paired across policies)."""
    if design:
        check_design_keys(keys)
    out = {}
    for s in scenarios:
        p = params_of(s) if params_of else None
        Rs, Refs, ms = [], [], []
        for k in keys:
            m = run_unit(make_policy, s, k, regime, p)
            Rs.append(m["R"])
            Refs.append(reference_unit(s, k, regime, p)["R"])
            m.pop("actions", None)
            ms.append(m)
        out[s] = {"R": Rs, "Ref": Refs, "m": ms}
    return out


def normalised(res, scenarios=SCEN):
    ns = {}
    for s in scenarios:
        ref = sum(res[s]["Ref"])
        ns[s] = (sum(res[s]["R"]) / ref) if ref > 0 else None
    vals = [v for v in (ns[s] for s in scenarios) if v is not None]
    ns["primary"] = sum(vals) / len(vals) if vals else None
    return ns


def describe(res, scenarios=SCEN):
    """Per-unit means: verified successes, wrong commits, abstentions, missed opportunities, spending, cost per
    success, memory / controller / failure cu (Founder item 5: decisions vs spending reported separately)."""
    d = {}
    for s in scenarios:
        ms = res[s]["m"]
        n = len(ms)
        succ = sum(m["success"] for m in ms)
        spent = sum(m["spent"] for m in ms)
        d[s] = {"success": succ / n, "wrong": sum(m["wrong"] for m in ms) / n,
                "abstain": sum(m["missed_good"] + m["abstain_bad"] for m in ms) / n,
                "missed_good": sum(m["missed_good"] for m in ms) / n, "enter": sum(m["enter"] for m in ms) / n,
                "spent": spent / n, "cu_per_success": (spent / succ) if succ else None,
                "mem_cu": sum(m["cost"]["mem_cu"] for m in ms) / n,
                "ctrl_cu": sum(m["cost"]["ctrl_cu"] for m in ms) / n,
                "fail_cu": sum(m["cost"]["fail_cu"] for m in ms) / n,
                "refused": sum(m["cost"]["refused"] for m in ms) / n, "mean_R": sum(m["R"] for m in ms) / n}
    return d
