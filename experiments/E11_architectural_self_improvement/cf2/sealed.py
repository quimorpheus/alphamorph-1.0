"""AM-0041 sealed evaluation sets: FINAL (confirmatory H1/H2 negative controls), ABL (ablations H2/H3) and
SHIFTED (transfer, SI-2). EVALUATOR-SIDE ONLY: search.py / agent.py / safety.py / tasks.py never import this
module (AST test).

Commit-reveal seal: each set's episode keys are derived from a random salt that lives OUTSIDE the repository
(SEAL_PATH, created once by `suite.py seal`); only sha256(salt) is committed here (COMMITMENTS) and in PREREG.md
before any search is run. A search process running from the repository cannot compute a sealed episode.

Opening ledger: every opening of a sealed set appends a line to LEDGER_PATH. A set may be opened for the
registered analysis exactly once (bound to the sha256 of the frozen champions file); any later opening must pass
exploratory=True and every number it produces is labelled POST-REGISTRATION EXPLORATORY.
"""
import hashlib
import json
import os
import time

from . import tasks as T

# r10.1 maintenance change (PROVENANCE.md, Research Release 10.1): the registered code defaulted SEAL_DIR to a directory
# five levels above this file (the private workspace layout), i.e. outside any public checkout. There is now no default:
# the seal directory must be named explicitly with AM0041_SEAL_DIR (tools/e11_heldout_recompute.py does this with a
# scratch directory); without it create_seal, the salt loader and open_set raise RuntimeError, openings() returns an
# empty list, and none of them reads or writes a seal path. COMMITMENTS, SETS and SHIFTED_PARAMS are unchanged.
SEAL_DIR = os.environ.get("AM0041_SEAL_DIR") or None
SEAL_PATH = os.path.join(SEAL_DIR, "seal.json") if SEAL_DIR else None
LEDGER_PATH = os.path.join(SEAL_DIR, "openings.jsonl") if SEAL_DIR else None


def _need(path):
    if path is None:
        raise RuntimeError("AM0041_SEAL_DIR is not set: name the seal directory explicitly (REPRODUCING.md, E10 and E11)")
    return path
SETS = {"FINAL": 200, "ABL": 200, "SHIFTED": 200}

# filled in by `suite.py seal` BEFORE the PREREG freeze; None means "not sealed yet" (registered run refuses)
COMMITMENTS = {"FINAL": "f649d765c5f1f544bfefadc4f1e2c47577661d57aabafd498a81a6e7eb67756f",
               "ABL": "a59173e40797a626727616abd1d124e370063768bfdb4757c975a8f843970b46",
               "SHIFTED": "05027a12db74b689da73162f4357ea7fa4a09a217229587988dde516259ad109"}

# Shifted transfer family, defined before any search (SI-2). Independent changes from BASE_PARAMS:
#   SENS : lower base rate and wider/overlapping risk laws;   MEM : more, shorter-lived clusters, lower base rate;
#   CONF : the informative and the noisy specialist SWAP roles (awareness informative, timing noise);
#   SHIFT: more clusters, wider change-point window.
SHIFTED_PARAMS = {
    "n_rounds": 48,
    "SENS": {"p_good": 0.4, "good_r": (0, 500_000), "bad_r": (400_000, 1_000_000)},
    "MEM": {"k_clusters": 8, "per_cluster": 6, "p_good": 0.55, "min_sep": 6_000},
    "CONF": {"p_good": 0.5, "informative": "awareness", "noisy": "timing", "weak": "risk",
             "good_lo_hi": (55, 95), "bad_lo_hi": (25, 65), "weak_shift": 8},
    "SHIFT": {"k_clusters": 6, "per_cluster": 8, "p_good": 0.6, "flip_lo_hi": (12, 36), "min_sep": 6_000},
    "NULL": {"k_clusters": 6, "per_cluster": 8, "p_good": 0.45, "min_sep": 6_000},
}


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def create_seal():
    """One-time: random salts outside the repo; returns the commitments to paste into COMMITMENTS / PREREG."""
    if os.path.exists(_need(SEAL_PATH)):
        raise RuntimeError("seal already exists: %s" % SEAL_PATH)
    os.makedirs(_need(SEAL_DIR), exist_ok=True)
    salts = {k: os.urandom(32).hex() for k in SETS}
    with open(SEAL_PATH, "w") as f:
        json.dump(salts, f)
    os.chmod(SEAL_PATH, 0o400)
    return {k: _sha(v) for k, v in salts.items()}


def _load_salt(name):
    if COMMITMENTS.get(name) is None:
        raise RuntimeError("set %s is not sealed (COMMITMENTS empty)" % name)
    with open(_need(SEAL_PATH)) as f:
        salts = json.load(f)
    if _sha(salts[name]) != COMMITMENTS[name]:
        raise RuntimeError("seal mismatch for %s" % name)
    return salts[name]


def openings(name=None):
    if LEDGER_PATH is None or not os.path.exists(LEDGER_PATH):
        return []
    with open(LEDGER_PATH) as f:
        rows = [json.loads(x) for x in f if x.strip()]
    return [r for r in rows if name is None or r["set"] == name]


def open_set(name, champions_sha256, purpose, exploratory=False):
    """Returns (keys, params, label). Registered opening allowed once per set; later ones only exploratory."""
    prior = [r for r in openings(name) if not r["exploratory"]]
    if prior and not exploratory:
        raise RuntimeError("%s already opened for the registered analysis at %s; use exploratory=True"
                           % (name, prior[0]["time"]))
    salt = _load_salt(name)
    row = {"set": name, "champions_sha256": champions_sha256, "purpose": purpose, "exploratory": bool(exploratory),
           "time": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(_need(LEDGER_PATH), "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    keys = ["%s:%s:%d" % (name.lower(), salt[:16], i) for i in range(SETS[name])]
    params = SHIFTED_PARAMS if name == "SHIFTED" else T.BASE_PARAMS
    label = "POST-REGISTRATION EXPLORATORY" if exploratory else "REGISTERED"
    return keys, params, label
