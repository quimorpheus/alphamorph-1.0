"""Agent-facing contract: schema, abstention, invalid input, out-of-order use, and leakage of hidden information.

Raw WebSocket frames are captured with the `websockets` library (an OpenEnv dependency) so that the checks see exactly
what any client would receive, not what our typed client chooses to parse.
"""
import asyncio
import json
import urllib.error
import urllib.request

import pytest

from alphamorph_shift_env import ShiftAction, ShiftObservation, ShiftState
from alphamorph_shift_env.scenario import Scenario
from alphamorph_shift_env.server.shift_environment import ShiftEnvironment

OBS_FIELDS = {"done", "reward", "metadata", "t", "votes", "sig", "feedback"}
STATE_FIELDS = {"episode_id", "step_count", "env_version", "task", "rounds_total", "rounds_completed", "done",
                "started"}
FEEDBACK_FIELDS = {"t", "decision", "raw_reward", "outcome_revealed"}
# words/keys that only exist on the evaluator side of the published task
HIDDEN_KEYS = {"label", "cls", "pay", "aux", "cluster", "flipped", "quality", "change", "seed", "key", "flip_at",
               "flip_lo_hi", "params", "episode_key", "outcome", "phase", "source"}
HIDDEN_VALUES = {"good", "bad", "demo-v1", "openenv-v1", "flipped", "before", "after"}


def walk(x, keys, strings):
    if isinstance(x, dict):
        for k, v in x.items():
            keys.add(k)
            walk(v, keys, strings)
    elif isinstance(x, list):
        for v in x:
            walk(v, keys, strings)
    elif isinstance(x, str):
        strings.add(x)


def ws_session(server_url, messages):
    """Send raw messages over one WebSocket session; return the parsed responses."""
    import websockets

    async def go():
        out = []
        async with websockets.connect(server_url.replace("http", "ws") + "/ws", max_size=2 ** 22) as ws:
            for m in messages:
                await ws.send(m if isinstance(m, str) else json.dumps(m))
                out.append(json.loads(await ws.recv()))
        return out
    return asyncio.run(go())


def episode_messages(seed, change, decisions):
    msgs = [{"type": "reset", "data": {"seed": seed, "change": change}}]
    for d in decisions:
        msgs.append({"type": "step", "data": {"decision": d}})
        msgs.append({"type": "state"})
    return msgs


# --------------------------------------------------------------------------- schema and leakage
def test_published_schema_fields(server_url):
    with urllib.request.urlopen(server_url + "/schema") as r:
        schema = json.load(r)
    assert set(schema["observation"]["properties"]) == OBS_FIELDS
    assert set(schema["action"]["properties"]) == {"decision", "metadata"}
    assert schema["action"]["properties"]["decision"]["enum"] == ["enter", "abstain"]
    assert set(schema["state"]["properties"]) == STATE_FIELDS
    assert set(schema["reset"]["properties"]) == {"seed", "episode_id", "change"}


@pytest.mark.parametrize("seed,change", [(1, 16), (42, 24), (9999, 32), (7, None)])
def test_raw_frames_carry_no_hidden_information(server_url, seed, change):
    ep = Scenario(seed=seed, change=change).generate()
    decisions = ["enter" if i % 2 else "abstain" for i in range(48)]
    msgs = episode_messages(seed, change, decisions)
    if change is None:
        msgs[0]["data"].pop("change")
    frames = ws_session(server_url, msgs)
    assert all(f["type"] in ("observation", "state") for f in frames), [f for f in frames if f["type"] == "error"]
    keys, strings = set(), set()
    for f in frames:
        walk(f["data"], keys, strings)
    assert not (keys & HIDDEN_KEYS), keys & HIDDEN_KEYS
    assert not (strings & HIDDEN_VALUES), strings & HIDDEN_VALUES
    for f in frames:
        if f["type"] == "observation":
            assert set(f["data"]["observation"]) == OBS_FIELDS - {"done", "reward"}
            assert f["data"]["observation"]["metadata"] == {} and "metadata" not in f["data"]
            fb = f["data"]["observation"]["feedback"]
            if fb is not None:
                assert set(fb) == FEEDBACK_FIELDS
        else:
            assert set(f["data"]) == STATE_FIELDS
    # the change point value never appears in state, and observations equal the published obs exactly
    obs_frames = [f for f in frames if f["type"] == "observation"]
    for i, f in enumerate(obs_frames[:-1]):
        o = f["data"]["observation"]
        assert {"t": o["t"], "votes": o["votes"], "sig": o["sig"]} == ep[i]["obs"]
    assert obs_frames[-1]["data"]["done"] is True and obs_frames[-1]["data"]["observation"]["t"] is None


def test_abstention_reveals_nothing(server_url):
    """An abstention's response is the same whatever the round's hidden outcome: reward 0, raw 0, not revealed."""
    for seed, change in ((1, 16), (42, 24), (9999, 32)):
        ep = Scenario(seed=seed, change=change).generate()
        frames = ws_session(server_url, episode_messages(seed, change, ["abstain"] * 48))
        steps = [f for f in frames if f["type"] == "observation"][1:]
        good = [i for i, rd in enumerate(ep) if rd["label"]["cls"] == "good"]
        bad = [i for i, rd in enumerate(ep) if rd["label"]["cls"] == "bad"]
        assert good and bad
        for i, f in enumerate(steps):
            assert f["data"]["reward"] == 0.0
            assert f["data"]["observation"]["feedback"] == {"t": i, "decision": "abstain", "raw_reward": 0,
                                                            "outcome_revealed": False}


def test_enter_reveals_published_reward_exactly(server_url):
    ep = Scenario(seed=42, change=24).generate()
    frames = ws_session(server_url, episode_messages(42, 24, ["enter"] * 48))
    steps = [f for f in frames if f["type"] == "observation"][1:]
    for i, f in enumerate(steps):
        pay = ep[i]["label"]["pay"]
        assert f["data"]["observation"]["feedback"] == {"t": i, "decision": "enter", "raw_reward": pay,
                                                        "outcome_revealed": True}
        assert f["data"]["reward"] == pay / 100000 and f["data"]["reward"] in (1.0, -1.0)


def test_state_is_safe_and_progresses(client):
    st = client.state()
    assert set(st.model_dump()) == STATE_FIELDS
    client.reset(seed=3, change=19, episode_id="my-run-1")
    st = client.state()
    assert st.episode_id == "my-run-1" and st.step_count == 0 and st.started and not st.done
    client.step(ShiftAction(decision="enter"))
    assert client.state().step_count == 1


# --------------------------------------------------------------------------- invalid input
@pytest.mark.parametrize("bad", [{"decision": "buy"}, {}, {"decision": 1}, {"decision": "ENTER"},
                                 {"decision": "enter", "size": 2}, {"decision": None}])
def test_invalid_action_rejected_without_altering_episode(server_url, bad):
    ep = Scenario(seed=8, change=22).generate()
    frames = ws_session(server_url, [
        {"type": "reset", "data": {"seed": 8, "change": 22}},
        {"type": "step", "data": {"decision": "enter"}},
        {"type": "step", "data": bad},
        {"type": "state"},
        {"type": "step", "data": {"decision": "enter"}},
    ])
    assert frames[2]["type"] == "error" and frames[2]["data"]["code"] == "VALIDATION_ERROR"
    assert frames[3]["data"]["step_count"] == 1
    assert frames[4]["type"] == "observation"
    assert frames[4]["data"]["observation"]["feedback"]["t"] == 1
    assert frames[4]["data"]["observation"]["feedback"]["raw_reward"] == ep[1]["label"]["pay"]
    assert frames[4]["data"]["observation"]["t"] == 2


@pytest.mark.parametrize("data", [{"seed": 0}, {"seed": 10000}, {"seed": "1"}, {"seed": 1.5}, {"seed": True},
                                  {"seed": 1, "change": 15}, {"seed": 1, "change": 33}, {"seed": 1, "change": "24"},
                                  {"seed": 1, "scenario": "MEM"}, {"seed": 1, "params": {}},
                                  {"seed": 1, "episode_id": 5}])
def test_invalid_reset_rejected_and_previous_episode_kept(server_url, data):
    ep = Scenario(seed=8, change=22).generate()
    frames = ws_session(server_url, [
        {"type": "reset", "data": {"seed": 8, "change": 22}},
        {"type": "step", "data": {"decision": "enter"}},
        {"type": "reset", "data": data},
        {"type": "state"},
        {"type": "step", "data": {"decision": "enter"}},
    ])
    assert frames[2]["type"] == "error", data
    msg = frames[2]["data"]["message"]
    for w in ("good", "bad", "flipped", "cluster", "demo-v1", "Traceback"):
        assert w not in msg
    assert frames[3]["data"]["step_count"] == 1
    assert frames[4]["data"]["observation"]["feedback"]["raw_reward"] == ep[1]["label"]["pay"]


def test_step_before_reset_and_after_end():
    env = ShiftEnvironment()
    with pytest.raises(RuntimeError, match="reset"):
        env.step(ShiftAction(decision="enter"))
    env.reset(seed=1, change=16)
    for _ in range(48):
        o = env.step(ShiftAction(decision="abstain"))
    assert o.done
    with pytest.raises(RuntimeError, match="episode is over"):
        env.step(ShiftAction(decision="abstain"))
    with pytest.raises(ValueError):
        env.step("enter")


def test_ws_errors_are_generic(server_url):
    frames = ws_session(server_url, [{"type": "step", "data": {"decision": "enter"}}, "not json",
                                     {"type": "nope"}])
    assert frames[0]["type"] == "error" and frames[0]["data"]["message"] == "call reset() before step()"
    assert frames[1]["data"]["code"] == "INVALID_JSON"
    assert frames[2]["data"]["code"] == "UNKNOWN_TYPE"


def test_http_endpoints_do_not_leak(server_url):
    """HTTP /reset and /step act on throw-away instances (OpenEnv behaviour); errors are generic."""
    req = urllib.request.Request(server_url + "/reset", data=json.dumps({"seed": 4, "change": 20}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    keys, strings = set(), set()
    walk(body, keys, strings)
    assert not (keys & HIDDEN_KEYS) and not (strings & HIDDEN_VALUES)
    req = urllib.request.Request(server_url + "/step", data=json.dumps({"action": {"decision": "enter"}}).encode(),
                                 headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    text = e.value.read().decode()
    assert e.value.code == 500 and "Traceback" not in text and "label" not in text
    with urllib.request.urlopen(server_url + "/state") as r:
        assert set(json.load(r)) == STATE_FIELDS


def test_typed_models_reject_extra_fields():
    with pytest.raises(Exception):
        ShiftObservation.model_validate({"t": 0, "label": {"cls": "good"}})
    with pytest.raises(Exception):
        ShiftAction(decision="enter", label="good")
    assert set(ShiftState().model_dump()) == STATE_FIELDS
