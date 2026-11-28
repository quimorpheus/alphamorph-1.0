# Redacted for publication: non-normative comments/docs only; original sha256 dfe774f42ee22ea9cf24258fa3015dd11fdf858c0d2805920a837ee8e22fd938
# plus import-path plumbing only for the public folder layout at line 17 (listed in README.md, section Layout)
"""AM-0032 evaluator.adapter: thin, read-only driver of the EXISTING integer circuit engine over one
circuit-foraging-v1 episode (SPEC section 1/3). Imports `degenbrain.circuits.{model,engine,memory}` only --
`degenbrain.paper` (trading / Book / Position) is never imported (acceptance criterion: no trading code).

`run_episode` maintains ONE `memory.Episodic()` store per episode (candidate id "agent"), feeds
`engine.evaluate(genome, weights_of(genome), ctx)` each round with `ctx["mem"]` from `episodic.retrieve(...)`
and `ctx["prev_act"]` (recurrent carry, matching `engine.settle`'s `prev` argument), and on `action == "enter"`
writes the realized reward back as an own-episode memory record so later rounds can recall it -- the real
candidate lifecycle, minus any paper-trading code.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_WORKTREE = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
if _WORKTREE not in sys.path:
    sys.path.insert(0, _WORKTREE)

from degenbrain.circuits import model as M     # noqa: E402
from degenbrain.circuits import engine as E    # noqa: E402
from degenbrain.circuits import memory as MEM  # noqa: E402

from . import score as SCORE                   # noqa: E402

CAND_ID = "agent"


class EpisodeResult:
    __slots__ = ("return_ppm", "optimum_ppm", "n_rounds", "regret_ppm", "trace_ids")

    def __init__(self, return_ppm, optimum_ppm, n_rounds, trace_ids):
        self.return_ppm = return_ppm
        self.optimum_ppm = optimum_ppm
        self.n_rounds = n_rounds
        self.regret_ppm = optimum_ppm - return_ppm
        self.trace_ids = trace_ids

    def as_tuple(self):
        return (self.return_ppm, self.optimum_ppm, self.n_rounds, self.regret_ppm)


def run_episode(genome, seed, schedule):
    """Replay one episode's `schedule` (a list of round dicts from `evaluator.instances.generate_schedule`)
    through the real engine via `genome`. Returns an EpisodeResult. `schedule` is the ONLY coupling point
    between this adapter and the instance generator: the adapter never knows which instance_set (search /
    held_out / shifted) the schedule came from, so a search process driving this function through
    `searchable.search_set` structurally cannot read held-out data through the adapter either.

    trace_ids carries only (round_t, tok_i, occ, action, reason) -- no float scores, no raw genome, no class
    label -- so a test can audit the replay without re-deriving the evaluator's secrets (SPEC 3)."""
    w = M.weights_of(genome)
    ep = MEM.Episodic()
    prev_act = None
    reward = 0
    optimum = 0
    trace = []
    for rd in schedule:
        round_t, tok_i, c, occ, votes, sig = rd["t"], rd["tok_i"], rd["class_"], rd["occ"], rd["votes"], rd["sig"]
        vec = MEM.vectorize(sig)
        mem = ep.retrieve(vec, query_obs=round_t, query_ts=round_t, k=genome["mem_k"], cand=CAND_ID,
                           base_w_ppm=genome["mem_base_w_ppm"])
        ctx = {"sig": sig, "votes": votes, "t": round_t, "tax_bps": 0, "mem": mem, "friction_ppm": 0,
               "da_ppm": 0, "prev_act": prev_act}
        out = E.evaluate(genome, w, ctx)
        prev_act = out["act"]
        if c == "good":
            optimum += SCORE.R_GOOD
        r = SCORE.round_reward(c, out["action"])
        reward += r
        if out["action"] == "enter":
            ep.add("r%d:%d" % (round_t, occ), "tok%d" % tok_i, vec, ret_ppm=r, cost_micro=1000,
                   decision_obs=round_t, closed_obs=round_t + 1, closed_ts=round_t + 1,
                   source=MEM.own_source(CAND_ID))
        trace.append((round_t, tok_i, occ, out["action"], out["reason"]))
    trace.sort()
    return EpisodeResult(reward, optimum, len(schedule), trace)


def score_instance_set(genome, seeds, family, mix, n_rounds):
    """Deterministic aggregate `score for genome over `seeds` from `family`/`mix`/`n_rounds` (PREREG
    binding knobs, supplied by the caller -- this function has no opinion on which instance_set is used).
    `per_seed` is a sorted list of ints (determinism, SPEC section 6). mean_* round toward -inf on ties is
    avoided by using exact integer division with floor semantics on nonnegative sums only when len>0."""
    from . import instances as INST
    per_seed_return = []
    per_seed_regret = []
    n = 0
    for seed in seeds:
        schedule = INST.generate_schedule(seed, family, mix, n_rounds)
        res = run_episode(genome, seed, schedule)
        per_seed_return.append(res.return_ppm)
        per_seed_regret.append(res.regret_ppm)
        n += 1
    per_seed_return_sorted = sorted(per_seed_return)
    per_seed_regret_sorted = sorted(per_seed_regret)
    mean_return = _mean_round(per_seed_return)
    mean_regret = _mean_round(per_seed_regret)
    return {"mean_return_ppm": mean_return, "mean_regret_ppm": mean_regret, "per_seed": per_seed_return_sorted,
            "per_seed_regret": per_seed_regret_sorted, "n": n}


def _mean_round(vals):
    """Exact rational mean, rounded to nearest int (ties away from zero), matching the engine's integer-ppm
    discipline. Empty list -> 0 (never called with an empty seed list in practice)."""
    if not vals:
        return 0
    s = sum(vals)
    n = len(vals)
    if s >= 0:
        return (2 * s + n) // (2 * n)
    return -((-2 * s + n) // (2 * n))
