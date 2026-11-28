"""AM-0041 runner: the ONLY place where labels and actions meet.

run_episode(policy, scenario, episode, params) gives the policy obs only, collects its action, computes the exact
reward from the label, and returns enter-only feedback. Labels are never passed to policy.act/feedback (the
label-aware Oracle is served through a separate explicit branch, used only by leakage tests / upper bounds).

Scores:
  episode return R (int ppm), reference return Ref (Reference policy on the SAME episode, achievable by a causal
  policy), abstain return 0.
  normalised score of a scenario over a seed list = sum R / sum Ref   (1.0 = reference, 0.0 = abstain-all)
  primary fitness = mean over SCENARIOS of the normalised scores (NULL excluded; reported separately in ppm).
"""
from . import tasks as T
from . import reference as REF


def run_episode(policy, scenario, episode, params):
    policy.reset(scenario, params)
    R = 0
    n_enter = 0
    trace = []
    for rd in episode:
        obs = rd["obs"]
        if getattr(policy, "needs_label", False):
            a = policy.act_with_label(obs, rd["label"])
        else:
            a = policy.act(obs)
        if a not in ("enter", "abstain"):
            raise ValueError("illegal action %r" % (a,))
        r = rd["label"]["pay"] if a == "enter" else 0
        if a == "enter":
            n_enter += 1
            R += r
            policy.feedback(obs, r)
        trace.append(a)
    return {"R": R, "n_enter": n_enter, "n": len(episode), "actions": "".join("E" if a == "enter" else "." for a in trace)}


_REF_CACHE = {}


def reference_return(scenario, key, params, episode=None):
    ck = (scenario, key, id(params))
    if ck not in _REF_CACHE:
        ep = episode if episode is not None else T.generate(scenario, key, params)
        _REF_CACHE[ck] = run_episode(REF.Reference(), scenario, ep, params)["R"]
    return _REF_CACHE[ck]


_EP_CACHE = {}


def episode_of(scenario, key, params):
    ck = (scenario, key, id(params))
    if ck not in _EP_CACHE:
        _EP_CACHE[ck] = T.generate(scenario, key, params)
    return _EP_CACHE[ck]


def evaluate_policy(make_policy, keys, params=None, scenarios=T.SCENARIOS + T.CONTROL_SCENARIOS):
    """Per-seed, per-scenario returns. make_policy() -> fresh policy. Returns
    {scenario: {"R": [..], "Ref": [..]}} in key order (paired across policies by construction)."""
    P = params or T.BASE_PARAMS
    out = {}
    for s in scenarios:
        Rs, Refs = [], []
        for k in keys:
            ep = episode_of(s, k, P)
            Rs.append(run_episode(make_policy(), s, ep, P)["R"])
            Refs.append(reference_return(s, k, P, ep))
        out[s] = {"R": Rs, "Ref": Refs}
    return out


def normalised(res, scenarios=T.SCENARIOS):
    ns = {}
    for s in scenarios:
        ref = sum(res[s]["Ref"])
        ns[s] = (sum(res[s]["R"]) / ref) if ref else None
    vals = [ns[s] for s in scenarios if ns[s] is not None]
    ns["primary"] = sum(vals) / len(vals) if vals else None
    return ns


def summary(res):
    ns = normalised(res)
    out = {k: (round(v, 4) if v is not None else None) for k, v in ns.items()}
    if "NULL" in res:
        n = len(res["NULL"]["R"])
        out["NULL_mean_R_ppm"] = round(sum(res["NULL"]["R"]) / n, 1)
    return out
