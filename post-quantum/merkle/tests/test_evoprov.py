"""Checkpoint rules over synthetic store.py-format ledgers and synthetic row logs: continuity, monotonic size, explicit
gaps, duplicates, rollback / fork / rewrite refusal, conflict classification, privacy, canonical form, statement log,
and the regression tests for the shared schema, strict verifier, atomicity, conflicts and row logs."""
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import evoprov as E  # noqa: E402
import rfc9162 as R  # noqa: E402
import snapshot_io  # noqa: E402
from synth import make_rows, rewrite_from  # noqa: E402

K_TEST = bytes(32)    # TEST-ONLY placeholder for K_salt (all zero). Never a production value.
ORIGIN = "alphamorph.si/evoprov/test"
KS = "sha256:" + "ab" * 32           # placeholder key set id (TEST)
LOGS = {"engine_ledger#1": ("engine_ledger", "salted", "chain"),
        "circuit_decisions#1": ("circuit_decisions", "salted", "chain"),
        "releases#1": ("releases", "public", "rowlog")}
POLICY = {"origin": ORIGIN, "keyset_ids": {KS},
          "families": {"engine_ledger": {"mode": "salted", "kind": "chain"},
                       "circuit_decisions": {"mode": "salted", "kind": "chain"},
                       "releases": {"mode": "public", "kind": "rowlog"}}}
INTEG = None
TMP = None


def make_integrity(tmp):
    """A real (tiny) gz SQLite snapshot verified by snapshot_io: the only way to obtain an IntegrityReport."""
    p = os.path.join(tmp, "s.db")
    db = sqlite3.connect(p)
    db.execute("CREATE TABLE t(x)")
    db.commit()
    db.close()
    with open(p, "rb") as f, gzip.open(p + ".gz", "wb") as g:
        g.write(f.read())
    with open(p + ".gz", "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    work = os.path.join(tmp, "w")
    os.makedirs(work)
    out, rep = snapshot_io.verify_snapshot(p + ".gz", sha, work)
    os.remove(out)
    return rep


def setUpModule():
    global INTEG, TMP
    TMP = tempfile.mkdtemp(prefix="pqr4-evoprov-test-")
    INTEG = make_integrity(TMP)


def tearDownModule():
    shutil.rmtree(TMP)


def rel_rows(n, start_id=1, step=1):
    return [(start_id + i * step, hashlib.sha256(b"release-manifest-%d" % (start_id + i)).hexdigest()) for i in range(n)]


def snap(eng, cir, rel, integ="default", min_size=None):
    return {"integrity": INTEG if integ == "default" else integ,
            "logs": {"engine_ledger#1": eng, "circuit_decisions#1": cir, "releases#1": rel},
            "min_size": min_size or {}}


def mk(**kw):
    return E.Attestor(ORIGIN, LOGS, k_salt=K_TEST, software={"attestor": "test"}, keyset_id=KS,
                      attestation_date="2026-12-03", **kw)


def relink(payloads, i, mutate):
    """Simulate a COMPROMISED SIGNER: mutate statement i, then rebuild i.. with correct prev digests and statement-log
    roots, so the forged sequence is perfectly linked (the strict verifier must still catch the semantic violation)."""
    out = list(payloads[:i])
    for j in range(i, len(payloads)):
        st = json.loads(payloads[j])
        if j == i:
            mutate(st)
        t = R.Tree()
        for p in out:
            t.append(E.statement_leaf_input(p))
        pr = st["predicate"]
        if out:
            d = E.digests(out[-1])
            pr["prev"] = {"statement_seq": len(out) - 1, "sha256": d["sha256"], "sha3_512": d["sha3_512"]}
        pr["statement_log"] = {"size": t.size, "root": t.root().hex()}
        st["subject"] = [{"name": "%s/%s@%d" % (pr["origin"], f["log_id"], f["size"]), "digest": {E.ROOT_KEY: f["root"]}}
                         for f in pr["families"] if f["size"] > 0] or st["subject"]
        out.append(E.statement_bytes(st))
    return out


class Base(unittest.TestCase):
    def setUp(self):
        self.a = mk()
        self.eng = make_rows(50, seed=1)
        self.cir = make_rows(30, seed=2, circuit=True)
        self.rel = rel_rows(3)


class Continuity(Base):
    def test_three_epochs_and_public_verification(self):
        p0, pr0 = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        eng1 = make_rows(25, seed=4, start=self.eng)
        p1, pr1 = self.a.attest(101, snap(eng1, self.cir, self.rel))
        eng2 = make_rows(1, seed=5, start=eng1)
        cir2 = make_rows(40, seed=6, start=self.cir, circuit=True)
        p2, pr2 = self.a.attest(102, snap(eng2, cir2, self.rel))
        r = E.verify_log([p0, p1, p2], {0: pr0, 1: pr1, 2: pr2}, POLICY)
        self.assertEqual(r["status"], "PASS", r)
        st = E.parse(p2)["predicate"]
        f = {x["log_id"]: x for x in st["families"]}
        self.assertEqual((f["engine_ledger#1"]["size"], f["engine_ledger#1"]["first_seq"], f["engine_ledger#1"]["last_seq"]),
                         (76, 75, 75))
        self.assertEqual(f["releases#1"]["new_leaves"], 0)
        self.assertIsNone(f["releases#1"]["first_seq"])
        self.assertEqual(st["prev"]["sha256"], hashlib.sha256(p1).hexdigest())
        self.assertEqual(st["prev"]["sha3_512"], hashlib.sha3_512(p1).hexdigest())

    def test_booleans_are_not_integers(self):
        """Strict integers: JSON true must never pass where the integer 1 is expected (statement_seq, prev.statement_seq,
        statement_log.size, first_seq/last_seq, closure final_size); Python == would accept True == 1."""
        p0, pr0 = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        p1, pr1 = self.a.attest(101, snap(make_rows(5, seed=9, start=self.eng), self.cir, self.rel))
        self.assertEqual(E.verify_log([p0, p1], {0: pr0, 1: pr1}, POLICY)["status"], "PASS")

        def seq_true(st):
            st["predicate"]["statement_seq"] = True

        def size_true(st):
            st["predicate"]["statement_log"]["size"] = True

        def prev_true(st):
            st["predicate"]["prev"]["statement_seq"] = True

        for name, mut, code in (("statement_seq", seq_true, "statement_seq"), ("statement_log.size", size_true, "statement_log_root"),
                                ("prev.statement_seq", prev_true, "prev_digest")):
            forged = relink([p0, p1], 1, mut)
            if name != "statement_seq":            # relink rebuilds prev/statement_log: re-apply on the final bytes
                st = json.loads(forged[1])
                mut(st)
                forged[1] = E.statement_bytes(st)
            r = E.verify_log(forged, {0: pr0, 1: pr1}, POLICY)
            self.assertEqual(r["status"], "FAIL", name)
            self.assertIn(code, [q[1] for q in r["problems"]], name)
        self.assertFalse(E._eq(True, 1))
        self.assertFalse(E._eq({"size": True}, {"size": 1}))
        self.assertTrue(E._eq([1, None, "a"], [1, None, "a"]))

    def test_tampered_statement_breaks_log(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        p1, _ = self.a.attest(101, snap(make_rows(5, seed=9, start=self.eng), self.cir, self.rel))
        st = json.loads(p0)
        st["predicate"]["families"][0]["size"] += 1
        r = E.verify_log([E.canon(st).encode(), p1], None, POLICY)
        self.assertEqual(r["status"], "FAIL")
        self.assertIn("prev_digest", [x[1] for x in r["problems"]])

    def test_non_canonical_payload_rejected(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        with self.assertRaises(ValueError):
            E.parse(json.dumps(json.loads(p0), indent=1).encode())

    def test_statement_rejects_floats_and_non_ascii(self):
        for bad in ({"x": 1.5}, {"x": "caf\u00e9"}, {"x": 2 ** 60}):
            with self.assertRaises(ValueError):
                E.statement_bytes(bad)

    def test_parse_rejects_duplicate_keys(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        with self.assertRaises(ValueError):
            E.parse(p0[:-1] + b',"predicateType":"x"}')

    def test_bytes_equal_pqr3_amc_json_if_available(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                        "verifier", "python"))
        try:
            import pqr_verify as amattest
        except Exception as e:
            self.skipTest("verifier/python/pqr_verify not importable: %s" % e)
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        self.assertEqual(amattest.canon(json.loads(p0)), p0)
        self.assertEqual(amattest.PRED_CHECKPOINT, E.PREDICATE_TYPE)
        self.assertEqual(amattest.PT_INTOTO, E.PAYLOAD_TYPE)
        self.assertEqual(amattest.SCOPE_SENTENCE, E.SCOPE_SENTENCE)


class SharedSchema(Base):
    def test_shared_checkpoint_schema_fields(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        st = E.parse(p0)
        pr = st["predicate"]
        self.assertEqual(pr["attestation_date"], "2026-12-03")
        self.assertEqual(pr["scope_of_assurance"], E.SCOPE_SENTENCE)
        self.assertEqual(pr["attestor"], {"keyset_id": KS})
        self.assertNotIn("disclaimer", pr)
        for s in st["subject"]:
            self.assertEqual(list(s["digest"]), ["rfc9162_sha256"])     # a Merkle root is never labelled sha256

    def test_verifier_rejects_missing_common_fields(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        for k in ("attestation_date", "scope_of_assurance", "attestor"):
            forged = relink([p0], 0, lambda st, k=k: st["predicate"].pop(k))
            self.assertEqual(E.verify_log(forged, None, POLICY)["status"], "FAIL", k)
        forged = relink([p0], 0, lambda st: st["predicate"].__setitem__("attestor", {"keyset_id": "sha256:" + "cd" * 32}))
        self.assertIn("keyset_not_pinned", [x[1] for x in E.verify_log(forged, None, POLICY)["problems"]])


class StrictVerifier(Base):
    def _two(self):
        out, prs = [], {}
        p, pr = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        out.append(p)
        prs[0] = pr
        eng1 = make_rows(7, seed=4, start=self.eng)
        p, pr = self.a.attest(101, snap(eng1, make_rows(3, seed=5, start=self.cir, circuit=True), self.rel + rel_rows(1, 9)))
        out.append(p)
        prs[1] = pr
        return out, prs

    def codes(self, payloads, proofs=None):
        r = E.verify_log(payloads, proofs, POLICY)
        return r["status"], {x[1] for x in r["problems"]}

    def test_policy_is_required_and_origin_pinned(self):
        ps, prs = self._two()
        with self.assertRaises(ValueError):
            E.verify_log(ps, prs, None)
        r = E.verify_log(ps, prs, dict(POLICY, origin="alphamorph.si/evoprov/other"))
        self.assertIn("origin_not_pinned", {x[1] for x in r["problems"]})

    def test_growth_without_proof_is_unverified_not_pass(self):
        ps, prs = self._two()
        self.assertEqual(self.codes(ps, prs)[0], "PASS")
        r = E.verify_log(ps, None, POLICY)
        self.assertEqual(r["status"], "UNVERIFIED_CONSISTENCY")
        self.assertTrue(r["unverified"])
        bad = {0: prs[0], 1: dict(prs[1], **{"engine_ledger#1": dict(prs[1]["engine_ledger#1"],
                                                                     consistency=["00" * 32])})}
        self.assertEqual(self.codes(ps, bad), ("FAIL", {"invalid_consistency_proof"}))

    def test_compromised_signer_semantic_violations(self):
        ps, prs = self._two()

        def drop_log(st):
            st["predicate"]["families"] = [f for f in st["predicate"]["families"] if f["log_id"] != "releases#1"]

        def bad_range(st):
            st["predicate"]["families"][0]["new_leaves"] += 1

        def bad_first(st):
            f = [f for f in st["predicate"]["families"] if f["log_id"] == "engine_ledger#1"][0]
            f["first_seq"] += 1

        def dup(st):
            st["predicate"]["families"].append(dict(st["predicate"]["families"][0]))

        def mode(st):
            for f in st["predicate"]["families"]:
                if f["log_id"] == "engine_ledger#1":
                    f["mode"] = "public"

        cases = {"active_log_not_accounted": drop_log, "range_new_leaves": bad_range,
                 "range_first_last_seq": bad_first, "duplicate_family": dup, "mode_or_kind_not_pinned": mode}
        for code, fn in cases.items():
            status, codes = self.codes(relink(ps, 1, fn), prs)
            self.assertEqual(status, "FAIL", code)
            self.assertIn(code, codes)

    def test_closure_bound_to_final_root_and_never_reused(self):
        self.a.attest(100, snap(self.eng, self.cir, self.rel))
        rebuilt = make_rows(12, seed=42, circuit=True)
        self.a.close_log("circuit_decisions#1", "circuit code_version change (CircuitStore.reset)", "circuit_decisions#2")
        s = snap(self.eng, None, self.rel)
        s["logs"]["circuit_decisions#2"] = rebuilt
        self.a.attest(101, s)
        ps = self.a.statements
        self.assertEqual(self.codes(ps), ("PASS", set()))

        def wrong_root(st):
            st["predicate"]["closed_logs"][0]["final_root"] = "11" * 32

        def reappear(st):
            f0 = [f for f in json.loads(ps[0])["predicate"]["families"] if f["log_id"] == "circuit_decisions#1"][0]
            st["predicate"]["families"].append(dict(f0, consistency_from=30, new_leaves=0, first_seq=None, last_seq=None))
            st["predicate"]["families"].sort(key=lambda f: f["log_id"])

        def reuse_successor_id(st):
            st["predicate"]["closed_logs"][0]["successor"] = "circuit_decisions#1"

        def undeclared(st):
            st["predicate"]["opened_logs"] = []

        for code, fn in (("closure_not_bound_to_last_checkpoint", wrong_root), ("closed_log_in_families", reappear),
                         ("reused_log_id", reuse_successor_id), ("undeclared_new_log", undeclared)):
            status, codes = self.codes(relink(ps, 1, fn))
            self.assertEqual(status, "FAIL", code)
            self.assertIn(code, codes)


class RefusalHelpers:
    def _first(self):
        return self.a.attest(100, snap(self.eng, self.cir, self.rel))

    def state(self):
        return (len(self.a.statements), self.a.last_epoch, self.a.stmt_tree.size,
                {k: (l.tree.size, l.tree.root(), l.head, l.closed, l.last_id) for k, l in self.a.logs.items()},
                dict(self.a.pending_closures))

    def assertRefused(self, code, fn):
        before = self.state()
        with self.assertRaises(E.Refusal) as cm:
            fn()
        self.assertEqual(cm.exception.code, code, str(cm.exception))
        self.assertEqual(before, self.state(), "refusal must leave attestor state unchanged")


class Refusals(RefusalHelpers, Base):
    def test_epoch_info_reserved_keys_refused(self):
        s = snap(self.eng, self.cir, self.rel)
        s["epoch_info"] = {"kind": "gap"}
        self.assertRefused("bad_epoch_info", lambda: self.a.attest(100, s))

    def test_snapshot_integrity_requires_verified_report_not_boolean(self):
        self.assertRefused("snapshot_integrity", lambda: self.a.attest(100, snap(self.eng, self.cir, self.rel, integ=True)))
        bad = E.IntegrityReport(True, True, None, "00" * 32, 1)     # quick_check not run
        self.assertRefused("snapshot_integrity", lambda: self.a.attest(100, snap(self.eng, self.cir, self.rel, integ=bad)))

    def test_snapshot_io_detects_sidecar_and_gzip_corruption(self):
        work = tempfile.mkdtemp(dir=TMP)
        p = os.path.join(TMP, "c.gz")
        with gzip.open(p, "wb") as g:
            g.write(b"x" * 10000)
        with open(p, "rb") as f:
            raw = f.read()
        with self.assertRaises(E.Refusal):
            snapshot_io.verify_snapshot(p, "0" * 64, work)
        with open(p, "wb") as f:
            f.write(raw[:-6] + bytes([raw[-6] ^ 1]) + raw[-5:])           # CRC byte flipped
        with open(p, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        with self.assertRaises(E.Refusal):
            snapshot_io.verify_snapshot(p, sha, work)
        self.assertEqual(os.listdir(work), [])                              # no decompressed copy left

    def test_row_tamper(self):
        bad = [dict(r) for r in self.eng]
        bad[17]["body"] = bad[17]["body"].replace('"x":', '"x":1')
        self.assertRefused("row_hash_mismatch", lambda: self.a.attest(100, snap(bad, self.cir, self.rel)))

    def test_broken_link(self):
        bad = [dict(r) for r in self.eng]
        bad[10]["prev"] = "f" * 64
        self.assertRefused("broken_link", lambda: self.a.attest(100, snap(bad, self.cir, self.rel)))

    def test_duplicate_seq_and_gap(self):
        self.assertRefused("duplicate_seq", lambda: self.a.attest(100, snap(self.eng[:10] + [self.eng[9]] + self.eng[10:],
                                                                             self.cir, self.rel)))
        self.assertRefused("sequence_gap", lambda: self.a.attest(100, snap(self.eng[:10] + self.eng[11:], self.cir, self.rel)))

    def test_rollback_truncation(self):
        self._first()
        self.assertRefused("rollback", lambda: self.a.attest(101, snap(self.eng[:40], self.cir, self.rel)))

    def test_restore_of_older_backup_then_new_rows_is_fork(self):
        self._first()
        forked = make_rows(30, seed=77, start=self.eng[:40])
        self.assertRefused("fork_or_rewrite", lambda: self.a.attest(101, snap(forked, self.cir, self.rel)))

    def test_consistent_rewrite_detected(self):
        self._first()
        rw = rewrite_from(make_rows(10, seed=8, start=self.eng), 5)
        self.assertEqual(E.verify_chain(rw)[-1], rw[-1]["hash"])
        self.assertRefused("fork_or_rewrite", lambda: self.a.attest(101, snap(rw, self.cir, self.rel)))

    def test_missing_epoch_needs_explicit_gap(self):
        self._first()
        eng1 = make_rows(5, seed=4, start=self.eng)
        self.assertRefused("missing_epochs", lambda: self.a.attest(103, snap(eng1, self.cir, self.rel)))
        g1 = self.a.gap(101, "snapshot_missing")
        self.a.gap(102, "attestor_down")
        p, _ = self.a.attest(103, snap(eng1, self.cir, self.rel))
        self.assertEqual(E.verify_log(self.a.statements, None, POLICY)["problems"], [])
        st = E.parse(g1)["predicate"]
        self.assertEqual((st["epoch"]["kind"], st["families"]), ("gap", []))
        f = {x["log_id"]: x for x in E.parse(p)["predicate"]["families"]}
        self.assertEqual((f["engine_ledger#1"]["first_seq"], f["engine_ledger#1"]["consistency_from"]), (50, 50))
        self.assertEqual(E.verify_log([self.a.statements[0], g1, p], None, POLICY)["status"], "FAIL")

    def test_epoch_replay_and_reorder(self):
        self._first()
        self.assertRefused("epoch_not_increasing", lambda: self.a.attest(100, snap(self.eng, self.cir, self.rel)))
        self.assertRefused("epoch_not_increasing", lambda: self.a.attest(99, snap(self.eng, self.cir, self.rel)))

    def test_incomplete_snapshot_against_independent_head_report(self):
        self.assertRefused("incomplete_snapshot", lambda: self.a.attest(
            100, snap(self.eng, self.cir, self.rel, min_size={"engine_ledger#1": 60})))

    def test_missing_log(self):
        s = snap(self.eng, self.cir, self.rel)
        del s["logs"]["circuit_decisions#1"]
        self.assertRefused("log_missing", lambda: self.a.attest(100, s))

    def test_identical_duplicate_rows_allowed_distinct_seq(self):
        rows = make_rows(3, seed=1)
        e = json.loads(rows[-1]["body"])
        for seq in (3, 4):
            c = E.canon(dict(e, seq=seq))
            prev = rows[-1]["hash"]
            rows.append({"seq": seq, "prev": prev, "hash": E.sha_hex(prev + c), "type": e["type"], "ts": e["ts"], "body": c})
        self.assertEqual(len(E.verify_chain(rows)), 5)


class Atomicity(RefusalHelpers, Base):
    def test_failure_after_staging_leaves_state_unchanged_then_retry_is_idempotent(self):
        self._first()
        eng1 = make_rows(5, seed=4, start=self.eng)
        orig = E.build_statement

        def boom(*a, **k):
            raise ValueError("injected serialisation failure after staging")
        E.build_statement = boom
        try:
            self.assertRefused("bad_statement", lambda: self.a.attest(101, snap(eng1, self.cir, self.rel)))
        finally:
            E.build_statement = orig
        p_retry, _ = self.a.attest(101, snap(eng1, self.cir, self.rel))
        fresh = mk()
        fresh.attest(100, snap(self.eng, self.cir, self.rel))
        p_fresh, _ = fresh.attest(101, snap(eng1, self.cir, self.rel))
        self.assertEqual(p_retry, p_fresh)              # the failed attempt left no trace

    def test_invalid_inputs_rejected_before_mutation(self):
        self._first()
        eng1 = make_rows(5, seed=4, start=self.eng)
        self.assertRefused("bad_input", lambda: self.a.attest(101, snap(eng1, self.cir, self.rel),
                                                              withhold={"circuit_decisions#1": "caf\u00e9"}))
        self.assertRefused("bad_withhold", lambda: self.a.attest(101, snap(eng1, self.cir, self.rel),
                                                                 withhold={"nope#1": "x"}))
        self.assertRefused("bad_close", lambda: self.a.close_log("circuit_decisions#1", "x", "engine_ledger#1"))
        self.assertRefused("bad_close", lambda: self.a.close_log("circuit_decisions#1", "x", "circuit_decisions#1"))
        self.assertRefused("bad_input", lambda: self.a.close_log("circuit_decisions#1", "line1\nline2", "circuit_decisions#2"))

    def test_sampled_inclusion_self_check_runs(self):
        orig = E.verify_inclusion
        E.verify_inclusion = lambda *a, **k: False
        try:
            self.assertRefused("self_check_inclusion", lambda: self.a.attest(100, snap(self.eng, self.cir, self.rel)))
        finally:
            E.verify_inclusion = orig


class Regenesis(Base):
    def test_declared_regenesis(self):
        self.a.attest(100, snap(self.eng, self.cir, self.rel))
        rebuilt = make_rows(35, seed=42, circuit=True)
        with self.assertRaises(E.Refusal) as cm:
            self.a.attest(101, snap(self.eng, rebuilt, self.rel))
        self.assertEqual(cm.exception.code, "fork_or_rewrite")
        self.a.close_log("circuit_decisions#1", "circuit code_version 3 -> 4 (CircuitStore.reset)", "circuit_decisions#2",
                         authorisation={"decision_id": "SIM-TEST", "simulated_placeholder": True})
        with self.assertRaises(E.Refusal):                                    # pending successor id cannot be reused
            self.a.close_log("engine_ledger#1", "x", "circuit_decisions#2")
        s = snap(self.eng, None, self.rel)
        s["logs"]["circuit_decisions#2"] = rebuilt
        del s["logs"]["circuit_decisions#1"]
        p, _ = self.a.attest(101, s)
        st = E.parse(p)["predicate"]
        c = st["closed_logs"][0]
        self.assertEqual((c["final_size"], c["successor"], c["predecessor_rows_carried"]), (30, "circuit_decisions#2", False))
        self.assertEqual({f["log_id"] for f in st["families"]}, {"engine_ledger#1", "circuit_decisions#2", "releases#1"})
        self.assertEqual(st["opened_logs"], [{"log_id": "circuit_decisions#2", "reason": "declared_regenesis",
                                              "predecessor": "circuit_decisions#1"}])
        self.assertEqual(E.verify_log(self.a.statements, None, POLICY)["problems"], [])


class Conflicts(Base):
    def test_signed_vs_unauthenticated_same_epoch(self):
        b = mk()
        pa, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        pb, _ = b.attest(100, snap(rewrite_from(self.eng, 20), self.cir, self.rel))
        ev = E.find_equivocation([pa], [pb])
        self.assertTrue(ev and all(not e["equivocation_evidence"] for e in ev))
        self.assertIn("unauthenticated_conflict_same_epoch", {e["class"] for e in ev})
        ev = E.find_equivocation([pa], [pb], authenticated=True)
        self.assertIn(("signed_conflict_same_size", True), {(e["class"], e["equivocation_evidence"]) for e in ev})
        self.assertEqual(E.find_equivocation([pa], [pa], authenticated=True), [])

    def test_unequal_sizes_consume_proofs(self):
        pa, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        p1, pr1 = self.a.attest(101, snap(make_rows(10, seed=3, start=self.eng), self.cir, self.rel))
        fam = lambda p: {f["log_id"]: f for f in E.parse(p)["predicate"]["families"]}["engine_ledger#1"]  # noqa: E731
        key = (ORIGIN, "engine_ledger#1", 50, 60)
        good = {key: pr1["engine_ledger#1"]["consistency"]}
        ev = [e for e in E.find_equivocation([pa], [p1], proofs=good, authenticated=True) if e["key"] == key]
        self.assertEqual(ev, [])                                                         # honest, proven consistent
        ev = [e for e in E.find_equivocation([pa], [p1], proofs={}, authenticated=True) if e["key"] == key]
        self.assertEqual([(e["class"], e["equivocation_evidence"]) for e in ev], [("proof_unavailable", False)])
        ev = [e for e in E.find_equivocation([pa], [p1], proofs={key: ["00" * 32]}, authenticated=True) if e["key"] == key]
        self.assertEqual([(e["class"], e["equivocation_evidence"]) for e in ev], [("invalid_proof", False)])
        self.assertEqual(E.check_consistency(50, fam(pa)["root"], 60, fam(p1)["root"], ["00" * 32]), "invalid_proof")

    def test_established_inconsistent_history(self):
        pa, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))                 # honest view: (50, r)
        b = mk()
        rw = rewrite_from(self.eng, 20)
        pb0, _ = b.attest(100, snap(rw, self.cir, self.rel))                            # other view: (50, r')
        pb1, prb = b.attest(101, snap(make_rows(10, seed=3, start=rw), self.cir, self.rel))  # (60, r'') extends r'
        key = (ORIGIN, "engine_ledger#1", 50, 60)
        ev = E.find_equivocation([pa], [pb0, pb1], proofs={key: prb["engine_ledger#1"]["consistency"]}, authenticated=True)
        self.assertIn(("established_inconsistent_history", True), {(e["class"], e["equivocation_evidence"]) for e in ev})


class RowLogs(Base):
    def test_sparse_source_ids_are_reported_not_refused(self):
        rel = [(1, "11" * 32), (2, "22" * 32), (5, "33" * 32)]                        # AUTOINCREMENT holes 3, 4
        p, _ = self.a.attest(100, snap(self.eng, self.cir, rel))
        f = {x["log_id"]: x for x in E.parse(p)["predicate"]["families"]}["releases#1"]
        self.assertEqual((f["size"], f["source_ids"]["first_new_id"], f["source_ids"]["last_new_id"],
                          f["source_ids"]["unexplained_id_holes"]), (3, 1, 5, 2))
        p2, _ = self.a.attest(101, snap(self.eng, self.cir, rel + [(9, "44" * 32), (10, "55" * 32)]))
        f2 = {x["log_id"]: x for x in E.parse(p2)["predicate"]["families"]}["releases#1"]
        self.assertEqual((f2["first_seq"], f2["source_ids"]["first_new_id"], f2["source_ids"]["unexplained_id_holes"]),
                         (3, 9, 3))                                                    # holes 6,7,8 between nights

    def test_rowlog_order_and_prefix_enforced(self):
        rel = [(1, "11" * 32), (2, "22" * 32), (5, "33" * 32)]
        with self.assertRaises(E.Refusal) as cm:
            self.a.attest(100, snap(self.eng, self.cir, [(2, "22" * 32), (1, "11" * 32)]))
        self.assertEqual(cm.exception.code, "source_id_not_increasing")
        self.a.attest(100, snap(self.eng, self.cir, rel))
        with self.assertRaises(E.Refusal) as cm:                                       # an attested row removed
            self.a.attest(101, snap(self.eng, self.cir, [(1, "11" * 32), (5, "33" * 32), (6, "44" * 32)]))
        self.assertEqual(cm.exception.code, "fork_or_rewrite")
        with self.assertRaises(E.Refusal) as cm:                                       # an attested row changed
            self.a.attest(101, snap(self.eng, self.cir, [(1, "11" * 32), (2, "99" * 32), (5, "33" * 32)]))
        self.assertIn(cm.exception.code, ("fork_or_rewrite", "prefix_root_mismatch"))

    def test_completeness_status_is_explicit(self):
        p, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel, min_size={"engine_ledger#1": 50}))
        f = {x["log_id"]: x["completeness"] for x in E.parse(p)["predicate"]["families"]}
        self.assertEqual(f, {"engine_ledger#1": "checked_against_independent_head_report",
                             "circuit_decisions#1": "unverified_no_independent_head_report",
                             "releases#1": "unverified_no_independent_head_report"})


class Privacy(Base):
    def test_salted_leaf_disclosure_roundtrip(self):
        p, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        d = self.a.disclose("engine_ledger#1", 17, self.eng[17]["hash"])
        self.assertTrue(E.verify_disclosure(d, p, row={"prev": self.eng[17]["prev"], "body": self.eng[17]["body"]}))
        self.assertFalse(E.verify_disclosure(d, p, row={"prev": self.eng[17]["prev"], "body": self.eng[17]["body"] + " "}))
        self.assertFalse(E.verify_disclosure(dict(d, row_hash=self.eng[18]["hash"]), p))
        self.assertFalse(E.verify_disclosure(dict(d, salt="00" * 32), p))
        self.assertFalse(E.verify_disclosure(dict(d, seq=18), p))

    def test_public_statement_has_no_raw_confidential_values(self):
        p, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        text = p.decode()
        for r in self.eng + self.cir:
            self.assertNotIn(r["hash"], text)
        self.assertIn(E.rowlog_entry_hash(*self.rel[-1]), text)       # public log: raw head published by design

    def test_salt_hides_guessable_rows(self):
        a2 = E.Attestor("o", {"x#1": ("x", "public")})
        a2.attest(1, {"integrity": INTEG, "logs": {"x#1": self.eng}})
        pub_leaf = a2.logs["x#1"].tree._block(0, 7)
        self.a.attest(100, snap(self.eng, self.cir, self.rel))
        sal_leaf = self.a.logs["engine_ledger#1"].tree._block(0, 7)
        guess = hashlib.sha256(b"\x00" + E.leaf_input("x#1", 7, bytes.fromhex(self.eng[7]["hash"]), "public")).digest()
        self.assertEqual(guess, pub_leaf)
        guess_s = hashlib.sha256(b"\x00" + E.leaf_input("engine_ledger#1", 7, bytes.fromhex(self.eng[7]["hash"]),
                                                        "public")).digest()
        self.assertNotEqual(guess_s, sal_leaf)

    def test_domain_separation_between_logs(self):
        h = self.eng[3]["hash"]
        self.assertNotEqual(E.leaf_input("engine_ledger#1", 3, E.leaf_commit(h, "public"), "public"),
                            E.leaf_input("circuit_decisions#1", 3, E.leaf_commit(h, "public"), "public"))
        self.assertNotEqual(E.derive_salt(K_TEST, "a#1", 1), E.derive_salt(K_TEST, "a#1", 2))
        self.assertNotEqual(E.derive_salt(K_TEST, "a#1", 1), E.derive_salt(K_TEST, "b#1", 1))


class ArchivalAndWithheld(Base):
    def test_archival_leafstream_digest(self):
        p, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel), archival=True)
        f = {x["log_id"]: x for x in E.parse(p)["predicate"]["families"]}
        lid = "engine_ledger#1"
        leaves = [E.leaf_input(lid, i, E.leaf_commit(r["hash"], "salted", E.derive_salt(K_TEST, lid, i)), "salted")
                  for i, r in enumerate(self.eng)]
        self.assertEqual(f[lid]["leafstream_sha3_512"], E.leafstream_sha3_512(lid, leaves))
        leaves[3] = leaves[3][:-1] + bytes([leaves[3][-1] ^ 1])
        self.assertNotEqual(f[lid]["leafstream_sha3_512"], E.leafstream_sha3_512(lid, leaves))

    def test_withheld_log_is_explicit_and_resumes(self):
        self.a.attest(100, snap(self.eng, self.cir, self.rel))
        bad = [dict(r) for r in make_rows(5, seed=4, start=self.cir, circuit=True)]
        bad[-1]["body"] += " "
        with self.assertRaises(E.Refusal):
            self.a.attest(101, snap(make_rows(5, seed=4, start=self.eng), bad, self.rel))
        p, _ = self.a.attest(101, snap(make_rows(5, seed=4, start=self.eng), bad, self.rel),
                             withhold={"circuit_decisions#1": "source_failed_verification:row_hash_mismatch"})
        f = {x["log_id"]: x for x in E.parse(p)["predicate"]["families"]}
        self.assertEqual((f["circuit_decisions#1"]["size"], f["circuit_decisions#1"]["new_leaves"],
                          f["circuit_decisions#1"]["status"]), (30, 0, "withheld"))
        self.assertEqual(f["engine_ledger#1"]["size"], 55)
        self.a.attest(102, snap(make_rows(5, seed=4, start=self.eng), make_rows(5, seed=4, start=self.cir, circuit=True),
                                self.rel))
        self.assertEqual(E.verify_log(self.a.statements, None, POLICY)["problems"], [])


class StatementLogAndNote(Base):
    def test_statement_log_root_and_note(self):
        p0, _ = self.a.attest(100, snap(self.eng, self.cir, self.rel))
        p1, _ = self.a.attest(101, snap(self.eng, self.cir, self.rel))
        t = R.Tree()
        t.extend([E.statement_leaf_input(p0)])
        self.assertEqual(E.parse(p1)["predicate"]["statement_log"], {"size": 1, "root": t.root().hex()})
        note = E.checkpoint_note("alphamorph.si/evoprov/v1", self.a.stmt_tree.size, self.a.stmt_tree.root())
        self.assertEqual(note.split("\n")[1], "2")
        lh = self.a.stmt_tree.leaf_hash(E.statement_leaf_input(p0))
        self.assertTrue(R.verify_inclusion(lh, 0, 2, self.a.stmt_tree.inclusion_proof(0), self.a.stmt_tree.root()))


if __name__ == "__main__":
    unittest.main()
