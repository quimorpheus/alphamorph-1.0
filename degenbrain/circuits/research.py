"""Research-generation configuration: safe defaults and HARD bounds. Pure data, no authority.

A *research generation* is a bounded, deterministic evolution step that does NOT depend on closed shadow trades (the
performance-generation rule needs `gen_trades` closed trades, which a control that abstains on everything never
produces: an evolutionary deadlock). It fires when ALL of these hold, counted since the previous research generation:
  * eligible observations processed          >= research_obs_per_gen
  * valid evaluated opportunities            >= research_min_opps   (the frozen control's priced outcomes: closed
                                                counterfactuals + closed real shadow trades; a population-size-independent
                                                sample, so a bigger population does not speed the trigger up)
  * elapsed evaluation generations           >= research_min_gens   (one evaluation generation = research_eval_block
                                                eligible observations)
Eligible observation = a `trade` observation on a quoted, not graduated token.
Values come from the engine Config attributes of the same name when present, then from DEGEN_RESEARCH_<NAME> env vars
(upper case, without the `research_` prefix), then from DEFAULTS; everything is clamped into BOUNDS."""
import os

HARD_MAX_POP = 6                   # challengers alive at once (c0, the frozen control, is not counted); absolute cap
DEFAULTS = {"research_enabled": 1, "research_obs_per_gen": 300, "research_min_opps": 30, "research_min_gens": 2,
            "research_eval_block": 100, "research_pop": 3, "research_retire_min_opps": 60, "research_max_born": 60}
BOUNDS = {"research_enabled": (0, 1), "research_obs_per_gen": (50, 1_000_000), "research_min_opps": (5, 100_000),
          "research_min_gens": (1, 10_000), "research_eval_block": (10, 100_000), "research_pop": (1, HARD_MAX_POP),
          "research_retire_min_opps": (20, 100_000), "research_max_born": (1, 200)}
DISABLED = dict(DEFAULTS, research_enabled=0)


def normalize(over=None):
    """Defaults + overrides, ints only, clamped into BOUNDS. Unparseable values fall back to the default."""
    out = dict(DEFAULTS)
    for k, v in (over or {}).items():
        if k not in BOUNDS:
            continue
        try:
            v = int(v)
        except (TypeError, ValueError):
            continue
        lo, hi = BOUNDS[k]
        out[k] = max(lo, min(hi, v))
    return out


def from_config(cfg=None, environ=None):
    env = os.environ if environ is None else environ
    over = {}
    for k in DEFAULTS:
        v = getattr(cfg, k, None) if cfg is not None else None
        e = env.get("DEGEN_RESEARCH_" + k[len("research_"):].upper())
        if e is not None:
            v = e
        if v is not None:
            over[k] = v
    return normalize(over)
