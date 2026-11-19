"""Paper simulator versioning (replay-safe). PURE except activate()/CLI, which only append one row to the existing controls log.

PAPER_SIM_VERSION_LEGACY = 1: the frozen legacy maths (paper.curve_buy on net=X*BPS//(BPS+r), micro-truncated sell). Default.
PAPER_SIM_VERSION_LATEST = 2: chain-exact Pons V2 maths (paper.v2_buy / paper.v2_sell).

Selection rule (deterministic): the version for a BUY at observation id `o` is 2 iff a 'papersim_version' control row exists with
epoch E and o > E; otherwise 1. A position keeps the version of its buy for its whole life. There is no other input: no clock, no
env var, no config default. A store WITHOUT the control row is v1 forever, however many trades it holds. The control row is
write-once (first row wins on replay), is NOT a ledger event (v1 ledgers/hashes never change) and is the only thing that can switch
a store to v2.

    python -m degenbrain.papersim_version status   --data DIR
    python -m degenbrain.papersim_version activate --data DIR [--yes]

Activation MUST be done with the server stopped: the epoch is the store's last observation id, a restart replays everything up to
it under v1 (byte-identical) and everything after under v2. A live engine never hot-switches (live fills would then disagree with
the replay's ledger)."""
import argparse
import json
import os
import sys

PAPER_SIM_VERSION_LEGACY = 1
PAPER_SIM_VERSION_LATEST = 2
PAPER_SIM_VERSION = PAPER_SIM_VERSION_LATEST      # newest simulator implemented; NEVER the default for an existing store
ACTION = "papersim_version"
DB_NAME = "degen.db"


def encode_epoch(epoch, version=PAPER_SIM_VERSION_LATEST, note=""):
    return json.dumps({"version": int(version), "epoch": int(epoch), "note": str(note)[:200]}, sort_keys=True,
                      separators=(",", ":"))


def parse_epoch(arg):
    """Control arg -> epoch observation id (int >= 0). Strict: anything malformed raises (fail loud, never guess a version)."""
    d = json.loads(arg) if isinstance(arg, (str, bytes)) else arg
    if (not isinstance(d, dict) or type(d.get("epoch")) is not int or d["epoch"] < 0
            or d.get("version") != PAPER_SIM_VERSION_LATEST):
        raise ValueError("malformed papersim_version control")
    return d["epoch"]


def version_for(epoch, obs_id):
    """Pure: simulator version for a buy at observation id `obs_id` given the epoch (None => legacy)."""
    return (PAPER_SIM_VERSION_LATEST if epoch is not None and type(obs_id) is int and not isinstance(obs_id, bool)
            and obs_id > epoch else PAPER_SIM_VERSION_LEGACY)


def epoch_of(store):
    """The epoch recorded in the controls log (first valid row wins, like the engine), or None."""
    for c in store.controls():
        if c["action"] == ACTION:
            return parse_epoch(c["arg"])
    return None


def activate(store, obs_id=None, note="", allow_mid_stream=False):
    """Write the single control row that switches observations AFTER `obs_id` to v2. Idempotent-refusing: raises if a row exists.
    Default obs_id = the store's last observation id; an epoch before the last observation (history that already has recorded
    ledger/fills under v1) is refused unless allow_mid_stream=True (re-simulation on a COPY of a store)."""
    if epoch_of(store) is not None:
        raise ValueError("papersim_version already activated (epoch %s)" % epoch_of(store))
    last = store.last_obs_id()
    obs_id = last if obs_id is None else int(obs_id)
    if obs_id < 0 or obs_id > last:
        raise ValueError("epoch %d outside the stored observation range 0..%d" % (obs_id, last))
    if obs_id < last and not allow_mid_stream:
        raise ValueError("epoch %d is before the last observation %d: that history is already simulated under v1" % (obs_id, last))
    # Replay consumes controls in id order and stops at the first one whose at_obs is not yet reached, so a row appended with an
    # at_obs SMALLER than an existing control's would be applied late (after that control's observation). Refuse that outright.
    if any(c["at_obs"] > obs_id for c in store.controls()):
        raise ValueError("a control row with at_obs > %d already exists: the epoch row would replay out of order" % obs_id)
    store.add_control(obs_id, ACTION, encode_epoch(obs_id, note=note))
    return obs_id


def state_fields(engine_or_epoch):
    """Fields for /api/state-compatible payloads (Engine.state() embeds them under 'papersim')."""
    e = getattr(engine_or_epoch, "sim_epoch", engine_or_epoch)
    return {"papersim_version_epoch": e, "version_in_force": PAPER_SIM_VERSION_LEGACY if e is None else PAPER_SIM_VERSION_LATEST,
            "versions_available": [PAPER_SIM_VERSION_LEGACY, PAPER_SIM_VERSION_LATEST],
            "rule": "buys at observation id > epoch use v2; earlier observations and their positions stay v1; None => v1"}


def _open(data):
    from .store import Store
    p = os.path.join(data, DB_NAME)
    if not os.path.exists(p):
        raise SystemExit("no %s in %s" % (DB_NAME, data))
    return Store(p)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m degenbrain.papersim_version")
    ap.add_argument("cmd", choices=("status", "activate"))
    ap.add_argument("--data", required=True)
    ap.add_argument("--yes", action="store_true", help="required for activate")
    a = ap.parse_args(argv)
    st = _open(a.data)
    try:
        if a.cmd == "status":
            print(json.dumps(dict(state_fields(epoch_of(st)), last_obs_id=st.last_obs_id()), sort_keys=True))
            return 0
        if not a.yes:
            print("refusing: pass --yes (stop the server first; this is permanent and write-once)")
            return 2
        e = activate(st, note="cli")
        print(json.dumps({"activated": True, "epoch": e}))
        return 0
    except ValueError as ex:
        print("error: %s" % ex)
        return 1
    finally:
        st.close()


if __name__ == "__main__":
    sys.exit(main())
