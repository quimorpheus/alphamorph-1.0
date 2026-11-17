"""L1 observation validation + quarantine (P0 data integrity). PURE except activate()/persist()/CLI.

Every 'trade'/'mark' observation is judged against that token's OWN validated state (TokenQ) and gets a Verdict:
valid, or quarantined(reason). A quarantined observation, when the validator is ENFORCED, never reaches the engine: it does
not update reserves, marks, signals, books, Stat scores, the champion, the live hook, circuits or (via the obs_quarantine table)
research outcomes. The raw row is never modified; the verdict is a deterministic, versioned view of it.

VERSIONS (selection works exactly like papersim_version):
  QUALITY_VERSION_LEGACY = 0  today's behaviour: every observation is accepted. Default for every store.
  QUALITY_VERSION = 1         the rules below are enforced for observations with id > epoch.
The ONLY switch is a write-once 'quality_version' control row {"version": 1, "epoch": E} (activate()/CLI), or, for offline
re-simulation on a COPY, the explicit engine attribute `Engine.quality_epoch = E`. No env var, clock or config default.
A store without the row replays bit-identically to the pre-P0 code (the validator then runs in SHADOW only: in-memory
counters, no table writes, no state change).

Rules of version 1 (first failing rule wins; reasons are stable strings):
  malformed_reserves        vQuote/vToken missing or not integers
  nonpositive_vquote        vQuote <= 0
  nonpositive_vtoken        vToken <= 0 (the CLOVER failure: post-graduation curve state Q=phantom, T=0)
  post_graduation           a curve quote after the token's 'graduated' observation
  vtoken_above_supply       Pons: vToken > 1e27 (total virtual supply)
  graduation_state          Pons: vToken <= 2/7*1e27 (nothing sellable: graduation in progress / done)
  quote_below_phantom       Pons: vQuote < phantom (= 2/5 of graduationThreshold): negative real quote reserve
  curve_invariant_broken    Pons: |vQuote*vToken - k| > k*1e-6, k = vQuote*vToken of the launch state (constant product;
                            every one of 252,788 sane production quotes satisfies it exactly to 1e-4)
  onchain_quote_mismatch    Pons mark: onchain_quote_sell.quote_out_wei != qty*vQuote//(vToken+qty) (+-1 wei)
  mark_jump_uncorroborated  mark whose price differs > 3x from the token's last VALID state with no trade to corroborate it
  mark_not_corroborated     Pons mark whose reserves differ from the last valid state: every curve move is a trade event and
                            the feed polls all trades up to the mark's block, so such a state was read AHEAD of its label
                            (eth_call at 'latest', see docs/DATA-INTEGRITY.md) or a trade is missing; the next trade carries it.
Trades are on-chain events and corroborate themselves: a genuine pump/dump (any size) made of trades on the curve is valid.
Non-quarantining flag: quote_sell_exceeds_real_reserve (the held size is worth more by curve formula than the curve's real quote
reserve; that is a VALUATION limit handled by the paper guard, not a bad observation)."""
import argparse
import json
import os
import sys

QUALITY_VERSION_LEGACY = 0
QUALITY_VERSION = 1
ACTION = "quality_version"
DB_NAME = "degen.db"

PONS_SUPPLY = 10 ** 27                    # Pons V2 total virtual token supply per curve
PONS_RESERVED = 2 * PONS_SUPPLY // 7      # tokens reserved for the pool: sellable = vToken - reserved
JUMP_FACTOR = 3
K_TOL_DEN = 1_000_000                     # constant-product tolerance 1 ppm

REASONS = ("malformed_reserves", "nonpositive_vquote", "nonpositive_vtoken", "post_graduation", "vtoken_above_supply",
           "graduation_state", "quote_below_phantom", "curve_invariant_broken", "onchain_quote_mismatch",
           "mark_jump_uncorroborated", "mark_not_corroborated")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS obs_quarantine(obs_id INTEGER NOT NULL, version INTEGER NOT NULL, token TEXT NOT NULL,
  kind TEXT NOT NULL, block INTEGER, reason TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY(obs_id, version));
"""


def _is_int(v):
    return type(v) is int


def phantom_of(threshold):
    """Pons V2 phantom virtual quote reserve = 2/5 of the graduation threshold (verified on 120/120 curves)."""
    return threshold * 2 // 5 if _is_int(threshold) and threshold > 0 else None


class TokenQ:
    """Validated state of one token. Updated ONLY from observations judged valid (and from created/graduated rows)."""
    __slots__ = ("threshold", "phantom", "k", "graduated", "last", "pons")

    def __init__(self):
        self.threshold = self.phantom = self.k = None
        self.graduated = False
        self.last = None          # (vq, vt) of the last valid state (launch state or valid trade/mark)
        self.pons = False


class Verdict:
    __slots__ = ("reason", "flags", "detail")

    def __init__(self, reason=None, flags=(), detail=None):
        self.reason, self.flags, self.detail = reason, tuple(flags), detail or {}

    @property
    def valid(self):
        return self.reason is None

    def as_dict(self):
        return {"valid": self.valid, "reason": self.reason, "flags": list(self.flags), "detail": self.detail}


VALID = Verdict()


def _price_ratio_out(vq, vt, last):
    """True iff price vq/vt differs from last by more than JUMP_FACTOR (integer cross-multiplication, no floats)."""
    lq, lt = last
    a, b = vq * lt, lq * vt          # price ratio = a / b
    return a > JUMP_FACTOR * b or b > JUMP_FACTOR * a


def validate(obs, tq):
    """Pure: Verdict for observation `obs` given the token's validated state `tq` (TokenQ or None). Never mutates."""
    kind = obs.get("kind")
    if kind not in ("trade", "mark"):
        return VALID
    p = obs.get("payload") or {}
    vq, vt = p.get("vQuote"), p.get("vToken")
    if not _is_int(vq) or not _is_int(vt):
        return Verdict("malformed_reserves")
    if vq <= 0:
        return Verdict("nonpositive_vquote", detail={"vQuote": str(vq), "vToken": str(vt)})
    if vt <= 0:
        return Verdict("nonpositive_vtoken", detail={"vQuote": str(vq), "vToken": str(vt)})
    tq = tq or TokenQ()
    if tq.graduated:
        return Verdict("post_graduation")
    if tq.pons:
        if vt > PONS_SUPPLY:
            return Verdict("vtoken_above_supply", detail={"vToken": str(vt)})
        if vt <= PONS_RESERVED:
            return Verdict("graduation_state", detail={"vToken": str(vt)})
        if tq.phantom is not None and vq < tq.phantom:
            return Verdict("quote_below_phantom", detail={"vQuote": str(vq), "phantom": str(tq.phantom)})
        if tq.k is not None and abs(vq * vt - tq.k) * K_TOL_DEN > tq.k:
            return Verdict("curve_invariant_broken", detail={"k_ppm": (vq * vt - tq.k) * K_TOL_DEN // tq.k})
    flags = []
    if kind == "mark":
        qs = p.get("onchain_quote_sell")
        if isinstance(qs, dict) and "quote_out_wei" in qs and "qty" in qs:
            try:
                qty, out = int(qs["qty"]), int(qs["quote_out_wei"])
            except (TypeError, ValueError):
                qty = out = None
            if qty is not None and qty > 0:
                if tq.pons and abs(out - qty * vq // (vt + qty)) > 1:
                    return Verdict("onchain_quote_mismatch", detail={"quote_out_wei": str(out),
                                                                     "curve_wei": str(qty * vq // (vt + qty))})
                if tq.phantom is not None and out > vq - tq.phantom:
                    flags.append("quote_sell_exceeds_real_reserve")
        if tq.last is not None and (vq, vt) != tq.last:
            if _price_ratio_out(vq, vt, tq.last):
                return Verdict("mark_jump_uncorroborated", flags,
                               {"last": [str(tq.last[0]), str(tq.last[1])]})
            if tq.pons:
                return Verdict("mark_not_corroborated", flags, {"last": [str(tq.last[0]), str(tq.last[1])]})
    return Verdict(None, flags) if flags else VALID


def _launch_state(p):
    vq, vt = p.get("vQuote"), p.get("vToken")
    return (vq, vt) if _is_int(vq) and _is_int(vt) and vq > 0 and vt > 0 else None


class Tracker:
    """Per-token validated state + counters. `observe` = validate, then update state from VALID rows only.
    Deterministic: depends only on the observation sequence."""

    def __init__(self):
        self.tokens = {}
        self.counts = {}                 # reason -> n (all judged rows, enforced or shadow)
        self.flag_counts = {}
        self.judged = 0

    def phantom(self, token):
        tq = self.tokens.get(token)
        return tq.phantom if tq is not None else None

    def observe(self, obs):
        tok = obs.get("token")
        tq = self.tokens.get(tok)
        if tq is None:
            tq = self.tokens[tok] = TokenQ()
        kind, p = obs.get("kind"), obs.get("payload") or {}
        if kind == "created":
            th = p.get("graduationThreshold")
            if _is_int(th) and th > 0:
                tq.threshold, tq.phantom, tq.pons = th, phantom_of(th), True
            st = _launch_state(p)
            if tq.pons:
                tq.k = st[0] * st[1] if st else tq.phantom * PONS_SUPPLY
            if st is not None:
                tq.last = st
            return VALID
        if kind == "graduated":
            tq.graduated = True
            return VALID
        if kind not in ("trade", "mark"):
            return VALID
        v = validate(obs, tq)
        self.judged += 1
        for f in v.flags:
            self.flag_counts[f] = self.flag_counts.get(f, 0) + 1
        if not v.valid:
            self.counts[v.reason] = self.counts.get(v.reason, 0) + 1
            return v
        tq.last = (p["vQuote"], p["vToken"])
        return v


# ------------------------------------------------------------------ version selection (write-once control row)
def encode_epoch(epoch, version=QUALITY_VERSION, note=""):
    return json.dumps({"version": int(version), "epoch": int(epoch), "note": str(note)[:200]}, sort_keys=True,
                      separators=(",", ":"))


def parse_epoch(arg):
    """Control arg -> epoch (int >= 0). Strict: anything malformed raises (fail loud, never guess a version)."""
    d = json.loads(arg) if isinstance(arg, (str, bytes)) else arg
    if (not isinstance(d, dict) or type(d.get("epoch")) is not int or d["epoch"] < 0
            or d.get("version") != QUALITY_VERSION):
        raise ValueError("malformed quality_version control")
    return d["epoch"]


def enforced(epoch, obs_id):
    """Pure: True iff validator v1 is enforced for observation id `obs_id` under `epoch` (None => version 0)."""
    return epoch is not None and type(obs_id) is int and not isinstance(obs_id, bool) and obs_id > epoch


def version_for(epoch, obs_id):
    return QUALITY_VERSION if enforced(epoch, obs_id) else QUALITY_VERSION_LEGACY


def epoch_of(store):
    for c in store.controls():
        if c["action"] == ACTION:
            return parse_epoch(c["arg"])
    return None


def activate(store, obs_id=None, note="", allow_mid_stream=False):
    """Write the single control row that enforces v1 for observations AFTER `obs_id` (default: the last stored one).
    Same safety rules as papersim_version.activate. Server must be stopped."""
    if epoch_of(store) is not None:
        raise ValueError("quality_version already activated (epoch %s)" % epoch_of(store))
    last = store.last_obs_id()
    obs_id = last if obs_id is None else int(obs_id)
    if obs_id < 0 or obs_id > last:
        raise ValueError("epoch %d outside the stored observation range 0..%d" % (obs_id, last))
    if obs_id < last and not allow_mid_stream:
        raise ValueError("epoch %d is before the last observation %d: that history already has a v0 ledger" % (obs_id, last))
    if any(c["at_obs"] > obs_id for c in store.controls()):
        raise ValueError("a control row with at_obs > %d already exists: the epoch row would replay out of order" % obs_id)
    with store.lock:
        migrate(store.db)          # H2: the quarantine table exists from activation on (consumers fail closed without it)
    store.add_control(obs_id, ACTION, encode_epoch(obs_id, note=note))
    return obs_id


def migrate(db):
    db.executescript(SCHEMA_SQL)


def persist(store, obs, verdict, version=QUALITY_VERSION):
    """Record one ENFORCED quarantine verdict (additive table, idempotent; never the ledger)."""
    with store.lock:
        migrate(store.db)
        store.db.execute("INSERT OR IGNORE INTO obs_quarantine(obs_id,version,token,kind,block,reason,detail) "
                         "VALUES(?,?,?,?,?,?,?)", (obs.get("id"), version, obs.get("token"), obs.get("kind"),
                                                   obs.get("block"), verdict.reason,
                                                   json.dumps(verdict.detail, sort_keys=True)))


def has_table(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='obs_quarantine'").fetchone() is not None


def state_fields(epoch, tracker=None):
    out = {"quality_version_epoch": epoch,
           "version_in_force": QUALITY_VERSION_LEGACY if epoch is None else QUALITY_VERSION,
           "versions_available": [QUALITY_VERSION_LEGACY, QUALITY_VERSION],
           "rule": "observations with id > epoch are validated (v1) and quarantined rows never reach the engine; None => v0"}
    if tracker is not None:
        out.update(judged=tracker.judged, reasons=dict(sorted(tracker.counts.items())),
                   flags=dict(sorted(tracker.flag_counts.items())))
    return out


def scan(rows):
    """Offline helper: iterate observation dicts in id order -> list of (obs, verdict) for every non-valid verdict."""
    tr, out = Tracker(), []
    for o in rows:
        v = tr.observe(o)
        if not v.valid or v.flags:
            out.append((o, v))
    return out, tr


def _open(data):
    from .store import Store
    p = os.path.join(data, DB_NAME)
    if not os.path.exists(p):
        raise SystemExit("no %s in %s" % (DB_NAME, data))
    return Store(p)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m degenbrain.quality")
    ap.add_argument("cmd", choices=("status", "activate"))
    ap.add_argument("--data", required=True)
    ap.add_argument("--yes", action="store_true", help="required for activate")
    a = ap.parse_args(argv)
    st = _open(a.data)
    try:
        if a.cmd == "status":
            print(json.dumps(dict(state_fields(epoch_of(st)), last_obs_id=st.last_obs_id()), sort_keys=True))
            return 0
        if not a.yes:
            print("refusing: pass --yes (stop the server first; this is permanent and write-once)")
            return 2
        e = activate(st, note="cli")
        print(json.dumps({"activated": True, "epoch": e}))
        return 0
    except ValueError as ex:
        print("error: %s" % ex)
        return 1
    finally:
        st.close()


if __name__ == "__main__":
    sys.exit(main())
