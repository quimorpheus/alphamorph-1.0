"""Persistence for the circuit layer: additive `circuit_*` tables with a version column and a reversible migration.

Every row is DERIVED state (rebuilt bit-identically by replaying observations + recorded votes), so the down
migration is simply DROP of the circuit_* tables. Uses the engine's Store connection when there is one, otherwise a
private in-memory sqlite (so the API/benchmark work identically without a database)."""
import json
import sqlite3
import threading

from ..store import canon, sha, GENESIS_PREV
from .model import VERSION

SCHEMA_VERSION = 2
TABLES = ("circuit_state", "circuit_messages", "circuit_decisions", "circuit_memory", "circuit_weights",
          "circuit_lineage", "circuit_requests")
UP = """
CREATE TABLE IF NOT EXISTS circuit_state(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS circuit_messages(id INTEGER PRIMARY KEY AUTOINCREMENT, version INTEGER NOT NULL,
  chain_seq INTEGER NOT NULL, idx INTEGER NOT NULL, candidate_id TEXT NOT NULL, t INTEGER NOT NULL,
  kind TEXT NOT NULL, circuit TEXT NOT NULL, token TEXT, refs TEXT NOT NULL, detail TEXT NOT NULL,
  UNIQUE(chain_seq, idx));
CREATE TABLE IF NOT EXISTS circuit_decisions(seq INTEGER PRIMARY KEY, version INTEGER NOT NULL, prev TEXT NOT NULL,
  hash TEXT NOT NULL, type TEXT NOT NULL, t INTEGER NOT NULL, candidate_id TEXT, token TEXT, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS circuit_memory(id INTEGER PRIMARY KEY, version INTEGER NOT NULL, k TEXT NOT NULL UNIQUE,
  token TEXT NOT NULL, vec TEXT NOT NULL, ret_ppm INTEGER NOT NULL, cost_micro INTEGER NOT NULL,
  decision_obs INTEGER NOT NULL, closed_obs INTEGER NOT NULL, closed_ts INTEGER NOT NULL,
  source TEXT NOT NULL DEFAULT 'baseline');
CREATE TABLE IF NOT EXISTS circuit_weights(candidate_id TEXT PRIMARY KEY, version INTEGER NOT NULL, ghash TEXT NOT NULL,
  weights TEXT NOT NULL, updates INTEGER NOT NULL, updated_obs INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS circuit_lineage(id TEXT PRIMARY KEY, version INTEGER NOT NULL, parent_id TEXT,
  born_gen INTEGER NOT NULL, mutation TEXT NOT NULL, status TEXT NOT NULL, reason TEXT, genome TEXT NOT NULL,
  ghash TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS circuit_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, version INTEGER NOT NULL,
  token TEXT NOT NULL, candidate_id TEXT NOT NULL, decision_obs INTEGER NOT NULL, t INTEGER NOT NULL,
  attention_ppm INTEGER NOT NULL, specialists TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
  UNIQUE(token, candidate_id));
"""


def migrate_up(db):
    db.executescript(UP)
    db.execute("INSERT OR REPLACE INTO circuit_state(k,v) VALUES('schema_version',?)", (json.dumps(SCHEMA_VERSION),))


def migrate_down(db):
    """Reversible: removes every circuit_* table and nothing else."""
    for t in TABLES:
        db.execute("DROP TABLE IF EXISTS %s" % t)


class CircuitStore:
    def __init__(self, store=None):
        if store is not None:
            self.db, self.lock = store.db, store.lock
        else:
            self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
            self.db.row_factory = sqlite3.Row
            self.lock = threading.RLock()
        with self.lock:
            migrate_up(self.db)
            r = self.db.execute("SELECT v FROM circuit_state WHERE k='code_version'").fetchone()
            if r is not None and json.loads(r[0]) != VERSION:
                self.reset()                        # derived state of another code version: rebuild by replay
            self.db.execute("INSERT OR REPLACE INTO circuit_state(k,v) VALUES('code_version',?)", (json.dumps(VERSION),))
        self.mismatch = None

    def reset(self):
        with self.lock:
            migrate_down(self.db)
            migrate_up(self.db)
            self.db.execute("INSERT OR REPLACE INTO circuit_state(k,v) VALUES('code_version',?)", (json.dumps(VERSION),))

    # ---- state
    def set_state(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO circuit_state(k,v) VALUES(?,?)", (k, canon(v)))

    def get_state(self, k, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM circuit_state WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    # ---- hash chain (circuit_decisions)
    def chain_row(self, seq):
        with self.lock:
            return self.db.execute("SELECT * FROM circuit_decisions WHERE seq=?", (seq,)).fetchone()

    def chain_put(self, seq, prev, h, typ, t, cand, token, body):
        with self.lock:
            self.db.execute("INSERT INTO circuit_decisions(seq,version,prev,hash,type,t,candidate_id,token,body) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", (seq, VERSION, prev, h, typ, t, cand, token, body))

    def chain_rows(self, after=-1, limit=100000):
        with self.lock:
            return [dict(r) for r in self.db.execute(
                "SELECT * FROM circuit_decisions WHERE seq>? ORDER BY seq LIMIT ?", (after, limit))]

    # ---- events / messages
    def add_event(self, chain_seq, idx, cand, t, kind, circuit, token, refs, detail):
        with self.lock:
            cur = self.db.execute(
                "INSERT OR IGNORE INTO circuit_messages(version,chain_seq,idx,candidate_id,t,kind,circuit,token,refs,"
                "detail) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (VERSION, chain_seq, idx, cand, t, kind, circuit, token, canon(refs), canon(detail)))
        return cur.lastrowid if cur.rowcount else None

    def prune_events(self, keep=5000):
        with self.lock:
            m = self.db.execute("SELECT COALESCE(MAX(id),0) m FROM circuit_messages").fetchone()[0]
            self.db.execute("DELETE FROM circuit_messages WHERE id<=?", (m - keep,))

    def events_since(self, since=0, limit=100):
        with self.lock:
            rows = self.db.execute("SELECT * FROM circuit_messages WHERE id>? ORDER BY id LIMIT ?",
                                   (since, limit)).fetchall()
        return [{"id": r["id"], "t": r["t"], "kind": r["kind"], "circuit": r["circuit"], "token": r["token"],
                 "candidate_id": r["candidate_id"], "evidence_refs": json.loads(r["refs"]),
                 "detail": json.loads(r["detail"])} for r in rows]

    # ---- memory
    def memory_put(self, ep):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO circuit_memory(id,version,k,token,vec,ret_ppm,cost_micro,"
                            "decision_obs,closed_obs,closed_ts,source) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (ep["id"], VERSION, ep["key"], ep["token"], canon(ep["vec"]), ep["ret_ppm"],
                             ep["cost_micro"], ep["decision_obs"], ep["closed_obs"], ep["closed_ts"],
                             ep.get("source", "baseline")))

    def memory_del(self, ep_id):
        with self.lock:
            self.db.execute("DELETE FROM circuit_memory WHERE id=?", (ep_id,))

    # ---- weights / lineage
    def weights_put(self, cid, ghash, weights, updates, obs):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO circuit_weights VALUES(?,?,?,?,?,?)",
                            (cid, VERSION, ghash, canon(weights), updates, obs))

    def lineage_put(self, cid, parent, born_gen, mutation, status, reason, genome, ghash, meta=None):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO circuit_lineage VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (cid, VERSION, parent, born_gen, canon(mutation), status, reason, canon(genome), ghash,
                             canon(meta or {})))

    def load_weights(self):
        """Persisted learned weights {candidate_id: {'weights': {...}, 'updates': n, 'ghash': h}} (read-only view)."""
        with self.lock:
            rows = self.db.execute("SELECT candidate_id, ghash, weights, updates FROM circuit_weights").fetchall()
        return {r[0]: {"weights": json.loads(r[2]), "updates": r[3], "ghash": r[1]} for r in rows}

    def load_memory(self):
        """Persisted episodes (read-only view), ordered by id."""
        with self.lock:
            rows = self.db.execute("SELECT id,k,token,vec,ret_ppm,cost_micro,decision_obs,closed_obs,closed_ts,source "
                                   "FROM circuit_memory ORDER BY id").fetchall()
        return [{"id": r[0], "key": r[1], "token": r[2], "vec": json.loads(r[3]), "ret_ppm": r[4], "cost_micro": r[5],
                 "decision_obs": r[6], "closed_obs": r[7], "closed_ts": r[8], "source": r[9]} for r in rows]

    # ---- inference request queue (READ-ONLY for everyone else: nothing in circuits calls a provider)
    def request_put(self, token, cand, obs, t, attention_ppm, specialists):
        with self.lock:
            cur = self.db.execute("INSERT OR IGNORE INTO circuit_requests(version,token,candidate_id,decision_obs,t,"
                                  "attention_ppm,specialists) VALUES(?,?,?,?,?,?,?)",
                                  (VERSION, token, cand, obs, t, attention_ppm, canon(specialists)))
        return bool(cur.rowcount)

    def requests(self, status="pending", limit=100):
        """Pending requests merged per token (union of specialists, max attention): what the integration owner may
        later wire into a hosted-inference adapter (not part of this package)."""
        with self.lock:
            rows = self.db.execute("SELECT token,candidate_id,decision_obs,t,attention_ppm,specialists FROM "
                                   "circuit_requests WHERE status=? ORDER BY id", (status,)).fetchall()
        by = {}
        for r in rows:
            d = by.setdefault(r[0], {"token": r[0], "decision_obs": r[2], "t": r[3], "attention_ppm": 0,
                                     "specialists": set(), "candidates": []})
            d["attention_ppm"] = max(d["attention_ppm"], r[4])
            d["specialists"].update(json.loads(r[5]))
            d["candidates"].append(r[1])
        out = [dict(d, specialists=sorted(d["specialists"])) for d in by.values()]
        out.sort(key=lambda d: (-d["attention_ppm"], d["token"]))
        return out[:limit]


class Chain:
    """Hash chain over decision/learning/evolution records: hash = sha256(prev + canon(entry)). With a store, rows that
    already exist are VERIFIED (idempotent recovery); a mismatch disables persistence (never blocks the engine)."""

    def __init__(self, cstore=None):
        self.cstore = cstore
        self.head = GENESIS_PREV
        self.n = 0

    def append(self, typ, t, cand, token, body):
        entry = {"seq": self.n, "v": VERSION, "type": typ, "t": t, "cand": cand, "token": token, "body": body}
        c = canon(entry)
        h = sha(self.head + c)
        fresh = True
        if self.cstore is not None and self.cstore.mismatch is None:
            row = self.cstore.chain_row(self.n)
            if row is not None:
                fresh = False
                if row["hash"] != h:
                    self.cstore.mismatch = "chain seq %d" % self.n
            else:
                self.cstore.chain_put(self.n, self.head, h, typ, t, cand, token, c)
        seq = self.n
        self.head = h
        self.n += 1
        return seq, h, fresh
