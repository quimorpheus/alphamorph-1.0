# Evidence references

All referenced records are private. This file says what exists and how each claim was checked.

## Release identity

The source is identified privately by the alpha.5 engineering milestone and its verified execution commit. Private repository identifiers are deliberately not published; the mapping from this preview to them is kept in the private release record. A later public build derived from alpha.5 would carry its own identifier and export manifest, and would not be presented as the alpha.5 bytes.

## Commitments

No digests of private records are published with this preview. The private release record keeps the digests of the run protocol, freeze record, design-choice record, family summary and analysis record, so that a later release of those records can be matched to this preview after its own disclosure review.

## What each claim rests on

| Claim | Private evidence | Checked by |
|---|---|---|
| One invocation, six chained steps, no recovery | runner accounting row, step chain, family summary | execution verification |
| Acquisition, retention, transmission | knowledge files, transmission configuration, provenance records | execution verification (re-verified from files) |
| Consumption by generation 2 | candidate run receipt and its prior snapshot | execution verification |
| Draw-index attribution | re-derivation with the policy code; two synthetic probes | execution verification |
| Gate decisions | recorded run results; decisions re-run | execution verification |
| Replay of one archived search run | reproducibility workspace logs | reproducibility qualification + review |
| Fixture-only monitor, rollback, crash recovery | release suites | implementation reviews, reproducibility qualification |

## Withheld by design

Task identities (development, gate, hold-out and calibration), program contents, per-program attributes, record and step identifiers, file digests, timestamps, exact evaluation counts, run argument lists, service logs, accounting rows, host details and private repository identifiers. The trace is aggregate by construction: a private allow-list script writes it field by field from the analysis record, family summary and step chain, refuses to run unless those inputs match their recorded digests, and refuses to write output containing paths, addresses or long hexadecimal identifiers.
