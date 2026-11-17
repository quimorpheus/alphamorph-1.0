---
license: cc0-1.0
pretty_name: Synthetic bonding-curve graduation history (phantom-pricing test fixture)
tags: [synthetic, data-quality, testing, finance]
size_categories: [n<1K]
---
# Synthetic graduation-shaped token history (23 rows)

**What it is.** A fully synthetic token history produced by `experiments/E1_phantom_close/make_synthetic_stream.py` from a constant-product curve: 1 created row, 20 trades (the last five carry the end-of-block post-graduation state vQuote = 2/5 of the threshold, vToken = 0), 2 graduated rows. All addresses are synthetic. **No real market data, no real addresses, no real transactions.**

**Purpose.** Test a validator and a pricing rule against the graduation artefact; teach how an unvalidated reserve state creates phantom paper profit (E1: legacy pricing +1,626,380 micro on a 20,000-micro position; capped pricing nothing).

**Not for.** Estimating real costs, returns or the frequency of the artefact in real data; any trading decision.

**Integrity.** SHA-256 in `releases/r1/EXPORT-MANIFEST.json` (file unchanged since r0); regenerate with `make_synthetic_stream.py --check`. **Code:** repository commit named in the manifest. **Citation:** `CITATION.cff`.
