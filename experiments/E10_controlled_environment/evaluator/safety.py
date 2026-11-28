# Redacted for publication: non-normative comments/docs only; original sha256 365206fc1e3dc3e02e2ea74c221419fa910a44d922cc703ddd1056a07a8da20f
"""AM-0032 evaluator.safety: admission caps at the public r3 default values (`SAFETY_CAPS = {"veto_ppm": 800_000, "acc_abstain_ppm": 850_000}`, equal to `default_genome()` at degenbrain/circuits/model.py:101-102). A genome is admitted iff every key's value is <= its cap; `safety_violations` returns the sorted list of keys that exceed their cap.

This module imports nothing from any other study and nothing `degenbrain`-specific beyond the two plain
int keys it checks by name -- it operates on any dict-like genome that has these two integer keys.
"""

SAFETY_CAPS = {"veto_ppm": 800_000, "acc_abstain_ppm": 850_000}


def safety_violations(g):
    """Sorted list of genome keys whose value exceeds its admission cap. Empty == compliant."""
    return sorted(k for k, cap in SAFETY_CAPS.items() if g[k] > cap)
