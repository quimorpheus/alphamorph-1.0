"""AM-0054 evaluation helpers (evaluator side): run a policy factory over (scenario, key) pairs, normalise by the
reference on the SAME episodes, aggregate cost / quality metrics. Episode and reference caches are per process."""
from . import tasks as T
from . import env as ENV
from . import reference as REF

_EP, _REF = {}, {}


def episode_of(scenario, key, params=None):
    p = params if params is not None else T.BASE_PARAMS[scenario]
    ck = (scenario, key, id(p))
    if ck not in _EP:
        _EP[ck] = T.generate(scenario, key, p)
    return _EP[ck]


def reference_run(scenario, key, params=None, ref_cls=REF.Reference):
    p = params if params is not None else T.BASE_PARAMS[scenario]
    ck = (scenario, key, id(p), ref_cls.__name__)
    if ck not in _REF:
        ep = episode_of(scenario, key, p)
        _REF[ck] = ENV.run_episode(ref_cls(), scenario, ep, post_from=ep["meta"].get("t_shock") or
                                   ep["meta"].get("t_outage") or _flip_t(ep))
    return _REF[ck]


def _flip_t(ep):
    for rd in ep["rounds"]:
        if rd["label"]["aux"].get("flipped"):
            return rd["obs"]["t"]
    return None


def run(make_policy, scenario, key, params=None):
    p = params if params is not None else T.BASE_PARAMS[scenario]
    ep = episode_of(scenario, key, p)
    post = ep["meta"].get("t_shock") or ep["meta"].get("t_outage") or _flip_t(ep)
    return ENV.run_episode(make_policy(), scenario, ep, post_from=post)


def evaluate(make_policy, keys, scenarios, params_of=None):
    """{scenario: {"R": [...], "Ref": [...], "m": [metrics...]}} in key order (paired across policies)."""
    out = {}
    for s in scenarios:
        p = params_of(s) if params_of else None
        Rs, Refs, ms = [], [], []
        for k in keys:
            m = run(make_policy, s, k, p)
            Rs.append(m["R"])
            Refs.append(reference_run(s, k, p)["R"])
            ms.append(m)
        out[s] = {"R": Rs, "Ref": Refs, "m": ms}
    return out


def normalised(res, scenarios):
    ns = {}
    for s in scenarios:
        ref = sum(res[s]["Ref"])
        ns[s] = (sum(res[s]["R"]) / ref) if ref > 0 else None
    vals = [v for v in (ns[s] for s in scenarios) if v is not None]
    ns["primary"] = sum(vals) / len(vals) if vals else None
    return ns


def describe(res, scenarios):
    """Descriptive cost / quality metrics per scenario (means per episode)."""
    d = {}
    for s in scenarios:
        ms = res[s]["m"]
        n = len(ms)
        succ = sum(m["success"] for m in ms)
        spent = sum(m["spent"] for m in ms)
        d[s] = {"success": succ / n, "wrong": sum(m["wrong"] for m in ms) / n,
                "missed_good": sum(m["missed_good"] for m in ms) / n, "enter": sum(m["enter"] for m in ms) / n,
                "spent": spent / n, "cu_per_success": (spent / succ) if succ else None,
                "spec_calls": {sp: sum(m["cost"]["calls"][sp] for m in ms) / n for sp in T.SPECS},
                "mem_cu": sum(m["cost"]["mem_cu"] for m in ms) / n, "ctrl_cu": sum(m["cost"]["ctrl_cu"] for m in ms) / n,
                "fail_cu": sum(m["cost"]["fail_cu"] for m in ms) / n, "refused": sum(m["cost"]["refused"] for m in ms) / n,
                "budget_total": ms[0]["budget_total"] if ms else None,
                "mean_R": sum(m["R"] for m in ms) / n}
    return d
