# Provenance, review and rights

## Authorship and review

AlphaMorph 2.0 and this preview were developed by AI agents directed by the project owner. Verification passes were run by separate AI sessions using another vendor's models. There has been no human or external peer review, no independent laboratory replication and no signature.

| Activity | Performed by |
|---|---|
| AlphaMorph 2.0 alpha.5 implementation, real run and analysis | Anthropic `claude-opus-5-5` (builder sessions) |
| Six implementation review rounds; execution verification of the real run | OpenAI `gpt-6.2-sol` via a Codex subscription, separate sessions |
| Reproducibility qualification | Anthropic `claude-opus-5-5`; review session by OpenAI `gpt-6.2-sol` |
| This preview: trace extraction, checker, documents | Anthropic `claude-opus-5-5` |
| Release-readiness review of this preview | OpenAI `gpt-6.2-astra` via a Codex subscription: desk reviews of the supplied text in fresh sessions without tools (an initial review and confirmation rounds); findings and their disposition are kept in the private release record |

The execution verification audited records and recomputed decisions; it did not re-run the discovery search. The only search re-execution was the reproducibility qualification's replay of one archived run.

## Rights and licences

| Material | Licence |
|---|---|
| Text of this preview, `TRACE.json`, `ARCHITECTURE.svg` | CC BY 4.0, AlphaMorph Research |
| `check_trace.py` | Apache License 2.0 (text in `LICENSE-APACHE-2.0.txt`; also the repository's `LICENSE`) |

No third-party run inputs, code or runtime are redistributed in this preview; the only third-party text included is the Apache License 2.0, reproduced verbatim. The private run described here used third-party components that are **not redistributed** here and are **not relicensed** by this preview:

| Component used by the private run | Licence | In this preview |
|---|---|---|
| Integer sequences from the OEIS (The On-Line Encyclopedia of Integer Sequences, oeis.org) | CC BY-SA 4.0 | Name only; no sequence terms, identifiers or data |
| A third-party program evaluator for integer sequences and a corpus derived from its published solutions | GPL-3.0 | Not included; no code, programs or corpus entries |
| HOL4 and Poly/ML (native evaluation runtime) | HOL4: BSD-style licence (its COPYRIGHT file); Poly/ML: LGPL-2.1 | Not included |

The trace reports counts, block arithmetic and strategy labels produced by AlphaMorph's own (private) code; it contains no program, sequence or corpus content.

## Status

Architecture preview of a private milestone. Not a software release, not a deployment and not a numbered Research Release. Not cryptographically signed.
