"""Strategy lab (L3, offline/shadow only, no authority over live execution).

Modules:
  genome    strict, bounded, JSON-serialisable strategy genome (entry, exit, size, regime) + hashing
  validity  pluggable observation validity filter (minimal internal filter until degenbrain/quality.py lands)
  data      read-only loading of the observation stream (sqlite mode=ro) into compact tuples
  features  point-in-time feature store per eligible opportunity (as_of obs id, leakage guard)
  costs     CostModel interface (gas per fill, latency distribution in seconds)
  evaluate  replay evaluator: no-trade counterfactuals, latency-shifted entries, paper-v2 exits, result hash
  stats     token-clustered CIs, paired differences, Holm, half-split, concentration, MDE / power
  folds     chronological walk-forward folds with purge/embargo; TEST refusal + frozen manifest
  baselines B0..B3 frozen baselines and the exit-policy grid
  evolve    population search (mutation, crossover, immigrants, speciation by horizon), LCB selection
  synth     synthetic worlds (planted edge / all-losing) for self-validation

Everything here is a pure function of its inputs; nothing writes to the engine DB, nothing touches live code.
"""
LAB_VERSION = "lab.v1"
