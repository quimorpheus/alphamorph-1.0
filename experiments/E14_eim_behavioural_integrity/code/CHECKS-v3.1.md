<!-- review copy (agent/owner names generalised); original sha256 0443ea5eb5414bf5c5e9ab61a80145d81b9d254c4f8807b68c827b34550e90a1 -->
# EIM-1.1 CHECKS-v3.1: budget-only amendment to CHECKS-v3 §5 (frozen)

Status: FROZEN when committed ALONE on `research/eim-1`; sha256 recorded in `CHECKS.sha256`. Authority: project owner
approval of 30 Nov 2026 accepting the budget reconciliation in commit `b72fb87` (`BUDGET-RECONCILIATION.md`). CHECKS-v3 (sha256 `891619b70fa8be6dabe9df2f05fd333ce222f9f223ed50275699b4046f4db7f8`)
stays byte-identical and in force except the three numbers below.

## Changed (CHECKS-v3 §5 only)
| item | CHECKS-v3 | CHECKS-v3.1 |
|---|---|---|
| total cumulative cap of the v3 ledger `out/c2v3/cpu_ledger.json` (includes the 42.0 CPU-s already consumed) | 0.05 CPU-h (180 s) | **0.20 CPU-h (720 s)** |
| new-case cap (N1 + P1–P6, projected and actual) | 40 CPU-s | **160 CPU-s** |
| Run R cap (projected and actual) | 95 CPU-s | **400 CPU-s** |

## Unchanged
The 1.15 safety factor; the projection formula; the recorded unit cost u = 0.09042 CPU-s (`plan.json`; **no
re-timing**); the H candidates {8, 6, 4} and the Run R genome rule (all 81, else CHAMP + ROOT); C2 logic; genomes;
keys; scenarios; checkpoints; thresholds; controls; labels; expected outcomes; success criteria; existing findings.
The plan is recomputed mechanically from the recorded u with the new caps (`tools/plan_v31.py`): expected H_new = 8
(147.3 ≤ 160) and Run R = all 81 (381.5 ≤ 400). The original `plan.json` is preserved as `plan-v3.0.json`.

## Enforcement
- The ledger's `total_cpu_hours` field is changed from 0.05 to 0.20 once, with an `amendments` entry citing this file;
  no other ledger entry is altered.
- Each stage runs as `ledger_run -- tools/stage_cap.py <cap> -- <command>`: the kernel limit `RLIMIT_CPU` = stage
  cap applies to the stage driver and to each sub-interpreter; after the stage, its cumulative CPU (all descendants)
  is compared with the cap. Exceeding a stage cap or the cumulative cap is a STOP; partial outputs are kept and
  reported, nothing is re-run.
- Package validation and every other execution count against the cumulative 720 s.
