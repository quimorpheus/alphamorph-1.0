#!/usr/bin/env python3
"""pqr_verify: standalone verifier for AlphaMorph Research release attestations (PQR-2 trust model v2, PQR-3 policy v2).

Independently runnable: one file, Python >= 3.9 standard library, plus ONE signature backend:
  * "openssl-cli": the OpenSSL >= 3.5 command-line tool (Ed25519, ML-DSA-65, SLH-DSA-SHA2-256s), or
  * "pyca": pyca/cryptography >= 48 for Ed25519 + ML-DSA-65 (SLH-DSA still through the OpenSSL CLI).
It reads no repository state. The only trust input is the pinned root keyid (and recovery keyids) given on the command line.

    pqr_verify.py --root-keyid sha256:<hex> [--recovery-keyid sha256:<hex> ... --recovery-threshold N]
                  --trust-dir DIR --envelope FILE
                  (--release rN | --latest [--min-release-index N] | --any-release)
                  [--tarball FILE] [--artifact NAME=FILE ...] [--tree DIR] [--signature-only]
                  [--predicate release|release-ledger|evolution-checkpoint|paper] [--at YYYY-MM-DDTHH:MM:SSZ]
                  [--allow-stale-revocations] [--state FILE] [--backend openssl-cli|pyca] [--json]
    pqr_verify.py --vectors FILE          # run a conformance-vector file; exit 0 iff every case matches

Result status (one of):
  ARTIFACT_VERIFIED       signatures, trust chain, schema AND at least one supplied artifact (bytes, tree or expected digest)
                          verified against a subject; `verified_subjects` lists exactly which      exit 0
  SIGNATURE_ONLY          everything except artifact bytes; only with --signature-only               exit 4
  STALE_REVOCATION_DATA   as above but the revocation list is past next_update (--allow-stale-revocations)  exit 3
  FAIL                    first failing rule, with a stable code                                   exit 1
Usage errors exit 2. A signer-asserted date is a claim, never a timestamp; validity uses the verifier clock or --at.
"""
import base64
import binascii
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

VERSION = "pqr-verify-py/2.2"
OPENSSL = os.environ.get("PQR_OPENSSL", "/opt/homebrew/opt/openssl@3/bin/openssl")

PT_INTOTO = "application/vnd.in-toto+json"
PT_TRUST = "application/vnd.alphamorph.trust.v1+json"
STATEMENT_V1 = "https://in-toto.io/Statement/v1"
PRED_RELEASE = "urn:alphamorph:attestation:release:v1"
PRED_LEDGER = "urn:alphamorph:attestation:release-ledger:v1"
PRED_CHECKPOINT = "urn:alphamorph:attestation:evolution-checkpoint:v1"
PRED_PAPER = "urn:alphamorph:attestation:paper:v1"             # separately published paper / reproduction package (PQR-3 sec. 10.4)
DECLARATION_KIND = "discontinuity-declaration"          # PQR-4 discontinuity declaration (checkpoint predicate, predicate.kind)
T_DELEGATION = "urn:alphamorph:trust:delegation:v1"
T_REVOCATIONS = "urn:alphamorph:trust:revocations:v1"
T_SEAL = "urn:alphamorph:trust:seal:v1"
T_TRANSITION = "urn:alphamorph:trust:root-transition:v1"
T_ROOT_REVOCATION = "urn:alphamorph:trust:root-revocation:v1"
T_KEYSET = "urn:alphamorph:keyset:v1"
SCOPE_SENTENCE = ("A valid attestation proves that a trusted key asserted specific data. It does not establish "
                  "scientific validity, correct experimental execution or profitability.")
LEDGER_NOTICE = (
    "This statement was created and signed on attestation_date. No cryptographic signature existed for any listed release when "
    "it was originally published: all listed releases were published with annotated, unsigned git tags and unsigned "
    "hash manifests. The signature endorses the listed published identifiers from attestation_date onward. It is not evidence that "
    "any identifier existed before attestation_date; evidence of earlier existence is the operator-controlled replicated copies "
    "(Twigpine, Hugging Face) and any separately retained third-party evidence.")

OID_ALG = {"1.3.101.112": "ed25519", "2.16.840.1.101.3.4.3.18": "ml-dsa-65", "2.16.840.1.101.3.4.3.24": "slh-dsa-sha2-256s"}
CLASSICAL, PQ, HASHROOT = "ed25519", "ml-dsa-65", "slh-dsa-sha2-256s"
ROOT_ALGS = {HASHROOT}
ROLE_CEILING = {"release": {PRED_RELEASE, PRED_LEDGER, PRED_PAPER}, "operational": {PRED_CHECKPOINT}}
ROLE_ALGS = {"release": {CLASSICAL, PQ}, "operational": {CLASSICAL, PQ}}
DAY = datetime.timedelta(days=1)
ROLE_MAX_LIFETIME = {"release": 762 * DAY, "operational": 101 * DAY}     # 24 months (+slack) / 100 days (+1)
REVOCATION_MAX_LIFETIME = 125 * DAY                                      # next_update - issued_at (policy: 120 days)
CLOCK_SKEW = datetime.timedelta(minutes=5)
DIGEST_HEX_LEN = {"sha256": 64, "sha3_512": 128, "rfc9162_sha256": 64}
RE_DOI = re.compile(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/:-]+")                  # DOI name (registrant prefix / suffix)
REVOCATION_REASONS = {"compromise", "superseded", "retired"}
ROOT_REVOCATION_REASONS = {"compromise", "loss", "retired"}
RE_KEYID = re.compile(r"sha256:[0-9a-f]{64}")
RE_HEX64 = re.compile(r"[0-9a-f]{64}")
RE_TAG = re.compile(r"r(0|[1-9][0-9]{0,5})(\.[1-9][0-9]{0,5})?")   # rN or point release rN.M (M >= 1)
RE_GITID = re.compile(r"[0-9a-f]{40}")


class Fail(Exception):
    def __init__(self, code, detail=""):
        super().__init__("%s: %s" % (code, detail))
        self.code, self.detail = code, detail


# ---------------------------------------------------------------- AMC-JSON (RFC 8785 restricted profile) ---------
MAX_INT = 2 ** 53 - 1


def _check(o, path="$"):
    if isinstance(o, bool) or o is None:
        return
    if isinstance(o, int):
        if abs(o) > MAX_INT:
            raise Fail("E_MALFORMED_PAYLOAD", "integer out of range at " + path)
        return
    if isinstance(o, float):
        raise Fail("E_MALFORMED_PAYLOAD", "floats are not allowed at " + path)
    if isinstance(o, str):
        try:
            o.encode("utf-8")
        except UnicodeEncodeError:
            raise Fail("E_MALFORMED_PAYLOAD", "lone surrogate at " + path)
        return
    if isinstance(o, list):
        for i, v in enumerate(o):
            _check(v, "%s[%d]" % (path, i))
        return
    if isinstance(o, dict):
        for k, v in o.items():
            if not isinstance(k, str) or not k.isascii():
                raise Fail("E_MALFORMED_PAYLOAD", "object keys must be ASCII strings at " + path)
            _check(v, path + "." + k)
        return
    raise Fail("E_MALFORMED_PAYLOAD", "unsupported type at " + path)


def canon(obj):
    _check(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _no_dupes(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Fail("E_MALFORMED_PAYLOAD", "duplicate key " + k)
        d[k] = v
    return d


def _bad_const(x):
    raise Fail("E_MALFORMED_PAYLOAD", "non-finite number " + x)


def _no_surrogates(o, code):
    if isinstance(o, str):
        try:
            o.encode("utf-8")
        except UnicodeEncodeError:
            raise Fail(code, "lone surrogate")
    elif isinstance(o, list):
        for v in o:
            _no_surrogates(v, code)
    elif isinstance(o, dict):
        for k, v in o.items():
            _no_surrogates(k, code)
            _no_surrogates(v, code)


def strict_loads(b, code="E_MALFORMED_PAYLOAD"):
    """Strict JSON: UTF-8, no duplicate keys, no floats/exponents, no NaN/Infinity, no lone surrogates, no control characters
    in strings, nothing after the value."""
    try:
        s = b.decode("utf-8")
        o = json.loads(s, object_pairs_hook=_no_dupes, parse_constant=_bad_const,
                       parse_float=lambda x: (_ for _ in ()).throw(Fail(code, "float " + x)))
        _no_surrogates(o, code)
        return o
    except Fail as e:
        raise Fail(code, e.detail)
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise Fail(code, str(e)[:120])


def parse_canonical(b, code="E_MALFORMED_PAYLOAD"):
    obj = strict_loads(b, code)
    try:
        c = canon(obj)
    except Fail as e:
        raise Fail(code, e.detail)
    if c != b:
        raise Fail(code, "payload is not in AMC-JSON canonical form")
    return obj


# ---------------------------------------------------------------- DSSE ---------------------------------------------
def pae(payload_type, body):
    t = payload_type.encode("utf-8")
    return b"DSSEv1 %d %s %d %s" % (len(t), t, len(body), body)


_B64 = re.compile(r"[A-Za-z0-9+/\-_]*={0,2}")


def b64d(s):
    """DSSE: accept standard or URL-safe base64, padded or not. Anything else (junk, inner '=') is malformed."""
    if not isinstance(s, str) or not _B64.fullmatch(s):
        raise Fail("E_MALFORMED_ENVELOPE", "invalid base64")
    t = s.rstrip("=").replace("-", "+").replace("_", "/")
    if len(t) % 4 == 1:
        raise Fail("E_MALFORMED_ENVELOPE", "invalid base64 length")
    try:
        return base64.b64decode(t + "=" * (-len(t) % 4), validate=True)
    except (binascii.Error, ValueError):
        raise Fail("E_MALFORMED_ENVELOPE", "invalid base64")


def b64e(b):
    return base64.b64encode(b).decode("ascii")


def parse_envelope(raw):
    env = strict_loads(raw, "E_MALFORMED_ENVELOPE") if isinstance(raw, (bytes, bytearray)) else raw
    if not isinstance(env, dict) or not all(k in env for k in ("payload", "payloadType", "signatures")):
        raise Fail("E_MALFORMED_ENVELOPE", "missing payload/payloadType/signatures")
    if not isinstance(env["payloadType"], str) or not isinstance(env["signatures"], list):
        raise Fail("E_MALFORMED_ENVELOPE", "bad field types")
    payload = b64d(env["payload"])
    sigs = []
    for s in env["signatures"]:
        if not isinstance(s, dict) or "sig" not in s:
            raise Fail("E_MALFORMED_ENVELOPE", "signature without sig")
        kid = s.get("keyid", "")
        if not isinstance(kid, str) or not kid:
            raise Fail("E_MALFORMED_ENVELOPE", "policy requires a keyid on every signature")
        sigs.append((kid, b64d(s["sig"])))
    if not sigs:
        raise Fail("E_NO_SIGNATURES", "envelope has no signatures")
    kids = [k for k, _ in sigs]
    if len(set(kids)) != len(kids):
        raise Fail("E_DUPLICATE_SIGNATURE", "keyid appears more than once")
    return env["payloadType"], payload, sigs


# ---------------------------------------------------------------- keys ---------------------------------------------
def _der(b, i, tag):
    if i + 2 > len(b) or b[i] != tag:
        raise Fail("E_MALFORMED_KEY", "not a DER SubjectPublicKeyInfo")
    n, j = b[i + 1], i + 2
    if n & 0x80:
        k = n & 0x7F
        if k not in (1, 2) or j + k > len(b):
            raise Fail("E_MALFORMED_KEY", "DER length")
        n, j = int.from_bytes(b[j:j + k], "big"), j + k
    if j + n > len(b):
        raise Fail("E_MALFORMED_KEY", "DER truncated")
    return j, j + n


def spki_parse(spki):
    """DER SubjectPublicKeyInfo -> (algorithm, raw public key). Only the three supported OIDs; no parameters."""
    if not isinstance(spki, (bytes, bytearray)):
        raise Fail("E_MALFORMED_KEY", "SPKI is not bytes")
    s, e = _der(spki, 0, 0x30)
    if e != len(spki):
        raise Fail("E_MALFORMED_KEY", "trailing data")
    a, ae = _der(spki, s, 0x30)
    o, oe = _der(spki, a, 0x06)
    oid = spki[o:oe]
    arcs = [oid[0] // 40, oid[0] % 40] if oid else []
    v = 0
    for c in oid[1:]:
        v = (v << 7) | (c & 0x7F)
        if not c & 0x80:
            arcs.append(v)
            v = 0
    dotted = ".".join(map(str, arcs))
    bs, be = _der(spki, ae, 0x03)
    if be != e or bs >= be or spki[bs] != 0:
        raise Fail("E_MALFORMED_KEY", "bit string")
    if dotted not in OID_ALG:
        raise Fail("E_UNSUPPORTED_ALGORITHM", "OID " + dotted)
    if oe != ae:
        raise Fail("E_MALFORMED_KEY", "algorithm parameters present")
    alg, raw = OID_ALG[dotted], bytes(spki[bs + 1:be])
    if len(raw) != {CLASSICAL: 32, PQ: 1952, HASHROOT: 64}[alg]:
        raise Fail("E_MALFORMED_KEY", "public key length")
    return alg, raw


def spki_alg(spki):
    return spki_parse(spki)[0]


def keyid(spki):
    return "sha256:" + hashlib.sha256(spki).hexdigest()


def fingerprint(spki):
    h = hashlib.sha256(spki).hexdigest().upper()
    return "%s %s" % (spki_alg(spki).upper(), " ".join(h[i:i + 4] for i in range(0, 64, 4)))


def keyset_id(keyids):
    return "sha256:" + hashlib.sha256(canon({"_type": T_KEYSET, "keyids": sorted(keyids)})).hexdigest()


# ---------------------------------------------------------------- backends -----------------------------------------
def openssl_verify(alg, spki, msg, sig, workdir=None):
    with tempfile.TemporaryDirectory(dir=workdir) as d:
        for n, b in (("p.der", spki), ("m", msg), ("s", sig)):
            with open(os.path.join(d, n), "wb") as f:
                f.write(b)
        try:
            r = subprocess.run([OPENSSL, "pkeyutl", "-verify", "-rawin", "-pubin", "-keyform", "DER", "-inkey",
                                os.path.join(d, "p.der"), "-in", os.path.join(d, "m"), "-sigfile", os.path.join(d, "s")],
                               capture_output=True)
        except OSError as e:
            raise Fail("E_UNSUPPORTED_ALGORITHM", "OpenSSL CLI unavailable: %s" % e)
        return r.returncode == 0


def pyca_verify(alg, spki, msg, sig):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.serialization import load_der_public_key
    if alg not in (CLASSICAL, PQ):
        raise Fail("E_UNSUPPORTED_ALGORITHM", alg + " not available in pyca")
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa
    except ImportError:
        raise Fail("E_UNSUPPORTED_ALGORITHM", "pyca without ML-DSA")
    k = load_der_public_key(spki)
    if not isinstance(k, {CLASSICAL: ed25519.Ed25519PublicKey, PQ: mldsa.MLDSA65PublicKey}[alg]):
        raise Fail("E_MALFORMED_KEY", "key type does not match " + alg)
    try:
        k.verify(sig, msg)                    # ML-DSA: pure, empty context
        return True
    except (InvalidSignature, ValueError):
        return False


def default_verify(alg, spki, msg, sig):
    if alg in (CLASSICAL, PQ):
        try:
            import cryptography.hazmat.primitives.asymmetric.mldsa  # noqa: F401
            return pyca_verify(alg, spki, msg, sig)
        except ImportError:
            return openssl_verify(alg, spki, msg, sig)
    if alg in ROOT_ALGS:
        return openssl_verify(alg, spki, msg, sig)
    raise Fail("E_UNSUPPORTED_ALGORITHM", alg)


BACKENDS = {"pyca": default_verify, "openssl-cli": openssl_verify}


# ---------------------------------------------------------------- small validators -----------------------------------
def parse_utc(s, code="E_MALFORMED_PAYLOAD"):
    if not isinstance(s, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", s):
        raise Fail(code, "bad UTC time " + repr(s)[:40])
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        raise Fail(code, "bad UTC time " + repr(s)[:40])


def utc(dt):
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _req(d, k, typ, code, ctx):
    if not isinstance(d, dict) or k not in d or not isinstance(d[k], typ) or (typ is int and isinstance(d[k], bool)):
        raise Fail(code, "%s.%s missing or wrong type" % (ctx, k))
    return d[k]


def _hexdigest_ok(alg, v):
    n = DIGEST_HEX_LEN.get(alg)
    return n is not None and isinstance(v, str) and len(v) == n and all(c in "0123456789abcdef" for c in v)


# ---------------------------------------------------------------- trust anchors, state, trust statements -------------
class TrustStore:
    """Inputs of one verification.
    pinned_root: ROOT keyid pinned in the verifier (obtained out of band, PQR-2 sec. 4.3).
    root_spki: ROOT public key bytes (from the TRUST directory; checked against the pin).
    trust_envelopes: root-signed DSSE envelopes (delegations, revocations, seals, root transitions, root revocations).
    pinned_recovery: RECOVERY keyids pinned with the root; recovery_spki: their public keys; recovery_threshold: t of n.
    state: verifier state dict (see new_state); authenticated trust progress is written into it in place on EVERY result
           (also FAIL), the release high-water only on success; the caller must persist it.
    min_revocation_serial: legacy initial high-water mark for the pinned root."""

    def __init__(self, pinned_root, root_spki, trust_envelopes, min_revocation_serial=0, verify_fn=default_verify,
                 pinned_recovery=(), recovery_spki=(), recovery_threshold=1, state=None):
        self.pinned_root, self.root_spki, self.envs = pinned_root, root_spki, list(trust_envelopes)
        self.min_rev_serial, self.vf = min_revocation_serial, verify_fn
        self.pinned_recovery, self.recovery_spki = list(pinned_recovery), list(recovery_spki)
        self.recovery_threshold = recovery_threshold
        self.state = state


STATE_VERSION = 3


def new_state():
    """Verifier state v3 (PQR-2 sec. 8.1 rule 6). Everything except release_high_water is AUTHENTICATED TRUST STATE: it is
    learned only from root/recovery-signed statements and is persisted whether or not the target attestation passes.
      revocation_high_water{root: serial} + revocation_high_water_sha256{root: payload sha256 of that list}
      revoked_entries{root: {id: {id_type, reason, revoked_at, still_valid_payload_sha256, serial, source_sha256}}} (monotonic)
      delegation_high_water{root: {keyset_id: {serial, sha256}}}
      provenance{denied_roots{keyid: {by, source_sha256}}, root_transitions{epoch: {kind, old_root_keyid, new_root_keyid,
                 source_sha256}}}: which authenticated object taught the verifier each deny-pin / transition.
    release_high_water is target state: updated only after a successful --latest verification."""
    return {"version": STATE_VERSION, "current_root": None, "epoch": 1, "retired_roots": {}, "denied_roots": [],
            "carried_forward_sha256": [], "revocation_high_water": {}, "revocation_high_water_sha256": {},
            "revoked_entries": {}, "delegation_high_water": {}, "provenance": {"denied_roots": {}, "root_transitions": {}},
            "release_high_water": None}


def _isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _strmap(x, ok):
    return isinstance(x, dict) and all(isinstance(k, str) and ok(v) for k, v in x.items())


def _strlist(x):
    return isinstance(x, list) and all(isinstance(v, str) for v in x)


def _rev_rec_ok(d):
    return (isinstance(d, dict) and d.get("id_type") in ("keyid", "keyset_id") and isinstance(d.get("reason"), str)
            and isinstance(d.get("revoked_at"), str) and _strlist(d.get("still_valid_payload_sha256"))
            and _isint(d.get("serial")) and isinstance(d.get("source_sha256"), str))


def _prov_ok(p):
    return (isinstance(p, dict) and _strmap(p.get("denied_roots", {}), lambda d: isinstance(d, dict) and isinstance(d.get("by"), str)
                                            and isinstance(d.get("source_sha256"), str))
            and _strmap(p.get("root_transitions", {}), lambda d: isinstance(d, dict) and all(
                isinstance(d.get(k), str) for k in ("kind", "old_root_keyid", "new_root_keyid", "source_sha256"))))


def normalize_state(s):
    """Validate a persisted state (v2 or v3) and return a deep v3 copy. Raises Fail(E_STATE_INVALID)."""
    C = "E_STATE_INVALID"
    if not isinstance(s, dict) or not _isint(s.get("version")) or s["version"] not in (2, STATE_VERSION):
        raise Fail(C, "state must be an object with version 2 or %d" % STATE_VERSION)
    n = new_state()
    cr = s.get("current_root")
    if cr is not None and not (isinstance(cr, dict) and isinstance(cr.get("keyid"), str) and isinstance(cr.get("spki"), str)):
        raise Fail(C, "current_root")
    ep, rel = s.get("epoch", 1), s.get("release_high_water")
    if not _isint(ep) or ep < 1 or (rel is not None and not _isint(rel)):
        raise Fail(C, "epoch/release_high_water")
    checks = {"retired_roots": lambda x: _strmap(x, lambda v: isinstance(v, str)), "denied_roots": _strlist,
              "carried_forward_sha256": _strlist, "revocation_high_water": lambda x: _strmap(x, _isint),
              "revocation_high_water_sha256": lambda x: _strmap(x, lambda v: isinstance(v, str)),
              "revoked_entries": lambda x: _strmap(x, lambda m: _strmap(m, _rev_rec_ok)),
              "delegation_high_water": lambda x: _strmap(x, lambda m: _strmap(m, lambda d: isinstance(d, dict) and _isint(d.get("serial"))
                                                                          and isinstance(d.get("sha256"), str))),
              "provenance": _prov_ok}
    for k, ok in checks.items():
        v = s.get(k, n[k])
        if not ok(v):
            raise Fail(C, k)
        n[k] = v
    n["current_root"], n["epoch"], n["release_high_water"] = cr, ep, rel
    n["provenance"] = {"denied_roots": n["provenance"].get("denied_roots", {}), "root_transitions": n["provenance"].get("root_transitions", {})}
    return json.loads(json.dumps(n))


def _commit_state(state, new):
    state.clear()
    state.update(json.loads(json.dumps(new)))


class PostRenameError(OSError):
    """The new state file is already installed (rename done) but the directory sync failed."""


def save_state(path, state):
    """Atomic, durable state write: unique temp file in the same directory (mode 0600), write, fsync (F_FULLFSYNC on macOS),
    rename over the target, fsync the directory. An error BEFORE the rename leaves the old state file untouched; an error
    AFTER it (directory open/fsync) raises PostRenameError: the new file is installed and its durability is uncertain."""
    d = os.path.dirname(os.path.abspath(path))
    data = (json.dumps(state, sort_keys=True, indent=1) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=d)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            _full_fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        dfd = os.open(d, os.O_RDONLY)
        try:
            _full_fsync(dfd)
        finally:
            os.close(dfd)
    except OSError as e:
        raise PostRenameError(str(e))


def _full_fsync(fd):
    try:
        import fcntl
        if hasattr(fcntl, "F_FULLFSYNC"):
            fcntl.fcntl(fd, fcntl.F_FULLFSYNC)
            return
    except OSError:
        pass
    os.fsync(fd)


def _sig_by(env_sigs, m, keys, vf):
    """keys: {keyid: (alg, spki)}. Returns the set of those keyids whose signature verifies over m. A bad signature by one
    of them is fatal (signer fault or tampering)."""
    out = set()
    for kid, sig in env_sigs:
        if kid in keys:
            alg, spki = keys[kid]
            if not vf(alg, spki, m, sig):
                raise Fail("E_BAD_SIGNATURE", "trust signature by %s invalid" % kid)
            out.add(kid)
    return out


def _validate_trust(st, at):
    """Schema + bounds of a trust statement. Raises Fail(E_TRUST_INVALID)."""
    C = "E_TRUST_INVALID"
    t = _req(st, "_type", str, C, "trust")
    if t == T_DELEGATION:
        for k in ("root_keyid", "keyset_id", "role"):
            _req(st, k, str, C, "delegation")
        if not RE_KEYID.fullmatch(st["root_keyid"]) or not RE_KEYID.fullmatch(st["keyset_id"]) or st["role"] not in ROLE_CEILING:
            raise Fail(C, "delegation ids/role")
        if _req(st, "serial", int, C, "delegation") < 1:
            raise Fail(C, "serial")
        keys = _req(st, "keys", list, C, "delegation")
        if not keys:
            raise Fail(C, "no keys")
        for k in keys:
            for f in ("alg", "keyid", "spki"):
                _req(k, f, str, C, "delegation.keys[]")
        sc = _req(st, "scope", dict, C, "delegation")
        for f in ("payload_types", "predicate_types"):
            if not all(isinstance(x, str) for x in _req(sc, f, list, C, "scope")):
                raise Fail(C, "scope." + f)
        nb, na = parse_utc(st.get("not_before"), C), parse_utc(st.get("not_after"), C)
        ia = parse_utc(st.get("issued_at"), C)
        if not nb < na or na - nb > ROLE_MAX_LIFETIME[st["role"]] or ia > na:
            raise Fail(C, "delegation validity bounds (not_before < not_after, max lifetime %s)" % ROLE_MAX_LIFETIME[st["role"]].days)
    elif t == T_REVOCATIONS:
        if not RE_KEYID.fullmatch(_req(st, "root_keyid", str, C, "revocations")) or _req(st, "serial", int, C, "revocations") < 1:
            raise Fail(C, "revocations ids/serial")
        ia, nu = parse_utc(st.get("issued_at"), C), parse_utc(st.get("next_update"), C)
        if not ia < nu or nu - ia > REVOCATION_MAX_LIFETIME:
            raise Fail(C, "revocation list lifetime (issued_at < next_update <= issued_at + %d days)" % REVOCATION_MAX_LIFETIME.days)
        if ia > at + CLOCK_SKEW:
            raise Fail(C, "revocation list issued in the future")
        for e in _req(st, "entries", list, C, "revocations"):
            if not isinstance(e, dict) or (("keyid" in e) == ("keyset_id" in e)):
                raise Fail(C, "entry needs exactly one of keyid/keyset_id")
            if not RE_KEYID.fullmatch(str(e.get("keyid", e.get("keyset_id")))) or e.get("reason") not in REVOCATION_REASONS:
                raise Fail(C, "entry id/reason")
            parse_utc(e.get("revoked_at"), C)
            sv = e.get("still_valid_payload_sha256", [])
            if not isinstance(sv, list) or not all(isinstance(x, str) and RE_HEX64.fullmatch(x) for x in sv):
                raise Fail(C, "still_valid_payload_sha256")
    elif t == T_SEAL:
        if not RE_KEYID.fullmatch(_req(st, "root_keyid", str, C, "seal")) or not RE_KEYID.fullmatch(_req(st, "keyset_id", str, C, "seal")):
            raise Fail(C, "seal ids")
        parse_utc(st.get("issued_at"), C)
        if not all(isinstance(x, str) and RE_HEX64.fullmatch(x) for x in _req(st, "payload_sha256", list, C, "seal")):
            raise Fail(C, "seal digests")
    elif t == T_TRANSITION:
        if _req(st, "epoch", int, C, "transition") < 2 or _req(st, "kind", str, C, "transition") not in ("planned", "recovery"):
            raise Fail(C, "transition epoch/kind")
        if not RE_KEYID.fullmatch(_req(st, "old_root_keyid", str, C, "transition")):
            raise Fail(C, "old_root_keyid")
        nr = _req(st, "new_root", dict, C, "transition")
        for f in ("alg", "keyid", "spki"):
            _req(nr, f, str, C, "transition.new_root")
        parse_utc(st.get("issued_at"), C)
        if not all(isinstance(x, str) and RE_HEX64.fullmatch(x) for x in _req(st, "carry_forward_sha256", list, C, "transition")):
            raise Fail(C, "carry_forward_sha256")
    elif t == T_ROOT_REVOCATION:
        if not RE_KEYID.fullmatch(_req(st, "revoked_root_keyid", str, C, "root-revocation")):
            raise Fail(C, "revoked_root_keyid")
        if _req(st, "reason", str, C, "root-revocation") not in ROOT_REVOCATION_REASONS:
            raise Fail(C, "reason")
        parse_utc(st.get("issued_at"), C)
    else:
        raise Fail(C, "unknown trust statement type")
    return t


def load_trust(ts, at):
    """Resolve the current root (transitions, deny-pins), then the authority it issued. Returns a view dict.
    Rules (PQR-2 sec. 4.4, 7.3, 8): only the CURRENT root issues fresh authority; retired roots count only for payloads that a
    planned transition carried forward; denied roots count for nothing; serials are per (root, type) and an equal serial with
    different bytes is a conflict (also against the statement remembered in the state); delegations are selected by highest
    validated serial and may not fall below the remembered per-key-set high-water; revocations carry forward and are monotonic.
    The authenticated trust state learned so far is returned in view["new_state"] or, on failure, attached to the Fail as
    `trust_state`, so the caller persists it whatever happens to the target attestation."""
    st8 = normalize_state(ts.state) if ts.state is not None else new_state()
    if not isinstance(ts.pinned_root, str) or not RE_KEYID.fullmatch(ts.pinned_root):
        raise Fail("E_ROOT_UNTRUSTED", "pinned root keyid malformed")
    if keyid(ts.root_spki) != ts.pinned_root:
        raise Fail("E_ROOT_UNTRUSTED", "root key does not match the pinned fingerprint")
    if spki_alg(ts.root_spki) not in ROOT_ALGS:
        raise Fail("E_UNSUPPORTED_ALGORITHM", "root algorithm")
    recovery = {}
    for spki in ts.recovery_spki:
        kid = keyid(spki)
        if kid not in ts.pinned_recovery:
            raise Fail("E_RECOVERY_UNTRUSTED", "recovery key %s is not pinned" % kid)
        if spki_alg(spki) not in ROOT_ALGS:
            raise Fail("E_UNSUPPORTED_ALGORITHM", "recovery algorithm")
        recovery[kid] = (HASHROOT, spki)
    thr = ts.recovery_threshold
    if ts.pinned_recovery and not (isinstance(thr, int) and 1 <= thr <= len(ts.pinned_recovery)):
        raise Fail("E_RECOVERY_UNTRUSTED", "recovery threshold")
    # parse every trust envelope once; collect signers later
    items = []
    for env in ts.envs:
        try:
            pt, payload, sigs = parse_envelope(env)
            if pt != PT_TRUST:
                continue
            stmt = parse_canonical(payload, "E_TRUST_INVALID")
            if not isinstance(stmt, dict):
                continue
            items.append({"stmt": stmt, "payload": payload, "sigs": sigs, "sha": hashlib.sha256(payload).hexdigest(),
                          "pae": pae(pt, payload)})
        except Fail:
            continue
    items.sort(key=lambda i: i["sha"])           # processing order is independent of input order
    # ---- authenticated trust state (copied from the persisted state; only authenticated statements change it)
    denied = set(st8["denied_roots"])
    retired = dict(st8["retired_roots"])                                 # keyid -> spki b64
    carried = set(st8["carried_forward_sha256"])
    hw, hw_sha = dict(st8["revocation_high_water"]), dict(st8["revocation_high_water_sha256"])
    revoked, dhw = st8["revoked_entries"], st8["delegation_high_water"]
    prov_d, prov_t = st8["provenance"]["denied_roots"], st8["provenance"]["root_transitions"]
    if st8["current_root"]:
        try:
            cur_spki = b64d(st8["current_root"]["spki"])
        except Fail:
            raise Fail("E_STATE_INVALID", "state current_root spki does not hash to its keyid")
        cur_kid, epoch = st8["current_root"]["keyid"], st8["epoch"]
        if keyid(cur_spki) != cur_kid:
            raise Fail("E_STATE_INVALID", "state current_root spki does not hash to its keyid")
    else:
        cur_kid, cur_spki, epoch = ts.pinned_root, ts.root_spki, 1
    all_roots = {cur_kid: cur_spki}
    try:
        all_roots.update({k: b64d(v) for k, v in retired.items()})
    except Fail:
        raise Fail("E_STATE_INVALID", "retired root spki")

    def snapshot():
        return json.loads(json.dumps({
            "version": STATE_VERSION, "current_root": {"keyid": cur_kid, "spki": b64e(cur_spki)}, "epoch": epoch,
            "retired_roots": retired, "denied_roots": sorted(denied), "carried_forward_sha256": sorted(carried),
            "revocation_high_water": hw, "revocation_high_water_sha256": hw_sha, "revoked_entries": revoked,
            "delegation_high_water": dhw, "provenance": {"denied_roots": prov_d, "root_transitions": prov_t},
            "release_high_water": st8["release_high_water"]}))

    try:
        # ---- root chain
        transitions = [i for i in items if i["stmt"].get("_type") == T_TRANSITION]
        while True:
            cands = {}
            for it in transitions:
                s = it["stmt"]
                try:
                    _validate_trust(s, at)
                    if s["old_root_keyid"] != cur_kid or s["epoch"] != epoch + 1:
                        continue
                    nspki = b64d(s["new_root"]["spki"])
                    if keyid(nspki) != s["new_root"]["keyid"] or spki_alg(nspki) != s["new_root"]["alg"] or s["new_root"]["alg"] not in ROOT_ALGS:
                        continue
                    if s["new_root"]["keyid"] in denied or s["new_root"]["keyid"] in all_roots:
                        continue
                    keys = dict(recovery)
                    keys[s["new_root"]["keyid"]] = (HASHROOT, nspki)
                    if s["kind"] == "planned":
                        keys[cur_kid] = (HASHROOT, cur_spki)
                    signed = _sig_by(it["sigs"], it["pae"], keys, ts.vf)
                except Fail:
                    continue
                nrec = len(signed & set(recovery))
                ok = s["new_root"]["keyid"] in signed and nrec >= thr and (s["kind"] == "recovery" or cur_kid in signed)
                if ok and recovery:
                    cands[it["sha"]] = (it, nspki)
            if not cands:
                break
            if len(cands) > 1:
                raise Fail("E_ROOT_CONFLICT", "competing valid root transitions from %s at epoch %d" % (cur_kid, epoch + 1))
            it, nspki = next(iter(cands.values()))
            s = it["stmt"]
            if s["kind"] == "planned":
                retired[cur_kid] = b64e(cur_spki)
                carried.update(s["carry_forward_sha256"])
            else:
                denied.add(cur_kid)
                retired.pop(cur_kid, None)
                prov_d.setdefault(cur_kid, {"by": "recovery-transition", "source_sha256": it["sha"]})
            prov_t[str(epoch + 1)] = {"kind": s["kind"], "old_root_keyid": cur_kid, "new_root_keyid": s["new_root"]["keyid"],
                                      "source_sha256": it["sha"]}
            cur_kid, cur_spki, epoch = s["new_root"]["keyid"], nspki, epoch + 1
            all_roots[cur_kid] = cur_spki
        # ---- deny-pins: a root-revocation signed by the revoked root itself (pre-signed) or by the recovery threshold
        for it in items:
            s = it["stmt"]
            if s.get("_type") != T_ROOT_REVOCATION:
                continue
            try:
                _validate_trust(s, at)
                r = s["revoked_root_keyid"]
                keys = dict(recovery)
                if r in all_roots:
                    keys[r] = (HASHROOT, all_roots[r])
                signed = _sig_by(it["sigs"], it["pae"], keys, ts.vf)
            except Fail:
                continue
            if r in signed or (recovery and len(signed & set(recovery)) >= thr):
                denied.add(r)
                prov_d.setdefault(r, {"by": "root-revocation", "source_sha256": it["sha"]})
        for r in list(retired):
            if r in denied:
                retired.pop(r)
        if cur_kid in denied:
            raise Fail("E_ROOT_REVOKED", "the current root %s is revoked (deny-pin); re-pin through the recovery authority" % cur_kid)
        # ---- authority statements
        view = {"root": cur_kid, "epoch": epoch, "delegations": {}, "bad_delegations": {}, "rolled_back": {}, "reused": set(),
                "revocations": None, "rev_entries": [], "seals": {}, "denied": denied, "retired": retired, "carried": carried}
        seen_serial = {}
        committed = {}                                   # (root, type, serial) -> payload sha256 remembered in the state
        for root in sorted(hw_sha):
            if root in hw:
                committed[(root, T_REVOCATIONS, hw[root])] = hw_sha[root]
        for root in sorted(dhw):
            for ks in sorted(dhw[root]):
                committed[(root, T_DELEGATION, dhw[root][ks]["serial"])] = dhw[root][ks]["sha256"]
        by_type = {T_DELEGATION: [], T_REVOCATIONS: [], T_SEAL: []}
        for it in items:
            s = it["stmt"]
            t = s.get("_type")
            if t not in by_type:
                continue
            rk = s.get("root_keyid")
            if rk == cur_kid:
                fresh = True
            elif rk in retired and it["sha"] in carried:
                fresh = False
            else:
                if t == T_DELEGATION and isinstance(s.get("keyset_id"), str):
                    view["bad_delegations"].setdefault(s["keyset_id"], "not issued by the current root (or a carried-forward retired root)")
                continue
            try:
                signed = _sig_by(it["sigs"], it["pae"], {rk: (HASHROOT, all_roots[rk])}, ts.vf)
                if rk not in signed:
                    raise Fail("E_TRUST_INVALID", "not signed by the root it names")
            except Fail as e:                     # unauthenticated input: it cannot name or change anything
                if t == T_DELEGATION and isinstance(s.get("keyset_id"), str):
                    view["bad_delegations"].setdefault(s["keyset_id"], e.detail)
                continue
            try:
                _validate_trust(s, at)
            except Fail as e:                     # authentic but out of bounds: a signer fault
                if t == T_REVOCATIONS and fresh:
                    raise Fail("E_REVOCATION_INVALID", e.detail)
                if t == T_DELEGATION and isinstance(s.get("keyset_id"), str):
                    view["bad_delegations"].setdefault(s["keyset_id"], e.detail)
                continue
            if "serial" in s:
                k = (rk, t, s["serial"])
                if k in seen_serial and seen_serial[k] != it["sha"]:
                    raise Fail("E_TRUST_CONFLICT", "two different %s statements with serial %d from %s" % (t.rsplit(":", 2)[-2], s["serial"], rk))
                if k in committed and committed[k] != it["sha"]:
                    raise Fail("E_TRUST_CONFLICT", "%s serial %d from %s differs from the statement remembered in the verifier state"
                               % (t.rsplit(":", 2)[-2], s["serial"], rk))
                seen_serial[k] = it["sha"]
            by_type[t].append((s, fresh, it))
        # delegations: highest validated serial per key set (input order irrelevant), never below the remembered high-water
        chosen = {}
        for s, fresh, it in sorted(by_type[T_DELEGATION], key=lambda x: (x[0]["serial"], x[2]["sha"])):
            ok = True
            try:
                kids = []
                for k in s["keys"]:
                    spki = b64d(k["spki"])
                    if keyid(spki) != k["keyid"] or spki_alg(spki) != k["alg"]:
                        ok = False
                    kids.append(k["keyid"])
                if keyset_id(kids) != s["keyset_id"] or len(set(kids)) != len(kids):
                    ok = False
                if sorted(k["alg"] for k in s["keys"]) != sorted(ROLE_ALGS[s["role"]]):
                    ok = False
                if parse_utc(s["issued_at"]) > at + CLOCK_SKEW:
                    ok = False
            except (KeyError, TypeError, Fail):
                ok = False
            if not ok:
                view["bad_delegations"].setdefault(s["keyset_id"], "delegation content invalid")
                continue
            chosen[s["keyset_id"]] = (s, it)
        for ks in sorted(chosen):
            s, it = chosen[ks]
            prev = dhw.get(s["root_keyid"], {}).get(ks)
            if prev is not None and s["serial"] < prev["serial"]:
                view["rolled_back"][ks] = "delegation serial %d < remembered high-water %d for key set %s (root %s)" % (
                    s["serial"], prev["serial"], ks, s["root_keyid"])
                continue
            dhw.setdefault(s["root_keyid"], {})[ks] = {"serial": s["serial"], "sha256": it["sha"]}
            view["delegations"][ks] = s
        for ksid, s in view["delegations"].items():
            for k in s["keys"]:
                for other, s2 in view["delegations"].items():
                    if other != ksid and any(k["keyid"] == k2["keyid"] for k2 in s2["keys"]):
                        view["reused"].update({ksid, other})
        # revocations: highest serial from the CURRENT root; entries are remembered per issuing root and never dropped
        cur_lists = [(s, it) for s, fresh, it in by_type[T_REVOCATIONS] if fresh]
        if not cur_lists:
            raise Fail("E_REVOCATION_MISSING", "no valid revocation list issued by the current root %s" % cur_kid)
        rv, rv_it = max(cur_lists, key=lambda x: (x[0]["serial"], x[1]["sha"]))
        floor = max(hw.get(cur_kid, 0), ts.min_rev_serial if cur_kid == ts.pinned_root else 0)
        if rv["serial"] < floor:
            raise Fail("E_REVOCATION_ROLLBACK", "revocation list serial %d < high-water %d for root %s" % (rv["serial"], floor, cur_kid))
        view["revocations"] = rv

        def record(root, lst, sha):
            for e in lst["entries"]:
                idt = "keyid" if "keyid" in e else "keyset_id"
                m = revoked.setdefault(root, {})
                old = m.get(e[idt])
                if old is None or lst["serial"] >= old["serial"]:
                    m[e[idt]] = {"id_type": idt, "reason": e["reason"], "revoked_at": e["revoked_at"],
                                 "still_valid_payload_sha256": list(e.get("still_valid_payload_sha256", [])),
                                 "serial": lst["serial"], "source_sha256": sha}
        for s, fresh, it in sorted(by_type[T_REVOCATIONS], key=lambda x: (x[0]["serial"], x[2]["sha"])):
            if not fresh:                                   # carried-forward retired-root lists
                record(s["root_keyid"], s, it["sha"])
        record(cur_kid, rv, rv_it["sha"])
        hw[cur_kid] = max(hw.get(cur_kid, 0), rv["serial"])
        hw_sha[cur_kid] = rv_it["sha"]
        # entries in force: remembered entries of the current root and of retired (not denied) roots
        view["rev_entries"] = [{rec["id_type"]: i, "reason": rec["reason"], "revoked_at": rec["revoked_at"],
                                "still_valid_payload_sha256": list(rec["still_valid_payload_sha256"])}
                               for root in sorted({cur_kid} | set(retired)) for i, rec in sorted(revoked.get(root, {}).items())]
        view["revocation_fresh"] = at <= parse_utc(rv["next_update"])
        for s, fresh, _ in by_type[T_SEAL]:
            view["seals"].setdefault(s["keyset_id"], set()).update(s["payload_sha256"])
    except Fail as e:
        if getattr(e, "trust_state", None) is None:
            e.trust_state = snapshot()
        raise
    view["new_state"] = snapshot()
    return view


# ---------------------------------------------------------------- statement schema --------------------------------------
def _release_index(tag):
    """Latest-mode index: the major number N of rN / rN.M. Point releases share their major's index (use archival mode
    with the exact tag to pin a point release)."""
    return int(tag[1:].split(".", 1)[0])


def validate_statement(st, at):
    """Strict schema. Returns the predicate type. Raises Fail(E_STATEMENT)."""
    C = "E_STATEMENT"
    if not isinstance(st, dict) or st.get("_type") != STATEMENT_V1:
        raise Fail(C, "not an in-toto Statement v1")
    pt = st.get("predicateType")
    if pt not in (PRED_RELEASE, PRED_LEDGER, PRED_CHECKPOINT, PRED_PAPER):
        raise Fail(C, "unknown predicateType %r" % (pt,))
    subs = st.get("subject")
    if not isinstance(subs, list) or not subs:
        raise Fail(C, "subject must be a non-empty list")
    need = "rfc9162_sha256" if pt == PRED_CHECKPOINT else "sha256"
    allowed = {"rfc9162_sha256"} if pt == PRED_CHECKPOINT else {"sha256", "sha3_512"}
    names = set()
    for s in subs:
        if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not s["name"]:
            raise Fail(C, "subject without a non-empty name")
        if s["name"] in names:
            raise Fail(C, "duplicate subject name " + s["name"])
        names.add(s["name"])
        dg = s.get("digest")
        if not isinstance(dg, dict) or need not in dg:
            raise Fail(C, "subject %s lacks a %s digest" % (s["name"], need))
        for a, v in dg.items():
            if a not in allowed or not _hexdigest_ok(a, v):
                raise Fail(C, "subject %s: digest %s not allowed here or malformed" % (s["name"], a))
    p = st.get("predicate")
    if not isinstance(p, dict):
        raise Fail(C, "predicate must be an object")
    att = p.get("attestor")
    if not isinstance(att, dict) or not isinstance(att.get("keyset_id"), str) or not RE_KEYID.fullmatch(att["keyset_id"]):
        raise Fail(C, "predicate.attestor.keyset_id missing or malformed")
    if p.get("scope_of_assurance") != SCOPE_SENTENCE:
        raise Fail(C, "predicate.scope_of_assurance missing or not the exact sentence")
    ad = p.get("attestation_date")
    try:
        if not isinstance(ad, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", ad):
            raise ValueError
        d = datetime.datetime.strptime(ad, "%Y-%m-%d").date()
    except ValueError:
        raise Fail(C, "predicate.attestation_date is not a valid YYYY-MM-DD date (unfilled template?)")
    if d > (at + DAY).date():
        raise Fail(C, "attestation_date is after the verification time")
    if pt == PRED_RELEASE:
        r = p.get("release")
        if not isinstance(r, dict):
            raise Fail(C, "predicate.release missing")
        if not isinstance(r.get("tag"), str) or not RE_TAG.fullmatch(r["tag"]):
            raise Fail(C, "release.tag")
        if not isinstance(r.get("commit"), str) or not RE_GITID.fullmatch(r["commit"]):
            raise Fail(C, "release.commit")
        if not isinstance(r.get("tree_sha256"), str) or not RE_HEX64.fullmatch(r["tree_sha256"]):
            raise Fail(C, "release.tree_sha256")
        mp = r.get("manifest_path")
        if mp != "releases/%s/EXPORT-MANIFEST.json" % r["tag"] or mp not in names:
            raise Fail(C, "release.manifest_path must be releases/<tag>/EXPORT-MANIFEST.json and a subject")
        tb = r.get("tarball")
        if not isinstance(tb, dict) or tb.get("name") != "alphamorph-research-%s.tar.gz" % r["tag"] or tb["name"] not in names:
            raise Fail(C, "release.tarball.name must be alphamorph-research-<tag>.tar.gz and a subject")
    elif pt == PRED_LEDGER:
        rt = p.get("retrospective")
        if not isinstance(rt, dict) or rt.get("originally_signed") is not False or rt.get("notice") != LEDGER_NOTICE:
            raise Fail(C, "retrospective.originally_signed must be false and retrospective.notice the mandatory wording")
        if not isinstance(rt.get("preservation"), str) or not rt["preservation"]:
            raise Fail(C, "retrospective.preservation missing")
        rels = p.get("releases")
        if not isinstance(rels, list) or not rels:
            raise Fail(C, "releases must be a non-empty list")
        tags = set()
        bysub = {s["name"]: s for s in subs}
        for r in rels:
            if not isinstance(r, dict) or not isinstance(r.get("tag"), str) or not RE_TAG.fullmatch(r["tag"]) or r["tag"] in tags:
                raise Fail(C, "releases[].tag missing, malformed or duplicate")
            tags.add(r["tag"])
            if r.get("signed_at_original_publication") is not False:
                raise Fail(C, "releases[%s].signed_at_original_publication must be false" % r["tag"])
            if not isinstance(r.get("tree_sha256"), str) or not RE_HEX64.fullmatch(r["tree_sha256"]):
                raise Fail(C, "releases[%s].tree_sha256" % r["tag"])
            man, tb = r.get("manifest"), r.get("tarball")
            if not isinstance(man, dict) or not isinstance(tb, dict):
                raise Fail(C, "releases[%s] manifest/tarball" % r["tag"])
            for obj, nm in ((man, "%s/%s" % (r["tag"], man.get("path"))), (tb, "%s/%s" % (r["tag"], tb.get("name")))):
                if nm not in bysub or bysub[nm]["digest"]["sha256"] != obj.get("sha256"):
                    raise Fail(C, "releases[%s]: %s is not a subject with the same sha256" % (r["tag"], nm))
    elif pt == PRED_PAPER:
        # separately published paper / reproduction package: every subject is a published file named in predicate.paper.files
        # with the same sha256; the publication identifiers are present and well-formed; retrospective, never signed at
        # publication. No release binding exists for papers (check_release_binding refuses one).
        rt = p.get("retrospective")
        if not isinstance(rt, dict) or rt.get("originally_signed") is not False or not isinstance(rt.get("notice"), str) or not rt["notice"]:
            raise Fail(C, "retrospective.originally_signed must be false and retrospective.notice present")
        pp = p.get("paper")
        if not isinstance(pp, dict):
            raise Fail(C, "predicate.paper missing")
        for k in ("id", "version", "title", "publisher", "authorship"):
            if not isinstance(pp.get(k), str) or not pp[k]:
                raise Fail(C, "paper.%s missing or empty" % k)
        if not isinstance(pp.get("doi"), str) or not RE_DOI.fullmatch(pp["doi"]):
            raise Fail(C, "paper.doi missing or malformed")
        if "concept_doi" in pp and (not isinstance(pp["concept_doi"], str) or not RE_DOI.fullmatch(pp["concept_doi"])):
            raise Fail(C, "paper.concept_doi malformed")
        pd = pp.get("zenodo_publication_date", pp.get("publication_date"))
        if not isinstance(pd, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", pd):
            raise Fail(C, "paper publication date missing or malformed")
        if pp.get("signed_at_original_publication") is not False:
            raise Fail(C, "paper.signed_at_original_publication must be false")
        files = pp.get("files")
        if not isinstance(files, list) or not files:
            raise Fail(C, "paper.files must be a non-empty list")
        bysub = {s["name"]: s for s in subs}
        seen = set()
        for f in files:
            if not isinstance(f, dict) or not isinstance(f.get("name"), str) or f["name"] in seen:
                raise Fail(C, "paper.files[].name missing or duplicate")
            seen.add(f["name"])
            if f["name"] not in bysub or bysub[f["name"]]["digest"]["sha256"] != f.get("sha256"):
                raise Fail(C, "paper.files[%s] is not a subject with the same sha256" % f["name"])
            if not _isint(f.get("bytes")) or f["bytes"] < 0:
                raise Fail(C, "paper.files[%s].bytes" % f["name"])
        if seen != set(names):
            raise Fail(C, "every subject must be listed in paper.files")
    elif "kind" in p:
        # PQR-4 discontinuity declaration (an OPS-signed checkpoint-predicate statement that closes a log instance and
        # authorises its successor from seq 0). The three "nothing was reconstructed" flags must be present and false.
        if p["kind"] != DECLARATION_KIND:
            raise Fail(C, "predicate.kind %r is not a known checkpoint statement kind" % (p["kind"],))
        if not isinstance(p.get("declaration_id"), str) or not p["declaration_id"]:
            raise Fail(C, "declaration_id missing")
        ci, su = p.get("closed_instance"), p.get("successor")
        if not isinstance(ci, dict) or not isinstance(ci.get("log_id"), str) or not _isint(ci.get("final_size")) or ci["final_size"] < 0 \
                or not isinstance(ci.get("final_root"), str) or not RE_HEX64.fullmatch(ci["final_root"]):
            raise Fail(C, "closed_instance must carry log_id, final_size and final_root")
        if not isinstance(su, dict) or not isinstance(su.get("log_id"), str) or not _isint(su.get("starts_at_seq")) or su["starts_at_seq"] != 0:
            raise Fail(C, "successor must carry log_id and starts_at_seq 0")
        if su["log_id"] == ci["log_id"]:
            raise Fail(C, "successor must be a different log instance")
        for flag in ("bridged", "predecessor_rows_carried", "history_inferred"):
            if p.get(flag) is not False:
                raise Fail(C, "declaration flag %s must be present and false" % flag)
    return pt


def relevant_subjects(st, pt, expect):
    """Subjects that the caller's request is about (all, or those of the expected release in a ledger)."""
    subs = [s["name"] for s in st["subject"]]
    if pt == PRED_LEDGER and expect and expect.get("tag"):
        return [n for n in subs if n.startswith(expect["tag"] + "/")]
    return subs


def check_release_binding(st, pt, expect, state):
    """Release binding. expect = None (no binding; API only) | {"mode":"archival","tag":"rN"[, "tarball_sha256":hex]}
    | {"mode":"latest","min_index":N}."""
    if not expect:
        return None
    p = st["predicate"]
    mode = expect.get("mode")
    if pt == PRED_CHECKPOINT:
        raise Fail("E_RELEASE_MISMATCH", "a release binding was requested but this is a checkpoint statement")
    if pt == PRED_PAPER:
        raise Fail("E_RELEASE_MISMATCH", "a release binding was requested but this is a paper statement (no release binding exists)")
    if pt == PRED_RELEASE:
        tags = {p["release"]["tag"]: p["release"]["tarball"]["name"]}
    else:
        tags = {r["tag"]: "%s/%s" % (r["tag"], r["tarball"]["name"]) for r in p["releases"]}
    bysub = {s["name"]: s for s in st["subject"]}
    if mode == "archival":
        t = expect.get("tag")
        if t not in tags:
            raise Fail("E_RELEASE_MISMATCH", "statement does not attest the requested release %s (attests %s)" % (t, ",".join(sorted(tags))))
        want = expect.get("tarball_sha256")
        if want and bysub[tags[t]]["digest"]["sha256"] != want:
            raise Fail("E_RELEASE_MISMATCH", "tarball digest of %s differs from the expected digest" % t)
        return t
    if mode == "latest":
        if pt != PRED_RELEASE:
            raise Fail("E_RELEASE_MISMATCH", "latest-release mode needs a release statement, not a ledger")
        t = p["release"]["tag"]
        floor = max(int(expect.get("min_index") or 0), int((state or {}).get("release_high_water") or 0))
        if _release_index(t) < floor:
            raise Fail("E_RELEASE_ROLLBACK", "statement attests %s, older than the required minimum r%d" % (t, floor))
        return t
    raise Fail("E_USAGE", "unknown release-binding mode %r" % (mode,))


# ---------------------------------------------------------------- verification -----------------------------------
def verify(envelope, ts, at=None, expected_predicates=(PRED_RELEASE, PRED_LEDGER), artifacts=None, allow_stale_revocations=False,
           expected_subject_digests=None, expect_release=None, tree_checks=None):
    """Strict policy. Returns dict(status, code, detail, statement, payload, warnings, verified_subjects, revocation, ...).
    status: ARTIFACT_VERIFIED | SIGNATURE_ONLY | STALE_REVOCATION_DATA | FAIL ("scope" keeps the artifact scope when stale).
    Never raises on untrusted input: every schema/type error is a FAIL with a stable code."""
    at = at or datetime.datetime.now(datetime.timezone.utc)
    warn = []
    try:
        return _verify(envelope, ts, at, expected_predicates, artifacts or {}, allow_stale_revocations,
                       expected_subject_digests or {}, expect_release, warn, tree_checks or {})
    except Fail as e:
        if ts.state is not None and getattr(e, "trust_state", None) is not None:
            _commit_state(ts.state, e.trust_state)        # authenticated trust progress survives a FAIL
        return {"status": "FAIL", "code": e.code, "detail": e.detail, "statement": None, "payload": None, "warnings": warn,
                "verified_subjects": [], "verifier": VERSION}
    except (KeyError, TypeError, AttributeError, IndexError, ValueError, RecursionError) as e:   # defence in depth
        return {"status": "FAIL", "code": "E_MALFORMED_INPUT", "detail": "%s: %s" % (type(e).__name__, str(e)[:100]),
                "statement": None, "payload": None, "warnings": warn, "verified_subjects": [], "verifier": VERSION}


def _verify(envelope, ts, at, expected_predicates, artifacts, allow_stale, exp_digests, expect_release, warn, tree_checks):
    view = load_trust(ts, at)
    if ts.state is not None:                     # trust state is committed before (and independent of) target acceptance
        _commit_state(ts.state, view["new_state"])
    if not view["revocation_fresh"] and not allow_stale:
        raise Fail("E_REVOCATION_STALE", "revocation list expired at " + view["revocations"]["next_update"])
    pt, payload, sigs = parse_envelope(envelope)
    if pt != PT_INTOTO:
        raise Fail("E_PAYLOAD_TYPE", "expected %s, got %s" % (PT_INTOTO, pt))
    st = parse_canonical(payload)
    pred = validate_statement(st, at)
    if pred not in expected_predicates:
        raise Fail("E_STATEMENT", "predicateType %r not expected here" % pred)
    ksid = st["predicate"]["attestor"]["keyset_id"]
    if ksid in view["reused"]:
        raise Fail("E_DELEGATION_INVALID", "a component key is delegated in more than one key set")
    if ksid in view["rolled_back"]:
        raise Fail("E_DELEGATION_ROLLBACK", view["rolled_back"][ksid])
    dlg = view["delegations"].get(ksid)
    if dlg is None:
        if ksid in view["bad_delegations"]:
            raise Fail("E_DELEGATION_INVALID", "the delegation for this key set does not verify: " + view["bad_delegations"][ksid])
        raise Fail("E_NOT_DELEGATED", "key set %s is not delegated by the trusted root" % ksid)
    allowed = set(dlg["scope"]["predicate_types"]) & ROLE_CEILING[dlg["role"]]
    if pred not in allowed or PT_INTOTO not in dlg["scope"]["payload_types"]:
        raise Fail("E_SCOPE", "%s key set may not sign %s" % (dlg["role"], pred))
    comp = {k["keyid"]: (k["alg"], b64d(k["spki"])) for k in dlg["keys"]}
    m = pae(pt, payload)
    good = set()
    for kid, sig in sigs:
        if kid in comp:
            alg, spki = comp[kid]
            if not ts.vf(alg, spki, m, sig):
                raise Fail("E_BAD_SIGNATURE", "%s signature by %s does not verify over the DSSE PAE" % (alg, kid))
            good.add(alg)
        else:
            warn.append("ignored signature with keyid %s (not a component of the named key set)" % kid)
    need = {k["alg"] for k in dlg["keys"]}
    if not good:
        raise Fail("E_MISSING_SIGNATURE", "no signature by the named key set")
    if good != need:
        raise Fail("E_MISSING_COMPONENT", "classical-only" if good == {CLASSICAL} else "pq-only" if good == {PQ} else "partial")
    psha = hashlib.sha256(payload).hexdigest()
    sealed = psha in view["seals"].get(ksid, set())
    nb, na = parse_utc(dlg["not_before"]), parse_utc(dlg["not_after"])
    if not (nb <= at <= na) and not sealed:
        raise Fail("E_DELEGATION_EXPIRED" if at > na else "E_DELEGATION_NOT_YET_VALID", "%s..%s" % (dlg["not_before"], dlg["not_after"]))
    for e in view["rev_entries"]:
        if e.get("keyset_id") == ksid or e.get("keyid") in comp:
            keep = set(e.get("still_valid_payload_sha256", []))
            if e.get("reason") != "compromise":
                keep |= view["seals"].get(ksid, set())
            if psha not in keep:
                raise Fail("E_REVOKED", "%s (%s, revoked_at %s)" % (ksid, e.get("reason"), e.get("revoked_at")))
            warn.append("key set revoked (%s) but this payload is root-listed as still valid" % e.get("reason"))
    bound = check_release_binding(st, pred, expect_release, ts.state)
    bysub = {s["name"]: s for s in st["subject"]}
    verified = []
    for name, data in artifacts.items():
        if name not in bysub:
            raise Fail("E_SUBJECT_MISMATCH", "artifact %s is not a subject" % name)
        for alg, val in bysub[name]["digest"].items():
            h = {"sha256": hashlib.sha256, "sha3_512": hashlib.sha3_512}.get(alg)
            if h is None:
                raise Fail("E_SUBJECT_MISMATCH", "%s: digest %s cannot be checked from bytes" % (name, alg))
            if h(data).hexdigest() != val:
                raise Fail("E_SUBJECT_MISMATCH", "%s %s differs" % (name, alg))
        verified.append(name)
    for name, dg in exp_digests.items():
        if name not in bysub:
            raise Fail("E_SUBJECT_MISMATCH", "expected digest for %s, which is not a subject" % name)
        if not isinstance(dg, dict) or not dg:
            raise Fail("E_USAGE", "expected digests must be {alg: hex}")
        for alg, val in dg.items():
            if bysub[name]["digest"].get(alg) != val:
                raise Fail("E_SUBJECT_MISMATCH", "%s %s differs from the expected value" % (name, alg))
        verified.append(name)
    for name, tree_sha in tree_checks.items():                   # manifest subject name -> tree_sha256 recomputed by caller
        want = st["predicate"]["release"]["tree_sha256"] if pred == PRED_RELEASE else \
            {r["tag"]: r["tree_sha256"] for r in st["predicate"]["releases"]}.get(name.split("/")[0])
        if name not in verified or tree_sha != want:
            raise Fail("E_TREE_MISMATCH", "release tree sha256 %s does not equal the attested %s" % (tree_sha, want))
    rel = relevant_subjects(st, pred, {"tag": bound} if bound else None)
    outside = [n for n in verified if n not in rel]
    if outside:
        raise Fail("E_SUBJECT_MISMATCH", "artifacts outside the requested release: %s" % ",".join(outside))
    scope = "ARTIFACT_VERIFIED" if verified else "SIGNATURE_ONLY"
    status = scope if view["revocation_fresh"] else "STALE_REVOCATION_DATA"
    rv = view["revocations"]
    if ts.state is not None and bound and expect_release.get("mode") == "latest":     # target state: success only
        ts.state["release_high_water"] = max(int(ts.state.get("release_high_water") or 0), _release_index(bound))
    return {"status": status, "scope": scope, "code": "OK", "detail": "sealed" if sealed else "", "statement": st,
            "payload": payload, "warnings": warn, "verified_subjects": sorted(verified),
            "unverified_subjects": sorted(n for n in rel if n not in verified), "release": bound,
            "revocation": {"root": view["root"], "serial": rv["serial"], "issued_at": rv["issued_at"],
                           "next_update": rv["next_update"], "fresh": view["revocation_fresh"]},
            "root": view["root"], "root_epoch": view["epoch"], "verifier": VERSION}


# ---------------------------------------------------------------- release tree check -----------------------------
def tree_sha256_of(root, tag):
    """verify_release.py semantics: every manifest-listed file hashes as listed; no unlisted file (except the manifest
    itself, *.sig, *.pyc, and .git/__pycache__/scratch directories); returns (tree_sha256, manifest_bytes)."""
    man_rel = "releases/%s/EXPORT-MANIFEST.json" % tag
    with open(os.path.join(root, man_rel), "rb") as f:
        raw = f.read()
    try:                                       # the manifest bytes are already bound by a subject digest
        man = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Fail("E_TREE_MISMATCH", "manifest is not JSON")
    files = man.get("files") if isinstance(man, dict) else None
    if not isinstance(files, dict) or not all(isinstance(v, str) and RE_HEX64.fullmatch(v) for v in files.values()):
        raise Fail("E_TREE_MISMATCH", "manifest has no valid files map")
    for rel, h in files.items():
        p = os.path.join(root, rel)
        if ".." in rel.split("/") or not os.path.isfile(p):
            raise Fail("E_TREE_MISMATCH", "missing: " + rel)
        with open(p, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != h:
                raise Fail("E_TREE_MISMATCH", "hash differs: " + rel)
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in (".git", "__pycache__", "scratch"))
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), root).replace(os.sep, "/")
            if rel != man_rel and not rel.endswith((".pyc", ".sig")) and rel not in files:
                raise Fail("E_TREE_MISMATCH", "not in manifest: " + rel)
    tree = hashlib.sha256("".join("%s %s\n" % (k, files[k]) for k in sorted(files)).encode()).hexdigest()
    if tree != man.get("tree_sha256"):
        raise Fail("E_TREE_MISMATCH", "tree sha256 does not match the manifest's own value")
    return tree, raw


# ---------------------------------------------------------------- conformance vectors ------------------------------
def run_vector_case(case, objs, vf=default_verify):
    a = case["anchors"]
    trust = [objs[r] for r in case.get("trust", [])]
    state = json.loads(json.dumps(case["state"])) if case.get("state") is not None else None
    ts = TrustStore(a["root_keyid"], base64.b64decode(a["root_spki"]), trust, case.get("min_revocation_serial", 0), vf,
                    pinned_recovery=a.get("recovery_keyids", []), recovery_spki=[base64.b64decode(x) for x in a.get("recovery_spki", [])],
                    recovery_threshold=a.get("recovery_threshold", 1), state=state)
    env = case["envelope"]
    if isinstance(env, str) and env.startswith("ref:"):
        env = objs[env[4:]]
    elif isinstance(env, str):
        env = env.encode("utf-8")
    arts = {k: base64.b64decode(v) for k, v in case.get("artifacts", {}).items()}
    r = verify(env, ts, at=parse_utc(case["at"]), expected_predicates=tuple(case.get("expected_predicates", [PRED_RELEASE, PRED_LEDGER])),
               artifacts=arts, allow_stale_revocations=case.get("allow_stale", False),
               expected_subject_digests=case.get("expected_subject_digests"), expect_release=case.get("expect_release"))
    return r, state


def _vector_ok(c, r, state):
    return ({"status": r["status"], "code": r["code"]} == c["expected"]
            and (c.get("expected_state") is None or state == c["expected_state"]))


def run_vectors(path, vf=default_verify):
    """Runs "cases" (independent) and "scenarios" (ordered steps sharing one persisted state; between steps the state is
    serialised and re-read, i.e. a verifier restart). Exit 0 iff everything matches."""
    with open(path, "rb") as f:
        doc = json.loads(f.read())
    bad = n = 0
    for c in doc.get("cases", []):
        r, state = run_vector_case(c, doc["objects"], vf)
        ok = _vector_ok(c, r, state)
        bad, n = bad + (not ok), n + 1
        print("%-4s %-58s %-22s %s%s" % ("ok" if ok else "FAIL", c["id"], r["status"], r["code"],
                                         "" if ok else "  expected %s; detail: %s" % (c["expected"], r["detail"])))
    for sc in doc.get("scenarios", []):
        persisted = json.dumps(sc.get("state") or new_state())
        for i, step in enumerate(sc["steps"]):
            c = dict(step, anchors=sc["anchors"], state=json.loads(persisted))
            r, state = run_vector_case(c, doc["objects"], vf)
            persisted = json.dumps(state)                  # restart: the next step starts from the persisted bytes
            ok = _vector_ok(c, r, state)
            bad, n = bad + (not ok), n + 1
            sid = "%s/%d-%s" % (sc["id"], i + 1, step.get("id", ""))
            print("%-4s %-58s %-22s %s%s" % ("ok" if ok else "FAIL", sid, r["status"], r["code"],
                                             "" if ok else "  expected %s; detail: %s" % (c["expected"], r["detail"])))
    print("%d cases, %d mismatches (%s)" % (n, bad, VERSION))
    return 0 if bad == 0 else 1


# ---------------------------------------------------------------- CLI ----------------------------------------------
def _load_trust_dir(d):
    with open(os.path.join(d, "ROOT.json"), "rb") as f:
        root = strict_loads(f.read(), "E_ROOT_UNTRUSTED")
    envs = []
    for dp, dn, fn in os.walk(d):
        dn.sort()
        for f in sorted(fn):
            if f.endswith(".dsse.json"):
                with open(os.path.join(dp, f), "rb") as fh:
                    envs.append(fh.read())
    return root, envs


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="pqr_verify", description="AlphaMorph Research attestation verifier (" + VERSION + ")")
    ap.add_argument("--vectors")
    ap.add_argument("--root-keyid")
    ap.add_argument("--recovery-keyid", action="append", default=[])
    ap.add_argument("--recovery-threshold", type=int, default=1)
    ap.add_argument("--trust-dir")
    ap.add_argument("--envelope")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--release", help="archival mode: verify exactly this release (e.g. r11)")
    g.add_argument("--latest", action="store_true", help="latest mode: refuse releases older than --min-release-index / state")
    g.add_argument("--any-release", action="store_true", help="no release binding (only with --signature-only or checkpoints)")
    ap.add_argument("--min-release-index", type=int, default=0)
    ap.add_argument("--expected-tarball-sha256")
    ap.add_argument("--tarball")
    ap.add_argument("--artifact", action="append", default=[])
    ap.add_argument("--tree")
    ap.add_argument("--signature-only", action="store_true")
    ap.add_argument("--predicate", choices=["release", "release-ledger", "evolution-checkpoint", "paper"], action="append")
    ap.add_argument("--at")
    ap.add_argument("--allow-stale-revocations", action="store_true")
    ap.add_argument("--state")
    ap.add_argument("--backend", choices=sorted(BACKENDS), default="pyca")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    vf = BACKENDS[a.backend]
    if a.vectors:
        return run_vectors(a.vectors, vf)

    def usage(msg):
        print("usage error: " + msg, file=sys.stderr)
        return 2
    if not (a.root_keyid and a.trust_dir and a.envelope):
        return usage("--root-keyid, --trust-dir and --envelope are required")
    preds = tuple({"release": PRED_RELEASE, "release-ledger": PRED_LEDGER, "evolution-checkpoint": PRED_CHECKPOINT, "paper": PRED_PAPER}[p]
                  for p in (a.predicate or ["release", "release-ledger"]))
    if not (a.release or a.latest or a.any_release):
        return usage("choose --release rN (archival), --latest, or --any-release")
    if a.any_release and not (a.signature_only or preds == (PRED_CHECKPOINT,) or preds == (PRED_PAPER,)):
        return usage("--any-release needs --signature-only (or --predicate evolution-checkpoint / --predicate paper)")
    if not (a.tarball or a.artifact or a.tree or a.signature_only):
        return usage("no artifact supplied: give --tarball/--artifact/--tree, or --signature-only for a signature-only check")
    state, loaded = None, None
    try:
        root, envs = _load_trust_dir(a.trust_dir)
        rspki = b64d(root.get("spki", "")) if isinstance(root, dict) else b""
        rec = [b64d(x["spki"]) for x in root.get("recovery", [])] if isinstance(root, dict) else []
        if a.state and os.path.exists(a.state):
            with open(a.state, "rb") as f:
                state = strict_loads(f.read(), "E_STATE_INVALID")
        elif a.state:
            state = new_state()
        try:
            loaded = normalize_state(state) if state is not None else None
        except Fail:
            loaded = None
        ts = TrustStore(a.root_keyid, rspki, envs, 0, vf, pinned_recovery=a.recovery_keyid,
                        recovery_spki=[s for s in rec if keyid(s) in a.recovery_keyid], recovery_threshold=a.recovery_threshold,
                        state=state)
        with open(a.envelope, "rb") as f:
            env = f.read()
        arts, tree_checks = {}, {}
        for spec in a.artifact:
            name, _, path = spec.partition("=")
            with open(path, "rb") as f:
                arts[name] = f.read()
        expect = {"mode": "archival", "tag": a.release} if a.release else {"mode": "latest", "min_index": a.min_release_index} if a.latest else None
        if expect and a.expected_tarball_sha256:
            expect["tarball_sha256"] = a.expected_tarball_sha256
        prefix = ""
        # subject names: release statements use bare names, the ledger prefixes "<tag>/"
        envj = parse_envelope(env)
        stmt = strict_loads(envj[1]) if envj[0] == PT_INTOTO else {}
        if isinstance(stmt, dict) and stmt.get("predicateType") == PRED_LEDGER and a.release:
            prefix = a.release + "/"
        if a.tarball:
            with open(a.tarball, "rb") as f:
                arts[prefix + os.path.basename(a.tarball)] = f.read()
        if a.tree:
            tag = a.release or (stmt.get("predicate", {}).get("release", {}).get("tag") if isinstance(stmt, dict) else None)
            if not tag:
                return usage("--tree needs --release or a release statement")
            tsha, mraw = tree_sha256_of(a.tree, tag)
            mname = prefix + "releases/%s/EXPORT-MANIFEST.json" % tag
            arts[mname] = mraw
            tree_checks[mname] = tsha
        at = parse_utc(a.at) if a.at else None
        r = verify(env, ts, at=at, expected_predicates=preds, artifacts=arts, allow_stale_revocations=a.allow_stale_revocations,
                   expect_release=expect, tree_checks=tree_checks)
    except Fail as e:
        r = {"status": "FAIL", "code": e.code, "detail": e.detail, "verified_subjects": [], "warnings": []}
    except OSError as e:
        return usage(str(e))
    # persist on success, and on FAIL whenever authenticated trust state advanced (deny-pins, transitions, revocation and
    # delegation high-water). Unauthenticated input never reaches `state` (load_trust only learns from verified statements).
    if a.state and state is not None and loaded is not None and (r["status"] != "FAIL" or state != loaded):
        try:
            save_state(a.state, state)
        except PostRenameError as e:
            print("state write: new state file installed but directory sync failed (%s); durability uncertain: "
                  "inspect the state file and re-run" % e, file=sys.stderr)
            return 2
        except OSError as e:
            print("state write failed before install (%s); previous state file left unchanged" % e, file=sys.stderr)
            return 2
    out = {k: r.get(k) for k in ("status", "scope", "code", "detail", "release", "verified_subjects", "unverified_subjects",
                                 "warnings", "revocation", "root", "root_epoch")}
    out["pinned_root"] = a.root_keyid
    out["verifier"] = VERSION
    if a.json:
        print(json.dumps(out, sort_keys=True))
    else:
        print("%s %s %s" % (out["status"], out["code"], out["detail"] or ""))
        print("pinned root: %s | release: %s | verified subjects: %s" % (a.root_keyid, out["release"], ", ".join(out["verified_subjects"] or []) or "none"))
        for w in out["warnings"] or []:
            print("warning: " + w)
    return {"ARTIFACT_VERIFIED": 0, "SIGNATURE_ONLY": 4, "STALE_REVOCATION_DATA": 3}.get(r["status"], 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
