"""SQLite persistence + hash-chained append-only ledger."""
import hashlib, json, sqlite3, threading, time

GENESIS_PREV = "0" * 64


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


class LedgerMismatch(Exception):
    """The stored ledger disagrees with itself or with the deterministic replay. `seq` is the first offending row,
    `field` names the column that is wrong: 'seq' (gap/duplicate/reorder), 'prev' (link to the previous hash),
    'body' (stored canonical entry text), 'hash' (stored hash) or 'extra' (stored rows the replay did not reach).
    Raised before the engine serves anything: a tampered or corrupted ledger refuses to start (docs/LEDGER-INTEGRITY.md)."""

    def __init__(self, msg, seq=None, field=None):
        super().__init__(msg)
        self.seq, self.field = seq, field


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS observations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, block INTEGER NOT NULL, log_index INTEGER NOT NULL,
  kind TEXT NOT NULL, token TEXT NOT NULL, ts INTEGER NOT NULL, label TEXT NOT NULL,
  recorded INTEGER NOT NULL, source TEXT NOT NULL, tx TEXT, block_hash TEXT, payload TEXT NOT NULL,
  UNIQUE(block, log_index, kind, token));
CREATE TABLE IF NOT EXISTS ledger(seq INTEGER PRIMARY KEY, prev TEXT NOT NULL, hash TEXT NOT NULL,
  type TEXT NOT NULL, ts INTEGER NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, ts REAL NOT NULL,
  label TEXT NOT NULL, region TEXT, strategy TEXT, composition TEXT, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS controls(id INTEGER PRIMARY KEY AUTOINCREMENT, at_obs INTEGER NOT NULL,
  action TEXT NOT NULL, arg TEXT NOT NULL DEFAULT '');
"""


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)

    def close(self):
        with self.lock:
            self.db.close()

    # meta
    def get_meta(self, k, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return json.loads(r["v"]) if r else default

    def set_meta(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (k, json.dumps(v)))

    # observations (idempotent by block,log_index,kind,token)
    def add_obs(self, o):
        with self.lock:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO observations(block,log_index,kind,token,ts,label,recorded,source,tx,block_hash,payload)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (o["block"], o["log_index"], o["kind"], o["token"], o["ts"], o["label"], 1 if o["recorded"] else 0,
                 o["source"], o.get("tx"), o.get("block_hash"), canon(o["payload"])))
            if cur.rowcount == 0:
                return None
            return cur.lastrowid

    def iter_obs(self, after=0):
        with self.lock:
            rows = self.db.execute("SELECT * FROM observations WHERE id>? ORDER BY id", (after,)).fetchall()
        for r in rows:
            d = dict(r)
            d["recorded"] = bool(d["recorded"])
            d["payload"] = json.loads(d["payload"])
            yield d

    def count_obs(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) c FROM observations").fetchone()["c"]

    def last_obs_id(self):
        with self.lock:
            return self.db.execute("SELECT COALESCE(MAX(id),0) m FROM observations").fetchone()["m"]

    # controls
    def add_control(self, at_obs, action, arg=""):
        with self.lock:
            self.db.execute("INSERT INTO controls(at_obs,action,arg) VALUES(?,?,?)", (at_obs, action, arg))

    def controls(self):
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM controls ORDER BY id")]

    # ledger rows
    def ledger_rows(self):
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT * FROM ledger ORDER BY seq")]

    def ledger_insert(self, seq, prev, h, typ, ts, body):
        with self.lock:
            self.db.execute("INSERT INTO ledger(seq,prev,hash,type,ts,body) VALUES(?,?,?,?,?,?)", (seq, prev, h, typ, ts, body))

    # events
    def add_event(self, typ, label, payload, region=None, strategy=None, composition=None):
        ts = time.time()
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO events(type,ts,label,region,strategy,composition,payload) VALUES(?,?,?,?,?,?,?)",
                (typ, ts, label, region, strategy, composition, json.dumps(payload)))
        return {"id": cur.lastrowid, "type": typ, "ts": ts, "label": label, "region": region,
                "strategy": strategy, "composition": composition, "payload": payload}

    def events_since(self, since=0, limit=500):
        with self.lock:
            rows = self.db.execute("SELECT * FROM events WHERE id>? ORDER BY id LIMIT ?", (since, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d["payload"])
            out.append({k: v for k, v in d.items() if v is not None or k == "payload"})
        return out

    def last_event_id(self):
        with self.lock:
            return self.db.execute("SELECT COALESCE(MAX(id),0) m FROM events").fetchone()["m"]


def check_ledger_rows(rows):
    """Full-chain check of STORED ledger rows (ordered by seq), using only what is stored:
    seq contiguity from 0, prev == previous stored hash (genesis = 64 zeros), sha256(prev + body) == hash.
    Returns None if the chain is intact, else (index, field, detail) for the FIRST break.
    field: 'seq' | 'prev' | 'body' | 'hash'. When sha256(prev + body) != hash the stored hash is still trusted if the
    successor row links to it (or there is no successor): then 'body' is the column that changed; if the successor's
    prev disagrees too, the hash column itself was altered -> 'hash'. (A tail row cannot be told apart; 'body' then means
    "body and hash disagree".)"""
    prev = GENESIS_PREV
    n = len(rows)
    for i, r in enumerate(rows):
        if r["seq"] != i:
            return i, "seq", "expected seq %d, found %r (gap, duplicate or reordered rows)" % (i, r["seq"])
        if r["prev"] != prev:
            return i, "prev", "stored prev does not equal the hash of seq %d" % (i - 1)
        if sha(prev + r["body"]) != r["hash"]:
            if i + 1 < n and rows[i + 1]["prev"] != r["hash"]:
                return i, "hash", "stored hash altered (no longer linked by seq %d)" % (i + 1)
            return i, "body", "sha256(prev + body) != stored hash"
        prev = r["hash"]
    return None


def _raise_rows(rows, where):
    bad = check_ledger_rows(rows)
    if bad is not None:
        i, field, detail = bad
        seq = rows[i]["seq"] if field != "seq" else i
        raise LedgerMismatch("ledger %s: seq %s field %s: %s" % (where, seq, field, detail), seq=seq, field=field)


def verify_ledger(db_path):
    """Read-only full verification of the replay ledger in an existing SQLite file (ops tool; never writes, never
    creates the schema). Returns a dict: ok, rows, head, seq, field, detail, seconds."""
    import os
    t0 = time.perf_counter()
    if not os.path.exists(db_path):
        raise FileNotFoundError(db_path)
    def _read(uri):
        db = sqlite3.connect(uri, uri=True)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=1")
            has = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ledger'").fetchone()
            rows = [dict(r) for r in db.execute("SELECT seq, prev, hash, body FROM ledger ORDER BY seq")] if has else []
            return has, rows
        finally:
            db.close()

    from urllib.parse import quote
    base = "file:%s" % quote(os.path.abspath(db_path))
    opened = "ro"
    try:
        has, rows = _read(base + "?mode=ro")
    except sqlite3.OperationalError:
        # a WAL-mode file without its -wal/-shm (e.g. a `.backup` copy) cannot be opened mode=ro by SQLite; the file
        # then has no pending WAL content, so reading it as immutable is exact. Intended for COPIES only.
        has, rows = _read(base + "?mode=ro&immutable=1")
        opened = "ro+immutable"
    t1 = time.perf_counter()
    bad = check_ledger_rows(rows)
    t2 = time.perf_counter()
    out = {"db": db_path, "ok": bad is None, "rows": len(rows), "head": rows[-1]["hash"] if rows else GENESIS_PREV,
           "seq": None, "field": None, "detail": None, "ledger_table": bool(has), "opened": opened,
           "load_seconds": round(t1 - t0, 4), "verify_seconds": round(t2 - t1, 4), "seconds": round(t2 - t0, 4)}
    if bad is not None:
        i, field, detail = bad
        out.update(seq=rows[i]["seq"] if field != "seq" else i, field=field, detail=detail)
    return out


class Ledger:
    """Append-only, hash-chained. hash = sha256(prev_hash + canonical(entry)).
    With a store: on construction the WHOLE stored chain is verified from stored content (seq, prev, sha256(prev+body)
    == hash); during replay every entry that already exists must match byte-for-byte: stored body == recomputed
    canonical entry, stored prev == running head, stored hash == recomputed hash. Any difference raises LedgerMismatch
    (seq + field). An untampered store behaves exactly as before (same hashes, no rows written for existing seqs)."""

    def __init__(self, store=None):
        self.store = store
        self.hashes = []
        self.entries = []        # in-memory mirror (dicts)
        self.stored = {}
        if store:
            rows = store.ledger_rows()
            _raise_rows(rows, "stored chain broken")
            for r in rows:
                self.stored[r["seq"]] = r

    @property
    def head(self):
        return self.hashes[-1] if self.hashes else GENESIS_PREV

    def append(self, typ, label, ts, body):
        seq = len(self.hashes)
        entry = {"seq": seq, "type": typ, "label": label, "ts": ts, "body": body}
        c = canon(entry)
        prev = self.head
        h = sha(prev + c)
        if seq in self.stored:
            r = self.stored[seq]
            for field, want in (("body", c), ("prev", prev), ("hash", h)):
                if r[field] != want:
                    raise LedgerMismatch("ledger seq %d %s mismatch on recovery" % (seq, field), seq=seq, field=field)
        elif self.store:
            self.store.ledger_insert(seq, prev, h, typ, ts, c)
        self.hashes.append(h)
        entry["hash"] = h
        self.entries.append(entry)
        return entry

    def unreplayed(self):
        """Stored seqs the replay has not reached (should be empty right after a full replay)."""
        return sorted(s for s in self.stored if s >= len(self.hashes))

    def assert_replayed(self):
        """Optional post-replay check for the caller (server startup): stored rows beyond the replayed length mean the
        observations no longer reproduce the ledger (deleted observations or forged rows) -> LedgerMismatch('extra')."""
        extra = self.unreplayed()
        if extra:
            raise LedgerMismatch("ledger has %d stored rows beyond the replayed length %d (first seq %d)"
                                 % (len(extra), len(self.hashes), extra[0]), seq=extra[0], field="extra")

    @staticmethod
    def verify_rows(rows):
        bad = check_ledger_rows(rows)
        return (True, len(rows)) if bad is None else (False, bad[0])
