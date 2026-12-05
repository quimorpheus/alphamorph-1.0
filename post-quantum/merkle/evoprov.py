"""PQR-4 reference prototype: evolutionary-provenance checkpoints over AlphaMorph hash-chained ledgers and unchained row logs.

Specification: PQR-4 (post-quantum/spec/EVOLUTIONARY-PROVENANCE.md). Stdlib only, Python >= 3.9. This module never signs (signing is the
PQR-2 OPS key set over the PQR-3 DSSE envelope), never writes an engine database and is never a replay input. It:
  * re-verifies chained logs (store.py format: hash = sha256(prev + canonical(entry)), GENESIS_PREV = '0'*64);
  * adapts UNCHAINED tables as ordered (source_id, row_sha) sequences (row index = leaf position; the source id is bound
    inside the leaf; legitimate AUTOINCREMENT holes are reported, never treated as omissions or as errors);
  * wraps each existing row identifier in a domain-separated leaf and keeps one RFC 9162 SHA-256 tree per log;
  * builds statements in the SHARED PQR-3/PQR-4 checkpoint schema (attestation_date, scope_of_assurance,
    attestor.keyset_id; Merkle roots under the digest key rfc9162_sha256, never labelled sha256);
  * verifies statement logs strictly against a CALLER-PINNED policy (origin, families, modes, kinds, key sets);
  * classifies cross-view conflicts without calling an invalid or missing proof "equivocation".

Properties: shared statement schema; strict statement-log verifier; atomic staged commit; composed disclosure
verification; conflict classes; row-log adapters and completeness status.
On any failed check the attestor raises Refusal and its state is unchanged.
"""
import base64
import hashlib
import hmac
import json
import random
import re
import struct

from rfc9162 import Tree, verify_consistency, verify_inclusion

SPEC = "PQR-4/2"
PREDICATE_TYPE = "urn:alphamorph:attestation:evolution-checkpoint:v1"   # = PQR-2 OPS role ceiling
STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
PAYLOAD_TYPE = "application/vnd.in-toto+json"
TREE_ALG = "rfc9162-sha256"
LEAF_FORMAT = "AMPQR4/v1"
GENESIS_PREV = "0" * 64
ROOT_KEY = "rfc9162_sha256"            # DigestSet key for Merkle roots: a tree root is NOT the SHA-256 of any artifact
SCOPE_SENTENCE = ("A valid attestation proves that a trusted key asserted specific data. It does not establish "
                  "scientific validity, correct experimental execution or profitability.")   # = PQR-3 SCOPE_SENTENCE
DISCLAIMER = SCOPE_SENTENCE            # backwards-compatible alias
KINDS = ("chain", "rowlog", "state")
STATUSES = ("normal", "withheld")
COMPLETENESS = ("checked_against_independent_head_report", "unverified_no_independent_head_report", "not_applicable")

DS_LEAF = b"AMPQR4/v1/leaf\x00"
DS_LEAF_COMMIT = b"AMPQR4/v1/leaf-commit\x00"
DS_SALT = b"AMPQR4/v1/salt\x00"
DS_HEAD_COMMIT = b"AMPQR4/v1/head-commit\x00"
DS_STATEMENT_LEAF = b"AMPQR4/v1/statement\x00"
DS_LEAFSTREAM = b"AMPQR4/v1/leafstream-sha3-512\x00"
DS_ROWLOG = b"AMPQR4/v1/rowlog-entry\x00"
MODES = {"public": 1, "salted": 2}
MAX_SAFE_INT = 2 ** 53 - 1
SAMPLED_INCLUSION = 8
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX128 = re.compile(r"^[0-9a-f]{128}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOG_ID = re.compile(r"^([a-z][a-z0-9_/]{0,63})#([1-9][0-9]{0,5})$")


class Refusal(Exception):
    """The attestor refuses to produce a statement. `code` is a stable machine-readable reason."""

    def __init__(self, code, detail="", log_id=None, extra=None):
        Exception.__init__(self, "%s: %s" % (code, detail))
        self.code, self.detail, self.log_id, self.extra = code, detail, log_id, extra or {}


# ------------------------------------------------------------------ canonical serialisation
def canon(obj):
    """Identical to degenbrain.store.canon (sorted keys, no whitespace, ASCII escapes)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha_hex(s):
    """Identical to degenbrain.store.sha."""
    return hashlib.sha256(s.encode()).hexdigest()


def _check_canonical_value(v, path="$"):
    """Statements are restricted to the JSON subset on which canon() equals RFC 8785 (JCS)."""
    if v is None or isinstance(v, bool):
        return
    if isinstance(v, int):
        if abs(v) > MAX_SAFE_INT:
            raise ValueError("%s: integer outside JCS-safe range" % path)
        return
    if isinstance(v, float):
        raise ValueError("%s: floats are not allowed in statements" % path)
    if isinstance(v, str):
        try:
            v.encode("ascii")
        except UnicodeEncodeError:
            raise ValueError("%s: non-ASCII string" % path)
        return
    if isinstance(v, list):
        for i, x in enumerate(v):
            _check_canonical_value(x, "%s[%d]" % (path, i))
        return
    if isinstance(v, dict):
        for k, x in v.items():
            if not isinstance(k, str):
                raise ValueError("%s: non-string key" % path)
            _check_canonical_value(k, path + ".<key>")
            _check_canonical_value(x, "%s.%s" % (path, k))
        return
    raise ValueError("%s: unsupported type %s" % (path, type(v).__name__))


def statement_bytes(stmt):
    _check_canonical_value(stmt)
    return canon(stmt).encode("ascii")


def digests(payload):
    return {"sha256": hashlib.sha256(payload).hexdigest(), "sha3_512": hashlib.sha3_512(payload).hexdigest()}


def _ascii_text(x, what, maxlen=512):
    if not isinstance(x, str) or not x or len(x) > maxlen:
        raise Refusal("bad_input", "%s must be a non-empty string <= %d chars" % (what, maxlen))
    try:
        x.encode("ascii")
    except UnicodeEncodeError:
        raise Refusal("bad_input", "%s must be ASCII" % what)
    if "\n" in x or "\r" in x:
        raise Refusal("bad_input", "%s must be one line" % what)
    return x


# ------------------------------------------------------------------ leaves
def _lp(b):
    if len(b) > 0xFFFF:
        raise ValueError("field too long")
    return struct.pack(">H", len(b)) + b


def derive_salt(k_salt, log_id, seq):
    if not isinstance(k_salt, bytes) or len(k_salt) != 32:
        raise ValueError("K_salt must be 32 bytes")
    return hmac.new(k_salt, DS_SALT + _lp(log_id.encode("ascii")) + struct.pack(">Q", seq), hashlib.sha256).digest()


def leaf_commit(row_hash_hex, mode, salt=None):
    raw = bytes.fromhex(row_hash_hex)
    if len(raw) != 32:
        raise ValueError("row hash must be 32 bytes")
    if mode == "public":
        return raw
    if mode == "salted":
        if not isinstance(salt, bytes) or len(salt) != 32:
            raise ValueError("salted leaf needs a 32-byte salt")
        return hashlib.sha256(DS_LEAF_COMMIT + salt + raw).digest()
    raise ValueError("mode")


def leaf_input(log_id, seq, commit, mode):
    if not (0 <= seq < 2 ** 64):
        raise ValueError("seq")
    return (DS_LEAF + b"\x01" + _lp(log_id.encode("ascii")) + struct.pack(">Q", seq) + bytes([MODES[mode]])
            + bytes([len(commit)]) + commit)


def rowlog_entry_hash(source_id, row_sha_hex):
    """Row-log entry identifier: binds the SOURCE id (e.g. observations.id, which has legitimate AUTOINCREMENT holes)
    to the existing row identifier (e.g. an observation row sha). The leaf position is the row index in source-id order."""
    if not isinstance(source_id, int) or not (0 <= source_id < 2 ** 63):
        raise ValueError("source id")
    raw = bytes.fromhex(row_sha_hex)
    if len(raw) != 32:
        raise ValueError("row sha")
    return hashlib.sha256(DS_ROWLOG + struct.pack(">Q", source_id) + raw).hexdigest()


def salt_key_id(k_salt):
    """Public identifier of a K_salt (hash of a 256-bit secret: no dictionary risk). Tells an auditor which escrowed key
    (or retained opening set) is needed to open leaves of a log instance."""
    return hashlib.sha256(b"AMPQR4/v1/salt-key-id\x00" + k_salt).hexdigest()


def head_commit(head_hex, salt):
    return hashlib.sha256(DS_HEAD_COMMIT + salt + bytes.fromhex(head_hex)).hexdigest()


def statement_leaf_input(payload):
    return DS_STATEMENT_LEAF + payload


def leafstream_sha3_512(log_id, leaf_inputs):
    h = hashlib.sha3_512(DS_LEAFSTREAM + _lp(log_id.encode("ascii")))
    n = 0
    for x in leaf_inputs:
        h.update(struct.pack(">I", len(x)) + x)
        n += 1
    h.update(struct.pack(">Q", n))
    return h.hexdigest()


# ------------------------------------------------------------------ adapters
def verify_chain(rows, genesis=GENESIS_PREV):
    """Chained logs (store.py / circuits Chain format). rows ordered by seq. Returns the row hashes."""
    hashes = []
    prev = genesis
    for i, r in enumerate(rows):
        seq = r["seq"]
        if seq < i:
            raise Refusal("duplicate_seq", "seq %d repeated at position %d" % (seq, i))
        if seq > i:
            raise Refusal("sequence_gap", "expected seq %d, found %d" % (i, seq))
        if r["prev"] != prev:
            raise Refusal("broken_link", "seq %d prev does not equal hash of seq %d" % (seq, seq - 1))
        if sha_hex(prev + r["body"]) != r["hash"]:
            raise Refusal("row_hash_mismatch", "seq %d" % seq)
        hashes.append(r["hash"])
        prev = r["hash"]
    return hashes


def adapt_rowlog(rows, prev_last_id=None):
    """Unchained row logs: rows = [(source_id, row_sha_hex)] in source-id order. Source ids must be strictly increasing
    (duplicates/reordering refused). Holes are counted, not refused: AUTOINCREMENT + INSERT OR IGNORE legitimately skips
    ids. Returns (entry hashes, stats)."""
    out, last, holes = [], None, 0
    for sid, rsha in rows:
        if not isinstance(sid, int):
            raise Refusal("bad_source_id", repr(sid))
        if last is not None:
            if sid <= last:
                raise Refusal("source_id_not_increasing", "%d after %d" % (sid, last))
            holes += sid - last - 1
        out.append(rowlog_entry_hash(sid, rsha))
        last = sid
    return out, {"ids": [r[0] for r in rows], "holes_total": holes}


# ------------------------------------------------------------------ snapshot integrity token
class IntegrityReport:
    """Produced ONLY by snapshot_io.verify_snapshot after it actually checked the sidecar SHA-256 over the .gz bytes,
    the gzip CRC/ISIZE and SQLite quick_check. A caller boolean is not accepted."""
    __slots__ = ("sidecar_sha256_ok", "gzip_ok", "quick_check_ok", "gz_sha256", "db_bytes")

    def __init__(self, sidecar_sha256_ok, gzip_ok, quick_check_ok, gz_sha256, db_bytes):
        self.sidecar_sha256_ok, self.gzip_ok, self.quick_check_ok = sidecar_sha256_ok, gzip_ok, quick_check_ok
        self.gz_sha256, self.db_bytes = gz_sha256, db_bytes

    @property
    def verified(self):
        return self.sidecar_sha256_ok is True and self.gzip_ok is True and self.quick_check_ok is True


# ------------------------------------------------------------------ statement construction (shared schema)
def family_entry(log_id, family, mode, kind, size, root_hex, old_size, head_hex, salt_for_head, completeness,
                 source_ids=None, status="normal", withheld=None, leafstream=None, extra=None, key_id=None):
    new = size - old_size
    f = {"log_id": log_id, "family": family, "mode": mode, "kind": kind, "status": status, "size": size,
         "root": root_hex, "new_leaves": new, "first_seq": old_size if new > 0 else None,
         "last_seq": size - 1 if new > 0 else None, "consistency_from": old_size, "completeness": completeness,
         "source_ids": source_ids}
    if status == "withheld" or size == 0:
        f["head"], f["head_commit"] = None, None
    elif mode == "public":
        f["head"], f["head_commit"] = head_hex, None
    else:
        f["head"], f["head_commit"] = None, head_commit(head_hex, salt_for_head)
    if key_id is not None:
        f["salt_key_id"] = key_id
    if withheld is not None:
        f["withheld"] = withheld
    if leafstream is not None:
        f["leafstream_sha3_512"] = leafstream
    if extra:
        f.update(extra)
    return f


def build_statement(origin, prev_payloads, epoch, families, closed_logs, opened_logs, keyset_id, attestation_date,
                    software, stmt_tree=None):
    """Shared checkpoint schema. `epoch` = {"id", "kind", ...claims}. Returns canonical payload bytes (validated)."""
    if stmt_tree is None:
        stmt_tree = Tree()
        for p in prev_payloads:
            stmt_tree.append(statement_leaf_input(p))
    prev = None
    if prev_payloads:
        d = digests(prev_payloads[-1])
        prev = {"statement_seq": len(prev_payloads) - 1, "sha256": d["sha256"], "sha3_512": d["sha3_512"]}
    fams = sorted(families, key=lambda f: f["log_id"])
    pred = {"spec": SPEC, "origin": origin, "statement_seq": len(prev_payloads), "prev": prev, "epoch": epoch,
            "attestation_date": attestation_date, "attestor": {"keyset_id": keyset_id},
            "scope_of_assurance": SCOPE_SENTENCE,
            "statement_log": {"size": stmt_tree.size, "root": stmt_tree.root().hex()},
            "tree_alg": TREE_ALG, "leaf_format": LEAF_FORMAT, "families": fams,
            "closed_logs": sorted(closed_logs, key=lambda c: c["log_id"]),
            "opened_logs": sorted(opened_logs, key=lambda o: o["log_id"]), "software": software}
    subjects = [{"name": "%s/%s@%d" % (origin, f["log_id"], f["size"]), "digest": {ROOT_KEY: f["root"]}}
                for f in fams if f["size"] > 0]
    if not subjects:
        subjects = [{"name": "%s/statement-log@%d" % (origin, stmt_tree.size),
                     "digest": {ROOT_KEY: stmt_tree.root().hex()}}]
    stmt = {"_type": STATEMENT_TYPE, "subject": subjects, "predicateType": PREDICATE_TYPE, "predicate": pred}
    payload = statement_bytes(stmt)
    parse(payload)
    return payload


# ------------------------------------------------------------------ attestor (in-memory reference)
class _Log:
    __slots__ = ("log_id", "family", "mode", "kind", "tree", "head", "closed", "last_id")

    def __init__(self, log_id, family, mode, kind):
        self.log_id, self.family, self.mode, self.kind = log_id, family, mode, kind
        self.tree, self.head, self.closed, self.last_id = Tree(), GENESIS_PREV, False, None


def _copy_tree(t):
    c = Tree()
    c.levels = [bytearray(b) for b in t.levels]
    c.size = t.size
    return c


class Attestor:
    """`logs`: {log_id: (family, mode[, kind])}, kind in chain|rowlog|state (default chain). `k_salt`: 32-byte secret.
    `keyset_id`: the PQR-2 OPS key set that will sign (placeholder string in tests). Epochs are integers."""

    def __init__(self, origin, logs, k_salt=None, software=None, keyset_id="sha256:" + "0" * 64,
                 attestation_date="1970-01-01"):
        _ascii_text(origin, "origin", 128)
        self.origin = origin
        self.logs = {}
        for lid, spec in logs.items():
            fam, mode = spec[0], spec[1]
            kind = spec[2] if len(spec) > 2 else "chain"
            m = LOG_ID.match(lid)
            if not m or m.group(1) != fam or mode not in MODES or kind not in KINDS:
                raise ValueError("bad log spec %r" % lid)
            self.logs[lid] = _Log(lid, fam, mode, kind)
        self.k_salt = dict(k_salt) if isinstance(k_salt, dict) else k_salt     # bytes, or {log_id: bytes} (rotation)
        for l in self.logs.values():
            if l.mode == "salted":
                k = self._key(l.log_id)
                if not isinstance(k, bytes) or len(k) != 32:
                    raise ValueError("salted log %s needs a 32-byte K_salt" % l.log_id)
        _check_canonical_value(software or {})
        self.software = software or {}
        _ascii_text(keyset_id, "keyset_id", 128)
        self.keyset_id = keyset_id
        if not DATE.match(attestation_date):
            raise ValueError("attestation_date")
        self.attestation_date = attestation_date
        self.stmt_tree = Tree()
        self.statements = []
        self.last_epoch = None
        self._committed_keys = None
        self.pending_closures = {}          # log_id -> closure decision (operator intent, applied atomically)
        self.ever = set(self.logs)          # every log id ever registered (never reusable)
        self.opened_pending = {lid: "first_seen" for lid in self.logs}

    def policy(self):
        fams = {}
        for l in self.logs.values():
            fams[l.family] = {"mode": l.mode, "kind": l.kind}
        return {"origin": self.origin, "families": fams, "keyset_ids": {self.keyset_id}}

    # ---- helpers
    def _key(self, log_id):
        if isinstance(self.k_salt, dict):
            return self.k_salt.get(log_id)
        return self.k_salt

    def _salt(self, log, seq):
        return derive_salt(self._key(log.log_id), log.log_id, seq) if log.mode == "salted" else None

    def _leaf(self, log, seq, row_hash):
        return leaf_input(log.log_id, seq, leaf_commit(row_hash, log.mode, self._salt(log, seq)), log.mode)

    def _check_epoch(self, epoch):
        if not isinstance(epoch, int) or isinstance(epoch, bool):
            raise Refusal("bad_epoch", repr(epoch))
        if self.last_epoch is not None and epoch <= self.last_epoch:
            raise Refusal("epoch_not_increasing", "%d <= %d" % (epoch, self.last_epoch))
        if self.last_epoch is not None and epoch != self.last_epoch + 1:
            raise Refusal("missing_epochs", "epochs %d..%d need explicit gap statements" % (self.last_epoch + 1, epoch - 1))

    def _commit(self, payload, epoch):
        self.statements.append(payload)
        self.stmt_tree.append(statement_leaf_input(payload))
        self.last_epoch = epoch

    # ---- operations
    def close_log(self, log_id, reason, new_log_id=None, authorisation=None, new_k_salt=None):
        """Declared re-genesis intent (operator decision). Validated now, APPLIED atomically by the next
        successful attest(). The successor id must be new (never used), of the same family, and starts at size 0."""
        log = self.logs.get(log_id)
        if log is None or log.closed or log_id in self.pending_closures:
            raise Refusal("bad_close", "%s is not an active log" % log_id)
        _ascii_text(reason, "close reason")
        if new_log_id is not None:
            m = LOG_ID.match(new_log_id) if isinstance(new_log_id, str) else None
            if not m or m.group(1) != log.family:
                raise Refusal("bad_close", "successor must be <family>#<n> of the same family")
            if new_log_id in self.ever or any(c.get("successor") == new_log_id for c in self.pending_closures.values()):
                raise Refusal("bad_close", "successor id %s already used" % new_log_id)
        if authorisation is not None:
            _check_canonical_value(authorisation)
        if new_k_salt is not None and (not isinstance(new_k_salt, bytes) or len(new_k_salt) != 32):
            raise Refusal("bad_close", "new K_salt must be 32 bytes")
        if new_log_id and log.mode == "salted" and new_k_salt is None and isinstance(self.k_salt, dict) \
                and new_log_id not in self.k_salt:
            raise Refusal("bad_close", "successor needs a K_salt")
        self.pending_closures[log_id] = {"reason": reason, "successor": new_log_id, "authorisation": authorisation,
                                         "new_k_salt": new_k_salt}

    def attest(self, epoch, snapshot, archival=False, withhold=None, sample_seed=None):
        """snapshot = {"integrity": IntegrityReport, "logs": {log_id: rows}, "min_size": {log_id: n} (independent head
        report, optional), "epoch_info": {...signer claims}}. Rows: chain -> [{"seq","prev","hash","body"}];
        rowlog -> [(source_id, row_sha_hex)]; state -> [table_content_sha_hex] (one per night).
        Returns (payload, proofs). Raises Refusal; NOTHING is mutated unless the full payload was built and checked."""
        self._check_epoch(epoch)
        withhold = dict(withhold or {})
        info = snapshot.get("epoch_info") or {}
        if not isinstance(info, dict) or set(info) & {"id", "kind", "archival", "gap_reason"}:
            raise Refusal("bad_epoch_info", "epoch_info may not set reserved keys")
        try:
            _check_canonical_value(info)
        except ValueError as e:
            raise Refusal("bad_epoch_info", str(e))
        for lid, reason in withhold.items():
            if lid not in self.logs or self.logs[lid].closed or lid in self.pending_closures:
                raise Refusal("bad_withhold", lid)
            _ascii_text(reason, "withhold reason")
        integ = snapshot.get("integrity")
        if not isinstance(integ, IntegrityReport) or not integ.verified:
            raise Refusal("snapshot_integrity", "snapshot integrity was not verified by snapshot_io.verify_snapshot")
        # stage: successors of pending closures
        succ = {}
        key_overlay = {}
        for lid, c in self.pending_closures.items():
            if c["successor"] and c.get("new_k_salt") is not None:
                key_overlay[c["successor"]] = c["new_k_salt"]
        saved_keys = self.k_salt
        if key_overlay:
            base = dict(saved_keys) if isinstance(saved_keys, dict) else {l: saved_keys for l in self.ever}
            if not isinstance(saved_keys, dict):
                for lid, c in self.pending_closures.items():
                    if c["successor"] and c["successor"] not in key_overlay:
                        base[c["successor"]] = saved_keys
            base.update(key_overlay)
            self.k_salt = base
        try:
            return self._attest_staged(epoch, snapshot, archival, withhold, sample_seed, info, succ)
        finally:
            if self._committed_keys is None:
                self.k_salt = saved_keys
            else:
                self.k_salt = self._committed_keys
            self._committed_keys = None

    def _attest_staged(self, epoch, snapshot, archival, withhold, sample_seed, info, succ):
        self._committed_keys = None
        work = {lid: l for lid, l in self.logs.items() if not l.closed and lid not in self.pending_closures}
        for lid, c in self.pending_closures.items():
            if c["successor"]:
                s = _Log(c["successor"], self.logs[lid].family, self.logs[lid].mode, self.logs[lid].kind)
                succ[s.log_id] = s
                work[s.log_id] = s
        opened = [{"log_id": lid, "reason": r, "predecessor": None} for lid, r in self.opened_pending.items()]
        for lid, c in self.pending_closures.items():
            if c["successor"]:
                opened.append({"log_id": c["successor"], "reason": "declared_regenesis", "predecessor": lid})
        staged = []
        for lid in sorted(work):
            log = work[lid]
            if lid in withhold:
                continue
            rows = snapshot.get("logs", {}).get(lid)
            if rows is None:
                raise Refusal("log_missing", lid, lid)
            stats = None
            if log.kind == "chain":
                hashes = verify_chain(rows)
            elif log.kind == "rowlog":
                hashes, stats = adapt_rowlog(rows)
            else:                                   # STATE-AS-FOUND: one leaf per night, no history to re-check
                if not isinstance(rows, str) or not HEX64.match(rows):
                    raise Refusal("bad_state_leaf", lid, lid)
                old = log.tree.size
                ext = _copy_tree(log.tree)
                ext.append(self._leaf(log, old, rows))
                staged.append((log, {old: rows}, ext, None, "not_applicable", None))
                continue
            n, old = len(hashes), log.tree.size
            need = snapshot.get("min_size", {}).get(lid)
            if need is not None and n < need:
                raise Refusal("incomplete_snapshot", "%s has %d rows, independent head report says >= %d" % (lid, n, need), lid)
            if n < old:
                raise Refusal("rollback", "%s shrank %d -> %d" % (lid, old, n), lid)
            if old and hashes[old - 1] != log.head:
                raise Refusal("fork_or_rewrite", "%s row %d no longer has the attested head" % (lid, old - 1), lid)
            if old:
                t = Tree()
                for i in range(old):
                    t.append(self._leaf(log, i, hashes[i]))
                if t.root() != log.tree.root():
                    raise Refusal("prefix_root_mismatch", lid, lid)
            if log.kind == "rowlog" and old and stats["ids"][old - 1] != log.last_id:
                raise Refusal("fork_or_rewrite", "%s attested last source id moved" % lid, lid)
            ext = _copy_tree(log.tree)
            for i in range(old, n):
                ext.append(self._leaf(log, i, hashes[i]))
            src = None
            if log.kind == "rowlog" and n > old:
                ids = stats["ids"]
                first_new, last_new = ids[old], ids[n - 1]
                holes = (last_new - first_new + 1) - (n - old) + (first_new - log.last_id - 1 if log.last_id is not None else 0)
                src = {"first_new_id": first_new, "last_new_id": last_new, "unexplained_id_holes": holes,
                       "semantics": "leaf index = row position in source-id order; holes are reported, not asserted as omissions"}
            staged.append((log, hashes, ext, src, "checked_against_independent_head_report" if need is not None
                           else "unverified_no_independent_head_report",
                           stats["ids"][-1] if stats and stats["ids"] else log.last_id))
        # self-checks on the candidate trees (consistency + sampled inclusion), all before any mutation
        rnd = random.Random(epoch if sample_seed is None else sample_seed)
        families, proofs = [], {}
        for log, hashes, ext, src, compl, last_id in staged:
            old_size, n = log.tree.size, ext.size
            cons = ext.consistency_proof(old_size, n) if 0 < old_size < n else []
            if old_size and not verify_consistency(old_size, n, log.tree.root(), ext.root(), cons):
                raise Refusal("self_check_consistency", log.log_id, log.log_id)
            root = ext.root()
            for _ in range(SAMPLED_INCLUSION if n else 0):
                m = rnd.randrange(n) if log.kind != "state" else n - 1
                if not verify_inclusion(ext.leaf_hash(self._leaf(log, m, hashes[m])), m, n, ext.inclusion_proof(m, n), root):
                    raise Refusal("self_check_inclusion", log.log_id, log.log_id)
            head = hashes[n - 1] if n else GENESIS_PREV
            ls = (leafstream_sha3_512(log.log_id, (self._leaf(log, i, hashes[i]) for i in range(n)))
                  if archival and log.kind != "state" else None)
            k = self._key(log.log_id) if log.mode == "salted" else None
            families.append(family_entry(log.log_id, log.family, log.mode, log.kind, n, root.hex(), old_size, head,
                                         derive_salt(k, log.log_id + "#head", n) if k else None,
                                         compl, source_ids=src, leafstream=ls, key_id=salt_key_id(k) if k else None))
            proofs[log.log_id] = {"from": old_size, "to": n, "consistency": [p.hex() for p in cons]}
        for lid in sorted(withhold):
            log = self.logs[lid]
            families.append(family_entry(lid, log.family, log.mode, log.kind, log.tree.size, log.tree.root().hex(),
                                         log.tree.size, None, None, "not_applicable", status="withheld",
                                         withheld=withhold[lid]))
        closed = []
        for lid, c in sorted(self.pending_closures.items()):
            log = self.logs[lid]
            closed.append({"log_id": lid, "final_size": log.tree.size, "final_root": log.tree.root().hex(),
                           "reason": c["reason"], "successor": c["successor"], "predecessor_rows_carried": False,
                           "authorisation": c["authorisation"]})
        epoch_obj = dict(info, id=epoch, kind="normal", archival=bool(archival))
        try:
            payload = build_statement(self.origin, self.statements, epoch_obj, families, closed, opened, self.keyset_id,
                                      self.attestation_date, self.software, _copy_tree(self.stmt_tree))
        except ValueError as e:
            raise Refusal("bad_statement", str(e))
        res = verify_log(self.statements + [payload], None, self.policy_with(succ))
        if res["status"] == "FAIL":
            raise Refusal("self_check_statement_log", str(res["problems"][:3]))
        # ---- atomic commit (no exception paths below)
        for log, hashes, ext, src, compl, last_id in staged:
            log.tree, log.head = ext, (hashes[ext.size - 1] if ext.size else GENESIS_PREV)
            if log.kind == "rowlog":
                log.last_id = last_id
        for lid, c in self.pending_closures.items():
            self.logs[lid].closed = True
        for s in succ.values():
            self.logs[s.log_id] = s
            self.ever.add(s.log_id)
        self.pending_closures = {}
        self.opened_pending = {}
        self._committed_keys = self.k_salt
        self._commit(payload, epoch)
        return payload, proofs

    def policy_with(self, extra_logs):
        p = self.policy()
        for l in extra_logs.values():
            p["families"].setdefault(l.family, {"mode": l.mode, "kind": l.kind})
        return p

    def gap(self, epoch, reason):
        """Explicit statement that epoch `epoch` was NOT attested (asserts no data; never back-dates later rows)."""
        self._check_epoch(epoch)
        _ascii_text(reason, "gap reason")
        payload = build_statement(self.origin, self.statements, {"id": epoch, "kind": "gap", "gap_reason": reason},
                                  [], [], [], self.keyset_id, self.attestation_date, self.software,
                                  _copy_tree(self.stmt_tree))
        self._commit(payload, epoch)
        return payload

    def inclusion(self, log_id, seq, size=None):
        log = self.logs[log_id]
        size = log.tree.size if size is None else size
        return [p.hex() for p in log.tree.inclusion_proof(seq, size)]

    def disclose(self, log_id, seq, row_hash):
        """Leaf opening for one row: row identifier + per-leaf salt (salted logs) + inclusion proof. Revealing this salt
        reveals nothing about other leaves (PRF)."""
        log = self.logs[log_id]
        salt = self._salt(log, seq)
        return {"log_id": log_id, "seq": seq, "row_hash": row_hash, "mode": log.mode,
                "salt": salt.hex() if salt else None, "size": log.tree.size, "proof": self.inclusion(log_id, seq)}


# ------------------------------------------------------------------ public verification
def _no_dupes(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key %r" % k)
        d[k] = v
    return d


def _no_float(x):
    raise ValueError("float %s" % x)


def parse(payload):
    """Strict parse: ASCII, no duplicate keys, no floats/NaN, byte-identical to canonical form."""
    stmt = json.loads(payload.decode("ascii"), object_pairs_hook=_no_dupes, parse_float=_no_float,
                      parse_constant=_no_float)
    if statement_bytes(stmt) != payload:
        raise ValueError("payload is not in canonical form")
    if stmt.get("_type") != STATEMENT_TYPE or stmt.get("predicateType") != PREDICATE_TYPE:
        raise ValueError("not a PQR-4 statement")
    return stmt


def verify_disclosure(disc, statement_payload, row=None):
    """Verify one opened leaf against a statement whose PQR-3 envelope was verified first (outside this function).
    row (optional, composed check): chain -> {"prev", "body"}: requires sha256(prev+body) == row_hash;
    rowlog -> {"source_id", "row_sha"}: requires rowlog_entry_hash(source_id, row_sha) == row_hash."""
    st = parse(statement_payload)["predicate"]
    fam = [f for f in st["families"] if f["log_id"] == disc["log_id"]]
    if len(fam) != 1 or fam[0]["size"] != disc["size"] or fam[0].get("status", "normal") != "normal":
        return False
    if row is not None:
        if fam[0]["kind"] == "chain" and sha_hex(row["prev"] + row["body"]) != disc["row_hash"]:
            return False
        if fam[0]["kind"] == "rowlog" and rowlog_entry_hash(row["source_id"], row["row_sha"]) != disc["row_hash"]:
            return False
    salt = bytes.fromhex(disc["salt"]) if disc["salt"] else None
    try:
        li = leaf_input(disc["log_id"], disc["seq"], leaf_commit(disc["row_hash"], fam[0]["mode"], salt), fam[0]["mode"])
    except ValueError:
        return False
    lh = hashlib.sha256(b"\x00" + li).digest()
    return verify_inclusion(lh, disc["seq"], disc["size"], [bytes.fromhex(p) for p in disc["proof"]],
                            bytes.fromhex(fam[0]["root"]))


PRED_KEYS = {"spec", "origin", "statement_seq", "prev", "epoch", "attestation_date", "attestor", "scope_of_assurance",
             "statement_log", "tree_alg", "leaf_format", "families", "closed_logs", "opened_logs", "software"}
FAM_REQ = {"log_id", "family", "mode", "kind", "status", "size", "root", "new_leaves", "first_seq", "last_seq",
           "consistency_from", "completeness", "source_ids", "head", "head_commit"}
FAM_OPT = {"withheld", "leafstream_sha3_512", "withheld_observed", "withheld_authorisation", "salt_key_id"}
CLOSED_KEYS = {"log_id", "final_size", "final_root", "reason", "successor", "predecessor_rows_carried", "authorisation"}
CLOSED_OPT = {"observed"}
OPENED_KEYS = {"log_id", "reason", "predecessor"}


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def _eq(a, b):
    """Type-strict structural equality: unlike Python ==, JSON true/false never equals 1/0 (strict integers: statement_seq,
    prev.statement_seq, statement_log.size, final_size, first_seq/last_seq must be integers, not booleans)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_eq(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_eq(x, y) for x, y in zip(a, b))
    return a == b


def verify_log(payloads, proofs_by_stmt, policy):
    """Strict verification of a statement sequence (signatures verified beforehand, outside this function).
    policy (caller-pinned, REQUIRED): {"origin": str, "families": {family: {"mode", "kind"}}, "keyset_ids": set|None}.
    Returns {"status": PASS | UNVERIFIED_CONSISTENCY | FAIL, "problems": [(i, code, detail)], "unverified": [...]}.
    PASS requires a verifying consistency proof for EVERY growth of a previously non-empty log."""
    if not isinstance(policy, dict) or "origin" not in policy or "families" not in policy:
        raise ValueError("verify_log requires a caller-pinned policy")
    problems, unverified = [], []
    t = Tree()
    last = {}                 # log_id -> (size, root)
    active, closed, ever = set(), set(), set()
    fam_instances = {}
    prev_epoch, prev_payload = None, None

    def bad(i, code, detail=None):
        problems.append((i, code, detail))

    for i, p in enumerate(payloads):
        try:
            stmt = parse(p)
        except (ValueError, UnicodeDecodeError) as e:
            bad(i, "malformed", str(e))
            break
        if set(stmt) != {"_type", "subject", "predicateType", "predicate"}:
            bad(i, "schema_statement_keys")
            break
        st = stmt["predicate"]
        if not isinstance(st, dict) or set(st) != PRED_KEYS:
            bad(i, "schema_predicate_keys", sorted(set(st) ^ PRED_KEYS) if isinstance(st, dict) else None)
            break
        if st["origin"] != policy["origin"]:
            bad(i, "origin_not_pinned", st["origin"])
        if st["spec"] != SPEC or st["tree_alg"] != TREE_ALG or st["leaf_format"] != LEAF_FORMAT:
            bad(i, "schema_constants")
        if st["scope_of_assurance"] != SCOPE_SENTENCE:
            bad(i, "scope_of_assurance")
        if not isinstance(st["attestation_date"], str) or not DATE.match(st["attestation_date"]):
            bad(i, "attestation_date")
        if not isinstance(st["attestor"], dict) or set(st["attestor"]) != {"keyset_id"} or \
                not isinstance(st["attestor"]["keyset_id"], str):
            bad(i, "attestor_keyset_id")
        elif policy.get("keyset_ids") is not None and st["attestor"]["keyset_id"] not in policy["keyset_ids"]:
            bad(i, "keyset_not_pinned")
        if not _eq(st["statement_seq"], i):
            bad(i, "statement_seq", st["statement_seq"])
        exp_prev = None if prev_payload is None else digests(prev_payload)
        if exp_prev is None and st["prev"] is not None:
            bad(i, "prev_on_genesis")
        if exp_prev is not None and not _eq(st["prev"], {"statement_seq": i - 1, "sha256": exp_prev["sha256"],
                                                          "sha3_512": exp_prev["sha3_512"]}):
            bad(i, "prev_digest")
        if not _eq(st["statement_log"], {"size": t.size, "root": t.root().hex()}):
            bad(i, "statement_log_root")
        ep = st["epoch"]
        if not isinstance(ep, dict) or not _is_int(ep.get("id")) or ep.get("kind") not in ("normal", "gap"):
            bad(i, "schema_epoch")
            break
        if prev_epoch is not None and ep["id"] != prev_epoch + 1:
            bad(i, "epoch_not_contiguous", (prev_epoch, ep["id"]))
        prev_epoch = ep["id"]
        fams, cls, ops = st["families"], st["closed_logs"], st["opened_logs"]
        if not all(isinstance(x, list) for x in (fams, cls, ops)):
            bad(i, "schema_lists")
            break
        if ep["kind"] == "gap":
            if fams or cls or ops or not isinstance(ep.get("gap_reason"), str):
                bad(i, "gap_with_data")
        ids = [f.get("log_id") if isinstance(f, dict) else None for f in fams]
        if len(set(ids)) != len(ids):
            bad(i, "duplicate_family")
        opened_now = {}
        for o in ops:
            if not isinstance(o, dict) or set(o) != OPENED_KEYS or not isinstance(o["log_id"], str):
                bad(i, "schema_opened")
                continue
            if o["log_id"] in ever:
                bad(i, "reused_log_id", o["log_id"])
            if o["reason"] not in ("first_seen", "declared_regenesis"):
                bad(i, "schema_opened_reason")
            opened_now[o["log_id"]] = o
        closed_now = {}
        for c in cls:
            if not isinstance(c, dict) or not (CLOSED_KEYS <= set(c) <= CLOSED_KEYS | CLOSED_OPT):
                bad(i, "schema_closed")
                continue
            lid = c["log_id"]
            if lid not in active:
                bad(i, "close_of_inactive_log", lid)
            if not _eq([c["final_size"], c["final_root"]], list(last.get(lid, (0, Tree().root().hex())))):
                bad(i, "closure_not_bound_to_last_checkpoint", lid)
            if c["predecessor_rows_carried"] is not False:
                bad(i, "closure_carries_rows", lid)
            if lid in ids:
                bad(i, "closed_log_in_families", lid)
            s = c["successor"]
            if s is not None:
                o = opened_now.get(s)
                if o is None or o["reason"] != "declared_regenesis" or o["predecessor"] != lid:
                    bad(i, "successor_not_declared", s)
                if s in ever or s == lid:
                    bad(i, "reused_log_id", s)
            closed_now[lid] = c
        for lid, o in opened_now.items():
            m = LOG_ID.match(lid)
            fam = m.group(1) if m else None
            if o["reason"] == "first_seen" and fam_instances.get(fam):
                bad(i, "first_seen_but_family_had_instances", lid)
            if o["reason"] == "declared_regenesis" and (o["predecessor"] not in closed_now or
                                                       closed_now[o["predecessor"]]["successor"] != lid):
                bad(i, "regenesis_without_closure", lid)
            if lid not in ids and ep["kind"] == "normal":
                bad(i, "opened_log_not_reported", lid)
        # subjects
        exp_subj = [{"name": "%s/%s@%d" % (st["origin"], f["log_id"], f["size"]), "digest": {ROOT_KEY: f["root"]}}
                    for f in fams if isinstance(f, dict) and _is_int(f.get("size")) and f["size"] > 0]
        if not exp_subj:
            exp_subj = [{"name": "%s/statement-log@%d" % (st["origin"], t.size), "digest": {ROOT_KEY: t.root().hex()}}]
        if not _eq(stmt["subject"], exp_subj):
            bad(i, "subjects_do_not_match_families")
        reported = set()
        for f in fams:
            if not isinstance(f, dict) or not (FAM_REQ <= set(f) <= FAM_REQ | FAM_OPT):
                bad(i, "schema_family")
                continue
            lid = f["log_id"]
            m = LOG_ID.match(lid) if isinstance(lid, str) else None
            pol = policy["families"].get(f["family"])
            if not m or m.group(1) != f["family"] or pol is None:
                bad(i, "family_not_in_policy", lid)
                continue
            if f["mode"] != pol["mode"] or f["kind"] != pol["kind"]:
                bad(i, "mode_or_kind_not_pinned", lid)
            if lid in closed or lid in closed_now:
                bad(i, "closed_log_reused", lid)
            if lid not in ever and lid not in opened_now:
                bad(i, "undeclared_new_log", lid)
            if f["status"] not in STATUSES or f["completeness"] not in COMPLETENESS:
                bad(i, "schema_family_enums", lid)
            if not all(_is_int(f[k]) for k in ("size", "new_leaves", "consistency_from")) or \
                    not isinstance(f["root"], str) or not HEX64.match(f["root"]):
                bad(i, "schema_family_types", lid)
                continue
            psize, proot = last.get(lid, (0, None))
            n, new = f["size"], f["new_leaves"]
            if f["consistency_from"] != psize:
                bad(i, "consistency_from", lid)
            if n < psize:
                bad(i, "size_decreased", lid)
            if new != n - f["consistency_from"]:
                bad(i, "range_new_leaves", lid)
            if not _eq([f["first_seq"], f["last_seq"]], [psize, n - 1] if n > psize else [None, None]):
                bad(i, "range_first_last_seq", lid)
            if n == 0 and f["root"] != Tree().root().hex():
                bad(i, "empty_root", lid)
            if f["status"] == "withheld":
                if n != psize or (psize and f["root"] != proot) or "withheld" not in f:
                    bad(i, "withheld_changed_log", lid)
            if psize and n == psize and f["root"] != proot:
                bad(i, "root_changed_same_size", lid)
            if psize and n > psize:
                pr = (proofs_by_stmt or {}).get(i, {}).get(lid) if proofs_by_stmt is not None else None
                if pr is None:
                    unverified.append((i, lid, psize, n))
                elif not verify_consistency(psize, n, bytes.fromhex(proot), bytes.fromhex(f["root"]),
                                            [bytes.fromhex(x) for x in pr["consistency"]]):
                    bad(i, "invalid_consistency_proof", lid)
            if "leafstream_sha3_512" in f and not (isinstance(f["leafstream_sha3_512"], str)
                                                   and HEX128.match(f["leafstream_sha3_512"])):
                bad(i, "schema_leafstream", lid)
            last[lid] = (n, f["root"])
            reported.add(lid)
        if ep["kind"] == "normal":
            missing = active - reported - set(closed_now)
            for lid in sorted(missing):
                bad(i, "active_log_not_accounted", lid)
        for lid in closed_now:
            closed.add(lid)
            active.discard(lid)
        for lid in reported:
            active.add(lid)
            ever.add(lid)
            fam_instances.setdefault(LOG_ID.match(lid).group(1), set()).add(lid)
        for lid in opened_now:
            ever.add(lid)
        t.append(statement_leaf_input(p))
        prev_payload = p
    status = "FAIL" if problems else ("UNVERIFIED_CONSISTENCY" if unverified else "PASS")
    return {"status": status, "problems": problems, "unverified": unverified}


# ------------------------------------------------------------------ cross-view conflicts
def check_consistency(size1, root1_hex, size2, root2_hex, proof_hex):
    """Returns "consistent" or "invalid_proof". A failing SUPPLIED proof shows only that this proof is invalid; it is
    not, by itself, evidence that no valid proof exists (an untrusted mirror can corrupt proofs)."""
    if size1 > size2:
        size1, root1_hex, size2, root2_hex = size2, root2_hex, size1, root1_hex
    try:
        ok = verify_consistency(size1, size2, bytes.fromhex(root1_hex), bytes.fromhex(root2_hex),
                                [bytes.fromhex(p) for p in proof_hex])
    except (ValueError, TypeError):
        ok = False
    return "consistent" if ok else "invalid_proof"


def find_equivocation(view_a, view_b, proofs=None, authenticated=False):
    """Compare two statement sets for the same origin. `authenticated` must be True only if every payload's PQR-3
    envelope was verified. `proofs`: {(origin, log_id, size1, size2): [hex...]} consistency proofs (size1 < size2).
    Returns findings {"class", "key", "equivocation_evidence"}. Classes:
      signed_conflict_same_epoch / signed_conflict_same_size        evidence (authenticated only)
      unauthenticated_conflict_same_epoch / ..._same_size           not evidence (signatures unverified)
      established_inconsistent_history  evidence: a VALID proof links (s1, r1*) -> (s2, r2) while an authenticated
                                        statement claims (s1, r1) with r1 != r1*
      invalid_proof                     not evidence: supplied proof fails; ask the log for a valid one, refuse to cosign
      proof_unavailable                 not evidence: retrieval failure, recorded separately
    Identical duplicates are benign."""
    proofs = proofs or {}
    out = []

    def index(ps):
        by_epoch, by_size = {}, {}
        for p in ps:
            st = parse(p)["predicate"]
            by_epoch.setdefault((st["origin"], st["epoch"]["id"]), set()).add(p)
            for f in st["families"]:
                by_size.setdefault((st["origin"], f["log_id"], f["size"]), set()).add(f["root"])
        return by_epoch, by_size
    ea, sa = index(view_a)
    eb, sb = index(view_b)
    pre = "signed" if authenticated else "unauthenticated"
    for k in sorted(set(ea) | set(eb)):
        allp = ea.get(k, set()) | eb.get(k, set())
        if len(allp) > 1:
            out.append({"class": pre + "_conflict_same_epoch", "key": k, "equivocation_evidence": authenticated,
                        "digests": sorted(digests(p)["sha256"] for p in allp)})
    all_roots = {}
    for d in (sa, sb):
        for k, roots in d.items():
            all_roots.setdefault(k, set()).update(roots)
    for k in sorted(all_roots):
        if len(all_roots[k]) > 1:
            out.append({"class": pre + "_conflict_same_size", "key": k, "equivocation_evidence": authenticated,
                        "roots": sorted(all_roots[k])})
    # unequal sizes across the two views: consume supplied proofs
    for (o, lid, s1), r1s in sorted(sa.items()):
        for (o2, lid2, s2), r2s in sorted(sb.items()):
            if (o, lid) != (o2, lid2) or s1 == s2:
                continue
            lo, hi = (s1, s2) if s1 < s2 else (s2, s1)
            lo_roots = sa[(o, lid, lo)] if lo == s1 else sb[(o, lid, lo)]
            hi_roots = sb[(o, lid, hi)] if hi == s2 else sa[(o, lid, hi)]
            pr = proofs.get((o, lid, lo, hi))
            for rl in sorted(lo_roots):
                for rh in sorted(hi_roots):
                    if pr is None:
                        out.append({"class": "proof_unavailable", "key": (o, lid, lo, hi), "equivocation_evidence": False})
                        continue
                    if check_consistency(lo, rl, hi, rh, pr) == "consistent":
                        continue
                    others = [r for r in all_roots.get((o, lid, lo), set()) if r != rl]
                    if authenticated and any(check_consistency(lo, r, hi, rh, pr) == "consistent" for r in others):
                        out.append({"class": "established_inconsistent_history", "key": (o, lid, lo, hi),
                                    "equivocation_evidence": True})
                    else:
                        out.append({"class": "invalid_proof", "key": (o, lid, lo, hi), "equivocation_evidence": False})
    return out


def checkpoint_note(origin, size, root):
    """C2SP tlog-checkpoint note text for the STATEMENT LOG (body only)."""
    if "\n" in origin or not origin:
        raise ValueError("origin")
    return "%s\n%d\n%s\n" % (origin, size, base64.b64encode(root).decode("ascii"))
