"""ACRA-2 economic-information adequacy: information ablations of the law-aware REFERENCE (never arms).

Pre-declared in research/design/ACRA-2/PILOT-DECLARATION.md section 3. The reference (reference.py) is NOT modified:
each ablation is a subclass that removes exactly one kind of economic information from the reference's planning.
Real affordability is still enforced by the gateway for every ablation (it can be refused like any policy).

  RefPriceBlind   (reference.py)  plans with BASE prices instead of the current quotes
  RefBudgetBlind                  shadow price lambda = 0: ignores remaining budget / future demand when pacing
  RefAvailBlind                   never learns outages: keeps planning with pathways that failed (pays fail fees)
  RefEconBlind                    all three

Reward note (environment fact, env._play): R counts task payoffs only; spend is not subtracted and unspent budget
is worth 0 (HARD episode end / CARRY block end). Economic information can therefore change the optimal decision
ONLY through scarcity (the budget binds) or availability (failed attempts cost fees and evaluations).
"""
from . import reference as REF


class _NoLearn(set):
    """A set that never records anything (the availability-blind reference's outage memory)."""

    def add(self, x):
        return None


class RefBudgetBlind(REF.Reference):
    name = "ref_budget_blind"

    def _lambda(self, gw, t, avail):
        return 0.0


class RefAvailBlind(REF.Reference):
    name = "ref_avail_blind"

    def reset(self, scenario, gw):
        super().reset(scenario, gw)
        self.down = _NoLearn()


class RefEconBlind(RefAvailBlind):
    name = "ref_econ_blind"
    price_aware = False

    def _lambda(self, gw, t, avail):
        return 0.0


ABLATIONS = {"PRICE": REF.RefPriceBlind, "BUDGET": RefBudgetBlind, "AVAIL": RefAvailBlind, "ECON": RefEconBlind}
