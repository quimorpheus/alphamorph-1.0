"""Clean evaluation epoch (docs/CLEAN-EPOCH.md). PURE helpers, no I/O.

ONE evaluation epoch E = the validator activation epoch (the write-once 'quality_version' control row, quality.py). After the
engine has reached E, everything that SELECTS or PROMOTES (deterministic live champion, model champion / funded set, the
deterministic tournament's elimination / mutation-parent / challenger-partner choices, the model tournament's fitness, ranks,
culls, research selection, evidence_rule verdicts, lifecycle transitions, ensemble weights) uses ONLY evidence whose
entry/decision observation id is > E. Pre-epoch evidence stays stored untouched (ledger, intel_outcomes, research_outcomes)
and is only DISPLAYED, labelled ERA_PRE.

No epoch (quality_epoch None) => every helper is the identity / returns None and callers keep their legacy code path, so
behaviour and hashes are bit-identical to the pre-epoch code."""
from . import quality as Q

ERA_PRE = "pre_epoch_contaminated"
ERA_CLEAN = "clean"
PPM = 1_000_000


def is_clean(epoch, obs_id):
    """True iff `obs_id` (an entry/decision observation id) belongs to the clean era of `epoch`. Unknown/None ids are NOT
    clean (fail closed: evidence that cannot be dated never counts after the epoch)."""
    return epoch is not None and Q.enforced(epoch, obs_id)


def era_of(epoch, obs_id):
    """Era label of one piece of evidence; None when no epoch exists (legacy: no labels)."""
    if epoch is None:
        return None
    return ERA_CLEAN if is_clean(epoch, obs_id) else ERA_PRE


def selection_epoch(engine):
    """The epoch selection must honour NOW, or None (legacy selection). An epoch only applies once the engine has reached
    it (control row applied in replay order, or an observation with id > epoch processed), so every decision taken while
    processing observations <= E is exactly the legacy one (pre-epoch ledger unchanged even when the epoch is set up front
    on an offline copy)."""
    if engine is None:
        return None
    ep = getattr(engine, "quality_epoch", None)
    if ep is None:
        return None
    if getattr(engine, "epoch_reached", False) or Q.enforced(ep, getattr(engine, "last_obs_id", None)):
        return ep
    return None


def key_obs(k):
    """Entry observation id encoded as the LAST ':' field of an intel_outcomes key 'policy:token:entry_obs' (tokens may
    contain ':'), or None."""
    try:
        tail = str(k).rsplit(":", 1)[1]
    except IndexError:
        return None
    return int(tail) if tail.isdigit() else None


def clean_outcomes(rows, epoch):
    """intel_outcomes rows whose entry observation is in the clean era. epoch None => rows unchanged (same list)."""
    if epoch is None:
        return rows
    return [r for r in rows if is_clean(epoch, key_obs(r["k"]))]


def clean_research(rows, epoch):
    """research_outcomes rows whose decision observation (obs_id) is in the clean era. epoch None => rows unchanged."""
    if epoch is None:
        return rows
    return [r for r in rows if is_clean(epoch, r.get("obs_id"))]


class Counter:
    """Clean-era realized counters of ONE paper book (closes whose ENTRY observation id > epoch)."""
    __slots__ = ("n", "realized", "cost", "tainted")

    def __init__(self):
        self.n = self.realized = self.cost = self.tainted = 0

    def add(self, pnl, cost, tainted=False):
        self.n += 1
        self.realized += pnl
        self.cost += cost
        self.tainted += 1 if tainted else 0

    @property
    def score(self):
        return self.realized * PPM // self.cost if self.cost > 0 else None

    def as_dict(self):
        return {"closed_trades": self.n, "realized_micro": self.realized, "closed_cost_micro": self.cost,
                "score_ppm": self.score, "tainted": self.tainted, "era": ERA_CLEAN}


EMPTY = Counter()


def counters(engine, cid, model=False):
    """(n_closed, realized, closed_cost, tainted) used by SELECTION for book `cid`: clean-era counters after the epoch,
    the book's all-history counters otherwise (legacy)."""
    ep = selection_epoch(engine)
    if ep is None:
        b = (engine.model_books if model else engine.books)[cid]
        return b.n_closed, b.realized, b.closed_cost, getattr(b, "tainted", 0)
    c = (getattr(engine, "clean_model_books", {}) if model else getattr(engine, "clean_books", {})).get(cid, EMPTY)
    return c.n, c.realized, c.cost, c.tainted


def view(engine):
    """Additive API block (Engine.state()['evaluation'])."""
    ep = getattr(engine, "quality_epoch", None)
    sel = selection_epoch(engine)
    out = {"evaluation_epoch": ep, "quality_version": Q.QUALITY_VERSION_LEGACY if ep is None else Q.QUALITY_VERSION,
            "epoch_reached": sel is not None,
            "selection_evidence": ("clean_only" if sel is not None else "all_history"),
            "era_labels": [ERA_PRE, ERA_CLEAN] if ep is not None else [],
            "rule": "after the epoch every champion/selection/promotion uses only evidence whose entry/decision observation "
                    "id > evaluation_epoch; older evidence is kept, displayed and labelled pre_epoch_contaminated"}
    if ep is not None:                     # additive, epoch only (no-epoch shape unchanged)
        rs = getattr(engine, "epoch_reseeds", None)
        out["reseed"] = {"reached": rs is not None, "reseeded": list(rs["reseeded"]) if rs else [],
                         "skipped_composition_budget": list(rs["skipped_composition_budget"]) if rs else [],
                         "rule": "at the epoch every eliminated original seed returns once as a NEW challenger "
                                 "'<seed>-e<epoch>' with empty statistics; the eliminated record is kept for lineage"}
        pop = getattr(engine, "epoch_population", None)
        out["cohorts"] = {"continued": "strategy existed before the epoch: stats_pre_epoch is pre_epoch_contaminated, "
                                       "selection uses only stats_clean",
                          "new_after_epoch": "born after the epoch (reseed or mutation): no pre-epoch evidence",
                          "continued_n": len(pop) if pop is not None else None}
    return out
