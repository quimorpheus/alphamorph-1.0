"""AM-0054 sealed evaluation sets and the held-out SHIFTED family. EVALUATOR SIDE ONLY: the search side
(search callables built in acra.py from tasks/env/engine_policy/baselines + cf2.search) never imports this module
(AST test). Shift laws are PUBLIC and pre-declared in this file (the author designed and calibrated them on design keys, PREREG 8);
what is sealed is the episode keys (random salts). "Held out" therefore means excluded from candidate fitness and
from the search process, not unseen by the human designer (QA-GPT finding 15).
Commit-reveal seal: per-set random salts live OUTSIDE the repository in audit/si-v4-seal (a NEW seal; the
AM-0041 si-v2 and AM-0042 si-v3 seals are never read: asserted); only sha256(salt) is committed (COMMITMENTS) before
any search. One registered opening per set (ledger); later openings are POST-REGISTRATION EXPLORATORY.

SHIFTED family (fixed before any search; each is a separately normalised scenario, its reference knows the shifted
law but never the label or the shift time):
  S_PRICE    SPECIALIST; from t* ~ U[16,32] the previously CHEAP informative specialist (awareness) costs 10x
             (16 -> 160 cu).
  S_OUTAGE   SPECIALIST; from t* ~ U[16,32] the informative cheap specialist (awareness) is unavailable; each
             attempted call charges a failure fee (price // 4) and returns nothing.
  S_COMPLEX  TRIAGE with 75% hard tasks (was 50%).
  S_MISLEAD  RECALL; every source's quality flips at t* ~ U[16,32] (previously useful memories become misleading).
  S_BUDGET   TRIAGE with half the discretionary budget (600 cu).
  MIXED      unseen composition: per round easy 0.25 / hard-timing-informative 0.25 / hard-awareness-informative 0.25
             / recurring source 0.25 (4 sources); the two hard sub-types are NOT distinguishable from obs.
"""
import hashlib
import json
import os
import time

from . import tasks as T

_HERE = os.path.dirname(os.path.abspath(__file__))
_WS = os.path.abspath(os.path.join(_HERE, "..", "..", "..", "..", ".."))
SEAL_DIR = os.environ.get("AM0054_SEAL_DIR", os.path.join(_WS, "audit", "si-v4-seal"))
assert "si-v2-seal" not in SEAL_DIR and "si-v3-seal" not in SEAL_DIR, "AM-0054 must never use an earlier seal"
SEAL_PATH = os.path.join(SEAL_DIR, "seal.json")
LEDGER_PATH = os.path.join(SEAL_DIR, "openings.jsonl")
SETS = {"FINAL": 200, "ABL": 200, "SHIFTED": 200}

from .commitments import COMMITMENTS  # noqa: E402  (single source of truth, see commitments.py)

_B = T.BASE_PARAMS
SHIFT_SCENARIOS = ("S_PRICE", "S_OUTAGE", "S_COMPLEX", "S_MISLEAD", "S_BUDGET", "MIXED")
SHIFTED_PARAMS = {
    "S_PRICE": dict(_B["SPECIALIST"], price_shock={"spec": "awareness", "factor": 10, "t_lo": 16, "t_hi": 32}),
    "S_OUTAGE": dict(_B["SPECIALIST"], outage={"spec": "awareness", "t_lo": 16, "t_hi": 32}),
    "S_COMPLEX": dict(_B["TRIAGE"], hard_frac=0.75),
    "S_MISLEAD": dict(_B["RECALL"], flip={"t_lo": 16, "t_hi": 32}),
    "S_BUDGET": dict(_B["TRIAGE"], budget_disc=600),
    "MIXED": dict(T.COMMON, kind="mixed", p_good=0.45, p_good_cluster=0.5, k_clusters=4, min_sep=6_000,
                  mix={"easy": 1, "hard_timing": 1, "hard_awareness": 1, "cluster": 1}),
}


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def create_seal():
    if os.path.exists(SEAL_PATH):
        raise RuntimeError("seal already exists: %s" % SEAL_PATH)
    os.makedirs(SEAL_DIR, exist_ok=True)
    salts = {k: os.urandom(32).hex() for k in SETS}
    with open(SEAL_PATH, "w") as f:
        json.dump(salts, f)
    os.chmod(SEAL_PATH, 0o400)
    return {k: _sha(v) for k, v in salts.items()}


def _load_salt(name):
    if COMMITMENTS.get(name) is None:
        raise RuntimeError("set %s is not sealed (COMMITMENTS empty)" % name)
    with open(SEAL_PATH) as f:
        salts = json.load(f)
    if _sha(salts[name]) != COMMITMENTS[name]:
        raise RuntimeError("seal mismatch for %s" % name)
    return salts[name]


def openings(name=None):
    if not os.path.exists(LEDGER_PATH):
        return []
    with open(LEDGER_PATH) as f:
        rows = [json.loads(x) for x in f if x.strip()]
    return [r for r in rows if name is None or r["set"] == name]


def open_set(name, champions_sha256, purpose, exploratory=False):
    """Returns (keys, label). Registered opening allowed once per set; later ones only exploratory."""
    prior = [r for r in openings(name) if not r["exploratory"]]
    if prior and not exploratory:
        raise RuntimeError("%s already opened for the registered analysis at %s" % (name, prior[0]["time"]))
    salt = _load_salt(name)
    row = {"set": name, "champions_sha256": champions_sha256, "purpose": purpose, "exploratory": bool(exploratory),
           "time": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    with open(LEDGER_PATH, "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    keys = ["%s:%s:%d" % (name.lower(), salt[:16], i) for i in range(SETS[name])]
    return keys, ("POST-REGISTRATION EXPLORATORY" if exploratory else "REGISTERED")
