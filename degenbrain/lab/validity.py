"""Pluggable observation validity filter.

Interface (the only thing the lab depends on):

    filt.version            -> str
    filt.is_valid(obs, token_state) -> (bool, reason)    # reason is "" when valid

`obs` is a lab.data.Obs; `token_state` is the lab's per-token state BEFORE this observation (attributes: graduated,
last_vq, last_vt, created, phantom_wei). Invalid observations never reach features, prices, entries or exits; they are
counted per reason (quarantine counts) in the dataset.

An optional `reset()` member is called by features.build before every pass (stateful filters).

`QualityValidity` (version "quality-v1") is the default: degenbrain/quality.py v1 rules applied to the stream.
`MinimalValidity` ("lab-minimal-v1") is the former stop-gap, kept as a named sensitivity variant (`variants()`).
Any object with the two members above can be plugged in (`from_callable(fn, version)`)."""


class MinimalValidity:
    version = "lab-minimal-v1"

    def is_valid(self, obs, token_state):
        k = obs.kind
        if k in ("created", "graduated"):
            return True, ""
        if k not in ("trade", "mark"):
            return False, "unknown_kind"
        p = obs.p
        vq, vt = p.get("vQuote"), p.get("vToken")
        if type(vq) is not int or type(vt) is not int:
            return False, "malformed_reserves"
        if vq <= 0 or vt <= 0:
            return False, "nonpositive_reserve"
        if token_state is not None and token_state.graduated:
            return False, "post_graduation_quote"
        if k == "trade" and "isBuy" not in p:
            return False, "malformed_trade"
        return True, ""


class CallableValidity:
    def __init__(self, fn, version):
        self.fn, self.version = fn, version

    def is_valid(self, obs, token_state):
        ok, reason = self.fn(obs, token_state)
        return bool(ok), reason or ""


def from_callable(fn, version):
    return CallableValidity(fn, version)


def check_interface(filt):
    if not isinstance(getattr(filt, "version", None), str) or not callable(getattr(filt, "is_valid", None)):
        raise TypeError("validity filter must expose .version (str) and .is_valid(obs, token_state)")
    return filt


class QualityValidity:
    """degenbrain/quality.py (P0 validator, v1 rules) applied to the lab stream.

    Stateful exactly like the engine: a `quality.Tracker` keeps each token's VALIDATED state (launch state, phantom,
    constant-product k, graduation, last valid reserves) and is advanced by every observation in id order; quarantined
    observations never update it. `reset()` is called by features.build at the start of every pass, so one instance can
    be reused for several builds (leakage check on truncated prefixes). The lab adds one rule of its own after the v1
    verdict: a trade without an `isBuy` field is `lab_malformed_trade` (the flow features need the side).

    The P0 rules are taken verbatim from degenbrain.quality.validate (not re-implemented): malformed / non-positive
    reserves, post-graduation quotes, Pons supply / graduation-state / below-phantom / constant-product checks, on-chain
    quote mismatch, uncorroborated marks (read ahead of their label: docs/DATA-INTEGRITY.md)."""

    def __init__(self):
        from .. import quality
        self._q = quality
        self.version = "quality-v%d" % quality.QUALITY_VERSION
        self.reset()

    def reset(self):
        self.tracker = self._q.Tracker()
        self.flag_counts = self.tracker.flag_counts

    def is_valid(self, obs, token_state):
        v = self.tracker.observe({"id": obs.id, "kind": obs.kind, "token": obs.token, "block": obs.block, "payload": obs.p})
        if not v.valid:
            return False, v.reason
        if obs.kind == "trade" and "isBuy" not in obs.p:
            return False, "lab_malformed_trade"
        if obs.kind not in ("trade", "mark", "created", "graduated"):
            return False, "unknown_kind"
        return True, ""


# Mark policy (features.build(marks=...)):
#   "exclude"  marks never reach features, prices, entries or exits (DEFAULT). Rationale: 6,123 production marks carried
#              curve states read at 'latest' AHEAD of their label (look-ahead, docs/DATA-INTEGRITY.md); under v1 a Pons
#              mark is valid only when it equals the last valid trade state, so a corroborated mark adds no price
#              information -- only an extra evaluation time. Decisions and exits therefore use trade observations only.
#   "include"  marks that pass the validity filter are used like trades for prices/exits (pre-P0 lab behaviour; with
#              QualityValidity only corroborated marks survive). Sensitivity variant.
MARK_POLICIES = ("exclude", "include")


def variants():
    """Named validity variants for sensitivity: name -> (factory, marks policy)."""
    return {
        "quality_v1_trades_only": (QualityValidity, "exclude"),
        "quality_v1_corroborated_marks": (QualityValidity, "include"),
        "stopgap_minimal_with_marks": (MinimalValidity, "include"),
    }


def default():
    return QualityValidity()
