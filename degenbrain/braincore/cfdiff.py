"""Stage-level comparison of decision traces (R3 overlay file; DRAFT). Pure functions, no `degenbrain` imports.

Shared by the fixture-host interventions (braincore.intervene) and the engine-driven interventions
(braincore.engine_intervene). Having no package imports, the engine harness can load this file by path next to any
source tree (the private-vs-public acceptance check runs the same file against both trees).

Stages of one circuit decision, in pipeline order (circuits.engine.evaluate, then the runtime): signals, plan (votes,
sensory proposal, plan), attention (salience, routing, attention), threat, memory, conflict (ACC, cerebellum),
competition (settle: Go/No-Go activations, edge inputs, margin), gate (the decision rule's reason), regime, execution,
verdict.
"""
STAGES = ("signals", "plan", "attention", "threat", "memory", "conflict", "competition", "gate", "regime",
          "execution", "verdict")


def _stage_of_path(path):
    p = path
    if p in ("outcome", "action", "reason", "stage", "why"):
        return "verdict"
    if p == "circuit_reason":
        return "gate"
    if p in ("regime", "candidate_regime"):
        return "regime"
    if p.startswith("execution") or p == "size_micro":
        return "execution"
    if p.startswith("signals.salience") or p.startswith("signals.routed") or p.startswith("signals.attention"):
        return "attention"
    if p.startswith("signals"):
        return "signals"
    if p.startswith("votes") or p.startswith("go_nogo.plan") or p == "source":
        return "plan"
    if p.startswith("memory"):
        return "memory"
    if p.startswith("inhibition.threat") or p == "inhibition.veto_ppm":
        return "threat"
    if p.startswith("inhibition.acc") or p.startswith("inhibition.cerebellum"):
        return "conflict"
    return "competition"


def _flat(x, pre=""):
    out = {}
    if isinstance(x, dict):
        for k, v in x.items():
            out.update(_flat(v, "%s.%s" % (pre, k) if pre else k))
    else:
        out[pre] = x
    return out


def diff_traces(base, alt):
    fb, fa = _flat(base), _flat(alt)
    skip = {"seq", "why"}
    changed = []
    for k in sorted(set(fb) | set(fa)):
        if k in skip:
            continue
        if fb.get(k) != fa.get(k):
            changed.append({"field": k, "stage": _stage_of_path(k), "baseline": fb.get(k), "intervened": fa.get(k)})
    order = {s: i for i, s in enumerate(STAGES)}
    changed.sort(key=lambda d: (order[d["stage"]], d["field"]))
    stages = sorted({d["stage"] for d in changed}, key=lambda s: order[s])
    return {"changed_fields": changed, "changed_stages": stages,
            "first_changed_stage": stages[0] if stages else None}


def verdict(tr):
    return {"outcome": tr["outcome"], "action": tr["action"], "reason": tr["reason"], "stage": tr["stage"]}
