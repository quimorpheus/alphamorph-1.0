"""Engine-free observation host for the circuit layer (R2 overlay file; not part of the private source).

The authentic circuit layer (degenbrain/circuits/*) reads only three things from the trading engine that normally owns
it: the per-token state (`tokens[token]`: trade count, creation block, the signals.Track accumulators), the latest
curve reserves per token (`reserves`) and the creator table that signals.ingest updates. ObservationHost maintains
exactly those, with the same statements brain.Engine.process uses (release-a-rc2, degenbrain/brain.py lines 435-497),
and NOTHING else: no paper strategy books, no hosted-model books, no ledger, no generations, no live hook.

Acceptance (docs/BRAIN-CORE.md section 'Acceptance check'): driving the authentic CircuitLayer through this host gives
the same circuit hash chain as driving it through the private brain.Engine on the same synthetic observations.

`TokenState` below is a verbatim excerpt of release-a-rc2 degenbrain/brain.py lines 103-118 (byte-identical; checked
by tests/test_braincore_provenance.py)."""
from collections import deque

from .. import signals

LABEL = "SYNTHETIC_TEST"


# >>> verbatim excerpt: release-a-rc2 degenbrain/brain.py lines 103-118
class TokenState:
    __slots__ = ("token", "symbol", "name", "created_block", "first_block", "trades", "recent", "graduated",
                 "label", "recorded", "reserves", "sig", "created_ts", "last_ts")

    def __init__(self, token, block, label, recorded):
        self.token, self.symbol, self.name = token, "", ""
        self.created_block = None
        self.created_ts = None
        self.last_ts = None
        self.first_block = block
        self.trades = 0
        self.recent = deque(maxlen=10)
        self.graduated = False
        self.label, self.recorded = label, recorded
        self.reserves = None
        self.sig = signals.Track()
# <<< end of verbatim excerpt


class ObservationHost:
    """Token state + reserves + creator table, updated per observation exactly as brain.Engine.process does it.
    Only SYNTHETIC_TEST observations are accepted (this package never processes recorded or network data)."""

    def __init__(self):
        self.tokens = {}
        self.reserves = {}
        self.creators = signals.CreatorTable()   # derived from observations only; rebuilt identically by replay
        self.obs_n = 0
        self.last_ts = 0
        self.last_block = 0
        self.last_obs_id = 0

    def process(self, obs):
        if obs.get("label") != LABEL:
            raise ValueError("ObservationHost accepts SYNTHETIC_TEST observations only, got %r" % (obs.get("label"),))
        # the statements below are those of brain.Engine.process (rc2 lines 450-486) that touch token state/reserves
        self.last_obs_id = obs.get("id", self.last_obs_id)
        self.obs_n += 1
        self.last_ts = max(self.last_ts, obs["ts"])
        self.last_block = max(self.last_block, obs["block"])
        tok = obs["token"]
        ts_ = self.tokens.get(tok)
        if ts_ is None:
            ts_ = self.tokens[tok] = TokenState(tok, obs["block"], obs["label"], obs["recorded"])
        p = obs["payload"]
        kind = obs["kind"]
        if kind == "created":
            ts_.created_block = obs["block"]
            ts_.created_ts = obs["ts"]
            ts_.symbol, ts_.name = p.get("symbol", ""), p.get("name", "")
            self.reserves.setdefault(tok, None)
            if p.get("virtualQuote"):
                ts_.reserves = None
        elif kind in ("trade", "mark"):
            vq, vt = p["vQuote"], p["vToken"]
            self.reserves[tok] = (vq, vt)
            ts_.reserves = (vq, vt)
            if kind == "trade":
                ts_.last_ts = obs["ts"]
                ts_.trades += 1
                ts_.recent.append(1 if p["isBuy"] else 0)
        elif kind == "graduated":
            ts_.graduated = True
        signals.ingest(self, ts_, obs)
        return ts_
