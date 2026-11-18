"""Model Lineage League backend (flag-gated, isolated from the trading engine). See docs/LEAGUE.md.

Importing this package starts nothing and touches no database. Only `league.config` is imported by the server hook
when the flag is off; every other module is imported lazily after the flag has been verified.
"""
NOTICE = ("Experimental research access, not an investment. No returns, no profit sharing. "
          "Past results do not predict future results.")
RULE_VERSION = "elig-v1"
