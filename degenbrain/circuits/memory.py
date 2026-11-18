"""Hippocampal episodic memory: (context vector -> closed paper outcome) with STRICT no-look-ahead retrieval.

Episodes are separated by SOURCE: 'own:<candidate>' (this candidate's own closed shadow trades) and 'baseline' (the
ensemble replica's closed trades). Retrieval for a decision uses the candidate's own episodes FIRST; baseline episodes
only fill the remaining slots as a labelled, lower-weight prior (weight `base_w_ppm`, genome-configurable) and their
TOTAL weight is capped at the total own weight whenever any own episode exists, so a baseline record can never
dominate a candidate that has its own experience.

An episode becomes visible only to queries issued strictly AFTER it closed: closed_obs < query_obs AND
closed_ts <= query_ts. Bounded size (oldest-closed evicted). Nearest neighbour over an integer vector, ties broken
by episode id, so retrieval is a pure function of the episode list and the query."""
from .model import PPM

DIMS = ("grad_progress_bps", "buy_flow_short_bps", "sniper_bps", "whale_bps", "price_chg_20_bps", "impact_small_bps",
        "trades_per_100b", "creator_self_buy_bps", "unique_traders", "drawdown_bps")
MAX_EPISODES = 1024
MAX_DIST = 30_000
MISSING_PENALTY = 5_000


def _scale(name, v):
    if v is None:
        return -1
    if name == "price_chg_20_bps":
        return min(10_000, max(0, v + 5_000))
    if name == "trades_per_100b":
        return min(10_000, max(0, v) * 200)
    if name == "unique_traders":
        return min(10_000, max(0, v) * 200)
    return min(10_000, max(0, v))


def vectorize(sig):
    return [_scale(n, sig.get(n)) for n in DIMS]


def distance(a, b):
    d = 0
    for x, y in zip(a, b):
        d += MISSING_PENALTY if x < 0 or y < 0 else abs(x - y)
    return d


BASELINE = "baseline"
MAX_BASE_W_PPM = 500_000


def own_source(cid):
    return "own:%s" % cid


class Episodic:
    def __init__(self, cap=MAX_EPISODES, sink=None):
        self.cap = cap
        self.eps = []              # ordered by insertion (= closing order, since closes arrive in obs order)
        self.keys = set()
        self.next_id = 1
        self.sink = sink           # optional CircuitStore for persistence (add/evict)

    def add(self, key, token, vec, ret_ppm, cost_micro, decision_obs, closed_obs, closed_ts, source=BASELINE):
        """Idempotent per (source, key). Returns the episode or None if duplicate."""
        k = "%s|%s" % (source, key)
        if k in self.keys:
            return None
        ep = {"id": self.next_id, "key": k, "source": source, "token": token, "vec": list(vec), "ret_ppm": int(ret_ppm),
              "cost_micro": int(cost_micro), "decision_obs": int(decision_obs), "closed_obs": int(closed_obs),
              "closed_ts": int(closed_ts)}
        self.next_id += 1
        self.eps.append(ep)
        self.keys.add(k)
        if self.sink:
            self.sink.memory_put(ep)
        while len(self.eps) > self.cap:
            old = self.eps.pop(0)
            self.keys.discard(old["key"])
            if self.sink:
                self.sink.memory_del(old["id"])
        return ep

    def counts(self):
        out = {}
        for e in self.eps:
            out[e["source"]] = out.get(e["source"], 0) + 1
        return out

    def _near(self, vec, query_obs, query_ts, match):
        cand = []
        for ep in self.eps:
            if not match(ep["source"]):
                continue
            if ep["closed_obs"] >= query_obs or ep["closed_ts"] > query_ts:
                continue                     # no look-ahead: not yet closed at query time
            d = distance(vec, ep["vec"])
            if d <= MAX_DIST:
                cand.append((d, ep["id"], ep))
        cand.sort(key=lambda x: (x[0], x[1]))
        return cand

    def retrieve(self, vec, query_obs, query_ts, k=5, cand=None, base_w_ppm=250_000):
        """k nearest episodes that closed strictly before (query_obs, query_ts) and within MAX_DIST.
        cand=None: legacy single pool (any source, weight 1). cand=<id>: own episodes first, then baseline as a prior
        weighted `base_w_ppm` (<= MAX_BASE_W_PPM) with its total weight capped at the own total when own exist.
        Returns n (episodes used), n_own, n_base, neff_ppm (evidence in own-episode equivalents) and the weighted mean."""
        if cand is None:
            top = [(e, PPM, "any") for _, _, e in self._near(vec, query_obs, query_ts, lambda s: True)[:k]]
        else:
            own = self._near(vec, query_obs, query_ts, lambda s: s == own_source(cand))[:k]
            base = self._near(vec, query_obs, query_ts, lambda s: s == BASELINE)[:max(0, k - len(own))]
            w = max(0, min(MAX_BASE_W_PPM, base_w_ppm))
            if own and base and w * len(base) > PPM * len(own):
                w = PPM * len(own) // len(base)          # baseline total weight <= own total weight
            top = [(e, PPM, "own") for _, _, e in own] + [(e, w, "baseline") for _, _, e in base]
        n = len(top)
        wsum = sum(w for _, w, _ in top)
        wret = sum(e["ret_ppm"] * w for e, w, _ in top)
        if wsum > 0:
            mean = wret // wsum if wret >= 0 else -((-wret) // wsum)
        else:
            mean = 0
        return {"n": n, "k": k, "mean_ret_ppm": mean, "neff_ppm": wsum,
                "n_own": sum(1 for _, _, s in top if s in ("own", "any")), "n_base": sum(1 for _, _, s in top if s == "baseline"),
                "refs": [e["decision_obs"] for e, _, _ in top],
                "episodes": [{"id": e["id"], "token": e["token"], "dist": distance(vec, e["vec"]), "ret_ppm": e["ret_ppm"],
                              "closed_obs": e["closed_obs"], "source": e["source"],
                              "role": "baseline" if s == "baseline" else "own" if s == "own" else "pool", "weight_ppm": w}
                             for e, w, s in top]}
