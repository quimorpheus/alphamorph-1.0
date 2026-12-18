# Redacted copies of frozen records

Eight files in this note are **redacted public copies** of frozen study records or of archived study code. This note's
publication rules exclude identifiers and digests of unpublished private objects: private repository commit ids, and
digests of private completion manifests, opening markers, approvals, review notes, CPU ledgers, accounting helpers,
launch scripts and calibration records. In each redacted copy, only those values were replaced in place by a readable
marker that begins with `withheld` or `[private commit id withheld]`. Nothing else in these files changed: no number,
rule, contrast, decision or verdict. All other files are byte-exact copies of the archived records and code.

| Redacted copy | Values withheld |
|---|---|
| `evidence/02/protocol.md` | one private commit id (status paragraph) |
| `evidence/02/frozen.json` | five digest pins: the unredacted protocol, one launch script, three accounting records or helpers |
| `evidence/03/frozen.json` | five digest pins: the unredacted runner `run03.py`, one launch script, three accounting records or helpers |
| `evidence/04/frozen.json` | eleven digest pins: the unredacted runner `run04.py`, two launch scripts, an audit note, a selection record, three calibration records, three accounting records or helpers |
| `evidence/03/verification.json` | two digests: private completion manifest and CPU ledger |
| `evidence/04/verification.json` | two digests: private completion manifest and CPU ledger |
| `code/03/run03.py` | two predecessor completion-manifest digests |
| `code/04/run04.py` | three predecessor completion-manifest digests and three predecessor-ledger digests |

The publication-authored `evidence/MANIFEST.json` no longer lists private study commit ids or digests of unpublished
archive records. Its hashes are SHA-256 values of distributed files only, and it names the redacted copies.

**What a reader can verify.** Every distributed file against `SHA256SUMS` and `evidence/MANIFEST.json`; the tables,
figures and plot data with `build_exhibits.py --check` and `build_figures.py --check`; for SHIFT-X 01, the complete
frozen chain (the frozen pins match the distributed code and protocol, and the analysis names the distributed frozen
file); for SHIFT-X 02–04, the frozen pins of every byte-exact distributed source file and protocol.

**What a reader cannot verify from this note.** That each redacted copy equals its frozen original outside the
markers; the identity of the private study commits; and the withheld archive, accounting, launch and calibration
records. As distributed, the predecessor checks in `run03.py` and `run04.py` cannot pass; these runners already require
the private archive, and they must not be invoked on the registered holdout split.
