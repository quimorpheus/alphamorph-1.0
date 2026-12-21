# From Classical Discovery to Quantum Computation

Testing whether quantum optimization helps an AI system choose where to start its search, in simulation and on IBM quantum processors. **AlphaMorph Research · Track Q · Research note · Published December 21, 2026**

Three completed studies:
- **Q-WARM1**, a registered experiment in simulation across 18 synthetic worlds;
- **Q-HW1**, an exploratory calibration on two physical IBM Heron r2 processors (IBM Kingston and IBM Fez): 20 optimization circuits, 2,048 shots each;
- **Q-WARM2**, a feasibility screen with a negative outcome.

**Findings in brief:**
- Acquired history improved the starting choice classically: 42.37 vs 27.48 verified held-out discoveries out of 48, 18 of 18 worlds.
- Simulated QAOA beat its matched uniform null but lost to exact classical optimization.
- On hardware, a median 0.81 (Kingston) and 0.62 (Fez) of the ideal mean-energy improvement survived at 16 variables.
- Instance specificity and a discovery benefit were not established.
- No quantum advantage is claimed.

## Contents

- [Research report](TECHNICAL-REPORT.md) · [website article](https://alphamorph.si/quantum-assisted-discovery.html)
- [Claim-to-evidence map](CLAIMS.md) · [limitations](LIMITATIONS.md)
- [Data dictionary](DATA-DICTIONARY.md) · `data/` aggregate results, the 8 synthetic hardware instances and per-circuit hardware mean energies (raw hardware samples are not included)
- `verify_results.py`: recomputes the main derived results from `data/` (Python 3.9+ and NumPy); [CLAIMS.md](CLAIMS.md) marks which values are reported from frozen analyses instead
- `figures.py` and `figures/`: figures and the website replay data, rebuilt from `data/`
- [Reproducibility](REPRODUCIBILITY.md) · [provenance, AI assistance and review scope](PROVENANCE.md) · [references](REFERENCES.md) · [licensing](LICENSING.md) · [citation](CITATION.cff)
- `SHA256SUMS`: checksums of every other file in this folder

```sh
python3 -B verify_results.py     # ends with "ALL CHECKS PASSED"
python3 -B figures.py --check    # figures and replay data match data/
```

## Scope

- This is an additional research note, not a software release. The world generator, the discovery engine, world definitions and private evaluation material are not included.
- The research was carried out by AI research agents under human direction. It was checked by internally commissioned AI reviews from a different vendor (OpenAI GPT-6.2 Astra), which are not independent human peer review.
- We acknowledge the use of IBM Quantum services for this work. The views expressed are those of the authors, and do not reflect the official policy or position of IBM or the IBM Quantum team. No IBM partnership, sponsorship or endorsement is implied.
