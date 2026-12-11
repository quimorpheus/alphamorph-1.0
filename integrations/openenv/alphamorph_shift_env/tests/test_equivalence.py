"""Native (published code) versus OpenEnv equivalence.

Native = the published task driven by the published runner: cf2.tasks.generate + cf2.runner.run_episode, and for the
three circuits the SHIFT v1 fixtures (computed by the SHIFT wrapper over the same published files).
OpenEnv = the same policy objects driven through the real OpenEnv client over a WebSocket session.
"""
import copy
import random

import pytest

from alphamorph_shift_env.driver import InProcessEnv, run_episode
from alphamorph_shift_env.policies import CIRCUITS, REFERENCE_POLICIES, make_policy
from alphamorph_shift_env.published import (A, RUN, SCENARIO, canon, load_genomes, public_law_params,
                                            sha256_hex)
from alphamorph_shift_env.report import adaptation_report
from alphamorph_shift_env.scenario import Scenario, change_point

FIXTURE_ID = {"alphamorph_original": "original", "alphamorph_tuned": "tuned", "alphamorph_evolved": "evolved"}
LABEL = {"original": "Original", "tuned": "Tuned", "evolved": "Evolved"}


def native(pid, sc, params=None):
    """Published runner on a fresh copy of the episode; the policy gets the public law unless params is given."""
    ep = sc.generate()
    return RUN.run_episode(make_policy(pid), SCENARIO, copy.deepcopy(ep), params or public_law_params()), ep


def sample_scenarios(n_fixed=24, n_drawn=12, rng_seed=20261211):
    rng = random.Random(rng_seed)
    out = [Scenario(seed=rng.randint(1, 9999), change=rng.randint(16, 32)) for _ in range(n_fixed)]
    out += [Scenario(seed=rng.randint(1, 9999)) for _ in range(n_drawn)]
    return out


# --------------------------------------------------------------------------- SHIFT v1 fixtures (three circuits)
def test_fixture_cases_are_the_nine_shift_validation_cases_plus_one(shift_cases):
    got = sorted((c["seed"], c["change"]) for c in shift_cases)
    assert got == sorted([(s, c) for s in (1, 42, 9999) for c in (16, 24, 32)] + [(2, 24)])


def test_circuits_through_openenv_reproduce_shift_fixtures_and_digest(client, shift_cases):
    """For all 10 SHIFT cases: every action, reward, cumulative value, reason code, total and the SHIFT result digest
    recomputed from runs made through the OpenEnv client equal the SHIFT v1 fixtures."""
    for case in shift_cases:
        sc = Scenario(seed=case["seed"], change=case["change"])
        fx = case["result"]
        pols = []
        for pid in CIRCUITS:
            run = run_episode(client, make_policy(pid), sc, policy_id=pid)
            f = next(p for p in fx["policies"] if p["id"] == FIXTURE_ID[pid])
            rows = run["rounds"]
            actions = "".join("E" if r["decision"] == "enter" else "." for r in rows)
            rewards = [r["raw_reward"] for r in rows]
            cum, acc = [], 0
            for x in rewards:
                acc += x
                cum.append(acc)
            assert actions == f["actions"], (sc, pid)
            assert rewards == f["rewards"], (sc, pid)
            assert cum == f["cumulative"], (sc, pid)
            assert [r["reason"] for r in rows] == f["reasons"], (sc, pid)
            assert run["total_raw"] == f["total"]
            assert sum(1 for r in rows if r["decision"] == "enter") == f["entered"]
            assert [r["outcome_revealed"] for r in rows] == [a == "E" for a in actions]
            gid = FIXTURE_ID[pid]
            pols.append({
                "id": gid, "label": LABEL[gid], "genome": f["genome"],
                "genome_sha256": sha256_hex(canon(load_genomes()[gid]).encode()),
                "actions": actions, "rewards": rewards, "cumulative": cum, "reasons": [r["reason"] for r in rows],
                "total": run["total_raw"], "entered": f["entered"], "abstained": 48 - f["entered"],
                "entered_good": sum(1 for x, a in zip(rewards, actions) if a == "E" and x > 0),
                "entered_bad": sum(1 for x, a in zip(rewards, actions) if a == "E" and x < 0),
                "runner_match": True,
            })
        # rebuild the SHIFT v1 result from OpenEnv runs + evaluator facts and recompute its digest
        rep = adaptation_report(run)
        n = rep["change_after_round"]
        result = {
            "schema": "alphamorph-demo-result/1",
            "recipe": {"demo": "shift", "v": 1, "seed": sc.seed, "change": sc.change},
            "manifest_id": fx["manifest_id"],
            "task": {"family": "cf2", "version": "cf2.0", "scenario": "SHIFT", "episode_key": sc.key,
                     "n_rounds": 48, "pay": 100000, "change_after_round": n, "first_changed_round": n + 1},
            "rounds": [{"round": r["round"], "cluster": "ABCD".index(r["source"]), "phase": r["phase"],
                        "outcome": r["outcome"]} for r in rep["per_round"]],
            "policies": pols,
        }
        assert sha256_hex(canon(result).encode()) == fx["digest"], sc


# --------------------------------------------------------------------------- all reference policies
@pytest.mark.parametrize("pid", list(REFERENCE_POLICIES))
def test_every_reference_policy_matches_published_runner_over_openenv(client, pid):
    for sc in sample_scenarios(n_fixed=12, n_drawn=6):
        nat, ep = native(pid, sc)
        run = run_episode(client, make_policy(pid), sc, policy_id=pid)
        actions = "".join("E" if r["decision"] == "enter" else "." for r in run["rounds"])
        assert (actions, run["total_raw"], sum(r["decision"] == "enter" for r in run["rounds"])) == \
            (nat["actions"], nat["R"], nat["n_enter"]), (pid, sc)
        assert [r["raw_reward"] for r in run["rounds"]] == \
            [rd["label"]["pay"] if a == "E" else 0 for rd, a in zip(ep, actions)]


@pytest.mark.parametrize("pid", list(REFERENCE_POLICIES))
def test_every_reference_policy_matches_published_runner_in_process(pid):
    env = InProcessEnv()
    for sc in sample_scenarios():
        nat, _ = native(pid, sc)
        run = run_episode(env, make_policy(pid), sc, policy_id=pid)
        assert "".join("E" if r["decision"] == "enter" else "." for r in run["rounds"]) == nat["actions"]
        assert run["total_raw"] == nat["R"]


def test_circuits_ignore_episode_params_so_public_law_is_equivalent():
    """The SHIFT wrapper gives the circuits the episode parameters (flip (N, N)); the OpenEnv driver gives every policy
    the public law (16..32). The published EngineAgent ignores params, so both are the same decisions."""
    for sc in sample_scenarios(n_fixed=10, n_drawn=0):
        for gid in ("original", "tuned", "evolved"):
            ep = sc.generate()
            a = RUN.run_episode(A.EngineAgent(load_genomes()[gid]), SCENARIO, copy.deepcopy(ep), sc.params())
            b = RUN.run_episode(A.EngineAgent(load_genomes()[gid]), SCENARIO, copy.deepcopy(ep), public_law_params())
            assert a == b


# --------------------------------------------------------------------------- observations, feedback, reversal
def test_observations_equal_published_generator_field_for_field(client):
    from alphamorph_shift_env import ShiftAction
    for sc in sample_scenarios(n_fixed=6, n_drawn=3):
        ep = sc.generate()
        kw = {"seed": sc.seed} if sc.change is None else {"seed": sc.seed, "change": sc.change}
        res = client.reset(**kw)
        for i, rd in enumerate(ep):
            obs = res.observation.published_obs()
            assert obs == rd["obs"] and canon(obs) == canon(rd["obs"]), (sc, i)
            res = client.step(ShiftAction(decision="enter" if i % 3 else "abstain"))
        assert res.done and res.observation.published_obs() is None


class Recorder:
    """Records the exact call sequence the published interface sees."""

    def __init__(self, inner):
        self.inner, self.log = inner, []

    def reset(self, scenario, params):
        self.log.append(("reset", scenario))
        self.inner.reset(scenario, params)

    def act(self, obs):
        a = self.inner.act(obs)
        self.log.append(("act", canon(obs), a))
        return a

    def feedback(self, obs, reward):
        self.log.append(("feedback", canon(obs), reward))
        self.inner.feedback(obs, reward)


@pytest.mark.parametrize("pid", ["reference_change_detect", "alphamorph_evolved", "memory_no_detect"])
def test_feedback_timing_and_call_sequence_identical(client, pid):
    """observation -> act -> (feedback only after enter, before the next act) -> next observation: the call log of
    the published runner and of the OpenEnv driver are identical; abstentions never call feedback."""
    for sc in sample_scenarios(n_fixed=5, n_drawn=3):
        a = Recorder(make_policy(pid))
        RUN.run_episode(a, SCENARIO, sc.generate(), public_law_params())
        b = Recorder(make_policy(pid))
        run_episode(client, b, sc, policy_id=pid)
        assert a.log == b.log, (pid, sc)
        for i, entry in enumerate(b.log):
            if entry[0] == "feedback":
                assert b.log[i - 1][0] == "act" and b.log[i - 1][2] == "enter" and b.log[i - 1][1] == entry[1]
            if entry[0] == "act" and entry[2] == "abstain":
                assert i + 1 == len(b.log) or b.log[i + 1][0] != "feedback"


def test_reversal_round_matches_native_generator(client):
    for sc in sample_scenarios(n_fixed=8, n_drawn=8):
        run = run_episode(client, make_policy("always_enter"), sc)
        rep = adaptation_report(run)
        n = change_point(sc.generate())
        assert rep["change_after_round"] == n
        if sc.change is not None:
            assert n == sc.change
        assert 16 <= n <= 32
        assert [r["phase"] for r in rep["per_round"]] == ["before"] * n + ["after"] * (48 - n)


def test_same_seed_different_change_same_sources_and_signals():
    """SHIFT's promise: the change point moves only the reversal (same observations and source sequence)."""
    for seed in (1, 42, 777, 9999):
        base = Scenario(seed=seed, change=16).generate()
        for c in range(17, 33):
            ep = Scenario(seed=seed, change=c).generate()
            assert [rd["obs"] for rd in ep] == [rd["obs"] for rd in base]
            assert [rd["label"]["aux"]["cluster"] for rd in ep] == [rd["label"]["aux"]["cluster"] for rd in base]


# --------------------------------------------------------------------------- termination, determinism
def test_termination_after_48_rounds(client):
    from alphamorph_shift_env import ShiftAction
    res = client.reset(seed=5, change=20)
    steps = 0
    while not res.done:
        res = client.step(ShiftAction(decision="abstain"))
        steps += 1
    assert steps == 48
    st = client.state()
    assert st.done and st.rounds_completed == 48 and st.step_count == 48
    with pytest.raises(RuntimeError, match="episode is over"):
        client.step(ShiftAction(decision="enter"))
    assert client.state().step_count == 48


def test_deterministic_reset_and_replay(client, server_url):
    from alphamorph_shift_env import ShiftEnv
    sc = Scenario(seed=314, change=27)
    pid = "alphamorph_evolved"
    r1 = run_episode(client, make_policy(pid), sc, policy_id=pid)
    r2 = run_episode(client, make_policy(pid), sc, policy_id=pid)        # same session, second reset
    with ShiftEnv(base_url=server_url).sync() as other:
        r3 = run_episode(other, make_policy(pid), sc, policy_id=pid)     # new session
    r4 = run_episode(InProcessEnv(), make_policy(pid), sc, policy_id=pid)
    strip = lambda r: {k: v for k, v in r.items() if k != "elapsed_s"}  # noqa: E731
    assert strip(r1) == strip(r2) == strip(r3) == strip(r4)
    d1, d2 = Scenario(seed=314), Scenario(seed=314)
    assert canon(d1.generate()) == canon(d2.generate())


def test_reset_mid_episode_starts_fresh(client):
    from alphamorph_shift_env import ShiftAction
    client.reset(seed=11, change=30)
    for _ in range(17):
        client.step(ShiftAction(decision="enter"))
    res = client.reset(seed=11, change=30)
    assert res.observation.t == 0 and res.observation.feedback is None and res.reward is None
    assert client.state().step_count == 0
    run = run_episode(client, make_policy("always_enter"), Scenario(seed=11, change=30))
    fresh = run_episode(InProcessEnv(), make_policy("always_enter"), Scenario(seed=11, change=30))
    assert run["rounds"] == fresh["rounds"]
