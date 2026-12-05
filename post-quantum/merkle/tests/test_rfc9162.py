"""RFC 9162 tree, inclusion and consistency proofs: known vectors + independent naive implementation + negatives."""
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rfc9162 as R  # noqa: E402

# Known vectors: transparency-dev/merkle testonly/constants.go (commit 29b90f24a06d3f3fc564771b568414cb76227931),
# the RFC 6962 / RFC 9162 reference test data used by the Certificate Transparency Go implementations.
LEAVES = [bytes.fromhex(x) for x in ("", "00", "10", "2021", "3031", "40414243", "5051525354555657",
                                       "606162636465666768696a6b6c6d6e6f")]
ROOTS = ["e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
         "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d",
         "fac54203e7cc696cf0dfcb42c92a1d9dbaf70ad9e621f4bd8d98662f00e3c125",
         "aeb6bcfe274b70a14fb067a5e5578264db0fa9b51af5e0ba159158f329e06e77",
         "d37ee418976dd95753c1c73862b9398fa2a2cf9b4ff0fdfe8b30cd95209614b7",
         "4e3bbb1f7b478dcfe71fb631631519a3bca12c9aefca1612bfce4c13a86264d4",
         "76e67dadbcdf1e10e1b74ddc608abd2f98dfb16fbce75277b5232a127f2087ef",
         "ddb89be403809e325750d3d263cd78929c2942b7942a34b77e122c9594a74c8c",
         "5dc9da79a70659a9ad559cb701ded9a2ab9d823aad2f4960cfe370eff4604328"]
NODES = [["6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d",
          "96a296d224f285c67bee93c30f8a309157f0daa35dc5b87e410b78630a09cfc7",
          "0298d122906dcfc10892cb53a73992fc5b9f493ea4c9badb27b791b4127a7fe7",
          "07506a85fd9dd2f120eb694f86011e5bb4662e5c415a62917033d4a9624487e7",
          "bc1a0643b12e4d2d7c77918f44e0f4f79a838b6cf9ec5b5c283e1f4d88599e6b",
          "4271a26be0d8a84f0bd54c8c302e7cb3a3b5d1fa6780a40bcce2873477dab658",
          "b08693ec2e721597130641e8211e7eedccb4c26413963eee6c1e2ed16ffb1a5f",
          "46f6ffadd3d06a09ff3c5860d2755c8b9819db7df44251788c7d8e3180de8eb1"],
         ["fac54203e7cc696cf0dfcb42c92a1d9dbaf70ad9e621f4bd8d98662f00e3c125",
          "5f083f0a1a33ca076a95279832580db3e0ef4584bdff1f54c8a360f50de3031e",
          "0ebc5d3437fbe2db158b9f126a1d118e308181031d0a949f8dededebc558ef6a",
          "ca854ea128ed050b41b35ffc1b87b8eb2bde461e9e3b5596ece6b9d5975a0ae0"],
         ["d37ee418976dd95753c1c73862b9398fa2a2cf9b4ff0fdfe8b30cd95209614b7",
          "6b47aaf29ee3c2af9af889bc1fb9254dabd31177f16232dd6aab035ca39bf6e4"],
         ["5dc9da79a70659a9ad559cb701ded9a2ab9d823aad2f4960cfe370eff4604328"]]
H = lambda b: hashlib.sha256(b).digest()  # noqa: E731


# ---- independent naive implementation: literal transcription of RFC 9162 2.1.1 / 2.1.3.1 / 2.1.4.1 (recursive)
def k_of(n):
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def mth(d):
    if not d:
        return H(b"")
    if len(d) == 1:
        return H(b"\x00" + d[0])
    k = k_of(len(d))
    return H(b"\x01" + mth(d[:k]) + mth(d[k:]))


def path(m, d):
    if len(d) <= 1:
        return []
    k = k_of(len(d))
    if m < k:
        return path(m, d[:k]) + [mth(d[k:])]
    return path(m - k, d[k:]) + [mth(d[:k])]


def subproof(m, d, b):
    n = len(d)
    if m == n:
        return [] if b else [mth(d)]
    k = k_of(n)
    if m <= k:
        return subproof(m, d[:k], b) + [mth(d[k:])]
    return subproof(m - k, d[k:], False) + [mth(d[:k])]


class KnownVectors(unittest.TestCase):
    def setUp(self):
        self.t = R.Tree()
        self.t.extend(LEAVES)

    def test_roots(self):
        for n, r in enumerate(ROOTS):
            self.assertEqual(self.t.root(n).hex(), r, "root of size %d" % n)

    def test_node_hashes(self):
        for level, row in enumerate(NODES):
            for i, h in enumerate(row):
                w = 1 << level
                self.assertEqual(self.t.subtree(i * w, (i + 1) * w).hex(), h)

    def test_proofs_are_built_from_reference_nodes(self):
        nh = [[bytes.fromhex(x) for x in row] for row in NODES]
        self.assertEqual(self.t.inclusion_proof(0, 8), [nh[0][1], nh[1][1], nh[2][1]])
        self.assertEqual(self.t.inclusion_proof(5, 8), [nh[0][4], nh[1][3], nh[2][0]])
        self.assertEqual(self.t.consistency_proof(6, 8), [nh[1][2], nh[1][3], nh[2][0]])
        self.assertEqual(self.t.consistency_proof(4, 8), [nh[2][1]])

    def test_all_vector_proofs_verify(self):
        for n in range(1, 9):
            root = self.t.root(n)
            for m in range(n):
                lh = self.t.leaf_hash(LEAVES[m])
                self.assertTrue(R.verify_inclusion(lh, m, n, self.t.inclusion_proof(m, n), root))
            for m in range(1, n + 1):
                self.assertTrue(R.verify_consistency(m, n, self.t.root(m), root, self.t.consistency_proof(m, n)))


class CrossCheck(unittest.TestCase):
    def test_against_naive(self):
        d = [b"leaf-%d" % i for i in range(70)]
        t = R.Tree()
        t.extend(d)
        for n in range(0, 71):
            self.assertEqual(t.root(n), mth(d[:n]))
        for n in range(1, 41):
            for m in range(n):
                self.assertEqual(t.inclusion_proof(m, n), path(m, d[:n]), (m, n))
            for m in range(1, n + 1):
                self.assertEqual(t.consistency_proof(m, n), subproof(m, d[:n], True), (m, n))

    def test_incremental_equals_batch(self):
        d = [b"x%d" % i for i in range(1000)]
        a, b = R.Tree(), R.Tree()
        a.extend(d[:333])
        a.extend(d[333:])
        b.extend(d)
        self.assertEqual(a.root(), b.root())
        self.assertEqual(a.root(777), mth(d[:777]))

    def test_other_hashes_supported(self):
        for name in ("sha512", "sha3_256", "sha3_512"):
            t = R.Tree(name)
            t.extend([b"a", b"b", b"c"])
            p = t.inclusion_proof(2, 3)
            self.assertTrue(R.verify_inclusion(t.leaf_hash(b"c"), 2, 3, p, t.root(), name))
            self.assertFalse(R.verify_inclusion(t.leaf_hash(b"c"), 2, 3, p, t.root()))  # wrong algorithm


class Negatives(unittest.TestCase):
    def setUp(self):
        self.d = [b"r%d" % i for i in range(37)]
        self.t = R.Tree()
        self.t.extend(self.d)

    def test_tampered_inclusion(self):
        n, m = 37, 20
        root, lh, p = self.t.root(), self.t.leaf_hash(self.d[m]), self.t.inclusion_proof(m, 37)
        self.assertTrue(R.verify_inclusion(lh, m, n, p, root))
        for i in range(len(p)):
            q = list(p)
            q[i] = bytes([q[i][0] ^ 1]) + q[i][1:]
            self.assertFalse(R.verify_inclusion(lh, m, n, q, root))
        self.assertFalse(R.verify_inclusion(lh, m, n, p[:-1], root))           # truncated
        self.assertFalse(R.verify_inclusion(lh, m, n, p + [p[0]], root))       # extended
        self.assertFalse(R.verify_inclusion(lh, m + 1, n, p, root))            # wrong index
        self.assertFalse(R.verify_inclusion(lh, m, n, p, self.t.root(36)))     # wrong root
        self.assertFalse(R.verify_inclusion(self.t.leaf_hash(b"evil"), m, n, p, root))
        self.assertFalse(R.verify_inclusion(lh, m, m, p, root))                # index >= size
        self.assertFalse(R.verify_inclusion(lh, -1, n, p, root))

    def test_wrong_tree_sizes(self):
        m, root, lh = 5, self.t.root(), self.t.leaf_hash(self.d[5])
        p = self.t.inclusion_proof(m, 37)
        for n in (6, 16, 32, 65, 200, 1 << 40):          # sizes that change the proof shape
            self.assertFalse(R.verify_inclusion(lh, m, n, p, root), n)
        # NOTE (RFC 9162 property, not a bug): sizes with the same proof shape (here 33..64) also verify against the
        # size-37 ROOT. A proof binds (index, root); the size is bound only because the verifier takes (size, root)
        # together from one signed checkpoint. PQR-4 verifiers MUST do so.
        self.assertTrue(R.verify_inclusion(lh, m, 33, p, root))

    def test_tampered_consistency(self):
        r1, r2, p = self.t.root(13), self.t.root(37), self.t.consistency_proof(13, 37)
        self.assertTrue(R.verify_consistency(13, 37, r1, r2, p))
        for i in range(len(p)):
            q = list(p)
            q[i] = H(q[i])
            self.assertFalse(R.verify_consistency(13, 37, r1, r2, q))
        self.assertFalse(R.verify_consistency(12, 37, r1, r2, p))
        self.assertFalse(R.verify_consistency(13, 65, r1, r2, p))
        self.assertFalse(R.verify_consistency(13, 37, r1, self.t.root(36), p))
        self.assertFalse(R.verify_consistency(13, 37, r2, r1, p))
        self.assertFalse(R.verify_consistency(13, 37, r1, r2, []))
        self.assertFalse(R.verify_consistency(37, 13, r2, r1, p))
        self.assertFalse(R.verify_consistency(13, 13, r1, r2, []))
        self.assertTrue(R.verify_consistency(13, 13, r1, r1, []))
        self.assertFalse(R.verify_consistency(13, 13, r1, r1, [r1]))

    def test_rewritten_history_is_inconsistent(self):
        """Same size-37 log but leaf 3 rewritten: no valid proof from the honest size-13 root exists."""
        d2 = list(self.d)
        d2[3] = b"rewritten"
        t2 = R.Tree()
        t2.extend(d2)
        self.assertFalse(R.verify_consistency(13, 37, self.t.root(13), t2.root(), t2.consistency_proof(13, 37)))
        self.assertFalse(R.verify_consistency(13, 37, self.t.root(13), t2.root(), self.t.consistency_proof(13, 37)))

    def test_empty_tree(self):
        e = R.Tree().root()
        self.assertEqual(e, H(b""))
        self.assertTrue(R.verify_consistency(0, 37, e, self.t.root(), []))
        self.assertFalse(R.verify_consistency(0, 37, self.t.root(1), self.t.root(), []))
        self.assertFalse(R.verify_consistency(0, 37, e, self.t.root(), [e]))
        with self.assertRaises(R.ProofError):
            self.t.inclusion_proof(37, 37)
        with self.assertRaises(R.ProofError):
            self.t.root(38)


if __name__ == "__main__":
    unittest.main()
