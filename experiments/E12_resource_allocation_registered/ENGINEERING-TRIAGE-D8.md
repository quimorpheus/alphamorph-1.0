# AM-0054 engineering triage item D8 — evaluation-cache memory growth in the transfer stage

Status: OPEN for separate engineering triage. Not fixed, not scheduled. AM-0054 stays frozen; this item must not be
used to reopen or rerun it.

Symptom: the registered transfer (28 Nov 04:33:58 CET) and the POST-REGISTRATION EXPLORATORY transfer (05:00:03) were
both killed by the Linux OOM killer after ~1,000 CPU-s, after their sealed SHIFTED openings were recorded
(results/openings-ledger.jsonl). Evidence: results/guard/transfer_cpu.json, transfer_exploratory_cpu.json,
results/transfer.log, results/transfer_exploratory.log, VPS journal "cpuguard-…scope: … killed by the OOM killer".

Root cause: `research/auto/AM-0054/cb1/evalr.py` caches episodes (`_EP`) and reference runs (`_REF`) keyed by
`(scenario, key, id(params))`. Transfer passes shifted params through multiprocessing; each job unpickles a fresh
dict, so ids differ per job, the caches never hit and grow without bound across ~100 champion jobs per worker. The
8-champion design rehearsal stayed below the memory limit. Confirm passes `params=None` (stable module objects), so
its caches hit correctly; cached episodes keep their params alive, so no id reuse / wrong hit is possible and the
registered confirm results are unaffected.

Candidate corrections for a FUTURE study (each needs that study's review):
1. Cache key = scenario + key + canonical hash of params (e.g. sha256 of sorted JSON), never object identity.
2. Bound per-process caches: clear at job start, or Pool(maxtasksperchild=1).
3. Before freezing, rehearse every evaluator stage at the full registered champion count under a memory cap.
4. Run the full test suite inside the CPU guard on the frozen commit with `set -o pipefail` before any registered
   stage (related process lessons: D7).
5. Optional, protocol-level: two-phase sealed opening (reserve, commit on success) so a crash does not consume a set.
