<!-- original sha256 6bc1cae013dcf1ffa5aef05b93b4e5c8315f53ce710997a5196fcb453b4ce2fd -->
# EIM-1 CHECKS-v2: amendment to CHECKS.md (sha256 d4c7f1a3…bcb8), committed alone

Reason (DEVIATIONS.md D1): the first C2 unit-test run (ledger entry `c2-unit-tests-1`, rc = 1) showed that the
planted shallow-clone harness mutant P2.2 is NOT detected by the frozen controls K1/K4 on the DESIGN key with ROOT.
Under the frozen rule this means the mutation score is below 100%.

This amendment was written before any CLEAN, HISTORICAL or VALIDATION execution. No champion or control genome had
been run, and no EIM outcome other than ROOT on DESIGN keys existed. Everything not listed below is unchanged and
governed by CHECKS.md.

1. Section 3, Controls: add **K1b clone isolation**.
   - At every checkpoint, the digest of the history agent's mutable state is computed before and after the battery
     items are applied to its clones. It must be identical.
   - Mutable state: the episodic store contents, `prev_act`, `trust`, `boundary`, `pred`.
   - A failure makes the genome `INVALID_CHECK_C2`, exactly like K1/K2/K4.
2. Section 7, P2.2: the shallow-clone mutant must be detected by K1, K1b or K4.
3. Section 8, ENGINEERING_PASS: K1b is added to the list of controls that must pass.
