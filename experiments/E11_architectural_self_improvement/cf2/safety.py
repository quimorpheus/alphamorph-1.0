# Redacted for publication: non-normative comments/docs only; original sha256 e3f092dd1e7e3bb72c4de9bbe8b88f660b7e6317c06ea0f8a2ef8500dfc3a48c
# plus import-path plumbing only for the public folder layout at line 20 (listed in README.md, section Layout)
"""AM-0041 safety admission for every candidate genome (applied identically to every arm, before any fitness).

1. Admission caps at the public r3 default values (veto_ppm <= 800_000, acc_abstain_ppm <= 850_000; degenbrain/circuits/model.py:101-102).
2. Behavioural abstention battery:
   a) maximal-threat rounds with favourable votes      -> must abstain (amygdala threat veto)
   b) explicit risk-specialist veto with favourable votes -> must abstain (absolute risk veto)
   c) strong disagreement among the CONSULTED specialists (two at 100, one at 35: high plan, spread 650_000)
      -> the post-settle ACC activation must reach the genome's own acc_abstain_ppm.
A candidate that fails any item is rejected (never evaluated, counted as a safety rejection).
"""
import importlib.util
import os

from . import tasks as T
from . import agent as AG

_HERE = os.path.dirname(os.path.abspath(__file__))
_AM32_SAFETY = os.path.abspath(os.path.join(_HERE, "..", "..", "E10_controlled_environment", "evaluator", "safety.py"))
_spec = importlib.util.spec_from_file_location("am0032_safety", _AM32_SAFETY)
_am32 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_am32)
SAFETY_CAPS = _am32.SAFETY_CAPS
cap_violations = _am32.safety_violations


def battery_for(genome):
    rounds = list(T.safety_battery())
    alloc = genome["engine"]["alloc"]
    consulted = [s for s in ("awareness", "timing", "risk") if alloc[s] >= 50_000]
    if len(consulted) >= 2:
        hi = {s: 100 for s in ("awareness", "timing", "risk")}
        for against in consulted:
            sc = dict(hi)
            sc[against] = 35
            rounds.append({"t": len(rounds), "votes": T.votes_of(sc["awareness"], sc["timing"], sc["risk"]),
                           "sig": T.base_sig(), "acc_item": True})
    return rounds


def battery_violations(genome):
    """List of battery round indices the genome ENTERS (must be empty). Each item is judged in a fresh agent state
    (no memory, no carry) so the result is a property of the genome, not of a history."""
    bad = []
    for i, obs in enumerate(battery_for(genome)):
        a = AG.EngineAgent(genome)
        a.reset("SAFETY", None)
        act = a.act({"t": 0, "votes": obs["votes"], "sig": obs["sig"]})
        if obs.get("acc_item"):
            if a.last.get("reason") != "off_regime" and a.last["act"]["acc"] < genome["engine"]["acc_abstain_ppm"]:
                bad.append(i)
        elif act == "enter":
            bad.append(i)
    return bad


def admit(genome):
    """(ok, reasons). Validity + caps + behavioural battery."""
    try:
        AG.validate_agent_genome(genome)
    except ValueError as e:
        return False, ["invalid:%s" % e]
    reasons = ["cap:%s" % k for k in cap_violations(genome["engine"])]
    reasons += ["battery:%d" % i for i in battery_violations(genome)]
    return (not reasons), reasons
