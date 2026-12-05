"""SLH-DSA-SHA2-256s signature VERIFICATION (FIPS 205), Python standard library only.

Written for alphamorph-verify so that the Python lineage verifies root/recovery signatures without the OpenSSL command-line
tool (pyca/cryptography has no SLH-DSA). Verification only: no key generation, no signing, no secret material.

Scope: parameter set SLH-DSA-SHA2-256s (n=32, h=64, d=8, h'=8, a=14, k=22, lg_w=4, m=47), "pure" SLH-DSA
(FIPS 205 Algorithm 24 slh_verify, empty context by default) and slh_verify_internal (Algorithm 20). HashSLH-DSA is not
implemented and pre-hash signatures are rejected as pure.

Tested against NIST ACVP SLH-DSA-sigVer-FIPS205 groups for this parameter set (internal and external/pure interfaces),
against OpenSSL 3.6 signatures and against the conformance vectors (tests/test_public_verifier.py).
Not constant time (verification handles public data only).
"""
import hashlib

N, H_FULL, D, HP, A, K, LG_W = 32, 64, 8, 8, 14, 22, 4
W = 1 << LG_W
LEN1 = 8 * N // LG_W                     # 64
LEN2 = 3                                 # floor(log2(LEN1 * (W - 1)) / LG_W) + 1
LEN = LEN1 + LEN2                        # 67
M_BYTES = 47
SIG_BYTES = N + K * (1 + A) * N + (H_FULL + D * LEN) * N     # 29792
PK_BYTES = 2 * N

WOTS_HASH, WOTS_PK, TREE, FORS_TREE, FORS_ROOTS = 0, 1, 2, 3, 4


class _Adrs:
    __slots__ = ("b",)

    def __init__(self, b=None):
        self.b = bytearray(32) if b is None else bytearray(b)

    def copy(self):
        return _Adrs(self.b)

    def _w(self, off, v, n=4):
        self.b[off:off + n] = v.to_bytes(n, "big")

    def layer(self, v):
        self._w(0, v)

    def tree(self, v):
        self._w(4, v, 12)

    def type_clear(self, t):
        self._w(16, t)
        self.b[20:32] = bytes(12)

    def keypair(self, v):
        self._w(20, v)

    def get_keypair(self):
        return int.from_bytes(self.b[20:24], "big")

    def chain(self, v):          # = tree height
        self._w(24, v)

    def hash(self, v):           # = tree index
        self._w(28, v)

    def get_index(self):
        return int.from_bytes(self.b[28:32], "big")

    def compressed(self):        # FIPS 205 sec. 11.2: ADRSc (22 bytes)
        b = self.b
        return bytes(b[3:4]) + bytes(b[8:16]) + bytes(b[19:20]) + bytes(b[20:32])


_PAD256 = bytes(64 - N)
_PAD512 = bytes(128 - N)


def _F(seed, adrs, m):
    return hashlib.sha256(seed + _PAD256 + adrs.compressed() + m).digest()[:N]


def _H(seed, adrs, m):           # also T_l (categories 3 and 5 use SHA-512)
    return hashlib.sha512(seed + _PAD512 + adrs.compressed() + m).digest()[:N]


def _mgf1_sha512(seed, length):
    out, c = b"", 0
    while len(out) < length:
        out += hashlib.sha512(seed + c.to_bytes(4, "big")).digest()
        c += 1
    return out[:length]


def _h_msg(r, pk_seed, pk_root, m):
    return _mgf1_sha512(r + pk_seed + hashlib.sha512(r + pk_seed + pk_root + m).digest(), M_BYTES)


def _base_2b(x, b, out_len):
    i = bits = total = 0
    out = []
    for _ in range(out_len):
        while bits < b:
            total = (total << 8) + x[i]
            i += 1
            bits += 8
        bits -= b
        out.append((total >> bits) & ((1 << b) - 1))
    return out


def _wots_pk_from_sig(sig, msg, seed, adrs):
    v = _base_2b(msg, LG_W, LEN1)
    csum = sum(W - 1 - x for x in v)
    csum <<= (8 - (LEN2 * LG_W) % 8) % 8
    v += _base_2b(csum.to_bytes((LEN2 * LG_W + 7) // 8, "big"), LG_W, LEN2)
    tmp = []
    for i in range(LEN):
        adrs.chain(i)
        x = sig[i * N:(i + 1) * N]
        for j in range(v[i], W - 1):
            adrs.hash(j)
            x = _F(seed, adrs, x)
        tmp.append(x)
    pk_adrs = adrs.copy()
    pk_adrs.type_clear(WOTS_PK)
    pk_adrs.keypair(adrs.get_keypair())
    return _H(seed, pk_adrs, b"".join(tmp))


def _xmss_pk_from_sig(idx, sig_xmss, msg, seed, adrs):
    adrs.type_clear(WOTS_HASH)
    adrs.keypair(idx)
    node = _wots_pk_from_sig(sig_xmss[:LEN * N], msg, seed, adrs)
    auth = sig_xmss[LEN * N:]
    adrs.type_clear(TREE)
    adrs.hash(idx)
    for k in range(HP):
        adrs.chain(k + 1)
        a = auth[k * N:(k + 1) * N]
        if (idx >> k) & 1 == 0:
            adrs.hash(adrs.get_index() // 2)
            node = _H(seed, adrs, node + a)
        else:
            adrs.hash((adrs.get_index() - 1) // 2)
            node = _H(seed, adrs, a + node)
    return node


def _fors_pk_from_sig(sig_fors, md, seed, adrs):
    idx = _base_2b(md, A, K)
    roots = []
    for i in range(K):
        base = i * (A + 1) * N
        adrs.chain(0)
        adrs.hash((i << A) + idx[i])
        node = _F(seed, adrs, sig_fors[base:base + N])
        for j in range(A):
            a = sig_fors[base + (j + 1) * N:base + (j + 2) * N]
            adrs.chain(j + 1)
            if (idx[i] >> j) & 1 == 0:
                adrs.hash(adrs.get_index() // 2)
                node = _H(seed, adrs, node + a)
            else:
                adrs.hash((adrs.get_index() - 1) // 2)
                node = _H(seed, adrs, a + node)
        roots.append(node)
    pk_adrs = adrs.copy()
    pk_adrs.type_clear(FORS_ROOTS)
    pk_adrs.keypair(adrs.get_keypair())
    return _H(seed, pk_adrs, b"".join(roots))


def verify_internal(msg, sig, pk):
    """FIPS 205 Algorithm 20 (slh_verify_internal). msg, sig, pk: bytes. Returns bool."""
    if not isinstance(sig, (bytes, bytearray)) or not isinstance(pk, (bytes, bytearray)):
        return False
    if len(sig) != SIG_BYTES or len(pk) != PK_BYTES:
        return False
    sig, pk = bytes(sig), bytes(pk)
    seed, root = pk[:N], pk[N:]
    r = sig[:N]
    sig_fors = sig[N:N + K * (1 + A) * N]
    sig_ht = sig[N + K * (1 + A) * N:]
    digest = _h_msg(r, seed, root, bytes(msg))
    md_len, tree_len, leaf_len = (K * A + 7) // 8, (H_FULL - H_FULL // D + 7) // 8, (H_FULL // D + 7) // 8
    md = digest[:md_len]
    idx_tree = int.from_bytes(digest[md_len:md_len + tree_len], "big") & ((1 << (H_FULL - H_FULL // D)) - 1)
    idx_leaf = int.from_bytes(digest[md_len + tree_len:md_len + tree_len + leaf_len], "big") & ((1 << (H_FULL // D)) - 1)
    adrs = _Adrs()
    adrs.tree(idx_tree)
    adrs.type_clear(FORS_TREE)
    adrs.keypair(idx_leaf)
    node = _fors_pk_from_sig(sig_fors, md, seed, adrs)
    xlen = (LEN + HP) * N
    adrs = _Adrs()
    adrs.tree(idx_tree)
    node = _xmss_pk_from_sig(idx_leaf, sig_ht[:xlen], node, seed, adrs)
    for j in range(1, D):
        idx_leaf = idx_tree & ((1 << HP) - 1)
        idx_tree >>= HP
        adrs.layer(j)
        adrs.tree(idx_tree)
        node = _xmss_pk_from_sig(idx_leaf, sig_ht[j * xlen:(j + 1) * xlen], node, seed, adrs)
    return node == root


def verify(msg, sig, pk, ctx=b""):
    """FIPS 205 Algorithm 24 (slh_verify, pure SLH-DSA): M' = 0x00 || len(ctx) || ctx || M."""
    if len(ctx) > 255:
        return False
    return verify_internal(b"\x00" + bytes([len(ctx)]) + bytes(ctx) + bytes(msg), sig, pk)
