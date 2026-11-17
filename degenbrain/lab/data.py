"""Read-only loading of the recorded observation stream into compact tuples.

The engine DB is opened with sqlite URI mode=ro (never written, never copied). Payloads are slimmed to the fields the
lab uses so ~250k observations fit comfortably in memory."""
import collections
import json
import sqlite3

from .genome import canon, sha256

Obs = collections.namedtuple("Obs", "id block ts kind token p")

_KEEP = {
    "created": ("creator", "feeBps", "creatorTaxBps", "graduationThreshold", "vQuote", "vToken", "virtualQuote"),
    "trade": ("trader", "isBuy", "quoteAmt", "tokens", "fee", "vQuote", "vToken"),
    "mark": ("vQuote", "vToken", "onchain_quote_sell"),
    "graduated": (),
}


def slim(kind, p):
    keep = _KEEP.get(kind)
    if keep is None:
        return {}
    out = {k: p[k] for k in keep if k in p}
    qs = out.get("onchain_quote_sell")
    if qs is not None:      # only the two fields quality.validate reads (on-chain quote vs curve maths)
        out["onchain_quote_sell"] = ({k: qs[k] for k in ("qty", "quote_out_wei") if k in qs}
                                     if isinstance(qs, dict) else qs)
    return out


def load_db(path, min_id=None, max_id=None):
    """All observations ordered by id (read-only). Unknown kinds are skipped."""
    db = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        q = "select id, block, ts, kind, token, payload from observations"
        cond, args = [], []
        if min_id is not None:
            cond.append("id >= ?")
            args.append(min_id)
        if max_id is not None:
            cond.append("id <= ?")
            args.append(max_id)
        if cond:
            q += " where " + " and ".join(cond)
        q += " order by id"
        out = []
        for i, blk, ts, kind, tok, pl in db.execute(q, args):
            if kind not in _KEEP:
                continue
            try:
                p = json.loads(pl)
            except ValueError:
                p = {"_malformed": True}
            out.append(Obs(i, blk, ts, kind, tok, slim(kind, p) if isinstance(p, dict) else {"_malformed": True}))
        return out
    finally:
        db.close()


def stream_hash(stream):
    h = sha256(canon([[o.id, o.block, o.ts, o.kind, o.token, o.p] for o in stream]))
    return h


def stream_span(stream):
    if not stream:
        return None
    return {"first_id": stream[0].id, "last_id": stream[-1].id, "first_ts": stream[0].ts, "last_ts": stream[-1].ts,
            "n": len(stream)}
