"""Compare policies on the same SHIFT scenarios and export adaptation reports.

    # server running (uv run --project . server), reference policies on the 9 SHIFT fixture scenarios:
    python -m alphamorph_shift_env.compare --base-url http://127.0.0.1:8000 --out results.json --markdown results.md

    # add your own policy (a class or zero-argument factory with reset/act/feedback):
    python -m alphamorph_shift_env.compare --policy examples/custom_policy.py:RecencyPolicy --seeds 1-20 --drawn

    # no server (in-process, same code path minus the network):
    python -m alphamorph_shift_env.compare --in-process --seeds 1-50 --drawn

The summary reports means over the chosen scenarios. It is descriptive: no ranking, no significance test, and public
scenarios are not a held-out evaluation (see report.LIMITATIONS).
"""
import argparse
import importlib
import importlib.util
import json
import os
import sys

from .driver import InProcessEnv, run_episode
from .models import ENV_VERSION
from .policies import ORIGIN, REFERENCE_POLICIES, make_policy
from .published import SOURCE, canon, sha256_hex
from .report import LIMITATIONS, adaptation_report
from .scenario import Scenario

COMPARISON_SCHEMA = "alphamorph-shift-comparison/1"
FIXTURE_SEEDS = (1, 42, 9999)
FIXTURE_CHANGES = (16, 24, 32)


def parse_ints(text):
    out = []
    for part in text.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def load_factory(spec):
    """'package.module:Name' or 'path/to/file.py:Name' -> zero-argument factory."""
    target, _, attr = spec.rpartition(":")
    if not target or not attr:
        raise SystemExit("--policy must look like module:Name or path/file.py:Name")
    if target.endswith(".py") or os.sep in target:
        name = "shift_custom_%d" % abs(hash(os.path.abspath(target)))
        mod_spec = importlib.util.spec_from_file_location(name, target)
        if mod_spec is None or mod_spec.loader is None:
            raise SystemExit("cannot load %s" % target)
        mod = importlib.util.module_from_spec(mod_spec)
        sys.modules[name] = mod
        mod_spec.loader.exec_module(mod)
    else:
        mod = importlib.import_module(target)
    return getattr(mod, attr)


def scenarios_from_args(seeds, changes, drawn):
    if drawn:
        return [Scenario(seed=s) for s in seeds]
    return [Scenario(seed=s, change=c) for s in seeds for c in changes]


KNOWN_PANELS = {   # named panels; any other scenario set is identified by its hash
    tuple("shift-v1:fixed:seed=%d:change=%d" % (s, c) for s in FIXTURE_SEEDS for c in FIXTURE_CHANGES):
        "shift-page-9",
}


def panel_of(scenarios):
    """Identity of a scenario panel. Means are comparable only between results with the same panel id."""
    ids = [s.scenario_id for s in scenarios]
    name = KNOWN_PANELS.get(tuple(ids))
    digest = sha256_hex(canon(sorted(ids)).encode())[:12]
    return {"id": name or ("panel-%s" % digest), "sha256_12": digest, "n_scenarios": len(ids), "scenarios": ids}


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def summarise(reports):
    by = {}
    for r in reports:
        by.setdefault(r["policy_id"], []).append(r)
    rows = []
    for pid, rs in by.items():
        rows.append({
            "policy_id": pid,
            "scenarios": len(rs),
            "mean_total_points": _mean([r["totals"]["total_points"] for r in rs]),
            "mean_points_per_round_before": _mean([r["before_change"]["points_per_round"] for r in rs]),
            "mean_points_per_round_after": _mean([r["after_change"]["points_per_round"] for r in rs]),
            "entered_share": sum(r["totals"]["entered"] for r in rs) / sum(r["totals"]["rounds"] for r in rs),
            "negative_after_change": sum(r["after_change"]["negative"] for r in rs),
        })
    return rows


def compare(make_env, policies, scenarios):
    """policies: {policy_id: zero-arg factory}. One environment session per policy; a fresh policy per scenario."""
    reports = []
    for pid, factory in policies.items():
        env = make_env()
        try:
            for sc in scenarios:
                run = run_episode(env, factory(), sc, policy_id=pid)
                reports.append(adaptation_report(run))
        finally:
            env.close()
    return {
        "schema": COMPARISON_SCHEMA,
        "env_version": ENV_VERSION,
        "published_source": dict(SOURCE),
        "scenarios": [s.scenario_id for s in scenarios],
        "panel": panel_of(scenarios),
        "policies": {pid: ORIGIN.get(pid, "custom") for pid in policies},
        "summary": summarise(reports),
        "reports": reports,
        "limitations": list(LIMITATIONS),
    }


def to_markdown(result):
    def f(x, nd=3):
        return "-" if x is None else ("%.*f" % (nd, x))
    pn = result["panel"]
    lines = ["# SHIFT comparison: panel `%s` (%d scenarios)" % (pn["id"], pn["n_scenarios"]), "",
             "Every policy below ran on the same %d scenarios. Compare these means only with results that have the "
             "same panel id." % pn["n_scenarios"], "",
             "| policy | scenarios | mean total points | points/round before change | points/round after change "
             "| entered share | negative outcomes after change |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in result["summary"]:
        lines.append("| %s | %d | %s | %s | %s | %s | %d |" % (
            r["policy_id"], r["scenarios"], f(r["mean_total_points"], 2), f(r["mean_points_per_round_before"]),
            f(r["mean_points_per_round_after"]), f(r["entered_share"], 2), r["negative_after_change"]))
    lines += ["", "Descriptive means over public synthetic scenarios; not a ranking, not a significance test, not a "
              "held-out evaluation.", ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--base-url", default="http://127.0.0.1:8000", help="running SHIFT OpenEnv server")
    g.add_argument("--in-process", action="store_true", help="run without a server")
    ap.add_argument("--seeds", default=",".join(map(str, FIXTURE_SEEDS)), help="e.g. 1,42,9999 or 1-50")
    ap.add_argument("--changes", default=",".join(map(str, FIXTURE_CHANGES)), help="change points 16..32")
    ap.add_argument("--drawn", action="store_true", help="let the generator draw the change point (hidden)")
    ap.add_argument("--reference", default=",".join(REFERENCE_POLICIES),
                    help="reference policies to include (comma list; empty for none)")
    ap.add_argument("--policy", action="append", default=[], help="custom policy module:Name or file.py:Name")
    ap.add_argument("--out", help="write the full JSON result here")
    ap.add_argument("--markdown", help="write the summary table here")
    a = ap.parse_args(argv)

    scenarios = scenarios_from_args(parse_ints(a.seeds), parse_ints(a.changes), a.drawn)
    policies = {}
    for pid in [p for p in a.reference.split(",") if p]:
        policies[pid] = (lambda pid=pid: make_policy(pid))
    for spec in a.policy:
        policies["custom:" + spec.rpartition(":")[2]] = load_factory(spec)

    if a.in_process:
        make_env = InProcessEnv
    else:
        from .client import ShiftEnv

        def make_env():
            c = ShiftEnv(base_url=a.base_url).sync()
            c.connect()
            return c
    result = compare(make_env, policies, scenarios)
    md = to_markdown(result)
    if a.out:
        with open(a.out, "w") as fh:
            json.dump(result, fh, indent=1, sort_keys=True)
    if a.markdown:
        with open(a.markdown, "w") as fh:
            fh.write(md)
    print(md)


if __name__ == "__main__":
    main()
