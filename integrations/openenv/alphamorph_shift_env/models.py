"""Typed OpenEnv contracts for the AlphaMorph SHIFT environment.

Agent-facing contract (unchanged from the published E11 CF2 task):
  * decision information = the published observation ``{"t", "votes", "sig"}`` of the current round, field for field;
  * action = ``"enter"`` (act on the opportunity) or ``"abstain"`` (skip it);
  * reward = the published integer reward of the decision just taken (+100000 / -100000 if entered, 0 if abstained),
    exposed as ``reward = raw / 100000`` (exactly +1.0, -1.0 or 0.0) plus the raw integer in ``feedback.raw_reward``;
  * the realised outcome is revealed only for entered rounds (bandit feedback); an abstention returns 0 and reveals
    nothing about what entering would have paid.
Nothing else is sent to the agent: no source identity, no source quality, no labels, no change point, no seed and no
evaluator data. ``metadata`` is always empty.
"""
from typing import Literal, Optional

from openenv.core.env_server.types import Action, Observation, ResetRequest, State
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr

ENV_NAME = "alphamorph_shift_env"
ENV_VERSION = "0.1.0"
REWARD_SCALE = 100_000     # = cf2.tasks.PAY; reward = raw_reward / REWARD_SCALE


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Vote(_Strict):
    score: StrictInt


class RiskVote(_Strict):
    score: StrictInt
    size_pct: StrictInt
    veto: StrictBool


class Votes(_Strict):
    """The three specialist votes of the published observation (in SHIFT they are uninformative by design)."""
    awareness: Vote
    timing: Vote
    risk: RiskVote


class Signals(_Strict):
    """The published synthetic signal vector ``sig`` (integer basis points / counts; ``creator_tier`` a string)."""
    grad_progress_bps: StrictInt
    buy_flow_short_bps: StrictInt
    price_chg_20_bps: StrictInt
    trades_per_100b: StrictInt
    whale_bps: StrictInt
    sniper_bps: StrictInt
    creator_self_buy_bps: StrictInt
    first_buyers_conc_bps: StrictInt
    impact_small_bps: StrictInt
    age_blocks: StrictInt
    unique_traders: StrictInt
    drawdown_bps: StrictInt
    creator_tier: StrictStr


class Feedback(_Strict):
    """What the agent learns about the decision it just took (published runner semantics)."""
    t: StrictInt = Field(description="Zero-based round of the decision this feedback is about")
    decision: Literal["enter", "abstain"]
    raw_reward: StrictInt = Field(description="Published integer reward: +/-100000 if entered, 0 if abstained")
    outcome_revealed: StrictBool = Field(description="True only for entered rounds; abstentions reveal nothing")


class ShiftAction(Action):
    """One decision for the current round."""
    decision: Literal["enter", "abstain"] = Field(
        ..., description="'enter' = act on the opportunity, 'abstain' = skip it")


class ShiftObservation(Observation):
    """Decision information for the next round plus feedback about the previous decision.

    ``t``, ``votes`` and ``sig`` are the published observation of the round to decide now (None once ``done``).
    ``feedback`` is None after reset and set after every step. ``reward`` is None after reset, otherwise
    ``feedback.raw_reward / 100000``.
    """
    t: Optional[StrictInt] = Field(default=None, description="Zero-based index of the round to decide (0..47)")
    votes: Optional[Votes] = None
    sig: Optional[Signals] = None
    feedback: Optional[Feedback] = None

    def published_obs(self):
        """The observation as the published code represents it: {"t", "votes", "sig"} (plain dicts and ints)."""
        if self.t is None:
            return None
        return {"t": self.t, "votes": self.votes.model_dump(), "sig": self.sig.model_dump()}


class ShiftState(State):
    """Agent-safe episode state. Deliberately excludes the seed, the change point, labels and generator state."""
    env_version: str = ENV_VERSION
    task: str = "cf2.0/SHIFT"
    rounds_total: int = 48
    rounds_completed: int = 0
    done: bool = False
    started: bool = False


class ShiftResetRequest(ResetRequest):
    """Reset parameters (published in /schema). ``seed`` 1..9999 (default 1). ``change`` 16..32 fixes the change point
    (the SHIFT page recipe); omit it to let the published generator draw the change point (16..32)."""
    seed: Optional[int] = Field(default=None, ge=1, le=9999, description="Scenario number 1..9999 (default 1)")
    change: Optional[int] = Field(default=None, ge=16, le=32,
                                  description="Change after round N (16..32); omit for a drawn change point")
