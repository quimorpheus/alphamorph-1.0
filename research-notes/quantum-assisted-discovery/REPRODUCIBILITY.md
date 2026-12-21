# Reproducibility

## What can be checked from this package

```sh
python3 -B verify_results.py     # NumPy only; about one second; ends with "ALL CHECKS PASSED"
python3 -B figures.py --check    # rebuilds figures/*.svg and figures/replay.json in memory and compares them
sha256sum -c SHA256SUMS          # on macOS: shasum -a 256 -c SHA256SUMS
```

**`verify_results.py` re-derives:**
- **Q-WARM1:**
  - every arm mean;
  - the five registered differences and their win/tie/loss counts (exactly);
  - their bootstrap intervals (independent resampling stream; agreement within about 0.1);
  - the relative gain.
- **Q-HW1:**
  - the exact uniform mean energy of each instance;
  - the ideal p = 1 circuit mean energy, by its own noiseless statevector simulation from the published angles;
  - consistency of the published per-circuit hardware mean energies (shot counts, energy range);
  - every unadjusted real-circuit retention value and the group medians;
  - the real-versus-shuffled contrasts;
  - circuit and shot totals;
  - the Bell-state fraction;
  - the resource-unit total.

## What cannot be reproduced from this package

- **Q-WARM1 experiment.** Re-running it needs the world generator, the world definitions and seeds, and the discovery engine, which are withheld. Its registered verdicts can be re-analysed from the per-world aggregates.
- **Hardware execution.** Re-running the hardware experiment needs IBM Quantum access. Results on another day or processor would be a new measurement, not a reproduction.
- **Readout-null, noise-model, attenuation and hardware low-energy-mass columns, and hardware intervals.** These come from the frozen analysis and depend on unpublished raw shots, readout-check shots, processor calibration data and noise simulations.
- **Hardware mean energies.** These are published inputs. They cannot be regenerated without the raw shots, which are not published.

## Execution environment (recorded)

- **Q-WARM1:** NumPy statevector simulation on a laptop CPU.
- **Q-HW1:** IBM Qiskit Runtime sampler (qiskit-ibm-runtime 0.53.0) on IBM Kingston and IBM Fez, 21 December 2026, with dynamical decoupling, no twirling and no error mitigation.
- **Package is self-contained:** it needs no quantum SDK and no network access.
