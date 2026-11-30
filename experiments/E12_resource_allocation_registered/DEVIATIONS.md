# AM-0054 deviations and disclosures (pre-freeze)

D1 — mini search scored unsealed SEARCH/SELECT keys (found by QA-GPT finding 2).
At 28 Nov ~00:55 CET, before the first commit, the author ran `acra.py search --mini` on the Mac
(out = ~/.hermes/cache/scratch/am54-mini on the Mac, retained, outside the repository). In code rev 02da34e `--mini` changed budgets but not key
namespaces, so the mini search (budget 6, pop 2, λ 3, 2 runs × 6 arms) scored candidates on `search:0`, `search:1`,
`select:0`, `select:1`. Seen by the author: the champions sha256 and the mini verdict words printed by confirm/
transfer (computed on design-mini keys). No sealed set existed; FINAL/ABL/SHIFTED are unaffected. Remedy: the
registered namespaces were rotated to `search2:*` / `select2:*` (never scored by anything); design modes may only
score `design-*` keys (asserted at the fitness boundary; test). No other execution touched `search:`/`select:`
(the P0, headroom and smoke probes use `design-*` keys only; the GPT reviewer ran no search).

D2 — n_search 16 → 12 (compute). The design-key rehearsal measured 684 CPU-s per run of all 8 arms on the VPS, i.e.
≈ 2.3 CPU-h for R = 12 at n_search 16, above the 2.0 CPU-h stage limit. n_search was lowered to 12 (≈ 1.8 CPU-h)
instead of lowering R (run-level power). No threshold, scenario, arm or rule changed.

D3 — design-key dress rehearsal outcomes were seen before the freeze.
`acra.py {search,confirm,transfer} --rehearsal` + `decide` ran once on the VPS at 4747e8c under the CPU guard (full
CFG except R = 1, n_search 16; design-rehearsal-* keys for search, select, FINAL, ABL and SHIFTED; outputs in
`probe/rehearsal_rev3/`). Purpose: measure end-to-end stage cost and exercise every code path (QA-GPT finding 17).
Because it is a full-budget single run, its numbers are an informal pilot and the author saw them (e.g. rehearsal
EVO_ARCH base primary 0.636 vs C_CACHE_EVO 0.660; H4 PARAMETER_DEPENDENCE_ONLY; shifted EVO_ARCH 0.542 vs C_TUNED
0.760; decision INCONCLUSIVE). They are NOT a result (R = 1, design keys) and nothing in the protocol was changed in
response, other than the compute-only change D2, which was decided from the CPU figure alone.

D4 — rev4 integrity repairs after the rehearsal (re-review t_201e13c4, QA-GPT-R2 N1-N4).
Changes are outcome-independent: identity envelopes + exact required gate sets + fail-closed decide (N1), SELECT
comparator / per-run provenance re-validated before openings (N2), the C1 net-value safeguard H3b.point >= -0.02 that
the code already applied since rev3 is now written into PREREG 5 unchanged (N3; its value was fixed before any
rehearsal and was not chosen from an outcome), safety suffix extended to claim 1 (N4). No arm, scenario, key range,
threshold, budget or statistical rule changed. The rehearsal artefacts in `probe/rehearsal_rev3/` are retained
UNMODIFIED in their pre-rev4 format; they carry no identity envelope, so rev4/rev5 decide() returns INCOMPLETE for them
(not DIAGNOSTIC_ONLY). They were not rewritten or re-run to claim a new-format execution.

D5 — rev5 integrity repairs (re-review R3 t_86b566be, QA-GPT-R3 R3-1/R3-2/R3-3). Outcome-independent validation
only: identity fields must be present / well-formed and labels must agree with mode and an explicit boolean
exploratory flag (decide and, for the search envelope, before any opening); the verdict rules were moved into
`cb1/decide.py` (w_* functions) and acra.py now calls them (behaviour-identical: re-deriving every word of the stored
rehearsal artefacts with the shared rules reproduces each stored word and the Holm flags; check_complete reports no
problem on them); decide re-derives every word from the stored numbers and requires complete coverage (every
champion x scenario, one safety count per engine champion) and valid numeric domains. Wording corrections per R3-3.
No arm, scenario, key range, threshold, budget or statistical rule changed.

## Held-out integrity statement
Author ATTESTATIONS are marked [A]; what an independent reviewer VERIFIED is marked [R] (QA-GPT-R3 2a-2e).
* FINAL / ABL / SHIFTED episode keys are derived from salts created by `sealed4.create_seal` in
  `~/.hermes/profiles/forge/workspace/audit/si-v4-seal`, which is created only after APPROVE.
  [R] the directory was absent on the VPS at the R3 review (both the default path and the worktree-local path,
  `ls -d` only). [A] it was also absent on the VPS and the Mac at 2026-11-28 02:52:41/42 CET (author `ls -d`), and the
  author never created it. A present-time listing does not prove it never existed or that no salt was ever generated
  elsewhere; there is no positive evidence of held-out contamination.
* The replacement registered panels `search2:*` / `select2:*` have never been scored: no artefact on either host
  contains such a key. [A] author grep of VPS /tmp, the reviewer scratch dir and the Mac scratch dir (28 Nov) found
  only a key literal in test source. [R] the reviewer's scan of 25 visible study/probe/scratch files found none; it is
  a bounded inspection, not a universal execution audit (the Mac was not independently inspected). Mini and rehearsal
  runs are restricted to `design-*` namespaces by an assertion at the fitness boundary in trusted audited code (not
  a sandbox). [R] test_mini_search_uses_design_keys_only.
* Protocol not tuned to the rehearsal: since 4747e8c (rehearsal code) acra.py changed only n_search 16 → 12 (D2, from
  the CPU figure), the provenance / identity / atomic-write / stale-refusal code (D4, D5) and the move of the verdict
  rules into decide.py (D5, behaviour-identical); cb1 task laws, references, baselines, engine adapter, shift laws
  and thresholds are byte-identical to 4747e8c except `decide.py`. [R] at b1316f5:
  `git diff 4747e8c..b1316f5 -- research/auto/AM-0054/cb1 ':!research/auto/AM-0054/cb1/decide.py'` is empty
  (re-checkable at the current HEAD). Motive and off-repository history cannot be certified by a diff.
* The author saw the rehearsal (D3); this is a pilot-informed design evaluated prospectively, not a design-blind
  study, and the report will say so.

D6 — rev6 integrity repair (re-review R4 t_ef6c60d8, R4-1): statistical / count domain checks and explicit-null
handling in `cb1/decide.py` only. Outcome-independent; no arm, scenario, key range, threshold, budget, statistical
rule or acra.py hypothesis code changed (`git diff d9c88e5..HEAD -- research/auto/AM-0054/acra.py` is empty).

D7 — post-freeze defect found before any registered stage (28 Nov ~03:45 CET).
After the approved freeze (seal created 03:40 CET on the VPS, freeze commit e87e669 = PREREG section 10 +
PREREG_SHA256 + public commitments only), the test suite failed 2 of 56 tests at the frozen commit:
`cmd_search` and `_identity` wrote `prereg_sha256 = PREREG_SHA256` in every mode while `_validate_selection` expects
`None` in design modes. Before the freeze the constant was None, so the mismatch was invisible to the tests and to
every review; after the freeze it made MINI / REHEARSAL runs refuse their own output. The REGISTERED path was
consistent (writer and validator both use the frozen sha). Process error disclosed: the freeze commit was made
although the tests failed, because the author's command chained `... | tail -2 && git commit` (tail's exit status);
the freeze file-list check in the author's script had also failed on locale sort order, and the freeze was completed
by hand after verifying the diff was exactly the three declared files.
Fix (commit after e87e669): one helper `_prereg_for(mode)` used by both writers and the validator; test
test_d7_prereg_field_by_mode_in_frozen_and_unfrozen_state; the real-mini tests now run in the frozen state. No
registered stage had run; the seal was not opened (no ledger); PREREG.md, its sha, the commitments, CFG, arms,
scenarios, thresholds and statistical rules are unchanged. The registered run waits for an independent review of the
correction commit and will run from that HEAD.

D8 — registered transfer killed by the OOM killer (28 Nov 04:33:58 CET) after the registered SHIFTED opening
(04:28:36); POST-REGISTRATION EXPLORATORY transfer (opened 04:55:05, decided before any confirm outcome was inspected)
killed the same way at 05:00:03. Root cause: cb1/evalr.py caches keyed by id(params); transfer jobs unpickle a fresh
params dict per job, so the caches never hit and grow without bound (~100 champion jobs; the 8-champion rehearsal fit
in memory). Confirm (params=None) is unaffected and cannot have wrong hits (cached episodes keep their params alive).
No shifted outcome was produced. Registered verdict INCOMPLETE; no relaunch (PREREG 6). A corrected transfer needs a
new registered study (not started). Evidence: results/ (guard states, logs, openings ledger), REPORT.md.
