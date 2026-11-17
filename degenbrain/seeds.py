"""Seed strategies of the brain, extracted verbatim from degenbrain/brain.py (lines NEW_REGIONS, SEEDS, NEW_COEFF).

Why a separate module: the strategy lab (degenbrain.lab.baselines) needs only these constants. Importing them from `brain` pulled the whole
engine (and, through it, inference and live-trading modules) into an evaluation-only workflow. brain.py is NOT modified; the private test
tests/test_seeds_equal_brain.py asserts that the two copies are identical. Proposal for the engine owner: make brain.py import from here.
"""
NEW_REGIONS = ["flow", "curve", "provenance"]         # born in this order, each only after the previous one
SEEDS = {
    "awareness": [("aw-fresh", {"min_trades": 1, "min_buy_pct": 0, "max_age_blocks": 2000}),
                  ("aw-momentum", {"min_trades": 4, "min_buy_pct": 60, "max_age_blocks": 20000}),
                  ("aw-crowd", {"min_trades": 8, "min_buy_pct": 40, "max_age_blocks": 20000})],
    "timing": [("ti-scalp", {"delay_blocks": 0, "take_profit_bps": 600, "stop_bps": 400, "max_hold_blocks": 200}),
               ("ti-patient", {"delay_blocks": 20, "take_profit_bps": 2000, "stop_bps": 1000, "max_hold_blocks": 1500}),
               ("ti-swing", {"delay_blocks": 5, "take_profit_bps": 5000, "stop_bps": 2500, "max_hold_blocks": 4000})],
    "risk": [("ri-cautious", {"size_pct": 25, "conviction_min": 60}),
             ("ri-balanced", {"size_pct": 50, "conviction_min": 40}),
             ("ri-aggressive", {"size_pct": 100, "conviction_min": 20})],
    "flow": [("fl-open", {"min_unique_traders": 0, "max_whale_bps": 10000, "min_velocity": 0, "max_sniper_bps": 10000}),
             ("fl-crowd", {"min_unique_traders": 3, "max_whale_bps": 8000, "min_velocity": 0, "max_sniper_bps": 10000}),
             ("fl-active", {"min_unique_traders": 0, "max_whale_bps": 10000, "min_velocity": 3, "max_sniper_bps": 9000})],
    "curve": [("cu-open", {"grad_min_bps": 0, "grad_max_bps": 10000, "max_impact_bps": 10000, "max_drawdown_bps": 10000,
                           "min_chg_bps": -10000}),
              ("cu-early", {"grad_min_bps": 0, "grad_max_bps": 7500, "max_impact_bps": 10000, "max_drawdown_bps": 10000,
                            "min_chg_bps": -10000}),
              ("cu-shallow", {"grad_min_bps": 0, "grad_max_bps": 10000, "max_impact_bps": 2000, "max_drawdown_bps": 5000,
                              "min_chg_bps": -10000})],
    "provenance": [("pr-open", {"min_creator_win_bps": 0, "max_prior_launches": 100, "max_creator_self_buy_bps": 10000,
                                "max_first_conc_bps": 10000}),
                   ("pr-clean", {"min_creator_win_bps": 0, "max_prior_launches": 100, "max_creator_self_buy_bps": 3000,
                                 "max_first_conc_bps": 8000}),
                   ("pr-track", {"min_creator_win_bps": 500, "max_prior_launches": 30, "max_creator_self_buy_bps": 10000,
                                 "max_first_conc_bps": 10000})],
}
NEW_COEFF = ((1, 1, 1), (1, 2, 1), (1, 1, 2))      # per new region: index = (c0*ia + c1*it + c2*ir) mod pool
