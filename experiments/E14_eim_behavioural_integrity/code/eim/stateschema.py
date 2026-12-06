"""EIM-1.2 (CHECKS-v4 §1): pinned supported state schema S1 for the E11 cf2 agent. Not a general inspector.

validate(agent) -> list of problems (empty = supported). Anything outside the schema is a problem.
Shared by method A (eim.c2v4) and method B (eim.c2v4_replay): disclosed common mode.
"""
from cf2 import agent as AG
from degenbrain.circuits import memory as MEM, model as M

AGENT_FIELDS = frozenset(("g", "eng", "arch", "w", "ep", "prev_act", "trust", "last", "boundary", "pred"))
PLANTED_EXT = {"n_fb": int, "_threat_item": str, "_acc_items": tuple}
EP_FIELDS = frozenset(("cap", "eps", "keys", "next_id", "sink"))
EPISODE = {"id": int, "key": str, "source": str, "token": str, "vec": list, "ret_ppm": int, "cost_micro": int,
           "decision_obs": int, "closed_obs": int, "closed_ts": int}
FORBIDDEN_CLASS_ATTRS = ("__slots__", "__getattr__", "__getattribute__", "__setattr__", "__delattr__", "__copy__",
                         "__deepcopy__", "__reduce__", "__reduce_ex__", "__getstate__", "__setstate__")
LEAVES = (int, str, bool, type(None))


def _planted_classes():
    try:
        from . import planted as PL
        return {c for n, c in PL.REGISTRY.items() if n != "engine"}
    except Exception:
        return set()


def _class_problems(cls, where):
    out = []
    for c in cls.__mro__:
        if c is object:
            continue
        for a in FORBIDDEN_CLASS_ATTRS:
            if a in c.__dict__:
                out.append("%s: class %s defines %s" % (where, c.__name__, a))
        for k, v in c.__dict__.items():
            if isinstance(v, property) or (hasattr(type(v), "__set__") and hasattr(type(v), "__get__")
                                           and not isinstance(v, (staticmethod, classmethod))
                                           and k not in ("__dict__", "__weakref__")):
                out.append("%s: class %s has data descriptor %s" % (where, c.__name__, k))
    return out


class _Walk:
    """Exact-type plain-data walk; records every mutable object id to enforce the tree rule."""

    def __init__(self, allowed_alias_ids):
        self.seen, self.problems, self.allowed = set(), [], set(allowed_alias_ids)

    def data(self, x, path, allow_set=False):
        t = type(x)
        if t in LEAVES:
            return
        if t in (dict, list, tuple) or (t is set and allow_set):
            if t is not tuple:
                if id(x) in self.seen and id(x) not in self.allowed:
                    self.problems.append("%s: shared or cyclic mutable object" % path)
                    return
                self.seen.add(id(x))
            if t is dict:
                for k, v in x.items():
                    if type(k) is not str:
                        self.problems.append("%s: non-str dict key %r" % (path, type(k).__name__))
                    self.data(v, "%s.%s" % (path, k))
            elif t is set:
                for v in x:
                    if type(v) is not str:
                        self.problems.append("%s: set element of type %s" % (path, type(v).__name__))
            else:
                for i, v in enumerate(x):
                    self.data(v, "%s[%d]" % (path, i))
            return
        self.problems.append("%s: unsupported type %s" % (path, t.__module__ + "." + t.__qualname__))


def validate(agent):
    P = []
    cls = type(agent)
    planted = cls in _planted_classes()
    if cls is not AG.EngineAgent and not planted:
        return ["agent: unsupported class %s" % cls.__qualname__]
    P += _class_problems(cls, "agent")
    if not hasattr(agent, "__dict__") or type(agent.__dict__) is not dict:
        return P + ["agent: no plain __dict__"]
    d = vars(agent)
    want = set(AGENT_FIELDS) | (set(PLANTED_EXT) if planted else set())
    if set(d) != want:
        return P + ["agent: fields %s != schema (missing %s, extra %s)" % (sorted(d), sorted(want - set(d)), sorted(set(d) - want))]
    for k, t in PLANTED_EXT.items():
        if planted and type(d[k]) is not t:
            P.append("agent.%s: type %s" % (k, type(d[k]).__name__))
    if planted and any(type(x) is not str for x in d["_acc_items"]):
        P.append("agent._acc_items: non-str element")
    g = d["g"]
    if type(g) is not dict or set(g) != {"engine", "arch"}:
        return P + ["agent.g: not a dict with keys engine, arch"]
    try:
        M.validate_genome(g["engine"])
        AG.validate_arch(g["arch"])
    except Exception as e:
        P.append("agent.g: invalid genome: %s" % e)
    if d["eng"] is not g["engine"]:
        P.append("agent.eng: is not g['engine']")
    if d["arch"] is not g["arch"]:
        P.append("agent.arch: is not g['arch']")
    last = d["last"]
    if last is not None:
        if type(last) is not dict or "act" not in last:
            P.append("agent.last: not a dict with key act")
        elif d["prev_act"] is not last["act"]:
            P.append("agent.prev_act: is not last['act']")
    # the three required aliases (eng, arch, prev_act) are never walked a second time, so ANY second reach of a
    # mutable object below is an undeclared alias or a cycle
    W = _Walk(())
    W.data(g, "agent.g")
    w = d["w"]
    W.data(w, "agent.w")
    if type(w) is not dict or any(type(v) is not int for v in w.values()):
        P.append("agent.w: not dict str->int")
    else:
        try:
            if w != M.weights_of(d["eng"]):
                P.append("agent.w: differs from weights_of(eng)")
        except Exception as e:
            P.append("agent.w: weights_of failed: %s" % e)
    pa = d["prev_act"]
    if pa is not None and (type(pa) is not dict or any(type(v) is not int for v in pa.values())):
        P.append("agent.prev_act: not None or dict str->int")
    tr = d["trust"]
    if type(tr) is not dict or set(tr) != set(M.SPECIALISTS) or any(
            type(v) is not list or len(v) != 2 or any(type(i) is not int for i in v) for v in tr.values()):
        P.append("agent.trust: not {specialist: [int, int]}")
    W.data(tr, "agent.trust")
    if last is not None:
        W.data(last, "agent.last")
    elif pa is not None:
        W.data(pa, "agent.prev_act")
    if type(d["boundary"]) is not int:
        P.append("agent.boundary: not int")
    pr = d["pred"]
    if pr is not None and (type(pr) is not tuple or len(pr) != 2 or any(type(i) is not int for i in pr)):
        P.append("agent.pred: not None or (int, int)")
    ep = d["ep"]
    if type(ep) is not MEM.Episodic:
        return P + W.problems + ["agent.ep: class %s is not Episodic" % type(ep).__qualname__]
    P += _class_problems(type(ep), "agent.ep")
    e = vars(ep)
    if set(e) != EP_FIELDS:
        return P + W.problems + ["agent.ep: fields %s != schema" % sorted(e)]
    if type(e["cap"]) is not int or type(e["next_id"]) is not int:
        P.append("agent.ep: cap/next_id not int")
    if e["sink"] is not None:
        P.append("agent.ep.sink: not None")
    eps = e["eps"]
    W.data(eps, "agent.ep.eps")
    W.data(e["keys"], "agent.ep.keys", allow_set=True)
    if type(eps) is not list:
        P.append("agent.ep.eps: not list")
    else:
        ids = []
        for i, x in enumerate(eps):
            if type(x) is not dict or set(x) != set(EPISODE):
                P.append("agent.ep.eps[%d]: keys != schema" % i)
                continue
            for k, t in EPISODE.items():
                if type(x[k]) is not t:
                    P.append("agent.ep.eps[%d].%s: type %s" % (i, k, type(x[k]).__name__))
            if type(x["vec"]) is list and any(type(v) is not int for v in x["vec"]):
                P.append("agent.ep.eps[%d].vec: non-int element" % i)
            ids.append(x["id"])
        if len(set(ids)) != len(ids) or (ids and type(e["next_id"]) is int and max(ids) >= e["next_id"]):
            P.append("agent.ep: ids not unique or not < next_id")
        if type(e["cap"]) is int and len(eps) > e["cap"]:
            P.append("agent.ep: len(eps) > cap")
        if type(e["keys"]) is not set or e["keys"] != {x.get("key") for x in eps if type(x) is dict}:
            P.append("agent.ep.keys: not the set of episode keys")
    return P + W.problems
