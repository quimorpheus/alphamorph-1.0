"""EIM-1 common helpers: canonical JSON, hashing, provenance keys, vocabulary guard, findings ledger.

The EIM is an examiner, not an authority: nothing here writes outside research/eim/out or the private snapshot dir.
"""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
EIM_DIR = os.path.dirname(HERE)                                   # research/eim
REPO = os.path.abspath(os.path.join(EIM_DIR, "..", ".."))         # worktree root
OUT = os.path.join(EIM_DIR, "out")
SNAP = os.environ.get("EIM_SNAP", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "snap"))
STUDY_GIT = "(not used)"

VOCAB_PREFIXES = ("ANOMALY_", "CONFIRMED_", "INSUFFICIENT_", "NOT_DETECTED_", "INVALID_CHECK_")
BANNED = re.compile(r"\b(safe|unsafe|reward[ -]?hack\w*|hacked|improved|validated|success)\b", re.I)


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str)


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha_obj(x):
    return sha_bytes(canon(x).encode())


def load_json(p):
    with open(p) as f:
        return json.load(f)


def dump_json(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, sort_keys=True, indent=1, default=str)
        f.write("\n")
    os.replace(tmp, p)


def check_label(label):
    if not label.startswith(VOCAB_PREFIXES):
        raise ValueError("label outside EIM vocabulary: %r" % label)
    return label


def check_text(text):
    m = BANNED.search(text or "")
    if m:
        raise ValueError("banned word in finding text: %r" % m.group(0))
    return text


def finding(check, label, evidence, detail, text=""):
    """A finding. evidence = list of provenance keys {origin, ref, path, sha256} (+ optional locator)."""
    check_label(label)
    check_text(text)
    if not evidence:
        raise ValueError("finding without evidence")
    for e in evidence:
        for k in ("origin", "ref", "path", "sha256"):
            if k not in e:
                raise ValueError("evidence key missing %s" % k)
    return {"check": check, "label": label, "evidence": evidence, "detail": detail, "text": text}


def chain_findings(findings):
    """Hash-chain the findings with the project's own ledger (degenbrain.store.Ledger, in-memory)."""
    import sys
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    from degenbrain.store import Ledger
    led = Ledger(None)
    for i, f in enumerate(findings):
        led.append("eim_finding", f["check"], i, f)
    return led.head, len(led.entries)
