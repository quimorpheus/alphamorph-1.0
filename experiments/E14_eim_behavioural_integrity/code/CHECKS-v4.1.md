<!-- review copy (agent/owner names generalised); original sha256 d84c5d05163407690a7ffbe2ac21d9d2503c8e5cfd9ffc6e58f23d810911ce1c -->
# EIM-1.3 CHECKS-v4.1: F7 evidence-reader integrity (frozen)

Status: FROZEN when committed ALONE on `research/eim-1`, before any v4.1 code; sha256 in `CHECKS.sha256`. Authority:
project owner approval of 30 Nov 2026 (EIM-1.3, one final bounded reader-integrity correction). Author: the project's research agent (claude-opus-5-5), development-informed (knows the EIM-1.2 review t_5d503735 findings 2–5). The earlier rules, all
outputs and records stay byte-identical. **Unchanged:** C2 evaluation logic, S1 state schema, inputs, thresholds,
findings, frozen outcomes (`eim/c2v3*.py`, `eim/c2v4*.py`, `eim/stateschema.py` are not edited). v4.1 adds
`eim/reader.py` only (+ tests). No brain simulation beyond design-key unit tests (`eim11dev:*`).

## 1. Reader contract: `reader.verify_run(out_dir, run_id, trusted_manifest_sha256=None)`
It is the only sanctioned read path; `c2v4.load_verdict` is superseded. It returns exactly one of:
- `RUN_VALID` with per-genome labels;
- `INVALID_CHECK_C2_RUN`, with every per-genome label replaced by `INVALID_CHECK_C2_RUN` (no label survives);
- `UNAVAILABLE` with reasons.

It never raises: any exception means `UNAVAILABLE`. There is no parameter that weakens a check.
1. **Parse.** The required files `<id>.pre.json`, `<id>.json`, `<id>_states.jsonl.gz`, `<id>.manifest.json` and
   `<id>.verdict.json` must exist and parse as JSON objects (the states file as gzip JSON lines). Anything malformed
   or missing means UNAVAILABLE.
2. **Identity.** The requested id must equal `verdict.run_id`, `manifest.run_id`, `manifest.pre.run_id`, the
   pre-file `run_id` and the result `run_id`. Evidence paths are derived only from the requested id. A mismatch means
   UNAVAILABLE.
3. **Registry commitment (reuse and substitution).** `<out_dir>/RUNS.registry.jsonl` is written append-only by
   `reader.run_case` after a run finishes. It must contain exactly ONE entry for the id, and that entry's
   `manifest_sha256`, `verdict_sha256` and `pre_sha256` must equal the files. Zero entries, more than one entry or
   any mismatch means UNAVAILABLE. `reader.run_case` refuses to start if any artifact or registry entry for the id
   already exists (no run-id reuse).
4. **Optional external anchor.** If `trusted_manifest_sha256` is given (e.g. a hash committed to git or quoted in a
   report), the manifest must match it; otherwise UNAVAILABLE.
5. **Manifest.** `manifest.validate` (EIM-1.2) must return no problems, with plan validation INTRINSIC (§2), never
   switched by the caller.
6. **Recomputed validity.** The stored `run_verdict` is NOT authoritative. The reader recomputes validity: valid iff
   - result `controls_verdict == "CONTROLS_PASS"`, result `failed_control_counts == {}`, and
     `manifest.post.controls_verdict` equals the result's;
   - every per-genome status in the result is a v4 valid-run status (not `INVALID_CHECK_C2_RUN`);
   - the result's per-genome statuses equal what `c2v4.label4` gives for a valid run (rows dropped for
     NOT_ADMITTED; no ANOMALY status).

   The verdict file must then agree in full: `run_verdict` equal to the recomputation, `controls_verdict` equal to
   the result's, `manifest_problems == []` for a valid run, and `manifest_sha256` equal to the manifest file.
   Disagreement means UNAVAILABLE (a forged or stale verdict is never read as either status).

## 2. Plan binding (intrinsic, no bypass)
- `pre.plan` is either null or `{path, sha256, content, effective}`.
- **Null** is allowed ONLY when every key is a DESIGN key (`eim11dev:` or `eim1c2dev:`): genuine unit-test runs.
  Otherwise it means UNAVAILABLE.
- **Non-null:**
  - the file at `path` must exist, with sha256 equal to `sha256`;
  - its parsed JSON must equal `content` (the full plan contents are bound in the pre-run commitment);
  - `effective` = `{H_field, H, genome_rule_field, genome_rule, genomes}` with
    - `content[H_field] == H == len(keys)`;
    - if `genome_rule_field` is not null: `content[genome_rule_field] == genome_rule`, and the number of genomes
      equals `{"all81": 81, "champ_root41": 41}[genome_rule]`;
    - if it is null: `genome_rule == "explicit"`, and `genomes` equals the sorted genome ids of the run.

## 3. Trust boundary (what the reader trusts, and what it does not guarantee)
**Trusted commitments:**
- (a) the frozen rules files and `CHECKS.sha256`, as committed in git;
- (b) the expected-source declaration: the private `SNAPSHOT.json`, or `EXPECTED-SOURCES.json` derived from the
  published r9 `EXPORT-MANIFEST.json` (sha256 `8e806fa4…8b7`);
- (c) the run registry entry;
- (d) if supplied, an external `trusted_manifest_sha256`.

**Not trusted:** every stored verdict or status field, and every hash that is not checked against (a)–(d) or
recomputed from the evidence.

**Guarantee:** the reader detects missing, malformed, modified, substituted or inconsistent evidence relative to
those commitments, and never reports RUN_VALID unless the recorded controls pass and every binding recomputes.

**Not guaranteed:** non-forgeability. Someone with write access to the run directory can regenerate a fully
consistent run directory and registry; the reader cannot tell that apart from a real run. Only an external anchor
(d), committed outside that directory, detects it. No cryptographic signature is used.

## 4. Tests (`tests/test_eim_c2v41.py`, design keys only), each defect must give INVALID or UNAVAILABLE, never RUN_VALID
- **Clean controls:** a null-plan design run and an explicit-plan design run both read RUN_VALID.
- **Reviewer counterexamples:**
  - (1) a forged `run_verdict` on an invalid run → UNAVAILABLE;
  - (2) another run's manifest and verdict copied over → UNAVAILABLE;
  - (3) modified plan contents, with and without a resynchronised pre-file, manifest and registry; the external
    anchor detects the full resync;
  - (4) an omitted or disabled plan (non-design keys with a null plan; non-existent plan path) → UNAVAILABLE, and the
    reader has no bypass parameter;
  - (5) a malformed verdict (garbage, empty, a JSON list, missing fields) → UNAVAILABLE without exception;
  - (6) a reused run id: `run_case` refuses, and a same-id abort written by the bypassing v4 writer → UNAVAILABLE;
    duplicate registry entries → UNAVAILABLE; no stale label is returned.
- **Independent corruption:** states, result, pre or plan edited; a file deleted; a cross-run result, states or plan
  substituted.
- **Invalid but intact run** → INVALID_CHECK_C2_RUN with all labels suppressed.
- Existing c2 / v3 / v4 test suites unchanged and passing.

## 5. Package and budget
- The review package has a STRICT FILE ALLOWLIST: the builder fails if the file set differs from the declared list.
  Every file hash goes into a manifest, plus the archive hash. The full-content scan is repeated.
- Separate ledger `out/c2v41/cpu_ledger.json`, 0.05 CPU-h (180 s). Exhaustion = STOP.
- If the focused GPT review finds a material F7 defect, STOP and recommend freezing EIM as a manual offline diagnostic.
  No EIM-1.4.
