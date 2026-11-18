"""Open Brain Core harness (R2 overlay package, not part of the private source).

The mechanisms themselves live, verbatim, at their original paths: degenbrain/circuits/* (attention, memory,
inhibition, go/no-go, conflict/threat, plasticity, mutation, promotion, lineage), degenbrain/ensemble.py,
degenbrain/evolution.py, degenbrain/selection.py, degenbrain/evidence_rule.py, degenbrain/research_eval.py, ...
This package only supplies what the private trading engine used to supply around them, on SYNTHETIC data:
  feed     seeded synthetic observation worlds (planted / null) and the original SyntheticFeed
  host     Engine-free token state + reserves (the subset of brain.Engine.process the circuits read)
  fixture  the shadow-run driver (private circuits/benchmark.run_fixture with the Engine swapped for the host)
  record   pass-through recorder of circuits.engine.evaluate inputs/outputs (for decision traces)
  trace    human-readable decision traces (ACCEPTED / INHIBITED / REJECTED)
  evidence walk-forward outcomes of every recorded decision + the authentic selection / evidence rules
See docs/BRAIN-CORE.md."""
