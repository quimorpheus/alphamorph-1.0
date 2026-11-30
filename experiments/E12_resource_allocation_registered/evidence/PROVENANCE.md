# AM-0054 errata evidence — provenance

Added 30 Nov 2026 on branch `errata/am-0054-r10` by Forge. These are existing records. Nothing was generated, rerun or
recomputed to create them.

## confirm_final_tables.json
* **What it is:** the registered confirm stage's own FINAL-panel checkpoint, written by `acra.py:602-603`
  ("checkpoint before ABL (never read by decide)").
* **Contents:**
  - `attempt_id` ab922d5b9f8f4ec3afd19161ec6ad06c (equal to the identity envelopes in
    `results/registered/{search_manifest,confirm}.json`);
  - `label` REGISTERED;
  - `tab`: 101 policies × {TRIAGE, RECALL, SPECIALIST, NULL} × {R, Ref, post, success, wrong} (200 values each),
    plus per-policy `desc`;
  - `rtab`: 11 reference policies.
* **Origin:** host run directory `research/auto/AM-0054/run/registered/` (untracked).
  - File mtime 2026-11-28 04:24:10 CET, inside the confirm guard scope (started 04:22:16, ended 04:28:34).
  - Copied byte-for-byte with `scp -p` on 30 Nov.
* **sha256:** 742fbc2e48c0d9c28d935e78ab92d6ddbe9b1264a3029f724f80a8ac16a306e0 (identical at source and here).
* **Disclosure check:** contains no episode keys and no salt-derived strings (pattern `(final|abl|shifted):<16 hex>`:
  0 matches). Values are outcomes of the consumed FINAL panel only.
* **Integrity of the sibling files:** every committed file in `results/` is byte-identical to its run-directory
  original. Checked 30 Nov: confirm.json, decision.json, search_manifest.json, champions.json, the four guard
  files and registered_run.log.

## journal-excerpt-2026-11-28.REDACTED.txt
* **Source:** the host's user systemd journal, 2026-11-28 03:55–05:05 CET, filtered to the four AM-0054 guard scopes
  and the agent scheduler's memory-pressure warnings. Retrieved read-only on 30 Nov.
* **Redactions:** host name → `[host]`; journal PIDs → `[user]` / `[agent-scheduler]`; absolute paths and the
  guarded command line → `<workspace>` / `[guarded command] acra.py <stage> --out <run dir>`. Message texts, times
  and guard unit names are unchanged.
* **Unredacted original:** retained privately by the scientific owner (22 lines).
  - Not for publication: it contains host name, user and paths.
  - sha256 recorded in the R10 handoff.
