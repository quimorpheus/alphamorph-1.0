#!/usr/bin/env python3
"""alphamorph-verify (Python lineage): independent verifier for AlphaMorph Research attestations.

    alphamorph_verify.py trust      PINS --trust-dir DIR [--at T] [--state F] [--json]
    alphamorph_verify.py release    PINS --trust-dir DIR --envelope F (--release rN | --latest [--min-release-index N])
                                    (--tarball F | --tree DIR | --artifact NAME=F ... | --signature-only) [COMMON]
    alphamorph_verify.py ledger     PINS --trust-dir DIR --envelope F [--release rN] [--tarball F ...] [--tarball-dir D]
                                    [--tree DIR] [--identifiers F] [--ls-remote git|huggingface=F ...] [--signature-only] [COMMON]
    alphamorph_verify.py checkpoint PINS --trust-dir DIR --log-dir D --policy F [--opening F ...] [--min-statements N]
                                    [--signature-only] [COMMON]
    alphamorph_verify.py checkpoint PINS --trust-dir DIR --envelope F [COMMON]
                                    (envelope-only: ONE operational envelope, e.g. a discontinuity declaration -- signature,
                                    schema and role only; no log, no openings; result is SIGNATURE_ONLY at best)
    alphamorph_verify.py paper      PINS --trust-dir DIR --envelope F (--file F ... | --artifact NAME=F ... | --signature-only) [COMMON]
                                    (a separately published paper / reproduction package, e.g. a Zenodo record: every --file
                                    is matched by its base name to a subject of the paper statement; ARTIFACT_VERIFIED only
                                    for the files given; the statement's DOI/record identifiers are printed, not fetched)
    alphamorph_verify.py vectors FILE
    alphamorph_verify.py version

    PINS   = --root-keyid sha256:<hex> [--recovery-keyid sha256:<hex> ... --recovery-threshold N]
           | --trust-file ROOT.json    (pins derived from a TRUST file; compare the printed fingerprints with
                                        independently published values, VERIFY.md section 2)
    COMMON = [--at YYYY-MM-DDTHH:MM:SSZ] [--allow-stale-revocations] [--state F] [--json] [--backend default|openssl-cli]

Dependencies: Python >= 3.9 standard library and pyca/cryptography >= 48 (Ed25519, ML-DSA-65). SLH-DSA-SHA2-256s (root,
recovery) is verified by slhdsa.py (standard library only). The policy engine is pqr_verify.py (PQR-3 policy v2 / PQR-2 trust
model v2) and the checkpoint log rules are evoprov.py / rfc9162.py (PQR-4/2), unchanged copies of the reference sources.

Statuses and exit codes (identical in the Go lineage):
  ARTIFACT_VERIFIED 0 | SIGNATURE_ONLY 4 | STALE_REVOCATION_DATA 3 | FAIL 1 | usage error 2 | TRUST_RESOLVED 0 (trust)
"""
import argparse
import base64
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import evoprov as E          # noqa: E402
import pqr_verify as V       # noqa: E402
import slhdsa                # noqa: E402

VERSION = "alphamorph-verify-py/1.0"
EXIT = {"ARTIFACT_VERIFIED": 0, "SIGNATURE_ONLY": 4, "STALE_REVOCATION_DATA": 3, "TRUST_RESOLVED": 0}
RE_TARBALL = re.compile(r"alphamorph-research-(r(?:0|[1-9][0-9]{0,5})(?:\.[1-9][0-9]{0,5})?)\.tar\.gz")   # rN or rN.M
RE_STMT_FILE = re.compile(r"([0-9]{6})\.dsse\.json")
RE_HEX64 = re.compile(r"[0-9a-f]{64}")
RE_SHA1 = re.compile(r"[0-9a-f]{40}")


class Usage(Exception):
    pass


# ---------------------------------------------------------------- signature backend
def _slh(spki, msg, sig):
    alg, raw = V.spki_parse(spki)
    if alg != V.HASHROOT:
        raise V.Fail("E_MALFORMED_KEY", "key type does not match " + V.HASHROOT)
    return slhdsa.verify(msg, sig, raw)


def default_verify(alg, spki, msg, sig):
    """Ed25519 and ML-DSA-65 (pure, empty context) via pyca/cryptography; SLH-DSA-SHA2-256s (pure, empty context) via
    slhdsa.py. No subprocess, no OpenSSL CLI."""
    if alg in (V.CLASSICAL, V.PQ):
        return V.pyca_verify(alg, spki, msg, sig)
    if alg == V.HASHROOT:
        return _slh(spki, msg, sig)
    raise V.Fail("E_UNSUPPORTED_ALGORITHM", alg)


BACKENDS = {"default": default_verify, "openssl-cli": V.openssl_verify}


# ---------------------------------------------------------------- helpers
def _read(p):
    with open(p, "rb") as f:
        return f.read()


def fingerprint(spki):
    return V.fingerprint(spki)


def resolve_pins(a):
    """Returns (root_keyid, recovery_keyids, threshold, pin_info). Raises Usage or V.Fail(E_ROOT_UNTRUSTED)."""
    if a.root_keyid and a.trust_file:
        raise Usage("give either --root-keyid (with --recovery-keyid) or --trust-file, not both")
    if a.root_keyid:
        return a.root_keyid, list(a.recovery_keyid), a.recovery_threshold, {"pin_source": "command-line"}
    if not a.trust_file:
        raise Usage("a root pin is required: --root-keyid sha256:<hex> or --trust-file ROOT.json")
    if a.recovery_keyid:
        raise Usage("--recovery-keyid cannot be combined with --trust-file (the TRUST file carries the recovery pins)")
    raw = _read(a.trust_file)
    info = {"pin_source": "trust-file", "pin_file_sha256": hashlib.sha256(raw).hexdigest()}
    doc = V.strict_loads(raw, "E_ROOT_UNTRUSTED")
    if not isinstance(doc, dict) or not isinstance(doc.get("spki"), str):
        raise V.Fail("E_ROOT_UNTRUSTED", "TRUST file has no root spki")
    spki = V.b64d(doc["spki"])
    kid = V.keyid(spki)
    if doc.get("keyid") != kid or doc.get("fingerprint") != fingerprint(spki):
        raise V.Fail("E_ROOT_UNTRUSTED", "TRUST file is self-inconsistent (keyid/fingerprint do not match its spki)")
    rec = []
    if not isinstance(doc.get("recovery", []), list) or not all(isinstance(r, dict) for r in doc.get("recovery", [])):
        raise V.Fail("E_ROOT_UNTRUSTED", "TRUST file recovery list")
    for r in doc.get("recovery") or []:
        rs = V.b64d(r.get("spki"))
        rk = V.keyid(rs)
        if r.get("keyid") != rk or ("fingerprint" in r and r["fingerprint"] != fingerprint(rs)):
            raise V.Fail("E_ROOT_UNTRUSTED", "TRUST file recovery entry is self-inconsistent")
        rec.append(rk)
    thr = doc.get("recovery_threshold", 1)
    if not V._isint(thr):
        raise V.Fail("E_ROOT_UNTRUSTED", "TRUST file recovery_threshold")
    return kid, rec, thr, info


def load_trust_dir(d, recovery_keyids):
    if not os.path.isdir(d):
        raise Usage("--trust-dir %s is not a directory" % d)
    root, envs = V._load_trust_dir(d)
    rspki = V.b64d(root.get("spki", "")) if isinstance(root, dict) else b""
    rec = [V.b64d(x["spki"]) for x in root.get("recovery", [])] if isinstance(root, dict) else []
    return rspki, [s for s in rec if V.keyid(s) in recovery_keyids], envs


def load_state(path):
    """Returns (state, loaded_normalised_copy). A malformed state file is a FAIL (E_STATE_INVALID), never silently replaced."""
    if not path:
        return None, None
    if os.path.exists(path):
        state = V.strict_loads(_read(path), "E_STATE_INVALID")
    else:
        state = V.new_state()
    return state, V.normalize_state(state)


def persist_state(path, state, loaded, status):
    """Trust state: written on success and on a FAIL whose authenticated trust state advanced. Returns an exit code override or None."""
    if not path or state is None or loaded is None or (status == "FAIL" and state == loaded):
        return None
    try:
        V.save_state(path, state)
    except V.PostRenameError as e:
        print("state write: new state file installed but directory sync failed (%s); durability uncertain: "
              "inspect the state file and re-run" % e, file=sys.stderr)
        return 2
    except OSError as e:
        print("state write failed before install (%s); previous state file left unchanged" % e, file=sys.stderr)
        return 2
    return None


def parse_at(s):
    if not s:
        return datetime.datetime.now(datetime.timezone.utc)
    try:
        return V.parse_utc(s, "E_USAGE")
    except V.Fail:
        raise Usage("--at must be YYYY-MM-DDTHH:MM:SSZ")


def fail(code, detail):
    return {"status": "FAIL", "code": code, "detail": detail}


def emit(a, r, pins):
    out = {k: r.get(k) for k in ("status", "scope", "code", "detail", "release", "verified_subjects", "unverified_subjects",
                                 "warnings", "revocation", "root", "root_epoch")}
    out["verified_subjects"] = out["verified_subjects"] or []
    out["warnings"] = out["warnings"] or []
    for k in ("verified_identifiers", "statements", "statement_log", "openings", "kind", "declaration", "paper"):
        if k in r:
            out[k] = r[k]
    out["pinned_root"] = pins[0] if pins else None
    out["pin_source"] = pins[3]["pin_source"] if pins else None
    if pins and "pin_file_sha256" in pins[3]:
        out["pin_file_sha256"] = pins[3]["pin_file_sha256"]
    out["verifier"] = VERSION
    if a.json:
        print(json.dumps(out, sort_keys=True))
    else:
        print("%s %s %s" % (out["status"], out["code"], out["detail"] or ""))
        print("pinned root: %s (%s) | release: %s | verified subjects: %s" % (
            out["pinned_root"], out["pin_source"], out["release"], ", ".join(out["verified_subjects"]) or "none"))
        if out.get("verified_identifiers"):
            print("verified identifiers: " + ", ".join(out["verified_identifiers"]))
        if out.get("statement_log"):
            print("statement log: size %d root %s" % (out["statement_log"]["size"], out["statement_log"]["root"]))
        if out.get("paper"):
            pp = out["paper"]
            print("paper: %s v%s DOI %s (record %s, published %s) %s" % (pp.get("id"), pp.get("version"), pp.get("doi"), pp.get("record_id"),
                                                                       pp.get("zenodo_publication_date"), json.dumps(pp.get("title"))))
        if out.get("kind"):
            print("statement kind: %s%s" % (out["kind"], (" " + json.dumps(out["declaration"], sort_keys=True)) if out.get("declaration") else ""))
        if out["pin_source"] == "trust-file":
            print("FIRST CONTACT: the root pin came from a TRUST file (sha256 %s). Compare the root fingerprint shown by "
                  "'trust' with independently published values (VERIFY.md section 2)." % out.get("pin_file_sha256"))
        for w in out["warnings"]:
            print("warning: " + w)
    return EXIT.get(r["status"], 1)


# ---------------------------------------------------------------- common setup
def setup(a):
    pins = resolve_pins(a)
    root_kid, rec_kids, thr, _ = pins
    rspki, rec_spki, envs = load_trust_dir(a.trust_dir, rec_kids)
    state, loaded = load_state(getattr(a, "state", None))
    ts = V.TrustStore(root_kid, rspki, envs, 0, BACKENDS[a.backend], pinned_recovery=rec_kids, recovery_spki=rec_spki,
                      recovery_threshold=thr, state=state)
    return pins, ts, state, loaded


def run_verified(a, fn):
    """Common driver: pins, trust, state, result, persistence, output. fn(ts, at) returns the result dict."""
    pins = None
    state = loaded = None
    try:
        at = parse_at(a.at)
        pins, ts, state, loaded = setup(a)
        r = fn(ts, at)
    except Usage:
        raise
    except V.Fail as e:
        r = fail(e.code, e.detail)
    except OSError as e:
        raise Usage(str(e))
    rc = persist_state(getattr(a, "state", None), state, loaded, r["status"])
    code = emit(a, r, pins)
    return rc if rc is not None else code


# ---------------------------------------------------------------- release
def cmd_release(a):
    if not (a.release or a.latest):
        raise Usage("choose --release rN (archival) or --latest")
    if not (a.tarball or a.artifact or a.tree or a.signature_only):
        raise Usage("no artifact supplied: give --tarball/--artifact/--tree, or --signature-only")

    def fn(ts, at):
        env = _read(a.envelope)
        arts, tree_checks = {}, {}
        for spec in a.artifact:
            name, sep, path = spec.partition("=")
            if not sep or not name:
                raise Usage("--artifact needs NAME=FILE")
            arts[name] = _read(path)
        if a.tarball:
            arts[os.path.basename(a.tarball)] = _read(a.tarball)
        expect = {"mode": "archival", "tag": a.release} if a.release else {"mode": "latest", "min_index": a.min_release_index}
        if a.expected_tarball_sha256:
            expect["tarball_sha256"] = a.expected_tarball_sha256
        if a.tree:
            tag = a.release
            if not tag:
                try:
                    st = V.strict_loads(V.parse_envelope(env)[1])
                    tag = st["predicate"]["release"]["tag"]
                except (V.Fail, KeyError, TypeError):
                    tag = None
            if not isinstance(tag, str) or not V.RE_TAG.fullmatch(tag):
                raise Usage("--tree needs --release or a release statement naming its tag")
            tsha, mraw = V.tree_sha256_of(a.tree, tag)
            mname = "releases/%s/EXPORT-MANIFEST.json" % tag
            arts[mname] = mraw
            tree_checks[mname] = tsha
        return V.verify(env, ts, at=at, expected_predicates=(V.PRED_RELEASE,), artifacts=arts,
                        allow_stale_revocations=a.allow_stale_revocations, expect_release=expect, tree_checks=tree_checks)
    return run_verified(a, fn)


# ---------------------------------------------------------------- ledger
def flatten(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = prefix + k
        if isinstance(v, dict):
            out.update(flatten(v, key + "."))
        elif not isinstance(v, list):
            out[key] = v
    return out


def parse_ls_remote(channel, raw):
    """`git ls-remote --tags URL` output -> {tag: {identifier: sha1}}. Annotated tags give the tag object id
    (refs/tags/rN) and the peeled commit (refs/tags/rN^{})."""
    keys = {"git": ("git.tag_object", "git.commit"),                        # PQR-3 sec. 10 ledger: releases[].git.*
            "huggingface": ("published_on.huggingface.tag_object",         # releases[].published_on.huggingface.*
                            "published_on.huggingface.tag_resolves_to_commit")}[channel]
    out = {}
    for ln in raw.decode("utf-8", "replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        parts = ln.split()
        if len(parts) != 2 or not RE_SHA1.fullmatch(parts[0]) or not parts[1].startswith("refs/tags/"):
            continue
        ref = parts[1][len("refs/tags/"):]
        peeled = ref.endswith("^{}")
        tag = ref[:-3] if peeled else ref
        out.setdefault(tag, {})[keys[1] if peeled else keys[0]] = parts[0]
    return out


def cmd_ledger(a):
    if a.tree and not a.release:
        raise Usage("--tree needs --release")
    ls = []
    for spec in a.ls_remote:
        ch, sep, path = spec.partition("=")
        if not sep or ch not in ("git", "huggingface"):
            raise Usage("--ls-remote needs git=FILE or huggingface=FILE")
        ls.append((ch, path))
    tarballs = list(a.tarball)
    if a.tarball_dir:
        tarballs += [os.path.join(a.tarball_dir, f) for f in sorted(os.listdir(a.tarball_dir)) if RE_TARBALL.fullmatch(f)]
    for t in tarballs:
        if not RE_TARBALL.fullmatch(os.path.basename(t)):
            raise Usage("ledger tarballs must be named alphamorph-research-rN[.M].tar.gz: %s" % t)
    if not (tarballs or a.tree or a.identifiers or ls or a.signature_only):
        raise Usage("nothing to compare: give --tarball/--tarball-dir/--tree/--identifiers/--ls-remote, or --signature-only")

    def fn(ts, at):
        env = _read(a.envelope)
        arts, tree_checks = {}, {}
        for t in tarballs:
            tag = RE_TARBALL.fullmatch(os.path.basename(t)).group(1)
            arts["%s/%s" % (tag, os.path.basename(t))] = _read(t)
        if a.tree:
            tsha, mraw = V.tree_sha256_of(a.tree, a.release)
            mname = "%s/releases/%s/EXPORT-MANIFEST.json" % (a.release, a.release)
            arts[mname] = mraw
            tree_checks[mname] = tsha
        observed = {}                      # tag -> {identifier: value}
        if a.identifiers:
            doc = V.strict_loads(_read(a.identifiers), "E_USAGE")
            if not isinstance(doc, dict) or not all(isinstance(v, dict) for v in doc.values()):
                raise Usage("--identifiers must be a JSON object {\"rN\": {\"identifier\": value}}")
            for tag, m in doc.items():
                observed.setdefault(tag, {}).update(m)
        ls_obs = {}
        for ch, path in ls:
            for tag, m in parse_ls_remote(ch, _read(path)).items():
                ls_obs.setdefault(tag, {}).update(m)
        expect = {"mode": "archival", "tag": a.release} if a.release else None
        r = V.verify(env, ts, at=at, expected_predicates=(V.PRED_LEDGER,), artifacts=arts,
                     allow_stale_revocations=a.allow_stale_revocations, expect_release=expect, tree_checks=tree_checks)
        if r["status"] == "FAIL":
            return r
        rels = {x["tag"]: flatten(x) for x in r["statement"]["predicate"]["releases"]}
        warn = list(r["warnings"])
        for tag in sorted(ls_obs):
            if tag not in rels or (a.release and tag != a.release):
                warn.append("ls-remote tag %s is not a release of this ledger%s; ignored" % (
                    tag, "" if not a.release else " request"))
                continue
            for k, v in ls_obs[tag].items():
                if k in observed.get(tag, {}) and observed[tag][k] != v:
                    return fail("E_USAGE", "conflicting observed values for %s %s" % (tag, k))
                observed.setdefault(tag, {})[k] = v
        ver = []
        for tag in sorted(observed):
            if tag not in rels:
                return fail("E_IDENTIFIER_MISMATCH", "%s is not a release of this ledger" % tag)
            if a.release and tag != a.release:
                return fail("E_IDENTIFIER_MISMATCH", "%s is outside the requested release %s" % (tag, a.release))
            for k in sorted(observed[tag]):
                if k not in rels[tag]:
                    return fail("E_IDENTIFIER_MISMATCH", "%s %s is not an identifier attested by the ledger" % (tag, k))
                if V.canon(rels[tag][k]) != V.canon(observed[tag][k]):
                    return fail("E_IDENTIFIER_MISMATCH", "%s %s: ledger %s, observed %s" % (
                        tag, k, json.dumps(rels[tag][k]), json.dumps(observed[tag][k])))
                ver.append("%s:%s" % (tag, k))
        r = dict(r, warnings=warn, verified_identifiers=ver)
        if ver and r["scope"] == "SIGNATURE_ONLY":
            r["scope"] = "ARTIFACT_VERIFIED"
            if r["status"] == "SIGNATURE_ONLY":
                r["status"] = "ARTIFACT_VERIFIED"
        return r
    return run_verified(a, fn)


# ---------------------------------------------------------------- paper (separately published paper / reproduction package)
def cmd_paper(a):
    if not (a.file or a.artifact or a.signature_only):
        raise Usage("no file supplied: give --file F (matched by base name) / --artifact NAME=F, or --signature-only")

    def fn(ts, at):
        env = _read(a.envelope)
        arts = {}
        for spec in a.artifact:
            name, sep, path = spec.partition("=")
            if not sep or not name:
                raise Usage("--artifact needs NAME=FILE")
            arts[name] = _read(path)
        for path in a.file:
            arts[os.path.basename(path)] = _read(path)
        r = V.verify(env, ts, at=at, expected_predicates=(V.PRED_PAPER,), artifacts=arts, allow_stale_revocations=a.allow_stale_revocations)
        if r["status"] != "FAIL":
            pp = r["statement"]["predicate"]["paper"]
            r = dict(r, paper={k: pp.get(k) for k in ("id", "version", "title", "publisher", "doi", "concept_doi", "record_id",
                                                     "zenodo_publication_date", "authorship")})
        return r
    return run_verified(a, fn)


# ---------------------------------------------------------------- checkpoint
def _policy(path):
    doc = V.strict_loads(_read(path), "E_USAGE")
    ok = (isinstance(doc, dict) and set(doc) <= {"origin", "families", "keyset_ids"} and isinstance(doc.get("origin"), str)
          and isinstance(doc.get("families"), dict) and doc["families"]
          and all(isinstance(v, dict) and set(v) == {"mode", "kind"} and isinstance(v["mode"], str) and isinstance(v["kind"], str)
                  for v in doc["families"].values())
          and (doc.get("keyset_ids") is None or (isinstance(doc["keyset_ids"], list)
                                                 and all(isinstance(x, str) for x in doc["keyset_ids"]))))
    if not ok:
        raise Usage("--policy must be {\"origin\": str, \"families\": {family: {\"mode\", \"kind\"}}, \"keyset_ids\": [..]|null}")
    return {"origin": doc["origin"], "families": doc["families"],
            "keyset_ids": None if doc.get("keyset_ids") is None else set(doc["keyset_ids"])}


def _proof_ok(p):
    return isinstance(p, dict) and all(
        isinstance(k, str) and isinstance(v, dict) and set(v) == {"from", "to", "consistency"} and V._isint(v["from"])
        and V._isint(v["to"]) and isinstance(v["consistency"], list)
        and all(isinstance(x, str) and RE_HEX64.fullmatch(x) for x in v["consistency"]) for k, v in p.items())


def _opening_ok(o):
    return (isinstance(o, dict) and isinstance(o.get("log_id"), str) and V._isint(o.get("seq")) and o["seq"] >= 0
            and V._isint(o.get("size")) and o["size"] > o["seq"] and isinstance(o.get("row_hash"), str)
            and RE_HEX64.fullmatch(o["row_hash"]) and (o.get("salt") is None or (isinstance(o["salt"], str)
                                                                                  and RE_HEX64.fullmatch(o["salt"])))
            and isinstance(o.get("proof"), list) and all(isinstance(x, str) and RE_HEX64.fullmatch(x) for x in o["proof"])
            and (o.get("row") is None or isinstance(o["row"], dict)))


def _row_ok(kind, row):
    if row is None:
        return True
    if kind == "chain":
        return set(row) == {"prev", "body"} and isinstance(row["prev"], str) and isinstance(row["body"], str)
    if kind == "rowlog":
        return (set(row) == {"source_id", "row_sha"} and V._isint(row["source_id"]) and 0 <= row["source_id"] < 2 ** 63
                and isinstance(row["row_sha"], str) and RE_HEX64.fullmatch(row["row_sha"]) is not None)
    return False


def statement_log_root(payloads):
    t = E.Tree()
    for p in payloads:
        t.append(E.statement_leaf_input(p))
    return {"size": t.size, "root": t.root().hex()}


def cmd_checkpoint_envelope(a):
    """Envelope-only mode: one operational (checkpoint-predicate) envelope -- a checkpoint statement or a PQR-4 discontinuity
    declaration -- checked for signature, trust chain, role ceiling and statement schema (pqr_verify.validate_statement,
    including the declaration shape: closed_instance, successor, and bridged / predecessor_rows_carried / history_inferred
    all false). No statement log, no consistency proofs, no openings: the result is SIGNATURE_ONLY at best."""
    def fn(ts, at):
        r = V.verify(_read(a.envelope), ts, at=at, expected_predicates=(V.PRED_CHECKPOINT,), allow_stale_revocations=a.allow_stale_revocations)
        if r["status"] == "FAIL":
            return r
        st = r["statement"]
        p = st["predicate"]
        out = {"status": r["status"], "scope": "SIGNATURE_ONLY", "code": "OK", "release": None, "verified_subjects": [],
               "unverified_subjects": sorted(s["name"] for s in st["subject"]), "warnings": r["warnings"], "revocation": r["revocation"], "detail": r["detail"],
               "root": r["root"], "root_epoch": r["root_epoch"], "kind": p.get("kind") or "checkpoint"}
        if p.get("kind") == V.DECLARATION_KIND:
            out["declaration"] = {"declaration_id": p["declaration_id"], "closed_log_id": p["closed_instance"]["log_id"],
                                  "final_size": p["closed_instance"]["final_size"], "final_root": p["closed_instance"]["final_root"],
                                  "successor_log_id": p["successor"]["log_id"], "bridged": False, "predecessor_rows_carried": False, "history_inferred": False}
        return out
    return run_verified(a, fn)


def cmd_checkpoint(a):
    if a.envelope:
        if a.log_dir or a.policy or a.opening or a.signature_only or a.min_statements:
            raise Usage("--envelope (envelope-only mode) takes no --log-dir/--policy/--opening/--signature-only/--min-statements")
        return cmd_checkpoint_envelope(a)
    if not (a.log_dir and a.policy):
        raise Usage("give --log-dir DIR --policy FILE (statement log), or --envelope FILE (one envelope: signature, schema, role only)")
    if not (a.opening or a.signature_only):
        raise Usage("give --opening FILE (leaf opening with inclusion proof) or --signature-only")
    policy = _policy(a.policy)
    sdir = os.path.join(a.log_dir, "statements")
    if not os.path.isdir(sdir):
        raise Usage("--log-dir must contain statements/NNNNNN.dsse.json")
    files = sorted(f for f in os.listdir(sdir) if RE_STMT_FILE.fullmatch(f))
    openings = []
    for p in a.opening:
        o = V.strict_loads(_read(p), "E_USAGE")
        openings.append(o)

    def fn(ts, at):
        if not files:
            return fail("E_LOG_INVALID", "no statements")
        for i, f in enumerate(files):
            if f != "%06d.dsse.json" % i:
                return fail("E_LOG_INVALID", "statement files are not contiguous from 000000: missing %06d" % i)
        if len(files) < a.min_statements:
            return fail("E_LOG_ROLLBACK", "%d statements, fewer than the required minimum %d" % (len(files), a.min_statements))
        payloads, stale, warn = [], False, []
        last = None
        for i, f in enumerate(files):
            r = V.verify(_read(os.path.join(sdir, f)), ts, at=at, expected_predicates=(V.PRED_CHECKPOINT,),
                         allow_stale_revocations=a.allow_stale_revocations)
            if r["status"] == "FAIL":
                return fail(r["code"], "statement %d: %s" % (i, r["detail"]))
            stale = stale or r["status"] == "STALE_REVOCATION_DATA"
            warn += ["statement %d: %s" % (i, w) for w in r["warnings"]]
            payloads.append(r["payload"])
            last = r
        proofs = {}
        pdir = os.path.join(a.log_dir, "proofs")
        for i in range(len(files)):
            p = os.path.join(pdir, "%06d.json" % i)
            if os.path.exists(p):
                try:
                    pj = V.strict_loads(_read(p), "E_LOG_INVALID")
                except V.Fail:
                    pj = None
                if not _proof_ok(pj):
                    return fail("E_LOG_INVALID", "proofs/%06d.json is malformed" % i)
                proofs[i] = pj
        try:
            lr = E.verify_log(payloads, proofs, policy)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            return fail("E_LOG_INVALID", "statement log is malformed")
        if lr["status"] == "FAIL":
            i, code, det = lr["problems"][0]
            return fail("E_LOG_INVALID", "statement %d: %s" % (i, code))
        if lr["status"] != "PASS":
            i, lid, s1, s2 = lr["unverified"][0]
            return fail("E_LOG_UNVERIFIED_CONSISTENCY", "statement %d: no consistency proof for %s %d -> %d" % (i, lid, s1, s2))
        stmts = [E.parse(p) for p in payloads]
        verified, opened = [], []
        for o in openings:
            if not _opening_ok(o):
                return fail("E_OPENING_INVALID", "malformed opening")
            o = dict(o, salt=o.get("salt"))
            idx = None
            for i in range(len(stmts) - 1, -1, -1):
                fams = [x for x in stmts[i]["predicate"]["families"] if x["log_id"] == o["log_id"]]
                if fams and fams[0]["size"] == o["size"] and fams[0]["status"] == "normal":
                    idx, fam = i, fams[0]
                    break
            if idx is None:
                return fail("E_OPENING_INVALID", "no signed checkpoint attests %s at size %d" % (o["log_id"], o["size"]))
            if not _row_ok(fam["kind"], o.get("row")) or (fam["mode"] == "salted") != (o.get("salt") is not None):
                return fail("E_OPENING_INVALID", "opening does not match the family kind/mode of %s" % o["log_id"])
            if not E.verify_disclosure(o, payloads[idx], o.get("row")):
                return fail("E_OPENING_INVALID", "inclusion proof for %s seq %d does not verify against statement %d"
                            % (o["log_id"], o["seq"], idx))
            name = "%s/%s@%d" % (stmts[idx]["predicate"]["origin"], o["log_id"], o["size"])
            if name not in verified:
                verified.append(name)
            opened.append("%s:%d@%d" % (o["log_id"], o["seq"], o["size"]))
        last_names = [s["name"] for s in stmts[-1]["subject"]]
        scope = "ARTIFACT_VERIFIED" if verified else "SIGNATURE_ONLY"
        return {"status": "STALE_REVOCATION_DATA" if stale else scope, "scope": scope, "code": "OK", "detail": "",
                "release": None, "verified_subjects": sorted(verified),
                "unverified_subjects": sorted(n for n in last_names if n not in verified), "warnings": warn,
                "revocation": last["revocation"], "root": last["root"], "root_epoch": last["root_epoch"],
                "statements": len(payloads), "statement_log": statement_log_root(payloads), "openings": sorted(opened)}
    return run_verified(a, fn)


# ---------------------------------------------------------------- trust
def cmd_trust(a):
    pins = None
    try:
        at = parse_at(a.at)
        pins, ts, state, _ = setup(a)
        r = trust_report(ts, at, pins)
    except V.Fail as e:
        r = fail(e.code, e.detail)
    except OSError as e:
        raise Usage(str(e))
    r["verifier"] = VERSION
    if pins:
        r.setdefault("pinned_root", {"keyid": pins[0]})
        r["pin_source"] = pins[3]["pin_source"]
        if "pin_file_sha256" in pins[3]:
            r["pin_file_sha256"] = pins[3]["pin_file_sha256"]
    if a.json:
        print(json.dumps(r, sort_keys=True))
    else:
        print_trust(r)
    return EXIT.get(r["status"], 1)


def trust_report(ts, at, pins):
    out = {"pinned_root": {"keyid": ts.pinned_root,
                           "fingerprint": fingerprint(ts.root_spki) if V.keyid(ts.root_spki) == ts.pinned_root else None},
           "recovery": [{"keyid": V.keyid(s), "fingerprint": fingerprint(s)} for s in ts.recovery_spki],
           "recovery_pins": sorted(ts.pinned_recovery), "recovery_threshold": ts.recovery_threshold}
    try:
        view = V.load_trust(ts, at)
    except V.Fail as e:
        out.update(status="FAIL", code=e.code, detail=e.detail)
        return out
    ns = view["new_state"]
    cur_spki = base64.b64decode(ns["current_root"]["spki"])
    rv = view["revocations"]
    entries = view["rev_entries"]
    dl = []
    for ks in sorted(view["delegations"]):
        s = view["delegations"][ks]
        nb, na = V.parse_utc(s["not_before"]), V.parse_utc(s["not_after"])
        kids = {k["keyid"] for k in s["keys"]}
        st = "valid" if nb <= at <= na else "expired" if at > na else "not-yet-valid"
        for e in entries:
            if e.get("keyset_id") == ks or e.get("keyid") in kids:
                st = "revoked:" + e["reason"]
                break
        if ks in view["reused"]:
            st = "invalid"
        dl.append({"keyset_id": ks, "role": s["role"], "serial": s["serial"], "issued_at": s["issued_at"],
                   "not_before": s["not_before"], "not_after": s["not_after"],
                   "predicate_types": sorted(s["scope"]["predicate_types"]),
                   "keys": [{"alg": k["alg"], "keyid": k["keyid"], "fingerprint": fingerprint(V.b64d(k["spki"]))}
                            for k in sorted(s["keys"], key=lambda k: k["keyid"])],
                   "status": st, "sealed_payloads": len(view["seals"].get(ks, ()))})
    for ks in sorted(set(view["bad_delegations"]) | set(view["rolled_back"])):
        if ks not in view["delegations"]:
            dl.append({"keyset_id": ks, "status": "rolled-back" if ks in view["rolled_back"] else "invalid"})
    out.update(status="TRUST_RESOLVED" if view["revocation_fresh"] else "STALE_REVOCATION_DATA", code="OK", detail="",
               current_root={"keyid": view["root"], "fingerprint": fingerprint(cur_spki), "epoch": view["epoch"]},
               retired_roots=sorted(view["retired"]), denied_roots=sorted(view["denied"]), delegations=dl,
               revocation={"root": view["root"], "serial": rv["serial"], "issued_at": rv["issued_at"],
                           "next_update": rv["next_update"], "fresh": view["revocation_fresh"],
                           "entries": [{"id_type": "keyset_id" if "keyset_id" in e else "keyid",
                                        "id": e.get("keyset_id", e.get("keyid")), "reason": e["reason"],
                                        "revoked_at": e["revoked_at"],
                                        "still_valid_payload_sha256": sorted(e["still_valid_payload_sha256"])}
                                       for e in entries]},
               evaluated_at=V.utc(at))
    return out


def print_trust(r):
    print("%s %s %s" % (r["status"], r["code"], r.get("detail") or ""))
    pr = r.get("pinned_root") or {}
    print("pinned root     %s  (pin source: %s%s)" % (pr.get("keyid"), r.get("pin_source"),
                                                     ", file sha256 " + r["pin_file_sha256"] if r.get("pin_file_sha256") else ""))
    print("  fingerprint   %s" % pr.get("fingerprint"))
    for x in r.get("recovery", []):
        print("recovery        %s\n  fingerprint   %s" % (x["keyid"], x["fingerprint"]))
    print("recovery threshold %s of %d pinned" % (r.get("recovery_threshold"), len(r.get("recovery_pins", []))))
    print("COMPARE every fingerprint group with independently published values (VERIFY.md section 2) before relying on them.")
    if r["status"] == "FAIL":
        return
    c = r["current_root"]
    print("current root    %s (epoch %d)\n  fingerprint   %s" % (c["keyid"], c["epoch"], c["fingerprint"]))
    for k in r["retired_roots"]:
        print("retired root    " + k)
    for k in r["denied_roots"]:
        print("DENIED root     " + k)
    rv = r["revocation"]
    print("revocation list serial %d issued %s next_update %s (%s) entries %d" % (
        rv["serial"], rv["issued_at"], rv["next_update"], "fresh" if rv["fresh"] else "STALE", len(rv["entries"])))
    for e in rv["entries"]:
        print("  revoked %s %s (%s, revoked_at %s)" % (e["id_type"], e["id"], e["reason"], e["revoked_at"]))
    for d in r["delegations"]:
        if "role" not in d:
            print("delegation %s: %s" % (d["keyset_id"], d["status"]))
            continue
        print("delegation %s role %s serial %d %s..%s status %s" % (d["keyset_id"], d["role"], d["serial"], d["not_before"],
                                                                    d["not_after"], d["status"]))
        for k in d["keys"]:
            print("  %-18s %s\n  %18s %s" % (k["alg"], k["keyid"], "", k["fingerprint"]))


# ---------------------------------------------------------------- CLI
def build_parser():
    ap = argparse.ArgumentParser(prog="alphamorph-verify", allow_abbrev=False,
                                 description="AlphaMorph Research attestation verifier (%s)" % VERSION)
    sub = ap.add_subparsers(dest="cmd")

    def common(p, state=True):
        p.add_argument("--root-keyid")
        p.add_argument("--recovery-keyid", action="append", default=[])
        p.add_argument("--recovery-threshold", type=int, default=1)
        p.add_argument("--trust-file")
        p.add_argument("--trust-dir", required=True)
        p.add_argument("--at")
        p.add_argument("--json", action="store_true")
        p.add_argument("--backend", choices=sorted(BACKENDS), default="default")
        if state:
            p.add_argument("--allow-stale-revocations", action="store_true")
        p.add_argument("--state")

    p = sub.add_parser("trust", allow_abbrev=False)
    common(p, state=False)
    p = sub.add_parser("release", allow_abbrev=False)
    common(p)
    p.add_argument("--envelope", required=True)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--release")
    g.add_argument("--latest", action="store_true")
    p.add_argument("--min-release-index", type=int, default=0)
    p.add_argument("--expected-tarball-sha256")
    p.add_argument("--tarball")
    p.add_argument("--tree")
    p.add_argument("--artifact", action="append", default=[])
    p.add_argument("--signature-only", action="store_true")
    p = sub.add_parser("ledger", allow_abbrev=False)
    common(p)
    p.add_argument("--envelope", required=True)
    p.add_argument("--release")
    p.add_argument("--tarball", action="append", default=[])
    p.add_argument("--tarball-dir")
    p.add_argument("--tree")
    p.add_argument("--identifiers")
    p.add_argument("--ls-remote", action="append", default=[])
    p.add_argument("--signature-only", action="store_true")
    p = sub.add_parser("checkpoint", allow_abbrev=False)
    common(p)
    p.add_argument("--envelope", help="envelope-only mode: one operational envelope (checkpoint statement or discontinuity declaration)")
    p.add_argument("--log-dir")
    p.add_argument("--policy")
    p.add_argument("--opening", action="append", default=[])
    p.add_argument("--min-statements", type=int, default=0)
    p.add_argument("--signature-only", action="store_true")
    p = sub.add_parser("paper", allow_abbrev=False)
    common(p)
    p.add_argument("--envelope", required=True)
    p.add_argument("--file", action="append", default=[], help="published file; matched to a subject by its base name")
    p.add_argument("--artifact", action="append", default=[])
    p.add_argument("--signature-only", action="store_true")
    p = sub.add_parser("vectors", allow_abbrev=False)
    p.add_argument("file")
    p.add_argument("--backend", choices=sorted(BACKENDS), default="default")
    sub.add_parser("version", allow_abbrev=False)
    return ap


def main(argv):
    ap = build_parser()
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if a.cmd is None:
        ap.print_usage(sys.stderr)
        return 2
    if a.cmd == "version":
        print("%s (policy %s; Python %s; SLH-DSA: slhdsa.py stdlib; Ed25519/ML-DSA: pyca/cryptography)" % (
            VERSION, V.VERSION, ".".join(map(str, sys.version_info[:3]))))
        return 0
    if a.cmd == "vectors":
        return V.run_vectors(a.file, BACKENDS[a.backend])
    try:
        return {"trust": cmd_trust, "release": cmd_release, "ledger": cmd_ledger, "checkpoint": cmd_checkpoint, "paper": cmd_paper}[a.cmd](a)
    except Usage as e:
        print("usage error: %s" % e, file=sys.stderr)
        return 2
    except V.Fail as e:                     # malformed inputs read before verification (e.g. an opening file)
        print("usage error: %s: %s" % (e.code, e.detail), file=sys.stderr)
        return 2
    except OSError as e:
        print("usage error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
