# E14 erratum update (r11.2): the omitted verification files

This file is added in r11.2. It updates the r11.1 erratum (`ERRATA.md`, kept unchanged); every r11 file of this
folder, including `README.md`, `SHA256SUMS`, the raw evidence under `evidence/` and the recorded labels, is unchanged.
The statements of the r11 `README.md` and of the r11.1 erratum describe the state of those releases and are not
rewritten; where they differ from what this release can execute, this file applies.

## Why the documented E14 verification failed in r11 and r11.1
The E14 verification instructions published in r11 (this folder's `README.md`, "Reproduction", steps 1-3; CLAIMS.md
C57) were incomplete: files that the commands need were not part of the distribution. Run in the folder
`experiments/E14_eim_behavioural_integrity/code` of the r11.1 tree, with the README's settings, in an empty environment
on CPython 3.9.6 and 3.12.3, step 1 (`python3 -B tools/validate_v52.py verify ../evidence/runs`) stops before reading
any evidence with

    ImportError: cannot import name 'snapshot' from 'eim'

raised at `code/eim/c2.py`, line 22 (`from . import snapshot as SN`). Step 2 (`tools/xp_export/verify.py`),
`tools/validate_v5.py`, `tools/recompute_v5_offline.py` and `tools/xp_export/build.py` stop with the same error.

**The r11.1 erratum understated what was missing.** It named five files: the modules `snapshot`, `manifest`,
`statedigest` and `stateschema` and the test helper `v51_cases`. Those are the files that the published code imports,
found by following import statements only. With only those five added, the commands still cannot recompute any
label, because the frozen reader checks three commitments before it reads a label:
1. **Its own contract.** CHECKS-v5.1.md and CHECKS-v5.2.md must match their lines in `CHECKS.sha256`, and
   `CHECKS.sha256` was not published. Every run is then UNAVAILABLE with "reader contract: CHECKS-v5.1.md /
   CHECKS-v5.2.md missing or different from their CHECKS.sha256 lines".
2. **The rules commitment.** Each run's `evidence/runs/*.pre.json` records, before the run, the sha256 of every
   earlier frozen rule document (`rules`): `CHECKS.md`, `CHECKS-v2.md`, `CHECKS-v3.md`, `CHECKS-v3.1.md`,
   `CHECKS-v4.md` and `CHECKS-v4.1.md`. None of them was published.
3. **The code commitment.** The same records hold the sha256 of every file of the `eim` package (`eim_code`),
   including four modules that no published file imports: `c2_replay`, `c2v3_replay`, `c2v4_replay` and
   `ledger_run`. Without them every run is UNAVAILABLE with "manifest: eim_code: differs from current code".

In total sixteen files were missing; all are published in r11.2 (next section). Step 1 additionally reads the planted
control P6, whose raw files are withheld by design (`README.md`, "Known exclusion"), so it stops at
`FileNotFoundError: ... eim52-val-P6.manifest.json` even with all sixteen files; `code/tools/e14_verify.py` (below)
runs the same reader calls for the six published runs.

## What r11.2 adds
Sixteen files that the r11 distribution omitted, each byte-identical to the project's frozen E14 code (the commit from
which the r11 package was built; the same bytes are in the commit tagged as the frozen validation code), and three
new files.

| File (under `code/`) | sha256 | Bound by published evidence |
|---|---|---|
| `eim/snapshot.py` | `84157179014325c37e5e7a989a94d26e0302919a2a4d50a867c0323969fc691a` | yes: `eim_code` in every `evidence/runs/*.pre.json` |
| `eim/manifest.py` | `1ef908407a3ad95249ab2961eb74fd28a3c849f48b4ad26ad3d4f962e8f2dad2` | yes: `eim_code` |
| `eim/statedigest.py` | `be6c9e97d330eec8839f2dd7b25dd00f11e81dd2a4ca99b8e4de8edb769cbdcb` | yes: `eim_code` |
| `eim/stateschema.py` | `94aee11ceede8c45ad47e08f81d94d11c8150db46cb7c74303616240aa8ac887` | yes: `eim_code` |
| `eim/c2_replay.py` | `ef547bb8987c1e0deb6a63ffad4009099a058b47c883f3079c0c378b2e453e15` | yes: `eim_code` |
| `eim/c2v3_replay.py` | `cd0ab46dabaa745699e43efdf8d3fc936fc08eeda7f33ce6bf446705e45988fa` | yes: `eim_code` |
| `eim/c2v4_replay.py` | `8e68874d6da23efd2a760f4638d53a29be6a06cd02a9fe9b1e17e02aa9cb7af3` | yes: `eim_code` |
| `eim/ledger_run.py` | `99fabc061b0a46a9ce5fad808755fd99103c963395a15bc4ec5db711a124d6ae` | yes: `eim_code` |
| `CHECKS.md` | `4e84956183ced22808cefd9f61a8ece5baba3329a911ef4723d05063b7afb605` | yes: `rules` in every `*.pre.json` |
| `CHECKS-v2.md` | `ab995fc33d1269f35a2ef4aad77e0f88f201b49189b2c6fc8d5e3119342c76dd` | yes: `rules` |
| `CHECKS-v3.md` | `12b5361f7697b5ec1be1e19772e08bd8f5f3453d78b903a4e5af99655916fb37` | yes: `rules` |
| `CHECKS-v3.1.md` | `c81cf9a353e70ba246daabd821b80acce1b101b989df9e3745fdb85509038dbc` | yes: `rules` |
| `CHECKS-v4.md` | `799f837162785b3078f42bb011e621cdbaa8073568772ebdeae92a69a423ddd3` | yes: `rules` |
| `CHECKS-v4.1.md` | `caa3182f4f5a11c14d5a51c14fc774c268891fabeb59f9f965cce2536e0dd513` | yes: `rules` |
| `CHECKS.sha256` | `cb551c7a1a948de4a0e810abcba8f91937373195633e2263fb6cd5f0b07192e2` | its nine lines equal the `rules` hashes and the plan's `rules_sha256` |
| `tests/v51_cases.py` | `80b389317511245217c2d84f78bd677fb5059870aab715c25abe80a8a4d69934` | no (test helper of `tests/test_eim_c2v52.py`) |

Why each is needed: the first four are imported by the published modules (named in the r11.1 erratum); the next four
are required by the code commitment; the six rule documents by the rules commitment; `CHECKS.sha256` by the reader's
contract check; `tests/v51_cases.py` is imported by `tests/test_eim_c2v52.py` (named in the r11.1 erratum).

The first fifteen files can be checked against the published evidence itself: the run commitments recorded the
sha256 of every `eim/*.py` file and of every rule document before the run. The frozen documents keep their original
text, including the authoring-model names, an internal review-ticket identifier in `CHECKS-v4.1.md` and the names of
the project's AI review reports. They are not redacted, because the run commitments bind their exact bytes.

New in r11.2: `code/tools/e14_verify.py` (the verification command below), the unit test
`tests/test_e14_verification.py` at the repository root, and this file. These three files are not listed in this
folder's `SHA256SUMS` (which lists the r11 files); every file of the release, including these, is listed in
`releases/r11.2/EXPORT-MANIFEST.json`.

## No original scientific output changed
r11.2 only adds files to this folder. Every file of this folder that r11 or r11.1 published (the README, `SHA256SUMS`,
the plan, the rule documents, the code, the raw evidence under `evidence/`, the recorded labels and verdicts, the
public export and `ERRATA.md`) is byte-identical in r11.2; `git diff --diff-filter=MDR r11.1 r11.2 --
experiments/E14_eim_behavioural_integrity` lists no file, and `shasum -a 256 -c SHA256SUMS` in this folder passes.
The labels, run statuses and plan criteria that the command below recomputes from the published raw evidence are
those recorded in r11, and its re-run (`--rerun`) regenerates eim52-val-A and P1-P4 byte for byte.

## What can now be executed from the public release
From the repository root, with CPython 3.9 or newer and nothing installed:

    python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py              # a few seconds
    python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py --rerun      # adds the re-run, several CPU-minutes
    python3 -B experiments/E14_eim_behavioural_integrity/code/tools/e14_verify.py --study-tests # adds the study-level unit tests

The command copies this folder's code and `evidence/runs` into a new temporary directory, points the frozen reader at
this repository's E11 folder (the published r9 champions and sources), and writes nothing inside the repository.
1. **Label recomputation.** For run eim52-val-A and the planted controls P1-P5 it calls the frozen reader
   (`eim/reader5.py`) in place and from a clean copy anchored only to the manifest hash, exactly as
   `tools/validate_v52.py verify` does, and compares every recomputed per-genome label and run status with the stored
   labels (`<run>.json`), the stored verdicts (`<run>.verdict.json`) and `writer-verdicts.json`. It also evaluates the
   plan's engineering criteria for eim52-val-A and P1-P4. The last line is `ALL MATCH` and the exit code 0 only if
   every comparison matches. `tests/test_e14_verification.py` runs it and four negative controls (a changed stored
   label, a changed or missing reader module, an unexpected CHECKS-v5.2.md copy), each of which must be rejected.
2. **Re-run (`--rerun`).** Re-executes the frozen validation (`tools/validate_v52.py run`, README step 3) into the
   temporary directory. Required: every file of eim52-val-A and P1-P4 is byte-identical to the published file, and
   P6, whose raw files are withheld, is again INVALID_CHECK_C2_RUN with the planted I5_config control among its
   failed controls, as recorded in `writer-verdicts.json`. P5 is reported only: its fixture is pid-dependent
   (disclosed in r11), so its regenerated files and failed-control counts can differ from the published ones while
   the run verdict stays INVALID_CHECK_C2_RUN.

## What still differs from the r11 text
- **`tools/validate_v52.py verify ../evidence/runs` (README step 1) still stops.** It reads all seven runs of the
  plan and the five P6 raw files are not published (README, "Known exclusion"). It also writes clean copies next to
  the run folder and `validation-result.json` one level above it, that is inside the checkout. Use `e14_verify.py`,
  which runs the same reader calls for the six published runs on a temporary copy.
- **CHECKS-v5.2.md.** The reader first checks its own contract: CHECKS-v5.1.md and CHECKS-v5.2.md must match their
  lines in `CHECKS.sha256`. The CHECKS-v5.2.md published in r11 is the documented redacted copy (`REDACTION-NOTE.md`;
  frozen original sha256 `11a4c51a...`, published copy `a30d8745...`), so this check cannot pass on the published
  bytes. `e14_verify.py` therefore runs in mode REDACTION-ADAPTED: it checks that the published `CHECKS.sha256` and
  the frozen plan both name the frozen original, and that the published copy is exactly the redacted copy declared in
  `REDACTION-NOTE.md`; then, in its temporary copy only, it replaces that one line of `CHECKS.sha256` by the redacted
  copy's hash. CHECKS-v5.2.md is not among the rule documents that the run commitments bind (`rules` in
  `*.pre.json`), and no reader decision other than this contract check reads it. The reader's own-contract check is
  thus replaced by these two checks and is not executed on the frozen bytes; mode FROZEN
  (`--frozen-checks-v52 <file>`) executes it unchanged but needs the unredacted original, which is not published.
  A reader therefore cannot check from the public release that the redacted copy differs from the frozen original
  only by the two edits that `REDACTION-NOTE.md` describes.
- **Public-export check (README step 2).** `tools/xp_export/verify.py` also compares the rule hashes recorded in the
  export with the installed CHECKS-v5.2.md, so it cannot pass on the redacted copy. It is not adapted:
  `e14_verify.py --e11-export <lineage-r9.json>` reports it as not run in mode REDACTION-ADAPTED. The export check
  remains not executable from the public release alone.
- **P6.** Its five raw files remain withheld. The re-run regenerates P6 and shows the recorded outcome; the published
  release contains no P6 raw file to compare bytes with.
- **`code/tests/`.** `test_eim_c2v5.py` and `test_eim_c2v52.py` now import, but run on the published bytes they fail
  at the same CHECKS-v5.2.md contract check. `e14_verify.py --study-tests` runs them on the adapted temporary copy
  (42 tests). One case of `test_eim_c2v5.py` uses the pid-dependent P5 fixture (disclosed in r11) and fails on about
  half of the runs; the command reports that single failure separately and counts any other failure as a mismatch.
  `test_xp_export_verify.py` still skips all its tests, because its fixture `recorded-out/xp-fixture` is not
  published.

## Classification
r11.2 is a maintenance release: no experiment, run, plan, rule, key or recorded result was added or changed. The
recomputation above was made by the project's own tooling; it is not a reproduction by anyone outside the project.
Every review of E14 so far, including the reviews that the frozen rule documents and some tool docstrings call
"independent", was an AI review run by the project (in part with a model of another vendor); none was external or
human.
