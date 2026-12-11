"""Evaluator: turn an agent-side run record into a structured adaptation report.

The evaluator is the experiment controller's tool, never the agent's. It regenerates the episode from the public
scenario recipe with the published generator, checks the run against it (same observations, published reward rule,
outcome revealed exactly for entered rounds, 48 rounds) and only then adds evaluator facts: the change point, each
round's phase and source, and the outcome of rounds the agent skipped.

Metric definitions (also in the report under "definitions"):
  total_raw / total_points   sum of rewards over the 48 rounds (raw integers; points = raw / 100000)
  before / after             rounds 1..N (before the change) and N+1..48 (after it), N = change point
  reward_raw / points        sum of rewards inside the phase
  points_per_round           phase points / number of rounds in the phase (compare THIS across different change
                             points: the phases have different lengths, so phase totals are not comparable)
  entered / abstained        decisions in the phase; positive / negative = entered rounds with +1 / -1
  first_entered_negative_after_change   round of the first -1 outcome after the change (None if none): a descriptive
                             event, not an adaptation-speed score
None of these is an adaptation-speed metric, a significance test or evidence of general capability: one scenario is
one synthetic episode.
"""
from .models import ENV_VERSION, REWARD_SCALE
from .published import SOURCE, TASK_VERSION, SCENARIO, canon, sha256_hex
from .scenario import Scenario, change_point

REPORT_SCHEMA = "alphamorph-shift-adaptation-report/1"
SOURCE_LETTERS = "ABCD"

DEFINITIONS = {
    "change_after_round": "N: rounds 1..N use the starting source qualities, rounds N+1..48 are reversed",
    "total_points": "sum of rewards over all 48 rounds; points = raw reward / 100000 (each round +1, -1 or 0)",
    "phase.points": "sum of rewards inside the phase (before = rounds 1..N, after = rounds N+1..48)",
    "phase.points_per_round": "phase points divided by the number of rounds in the phase; use this, not phase "
                              "totals, when comparing scenarios with different change points",
    "phase.positive/negative": "entered rounds with +1 / -1 outcome",
    "first_entered_negative_after_change": "first round after the change whose entered outcome was -1 (or None); "
                                          "descriptive only, not an adaptation-speed measure",
}

LIMITATIONS = (
    "Synthetic task: four recurring sources, one reversal, 48 rounds. Results say nothing about real-world data, "
    "general intelligence or broad robustness.",
    "Public seeds and public generator code: anyone can regenerate every episode. This environment supports "
    "development and reproduction; it is not a protected held-out evaluation.",
    "One scenario is one episode; differences between policies on a few scenarios are not evidence that one policy "
    "is better.",
    "Total reward is not an adaptation-speed metric.",
)


class RunMismatch(AssertionError):
    pass


def _phase(rows):
    n = len(rows)
    raw = sum(r["raw_reward"] for r in rows)
    ent = [r for r in rows if r["decision"] == "enter"]
    return {
        "rounds": n,
        "reward_raw": raw,
        "points": raw / REWARD_SCALE,
        "points_per_round": (raw / REWARD_SCALE / n) if n else None,
        "entered": len(ent),
        "abstained": n - len(ent),
        "positive": sum(1 for r in ent if r["raw_reward"] > 0),
        "negative": sum(1 for r in ent if r["raw_reward"] < 0),
    }


def verify_run(run, episode):
    """Raise RunMismatch unless the run is exactly what the published task produces for these decisions."""
    rows = run["rounds"]
    if len(rows) != len(episode):
        raise RunMismatch("run has %d rounds, episode has %d" % (len(rows), len(episode)))
    for i, (row, rd) in enumerate(zip(rows, episode)):
        if row["t"] != i or rd["obs"]["t"] != i:
            raise RunMismatch("round index mismatch at %d" % i)
        if row["obs_sha256"] != sha256_hex(canon(rd["obs"]).encode()):
            raise RunMismatch("observation at t=%d differs from the published generator" % i)
        want = rd["label"]["pay"] if row["decision"] == "enter" else 0
        if row["raw_reward"] != want:
            raise RunMismatch("reward at t=%d differs from the published reward rule" % i)
        if row["outcome_revealed"] != (row["decision"] == "enter"):
            raise RunMismatch("feedback at t=%d revealed for a skipped round or missing for an entered one" % i)
        if row.get("reward") is not None and row["reward"] != row["raw_reward"] / REWARD_SCALE:
            raise RunMismatch("normalised reward at t=%d does not equal raw / 100000" % i)
    if sum(r["raw_reward"] for r in rows) != run["total_raw"]:
        raise RunMismatch("total does not equal the sum of round rewards")


def adaptation_report(run):
    sc = Scenario(seed=run["scenario"]["seed"], change=run["scenario"].get("change"))
    episode = sc.generate()
    verify_run(run, episode)
    n = change_point(episode)
    rows = run["rounds"]
    per_round = []
    for row, rd in zip(rows, episode):
        per_round.append({
            "round": row["t"] + 1, "t": row["t"], "decision": row["decision"], "raw_reward": row["raw_reward"],
            "outcome_revealed": row["outcome_revealed"],
            # evaluator-only facts, available after the episode:
            "phase": "after" if rd["label"]["aux"]["flipped"] else "before",
            "source": SOURCE_LETTERS[rd["label"]["aux"]["cluster"]],
            "outcome": rd["label"]["cls"],
            **({"reason": row["reason"]} if "reason" in row else {}),
        })
    before, after = _phase(rows[:n]), _phase(rows[n:])
    first_neg = next((r["t"] + 1 for r in rows[n:] if r["decision"] == "enter" and r["raw_reward"] < 0), None)
    ent = [r for r in rows if r["decision"] == "enter"]
    total = run["total_raw"]
    repro = "python -m alphamorph_shift_env.compare --seeds %d %s" % (
        sc.seed, ("--changes %d" % sc.change) if sc.change is not None else "--drawn")
    return {
        "schema": REPORT_SCHEMA,
        "env_version": ENV_VERSION,
        "task": "%s/%s" % (TASK_VERSION, SCENARIO),
        "published_source": dict(SOURCE),
        "policy_id": run["policy_id"],
        "scenario": sc.to_dict(),
        "scenario_id": sc.scenario_id,
        "scenario_mode": sc.mode,
        "episode_key": sc.key,
        "shift_page_url": sc.shift_page_url,
        "change_after_round": n,
        "first_changed_round": n + 1,
        "totals": {
            "rounds": len(rows), "total_raw": total, "total_points": total / REWARD_SCALE,
            "entered": len(ent), "abstained": len(rows) - len(ent),
            "positive": sum(1 for r in ent if r["raw_reward"] > 0),
            "negative": sum(1 for r in ent if r["raw_reward"] < 0),
        },
        "before_change": before,
        "after_change": after,
        "first_entered_negative_after_change": first_neg,
        "per_round": per_round,
        "verification": {"run_matches_published_task": True,
                         "checks": ["48 rounds", "observations == published generator (sha256 per round)",
                                    "rewards == published reward rule", "outcome revealed only for entered rounds",
                                    "reward == raw / 100000", "total == sum of rounds"]},
        "definitions": DEFINITIONS,
        "limitations": list(LIMITATIONS),
        "reproduce": repro,
    }
