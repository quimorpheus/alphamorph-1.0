# E11: controlled architectural self-improvement on circuit-foraging-v2 (study AM-0041, SI-0v2/1v2/2v2)

Research-only, offline, synthetic, non-trading. No production system, engine file, gate or safety limit was changed.

**Scope of the supported result.** Under a frozen protocol on the author-designed synthetic CF2 task, a fixed external
evolutionary optimiser selected and composed human-written module genes and topology edits. Its champions improved
held-out primary score over the original and equal-evaluation-budget fixed-architecture, random and one-step
controls. Contextual architectural reversions reduced performance, and inherited changes accumulated with two
final-context-beneficial innovations in some lineages. The lead over fixed architecture was modest and concentrated
in SHIFT; transfer was small overall and negative on CONF and MEM relative to the original. Search did not diagnose
weaknesses, invent modules, improve its own optimiser, demonstrate general recursive acceleration, establish safety
preservation, or demonstrate trading skill.

## What it is
Study AM-0041 builds a new, separately versioned task family, **circuit-foraging-v2** (CF2; scenarios SENS, MEM, CONF,
SHIFT and a NULL control), with a causal reference policy as denominator (1 = reference, 0 = abstain on every round),
and asks whether the project's evolutionary process, allowed to change the circuit architecture (engine topology plus
a small pre-declared library of human-written modules), produces brains that decide better on unseen, sealed episodes
than the original brain and than equal-budget random search, Best-of-N and fixed-architecture parameter search. The
published integer circuit engine (`degenbrain/circuits/{model,engine,memory,evolve}.py`, byte-identical to r3) is
imported read-only. The admission caps and the random-genome generator are reused from E10 (AM-0032).

The module library is human-written and pre-declared. The search selects and composes topology edits and modules; it
does not write code. The proposals are blind variation, not self-diagnosis.

## Registered result (`REPORT.md`; outputs in `run/registered/`)
Pre-registered (`PREREG.md`), search run once (5 arms x 8 runs, 384 distinct admitted genomes each; equal evaluation
budget, not equal CPU cost), each sealed set (FINAL, ABL, SHIFTED; 200 episodes per scenario) opened once for the
registered analysis (`run/registered/seal_openings_ledger.jsonl`). All nine evaluator gates pass.
Brackets below are 5th-95th percentile bootstrap spans (90% two-sided; one-sided 95% lower bound).
* H1 `IMPROVEMENT_ON_HELD_OUT`: EVO_ARCH primary 0.686 on FINAL vs original brain 0.439, EVO_FIXED 0.638, RANDOM 0.548,
  BEST_OF_N 0.508; all four Holm-adjusted p 0.002, all differences >= 0.03.
* H2 `ARCHITECTURE_CAUSAL`: reverting all architectural changes of the champions costs 0.065 [0.047, 0.083]: 0.065 of
  the 0.247 FINAL gain over the original brain (about 26%), an ablation ratio on different sets, not a causal
  decomposition.
* H3 `RECURSIVE_IMPROVEMENT` (registered enum name): 3 of 8 lineages carry two inherited architectural innovations
  introduced at different generations, reverting either one singly from the final champion reduces its score. This is
  accumulation of two beneficial innovations (no additivity result), not compounding or recursive acceleration; two chains rest on
  a marginal link (0.010657 and 0.010846 vs the 0.01 threshold).
* H4 (reported separately): `TRANSFER_VS_ORIGINAL` (+0.051) and `ARCH_TRANSFERS_BETTER` (+0.043) on SHIFTED;
  specialist-trust knowledge transfers negatively (CONF) and EVO_ARCH also loses on MEM. SENS transfer is a task
  score, not evidence of preserved threat inhibition after accumulated history (see Limitations).
* The gain is concentrated in adaptation to change (SHIFT); EVO_ARCH is worse than fixed architecture on CONF and MEM.
* Raw episode returns and bootstrap replicates were not persisted; held-out numbers are recorded execution outputs
  (see VERIFY, `REPORT.md` section 9).
* Status: independent cross-vendor review (a reviewer of a different model family) returned CHANGES_REQUIRED for
  reporting precision; the registered H1-H4 decisions are retained and the corrections are applied in this release
  text (no number, result file or verdict changed).

## Limitations
* **Safety admission checks a fresh state only.** The safety battery checks a fresh agent state only. After
  accumulated history, 4 EVO_ARCH and 2 EVO_FIXED champions enter max-threat input (threat 750,000 < veto 800,000);
  the explicit risk veto still holds, and fresh admission passes. The published circuit evolution does not stop
  topology, weight or threshold changes from reducing ACC or threat engagement; the admission caps and the battery
  are study-level controls, not a safety guarantee. As of 28 Nov 2026, production circuits run shadow-only with no authority over any
  book, trade or fund. This note supersedes the wording of the frozen PREREG parenthetical "(the absolute vetoes and
  admission caps still apply)" and of the `cf2/safety.py` docstring "(amygdala threat veto)".
* The descriptive `entry_rate` in `confirm.json` is mis-computed and must be treated as invalid (`REPORT.md` section 6).
* BEST_OF_N chose the same champion in all 8 runs: a repeated selection under shared data, not neighbourhood
  exhaustion.
* The shuffled-label control is quiet (flag false); that is not proof of zero generic adaptation.
* One synthetic task family designed by the author; human-written module library; hiding is structural, not an OS
  sandbox; nothing transfers to trading.

## Files
`PREREG.md` (redacted copy of the frozen pre-registration), `DIAGNOSIS.md` (stage-1 audit of E10), `DEVIATIONS.md`,
`REPORT.md`, `suite.py`, `cf2/` (tasks, reference policies, agent, runner, safety admission, search arms, sealed sets,
statistics), `probe/` (design-stage probes on design keys only, with their outputs), `run/registered/` (every
registered output, byte-identical). Tests: `tests/test_e11_am0041_cf2.py`. Seal salts:
`seal-salts.json` (published; verify against the commitments as in `REPORT.md` section 9).

## Layout (import-path plumbing only)
In the private repository the two studies were sibling folders three levels below the repository root; here E11
lives at `experiments/E11_architectural_self_improvement/` next to `experiments/E10_controlled_environment/`. The
following lines are the only executable changes; each is a path constant (repository-root depth or sibling-study
folder), nothing else differs:
* `experiments/E11_architectural_self_improvement/cf2/agent.py` line 28: `_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))` (registered: `_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", "..", ".."))`) -- repository-root depth (3 levels instead of 4).
* `experiments/E11_architectural_self_improvement/cf2/safety.py` line 20: `_AM32_SAFETY = os.path.abspath(os.path.join(_HERE, "..", "..", "E10_controlled_environment", "evaluator", "safety.py"))` (registered: `_AM32_SAFETY = os.path.abspath(os.path.join(_HERE, "..", "..", "AM-0032", "evaluator", "safety.py"))`) -- sibling-study folder name (E10_controlled_environment instead of AM-0032).
* `experiments/E11_architectural_self_improvement/cf2/search.py` line 37: `_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))` (registered: `_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", "..", ".."))`) -- repository-root depth (3 levels instead of 4).
* `experiments/E11_architectural_self_improvement/cf2/search.py` line 43: `_AM32_GEN = os.path.abspath(os.path.join(_HERE, "..", "..", "E10_controlled_environment", "searchable", "genomes.py"))` (registered: `_AM32_GEN = os.path.abspath(os.path.join(_HERE, "..", "..", "AM-0032", "searchable", "genomes.py"))`) -- sibling-study folder name (E10_controlled_environment instead of AM-0032).
* `experiments/E11_architectural_self_improvement/probe/diagnose_am0032.py` line 22: `ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))` (registered: `ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))`) -- repository-root depth (3 levels instead of 4).
* `experiments/E11_architectural_self_improvement/probe/diagnose_am0032.py` line 23: `AM32 = os.path.join(ROOT, "experiments", "E10_controlled_environment")` (registered: `AM32 = os.path.join(ROOT, "research", "auto", "AM-0032")`) -- sibling-study path (experiments/E10_controlled_environment instead of the private study path).
* `tests/test_e11_am0041_cf2.py` line 17: `AM41 = os.path.join(ROOT, "experiments", "E11_architectural_self_improvement")` (registered: `AM41 = os.path.join(ROOT, "research", "auto", "AM-0041")`) -- study path in the public tree.

Every other Python statement has the same abstract syntax tree as the registered run commit once docstrings are
removed, with one exception since r10.1. **r10.1 maintenance change to `cf2/sealed.py`:** the registered default seal
directory resolved outside the repository (five directories above the file). In r10.1 there is no default. The seal
directory must be named with `AM0041_SEAL_DIR`; without it, `create_seal`, `open_set` and the salt loader raise
`RuntimeError`, and `openings()` returns an empty list. The commitments, set sizes, shifted parameters, key
derivation and opening rules are unchanged, and no registered output changes (PROVENANCE.md, Research Release 10.1;
`tests/test_r10_1_maintenance.py`). The registered code is unchanged under the tags `r9` and `r10`.

## Provenance and redaction
The published files differ from the files of the registered run commit only in comments, docstrings and documents,
plus the layout lines above; every registered output is byte-identical. Redacted files carry a header with the sha256
of the unredacted original; the frozen `PREREG.md` original is kept unchanged in the private repository (its sha256
is the `PREREG_SHA256` constant in `suite.py`, so registered mode refuses to run on the redacted copy). Not
published: the internal review records, the two aborted-launch logs (no driver output; see `DEVIATIONS.md` D1/D2 and
its provenance note) and the original README (replaced by this file). The seal salts are published in
`seal-salts.json`, a byte copy of the seal file read during the registered run. To verify them, check that the
sha256 of each salt equals the matching entry of `COMMITMENTS` in `cf2/sealed.py` and of `PREREG.md` section 10
(command in `REPORT.md` section 9). From them the project re-computed the FINAL primary scores (exploratory,
CPython 3.12 on Linux): every value agreed with the stored one to within 1.2e-16 (largest difference 1.11e-16). The ABL and SHIFTED sets and the
bootstrap p-values and spans were not re-computed; `tools/e11_heldout_recompute.py --full` re-computes them (not
run; estimated at most about 0.9 CPU-hours, REPRODUCING.md).

Provenance notes on unchanged executable strings (kept so that the code stays identical to the registered source):
* `suite.py` line 95: the private repository's run-directory path literal in the
  registered-mode git-dirty filter.
* `cf2/sealed.py` line 22 (r9 and r10): the default seal directory name of the private
  workspace. Removed in r10.1 (see Layout above).

## Running
From the repository root, CPython 3.9, standard library only:

    python3 experiments/E11_architectural_self_improvement/suite.py search --out <scratch dir> --mini   # MINI, design keys only
    python3 -m unittest tests.test_e11_am0041_cf2

`--mini` never produces a registered result. Registered `search`/`confirm`/`transfer` refuse on this tree by design.
