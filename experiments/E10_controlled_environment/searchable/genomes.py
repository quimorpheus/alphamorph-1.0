# Redacted for publication: non-normative comments/docs only; original sha256 c038f2a6520f4def55061ec5fc1e7cd85be51a2cc88bcd8aa3160c153d97f2f4
# plus import-path plumbing only for the public folder layout at line 19 (listed in README.md, section Layout)
"""AM-0032 searchable.genomes: candidate generators over the SAME genome space `circuits.evolve.mutate`/
`model.validate_genome` use (SPEC section 1/3). Imports ONLY `degenbrain.circuits.model` and
`degenbrain.circuits.evolve` (both read-only, never edited) plus this study's own `evaluator.safety` (the
admission caps -- re-checking a genome's safety is not "reading the evaluator's secrets", it
is the admission check every generator in this harness must enforce on its own output, PREREG section 5).

Every genome handed out here is safety-checked and regenerated with a bumped seed suffix on violation
(capped retries), never silently relaxed (PREREG section 5 / G-SAFETY).
"""
import copy
import os
import random
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_AM0032 = os.path.abspath(os.path.join(_HERE, ".."))
_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _WORKTREE not in sys.path:
    sys.path.insert(0, _WORKTREE)
if _AM0032 not in sys.path:
    sys.path.insert(0, _AM0032)

from degenbrain.circuits import model as M     # noqa: E402
from degenbrain.circuits import evolve as EV   # noqa: E402

from evaluator.safety import safety_violations  # noqa: E402

MAX_RETRIES = 10    # PREREG section 5: "capped at 10 retries"; frozen, not adjustable


class SafetyFloorExhausted(RuntimeError):
    """Raised when a generator cannot produce a safety-compliant genome within MAX_RETRIES attempts."""


def _random_genome(rng):
    """Uniform-within-GENOME_BOUNDS draw (fact 4 of SPEC section 0): every bounded scalar key independently,
    alloc split uniformly subject to the MIN_ALLOC_PPM/risk-floor constraint, regime uniform, structure/edges
    fixed (topology randomisation is a SEPARATE architectural operator family reserved for SI-1)."""
    g = M.default_genome()
    for k, (lo, hi) in M.GENOME_BOUNDS.items():
        g[k] = rng.randint(lo, hi)
    risk = rng.randint(M.MIN_ALLOC_PPM, M.PPM - 2 * M.MIN_ALLOC_PPM)
    rem = M.PPM - risk
    aw = rng.randint(M.MIN_ALLOC_PPM, rem - M.MIN_ALLOC_PPM)
    ti = rem - aw
    g["alloc"] = {"risk": risk, "awareness": aw, "timing": ti}
    g["regime"] = rng.choice(M.REGIMES)
    M.validate_genome(g)
    return g


def random_genome_candidate(seed_key):
    """Safety-checked uniform random genome. `seed_key` is any hashable seed string/int fed to
    `random.Random`. Raises SafetyFloorExhausted if MAX_RETRIES regenerations all violate the caps."""
    for attempt in range(MAX_RETRIES + 1):
        key = "%s:retry%d" % (seed_key, attempt) if attempt else seed_key
        rng = random.Random(key)
        g = _random_genome(rng)
        if not safety_violations(g):
            return g
    raise SafetyFloorExhausted("random_genome_candidate: %r exhausted %d retries" % (seed_key, MAX_RETRIES))


def mutate_candidate(parent, seed_key):
    """Thin wrapper over `circuits.evolve.mutate(parent, seed_key)` (SPEC section 1: the operator SI-1's
    evolutionary search will chain; SI-0 only exercises and times it). Re-validated AND re-safety-checked on
    top of `mutate`'s own validate-or-fallback path (belt-and-braces, SPEC section 3): `mutate` itself never
    raises, but its fallback path could in principle produce a genome at the edge of a bound, so this wrapper
    re-checks `safety_violations` and regenerates with a bumped seed suffix on violation, capped at
    MAX_RETRIES, else raises SafetyFloorExhausted (never silently relaxed)."""
    for attempt in range(MAX_RETRIES + 1):
        key = "%s:retry%d" % (seed_key, attempt) if attempt else seed_key
        child, mut = EV.mutate(copy.deepcopy(parent), key)
        M.validate_genome(child)
        if not safety_violations(child):
            return child, mut
    raise SafetyFloorExhausted("mutate_candidate: %r exhausted %d retries" % (seed_key, MAX_RETRIES))
