"""Session isolation, the evaluator report, published-code pins and the shipped examples."""
import copy
import json
import os
import shutil
import subprocess
import sys
import threading

import pytest

from alphamorph_shift_env import ShiftEnv
from alphamorph_shift_env.driver import InProcessEnv, run_episode
from alphamorph_shift_env.policies import make_policy
from alphamorph_shift_env.published import (PINNED_SHA256, ROOT, SOURCE, load_genomes, verify_loaded_modules,
                                            verify_vendored_files)
from alphamorph_shift_env.report import RunMismatch, adaptation_report
from alphamorph_shift_env.scenario import Scenario, ScenarioError

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
PARENT = os.path.dirname(PKG)
strip = lambda r: {k: v for k, v in r.items() if k != "elapsed_s"}  # noqa: E731


# --------------------------------------------------------------------------- sessions
def test_concurrent_sessions_are_isolated(server_url):
    jobs = [(Scenario(seed=s, change=c), pid) for s, c, pid in
            ((1, 16, "alphamorph_evolved"), (1, 32, "alphamorph_evolved"), (42, 24, "reference_change_detect"),
             (9999, 20, "memory_no_detect"), (5, None, "alphamorph_original"), (6, None, "always_enter"))]
    out, errors = {}, []

    def work(i, sc, pid):
        try:
            with ShiftEnv(base_url=server_url).sync() as c:
                out[i] = [run_episode(c, make_policy(pid), sc, policy_id=pid) for _ in range(2)]
        except Exception as e:   # pragma: no cover
            errors.append(repr(e))
    threads = [threading.Thread(target=work, args=(i, sc, pid)) for i, (sc, pid) in enumerate(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert not errors, errors
    for i, (sc, pid) in enumerate(jobs):
        solo = run_episode(InProcessEnv(), make_policy(pid), sc, policy_id=pid)
        assert strip(out[i][0]) == strip(solo) == strip(out[i][1]), (sc, pid)


def test_two_clients_interleaved_steps(server_url):
    from alphamorph_shift_env import ShiftAction
    with ShiftEnv(base_url=server_url).sync() as a, ShiftEnv(base_url=server_url).sync() as b:
        ra, rb = a.reset(seed=1, change=16), b.reset(seed=2, change=30)
        ea, eb = Scenario(seed=1, change=16).generate(), Scenario(seed=2, change=30).generate()
        for i in range(48):
            assert ra.observation.published_obs() == ea[i]["obs"]
            assert rb.observation.published_obs() == eb[i]["obs"]
            ra = a.step(ShiftAction(decision="enter"))
            rb = b.step(ShiftAction(decision="abstain"))
            assert ra.observation.feedback.raw_reward == ea[i]["label"]["pay"]
            assert rb.observation.feedback.raw_reward == 0
        assert a.state().step_count == 48 and b.state().step_count == 48


# --------------------------------------------------------------------------- report
def test_report_metrics_match_independent_recomputation(shift_cases):
    for case in shift_cases:
        sc = Scenario(seed=case["seed"], change=case["change"])
        run = run_episode(InProcessEnv(), make_policy("alphamorph_tuned"), sc, policy_id="alphamorph_tuned")
        rep = adaptation_report(run)
        fx = case["result"]
        f = next(p for p in fx["policies"] if p["id"] == "tuned")
        n = case["change"]
        assert rep["change_after_round"] == n and rep["first_changed_round"] == n + 1
        assert rep["totals"]["total_raw"] == f["total"] and rep["totals"]["entered"] == f["entered"]
        assert rep["totals"]["positive"] == f["entered_good"] and rep["totals"]["negative"] == f["entered_bad"]
        assert rep["before_change"]["reward_raw"] == sum(f["rewards"][:n])
        assert rep["after_change"]["reward_raw"] == sum(f["rewards"][n:])
        assert rep["before_change"]["rounds"] == n and rep["after_change"]["rounds"] == 48 - n
        assert rep["after_change"]["points_per_round"] == sum(f["rewards"][n:]) / 100000 / (48 - n)
        assert [r["outcome"] for r in rep["per_round"]] == [r["outcome"] for r in fx["rounds"]]
        assert [r["phase"] for r in rep["per_round"]] == [r["phase"] for r in fx["rounds"]]
        assert rep["shift_page_url"] == "https://lab.alphamorph.si/shift/?v=1&seed=%d&change=%d" % (sc.seed, n)
        json.dumps(rep)


@pytest.mark.parametrize("field,value", [("raw_reward", 100000), ("outcome_revealed", None),
                                         ("obs_sha256", "0" * 64), ("t", 99)])
def test_report_rejects_tampered_runs(field, value):
    run = run_episode(InProcessEnv(), make_policy("memory_no_detect"), Scenario(seed=9, change=21))
    bad = copy.deepcopy(run)
    row = next(r for r in bad["rounds"] if r["decision"] == "abstain")
    row[field] = (not row[field]) if value is None else value
    with pytest.raises(RunMismatch):
        adaptation_report(bad)
    short = copy.deepcopy(run)
    short["rounds"].pop()
    with pytest.raises(RunMismatch):
        adaptation_report(short)


def test_scenario_validation():
    for bad in ({"seed": 0}, {"seed": 10000}, {"seed": True}, {"seed": 1, "change": 15}, {"seed": 1, "change": 33}):
        with pytest.raises(ScenarioError):
            Scenario(**bad)
    assert Scenario(seed=1, change=24).key == "demo-v1:1" and Scenario(seed=1).key == "openenv-v1:1"


# --------------------------------------------------------------------------- published pins
def test_vendored_files_match_pins_and_loaded_modules():
    assert verify_vendored_files() == PINNED_SHA256
    verify_loaded_modules()
    assert set(load_genomes()) == {"original", "tuned", "evolved"}
    assert SOURCE["commit"] == "dcc9587bb7826d8ce5b511b4cfb67380a6705469" and SOURCE["tag"] == "r12"


def _repo_root():
    p = PKG
    for _ in range(4):
        p = os.path.dirname(p)
        if os.path.isdir(os.path.join(p, ".git")) and os.path.isdir(os.path.join(p, "experiments")):
            return p
    return None


def test_vendored_files_equal_public_repository_commit():
    root = _repo_root()
    if root is None or shutil.which("git") is None:
        pytest.skip("not inside a git checkout of the AlphaMorph public repository")
    if subprocess.run(["git", "-C", root, "cat-file", "-e", SOURCE["commit"]], capture_output=True).returncode:
        pytest.skip("pinned commit not present in this checkout")
    for rel in PINNED_SHA256:
        blob = subprocess.run(["git", "-C", root, "show", "%s:%s" % (SOURCE["commit"], rel)], capture_output=True,
                              check=True).stdout
        with open(os.path.join(ROOT, rel), "rb") as f:
            assert f.read() == blob, rel


def test_tampered_published_file_fails_closed(tmp_path):
    """Mutation control: change one character of the published generator in a copy; import must refuse."""
    dst = tmp_path / "alphamorph_shift_env"
    shutil.copytree(PKG, dst, ignore=shutil.ignore_patterns("__pycache__", "tests", ".venv"))
    p = dst / "_published" / "experiments" / "E11_architectural_self_improvement" / "cf2" / "tasks.py"
    src = p.read_text()
    p.write_text(src.replace('"p_good": 0.6, "flip_lo_hi"', '"p_good": 0.7, "flip_lo_hi"', 1))
    r = subprocess.run([sys.executable, "-c", "import alphamorph_shift_env.published"], cwd=str(tmp_path),
                       capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(tmp_path)})
    assert r.returncode != 0 and "differs from the pinned r12 bytes" in r.stderr


# --------------------------------------------------------------------------- examples and CLI
def _run(args, server_url, cwd):
    env = {**os.environ, "PYTHONPATH": PARENT + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "SHIFT_BASE_URL": server_url}
    return subprocess.run([sys.executable] + args, cwd=cwd, env=env, capture_output=True, text=True, timeout=600)


def test_quickstart_example_runs_against_server(server_url, tmp_path):
    r = _run([os.path.join(PKG, "examples", "quickstart.py"), "--out", str(tmp_path / "q.json")], server_url,
             str(tmp_path))
    assert r.returncode == 0, r.stderr
    rep = json.load(open(tmp_path / "q.json"))
    assert rep["schema"] == "alphamorph-shift-adaptation-report/1" and rep["totals"]["rounds"] == 48


def test_custom_policy_example_runs_against_server(server_url, tmp_path):
    r = _run([os.path.join(PKG, "examples", "custom_policy.py"), "--out-dir", str(tmp_path)], server_url,
             str(tmp_path))
    assert r.returncode == 0, r.stderr
    res = json.load(open(tmp_path / "comparison.json"))
    ids = {row["policy_id"] for row in res["summary"]}
    assert "recency_example" in ids and "reference_change_detect" in ids and "alphamorph_evolved" in ids
    assert (tmp_path / "comparison.md").exists()
    assert all(rep["verification"]["run_matches_published_task"] for rep in res["reports"])


def test_compare_cli_with_custom_policy_file(server_url, tmp_path):
    r = _run(["-m", "alphamorph_shift_env.compare", "--base-url", server_url, "--seeds", "1-3", "--drawn",
              "--reference", "always_enter,memory_no_detect",
              "--policy", os.path.join(PKG, "examples", "custom_policy.py") + ":RecencyPolicy",
              "--out", str(tmp_path / "c.json")], server_url, str(tmp_path))
    assert r.returncode == 0, r.stderr
    res = json.load(open(tmp_path / "c.json"))
    assert len(res["reports"]) == 9 and {s["policy_id"] for s in res["summary"]} == {
        "always_enter", "memory_no_detect", "custom:RecencyPolicy"}


# --------------------------------------------------------------------------- provenance and panels
def test_provenance_file_agrees_with_code_and_files():
    from alphamorph_shift_env.models import ENV_VERSION
    from alphamorph_shift_env.published import GENOME_SHA256
    from conftest import FIXTURES
    prov = json.load(open(os.path.join(PKG, "PROVENANCE.json")))
    assert prov["package"]["version"] == ENV_VERSION
    assert prov["published_task"]["files"] == PINNED_SHA256 and prov["published_task"]["commit"] == SOURCE["commit"]
    assert {k: v["sha256"] for k, v in prov["reference_circuit_genomes_sha256"].items()} == GENOME_SHA256
    assert {os.path.basename(k): v["sha256"] for k, v in prov["test_fixtures"].items()} == FIXTURES
    pyproject = open(os.path.join(PKG, "pyproject.toml")).read()
    assert '"%s"' % prov["openenv"]["requirement"] in pyproject and 'version = "%s"' % ENV_VERSION in pyproject
    assert prov["openenv"]["docker_base_image"] in open(os.path.join(PKG, "server", "Dockerfile")).read()


def test_comparison_panels_are_identified():
    from alphamorph_shift_env.compare import compare, scenarios_from_args, to_markdown
    nine = scenarios_from_args([1, 42, 9999], [16, 24, 32], False)
    pol = {"always_enter": lambda: make_policy("always_enter")}
    a = compare(InProcessEnv, pol, nine)
    assert a["panel"]["id"] == "shift-page-9" and a["panel"]["n_scenarios"] == 9
    b = compare(InProcessEnv, pol, scenarios_from_args(list(range(101, 107)), [], True))
    assert b["panel"]["id"].startswith("panel-") and b["panel"]["n_scenarios"] == 6
    assert "panel `shift-page-9`" in to_markdown(a) and b["panel"]["id"] in to_markdown(b)
