"""Engine configuration for the exported degenbrain/brain.py (R3 overlay file; not part of the private source).

brain.Engine reads only these configuration attributes: min_trades, t2_crit, gen_trades, gen_seconds, seed and
unlock_<region>_gen / unlock_<region>_trades (region birth rule); the circuit hook additionally reads seed and
gen_trades, and circuits.research.from_config reads optional research_* attributes (absent here => research defaults /
DEGEN_RESEARCH_* environment). The private configuration class also holds network endpoints, provider, chain and
server settings; it is not published. The defaults below are the private class's default values of exactly these
tournament parameters (no endpoint, credential, address or operational limit).

The acceptance check (experiments/E7_interventions/acceptance_private_vs_public_engine.json) runs the private Engine with
the private configuration class and the public Engine with EngineConfig, both constructed with the same overrides.
"""
from dataclasses import dataclass


@dataclass
class EngineConfig:
    seed: int = 1337
    gen_trades: int = 40
    gen_seconds: int = 600
    min_trades: int = 20
    t2_crit: float = 2.7
    unlock_flow_gen: int = 6
    unlock_flow_trades: int = 150
    unlock_curve_gen: int = 12
    unlock_curve_trades: int = 300
    unlock_provenance_gen: int = 20
    unlock_provenance_trades: int = 500


# The faster tournament used by the acceptance check and E7 (short generations, early region births).
FAST = {"gen_trades": 5, "gen_seconds": 60, "min_trades": 3, "unlock_flow_gen": 2, "unlock_flow_trades": 20,
        "unlock_curve_gen": 4, "unlock_curve_trades": 40, "unlock_provenance_gen": 6, "unlock_provenance_trades": 60}
