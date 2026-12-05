"""Synthetic ledgers in the exact row format of degenbrain.store.Ledger :
    entry = {"seq", "type", "label", "ts", "body"};  c = canon(entry);  hash = sha256(prev + c);
    stored row = (seq, prev, hash, type, ts, body=c);  GENESIS_PREV = '0'*64.
The circuit chain (circuits/store.py Chain) uses the same formula with entry {"seq","v","type","t","cand","token","body"}.
No production data is used."""
import random

from evoprov import GENESIS_PREV, canon, sha_hex

TYPES = ("decision", "fill", "birth", "elimination", "generation", "control")


def make_rows(n, seed=1, start=None, circuit=False):
    rng = random.Random(seed)
    rows = [] if start is None else [dict(r) for r in start]
    prev = rows[-1]["hash"] if rows else GENESIS_PREV
    for seq in range(len(rows), len(rows) + n):
        typ = rng.choice(TYPES)
        if circuit:
            entry = {"seq": seq, "v": 3, "type": typ, "t": 1_700_000_000 + seq, "cand": "c%d" % rng.randrange(8),
                     "token": None, "body": {"x": rng.randrange(10 ** 6)}}
        else:
            entry = {"seq": seq, "type": typ, "label": "SYNTHETIC_TEST", "ts": 1_700_000_000 + seq,
                     "body": {"generation": rng.randrange(100), "x": rng.randrange(10 ** 6)}}
        c = canon(entry)
        h = sha_hex(prev + c)
        rows.append({"seq": seq, "prev": prev, "hash": h, "type": typ, "ts": entry.get("ts", entry.get("t")), "body": c})
        prev = h
    return rows


def rewrite_from(rows, k, seed=99):
    """A consistent REWRITE of history from seq k (what an operator with DB write access could do: the unkeyed chain
    re-verifies perfectly). Used to show the attestor detects it against its previous checkpoint."""
    base = [dict(r) for r in rows[:k]]
    return make_rows(len(rows) - k, seed=seed, start=base)
