"""RFC 9162 (Certificate Transparency v2, section 2.1) Merkle tree hashing, inclusion and consistency proofs.

Reference prototype for PQR-4. Stdlib only, Python >= 3.9. Not a service: no I/O, no keys.

    MTH({})        = HASH()
    MTH({d0})      = HASH(0x00 || d0)
    MTH(D[n])      = HASH(0x01 || MTH(D[0:k]) || MTH(D[k:n]))   k = largest power of two < n

The hash function is a parameter (default SHA-256, as in RFC 9162 and C2SP tlog-checkpoint). All algorithms are those of
RFC 9162 sections 2.1.3 (PATH / inclusion verification) and 2.1.4 (SUBPROOF / consistency verification), unmodified.
"""
import hashlib

LEAF_PREFIX = b"\x00"
NODE_PREFIX = b"\x01"


class ProofError(Exception):
    """A proof or tree-size argument is invalid. Verification functions return False instead of raising."""


def hasher(name="sha256"):
    """Return (hash_fn(bytes)->bytes, digest_size). Only fixed-length standardized hashes are accepted."""
    if name not in ("sha256", "sha512", "sha3_256", "sha3_512"):
        raise ValueError("unsupported tree hash %r" % (name,))
    ctor = getattr(hashlib, name)
    return (lambda b: ctor(b).digest()), ctor().digest_size


def _largest_pow2_lt(n):
    """Largest power of two strictly smaller than n (n >= 2)."""
    k = 1
    while k << 1 < n:
        k <<= 1
    return k


class Tree:
    """Append-only RFC 9162 tree over leaf *inputs* (bytes).

    Storage: one bytearray per level holding the hashes of COMPLETE, aligned subtrees of size 2^level (level 0 = leaf
    hashes). ~2 * n * digest_size bytes. Any RFC 9162 subtree (always [lo, hi) with lo aligned to the largest power of two
    below hi - lo, or a complete aligned block) is then computed in O(log n)."""

    def __init__(self, hash_name="sha256"):
        self.hash_name = hash_name
        self.H, self.ds = hasher(hash_name)
        self.levels = [bytearray()]
        self.size = 0

    # -------------------------------------------------------------- building
    def leaf_hash(self, leaf_input):
        return self.H(LEAF_PREFIX + leaf_input)

    def node_hash(self, left, right):
        return self.H(NODE_PREFIX + left + right)

    def append(self, leaf_input):
        self.append_leaf_hash(self.leaf_hash(leaf_input))

    def append_leaf_hash(self, lh):
        if len(lh) != self.ds:
            raise ValueError("leaf hash length")
        ds, lv = self.ds, self.levels
        lv[0] += lh
        self.size += 1
        idx, level, h = self.size - 1, 0, lh
        while idx & 1:                         # this node completes a pair: build the parent
            left = bytes(lv[level][(idx - 1) * ds: idx * ds])
            h = self.node_hash(left, h)
            level += 1
            idx >>= 1
            if len(lv) <= level:
                lv.append(bytearray())
            lv[level] += h

    def extend(self, leaf_inputs):
        for x in leaf_inputs:
            self.append(x)

    def _block(self, level, i):
        ds = self.ds
        return bytes(self.levels[level][i * ds:(i + 1) * ds])

    def subtree(self, lo, hi):
        """MTH(D[lo:hi]) for the ranges RFC 9162 recursion produces. Requires 0 <= lo < hi <= size."""
        if not (0 <= lo < hi <= self.size):
            raise ProofError("subtree range")
        n = hi - lo
        if n & (n - 1) == 0 and lo % n == 0:   # complete aligned block
            return self._block(n.bit_length() - 1, lo // n)
        k = _largest_pow2_lt(n)
        return self.node_hash(self.subtree(lo, lo + k), self.subtree(lo + k, hi))

    def root(self, size=None):
        """MTH of the first `size` leaves (default: all). size 0 => HASH(empty)."""
        size = self.size if size is None else size
        if not (0 <= size <= self.size):
            raise ProofError("tree size %r beyond %d leaves" % (size, self.size))
        if size == 0:
            return self.H(b"")
        return self.subtree(0, size)

    # -------------------------------------------------------------- proofs (RFC 9162 2.1.3.1 / 2.1.4.1)
    def inclusion_proof(self, m, size=None):
        """PATH(m, D[0:size])."""
        size = self.size if size is None else size
        if not (0 <= m < size <= self.size):
            raise ProofError("leaf index %r not in tree of size %r" % (m, size))
        path = []
        lo, hi = 0, size
        while hi - lo > 1:                     # iterative PATH; collected root-down, returned leaf-up
            k = _largest_pow2_lt(hi - lo)
            if m < lo + k:
                path.append(self.subtree(lo + k, hi))
                hi = lo + k
            else:
                path.append(self.subtree(lo, lo + k))
                lo = lo + k
        path.reverse()
        return path

    def consistency_proof(self, m, n=None):
        """PROOF(m, D[0:n]) = SUBPROOF(m, D[0:n], true), 0 < m <= n."""
        n = self.size if n is None else n
        if not (0 < m <= n <= self.size):
            raise ProofError("consistency sizes %r -> %r" % (m, n))
        if m == n:
            return []
        out = []
        lo, hi, b = 0, n, True
        mm = m
        while True:
            if mm == hi - lo:
                if not b:
                    out.append(self.subtree(lo, hi))
                break
            k = _largest_pow2_lt(hi - lo)
            if mm <= k:
                out.append(self.subtree(lo + k, hi))
                hi = lo + k
            else:
                out.append(self.subtree(lo, lo + k))
                lo, mm, b = lo + k, mm - k, False
        out.reverse()
        return out


# ------------------------------------------------------------------ verification (RFC 9162 2.1.3.2 / 2.1.4.2)
def verify_inclusion(leaf_hash, leaf_index, tree_size, path, root, hash_name="sha256"):
    H, ds = hasher(hash_name)
    if not isinstance(leaf_index, int) or not isinstance(tree_size, int) or leaf_index < 0 or leaf_index >= tree_size:
        return False
    if len(leaf_hash) != ds or len(root) != ds or any(len(p) != ds for p in path):
        return False
    fn, sn, r = leaf_index, tree_size - 1, leaf_hash
    for p in path:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = H(NODE_PREFIX + p + r)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = H(NODE_PREFIX + r + p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def verify_consistency(first, second, first_hash, second_hash, path, hash_name="sha256"):
    H, ds = hasher(hash_name)
    if not all(isinstance(x, int) for x in (first, second)) or first < 0 or second < first:
        return False
    if len(first_hash) != ds or len(second_hash) != ds or any(len(p) != ds for p in path):
        return False
    if first == second:
        return len(path) == 0 and first_hash == second_hash
    if first == 0:                       # RFC 9162: the empty tree is consistent with every tree, proof is empty
        return len(path) == 0 and first_hash == H(b"")
    if not path:
        return False
    path = list(path)
    if first & (first - 1) == 0:         # first is an exact power of two
        path.insert(0, first_hash)
    fn, sn = first - 1, second - 1
    while fn & 1:
        fn >>= 1
        sn >>= 1
    fr = sr = path[0]
    for c in path[1:]:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            fr = H(NODE_PREFIX + c + fr)
            sr = H(NODE_PREFIX + c + sr)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            sr = H(NODE_PREFIX + sr + c)
        fn >>= 1
        sn >>= 1
    return fr == first_hash and sr == second_hash and sn == 0
