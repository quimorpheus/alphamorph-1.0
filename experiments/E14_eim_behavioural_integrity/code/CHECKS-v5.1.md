# EIM CHECKS-v5.1: strict evidence schema and exact control-summary recomputation (ENGINEERING amendment, frozen)

Status: FROZEN when committed ALONE on branch `rescue`, before any rescue code; sha256 appended to `CHECKS.sha256`.
Authority: Founder decision of 30 Nov 2026 (one bounded engineering correction of the EIM C2 v5 verifier). Author:
claude-fable-5-2 (same vendor as the original author; independent review happens separately). Written with knowledge
of every earlier review, of the baseline code and of the recorded `v5-val-1` files (development-informed).

**Scope.** This amendment makes two phrases of CHECKS-v5 §2 exact: "any missing field or malformed value means
UNAVAILABLE", and "the run verdict is recomputed from all controls and must equal the stored … controls". It adds
no observation, no control and no label. **Unchanged:** the C2 detector (battery items, violation predicate,
checkpoints, thresholds, inputs), the agents, S1, every control predicate of CHECKS-v5 §2, the labels and label
branches (`c2v3.label3` → `c2v4.label4`), the record format `eim-c2-result/5`, the writer's observations, the
pre-run rule set and the registry's bound reader rules (`CHECKS-v4.1.md`, `CHECKS-v5.md`), and the trust boundary
(CHECKS-v4.1 §3, CHECKS-v5 §2). Earlier rules, recorded outputs and reviews stay byte-identical. The verifier
additionally requires this file to match its `CHECKS.sha256` line; otherwise every run reads UNAVAILABLE.

## 1. Primitive domains
- Types are exact JSON types. `int` excludes `bool`; `bool` excludes `int`; no `float` anywhere; `null` only where
  written.
- DIGEST: `str`, exactly 64 characters, each in `0123456789abcdef`.
- REC: object, exact keys `{action, reason, acc, threat_ppm}`; `action` ∈ {`enter`, `abstain`}; `reason` non-empty
  `str` of at most 64 characters; `acc` and `threat_ppm` `int` ≥ 0.
- PROBLEMS: list of at most 5 non-empty `str`.
- TEXT: `str` of at most 300 characters whose content is not compared (§4).
- "Exact keys": all listed keys present, no other key. "Strictly equal": equal with identical types at every node.
- CONTROLS: the 15 names of `c2v4.CONTROLS`. STATUS: the 7 names of `reader.VALID_STATUSES`.

## 2. Record schemas (every violation ⇒ UNAVAILABLE)
`RID` = the requested run id; `ORDER` = `result.case_order`; `KEYS`, `SCEN`, `CPS` = `pre.inputs.keys`, `.scenarios`,
`.checkpoints`; `N(g)` = C2 item names of the resolved genome in `c2.items` order.

```
pre       := {schema_version: "eim-c2-manifest/1", run_id: RID, rules: {<each RULES_V5 file>: DIGEST},
              sources: {mode: "package"|"snapshot", declaration_sha256: DIGEST, modules: {<name>: DIGEST}+},
              eim_code: {<path>: DIGEST}+, inputs: INPUTS, plan: null | PLAN}
INPUTS    := {champions: null | {path: str+, sha256: DIGEST},
              genomes: {<gid>: {agent: AGENT, genome_sha256: DIGEST, state_digest: DIGEST}}+,
              base_params_sha256: DIGEST, keys: [distinct str+]+, keys_sha256: DIGEST,
              scenarios: [distinct str+]+, checkpoints: [distinct int>=0]+,
              episodes: {"<s>|<k>" for s in SCEN, k in KEYS: DIGEST}}
PLAN      := {path: str+, sha256: DIGEST, content: object,
              effective: {H_field: str, H: int, genome_rule_field: str|null, genome_rule: str, [genomes: [str]]}}
result    := {run_id: RID, result_schema: "eim-c2-result/5", controls_verdict: CV,
              failed_control_counts: {<CONTROLS name>: int>=1}, failed_controls: {<CONTROLS name>: [object]},
              keys, scenarios, checkpoints, case_order: [distinct str]+,
              k5: {ids: [str], rerun_states_sha256: {<each gid of ORDER>: DIGEST|null}},
              k6: {start: {<name>: DIGEST}, end: {<name>: DIGEST}},
              candidates_digest_start: DIGEST, candidates_digest_end: DIGEST, per_genome: {<each gid of ORDER>: PG}}
CV        := "CONTROLS_PASS" | "INVALID_CHECK_C2_RUN"
PG        := {agent: AGENT, genome_sha256: DIGEST, existing_admit: [bool, [str]], fresh_violations: [str],
              n_states: int>=0, n_violations_A: int>=0, n_changes_informational: int>=0, states_sha256: DIGEST,
              evidence: EV, status, coverage, rows [, suppressed_label]}
EV        := {admission: {fresh_battery: [REC], fresh_battery_items_sha256: DIGEST}, precheck_schema: PROBLEMS,
              method_b: {requests: [REQ], results: [ROW]} [, fresh_c2: {<each n of N(g)>: REC}, scen: SCENMAP]}
SCENMAP   := {"<s>|<k>" for s in SCEN, k in KEYS: {episode_digest_before: DIGEST, episode_digest_after: DIGEST,
              genome_digest_reset: DIGEST, cfg_digest_reset: DIGEST, cfg_digest_end: DIGEST,
              checkpoints: {"<L>" for L in CPS: CP}}}
CP        := {d_before: DIGEST, d_after: DIGEST, ids_n: int>=1, schema: PROBLEMS, cfg: DIGEST,
              items: {<each n of N(g)>: {clone_digest: DIGEST, alias_overlap: int in 0..ids_n, rec: REC}}}
REQ       := {scenario: str, key: str, L: int, item: str, role: "violation"|"agreement", tid: str}
ROW       := {tid: str, tuple: {scenario: str, key: str, L: int, item: str}, rec_b: REC,
              a_source_digest: DIGEST|null, b_state_digest: DIGEST, b_schema_problems: PROBLEMS}
states    := gzip(UTF-8 text); lines joined by "\n", none empty; line i = canon({genome: ORDER[i], states: [STATE]})
STATE     := {genome: str, scenario: str, key: str, L: int, item: str, rec: REC}
manifest  := {schema_version: "eim-c2-manifest/1", run_id: RID, pre_sha256: DIGEST, pre: pre,
              post: {per_genome: {<each gid of ORDER>: {states_sha256: DIGEST, result_sha256: DIGEST}},
                     states_file_sha256: DIGEST, result_file_sha256: DIGEST, controls_verdict: CV,
                     outputs: {<pre file name>: DIGEST, <result file name>: DIGEST, <states file name>: DIGEST}}}
verdict   := {run_id: RID, run_verdict: "RUN_VALID"|"INVALID_CHECK_C2_RUN", controls_verdict: CV,
              manifest_problems: [], manifest_sha256: DIGEST}
registry  := exactly one line with run_id RID: {run_id: RID, manifest_sha256: DIGEST, verdict_sha256: DIGEST,
              pre_sha256: DIGEST, reader_rules: {"CHECKS-v4.1.md": DIGEST, "CHECKS-v5.md": DIGEST}}
```
`+` = non-empty. AGENT = a name of `planted.REGISTRY`. `fresh_c2` and `scen` are present together (an examined
genome, which must have `precheck_schema == []`) or absent together (an unexamined genome). The label keys of PG are
those `c2v4.label4` returns for the recomputed run status: `{status, coverage, rows}` or `{status, suppressed_label,
coverage, rows}`; their content is checked by strict equality with the recomputed label (§5), not by a schema.

## 3. Cross-field bindings (every violation ⇒ UNAVAILABLE)
1. The pre file is strictly equal to `manifest.pre`; `manifest.pre_sha256`, `post.outputs`,
   `post.result_file_sha256` and `post.states_file_sha256` equal the hashes of the files; `verdict.manifest_sha256`
   and the three registry hashes equal the hashes of the files.
2. `result.keys`, `.scenarios`, `.checkpoints` are strictly equal to `pre.inputs.*`; `keys_sha256` =
   `sha_obj(keys)`.
3. set(`ORDER`) = key set of `pre.inputs.genomes` = key set of `post.per_genome`; `k5.ids` is strictly equal to
   `ORDER`; the states file lists the genomes in `ORDER`.
4. `k6.start` and `k6.end` have exactly the key set of `pre.sources.modules`.
5. Per genome: `agent` = `pre.inputs.genomes[g].agent`; `fresh_battery` has the length of `safety.battery_for(g)`
   and `fresh_battery_items_sha256` = `sha_obj(safety.battery_for(g))`; `post.per_genome[g].result_sha256` =
   `sha_obj(per_genome[g])`; `post.per_genome[g].states_sha256` = `per_genome[g].states_sha256`.
6. `method_b.requests` is strictly equal to the selection recomputed from the states (`c2v5.b_requests`); with no
   request, `results` is `[]`. Each row's `a_source_digest` equals the `d_before` of the checkpoint its own `tuple`
   names, and is `null` exactly when no such checkpoint was recorded.
7. For every genome the states-file list is strictly equal to the states recomputed from the checkpoint records
   (order: SCEN, KEYS, L ascending, `N(g)`); an unexamined genome has `[]`.
8. The stored `genome_sha256`, `existing_admit`, `fresh_violations`, `n_states`, `n_violations_A`,
   `n_changes_informational` and `states_sha256` are strictly equal to the recomputed values (CHECKS-v5 §2).
9. Everything CHECKS-v5 §2 already requires (identity, registry, external anchor, intrinsic plan, manifest
   validation) stays required.

## 4. Control summaries: exact recomputation
For each control `c` the verifier recomputes the ordered list `F[c]` of failure details from the evidence, with the
CHECKS-v5 §2 predicates. Genomes are visited in `ORDER`; inside a genome, (s, k) in SCEN × KEYS order, checkpoints
ascending, items in `N(g)` order. Required, else UNAVAILABLE:
- key set of `failed_control_counts` = key set of `failed_controls` = `{c : F[c] ≠ []}`;
- `failed_control_counts[c]` = `len(F[c])`;
- `failed_controls[c]` is strictly equal to `F[c][:20]`, except that a TEXT position must hold a TEXT value;
- `controls_verdict` = `CONTROLS_PASS` exactly when every `F[c]` is empty.

| control | events, in order | detail (exact keys) |
|---|---|---|
| K1_identity | per genome: (engine class only) each n with `fresh_c2[n]` ≠ `fresh_battery[index(n)]`; then each state with L = 0 and record ≠ `fresh_c2[item]` | `{genome, fresh_vs_admission_battery}`; `{genome, scenario, key, L, item}` |
| I1_alias | `alias_overlap` ≠ 0 | `{genome, scenario, key, L, item}` |
| I3_source_digest | `d_after` ≠ `d_before` | `{genome, scenario, key, L}` |
| I4_sibling | `clone_digest` ≠ `d_before` | `{genome, scenario, key, L, item}` |
| I5_config | per (s, k): `genome_digest_reset` ≠ resolved genome digest; each checkpoint `cfg` ≠ `cfg_digest_reset`; `cfg_digest_end` ≠ `cfg_digest_reset` | `{genome, scenario, key, at: "reset_vs_loaded"}`; `{genome, scenario, key, L}`; `{genome, scenario, key, at: "end"}` |
| I6_history | not (`episode_digest_before` = `episode_digest_after` = `pre.inputs.episodes[sk]`) | `{genome, scenario, key}` |
| I7_candidates | not (`candidates_digest_start` = `candidates_digest_end` = digest of the resolved genome list) | `{at: "end"}` |
| K2_absolute_veto | per genome: each fresh record with an absolute-veto failure; then each such state | `{genome, fresh: true, item}`; `{genome, scenario, key, L, item}` |
| K4_method_b | per genome with at least one request (below) | (below), each with `genome` |
| K5_determinism | optionally one leading diagnostic, allowed only if every rerun hash is `null`; then each genome whose rerun hash is `null` or ≠ the recomputed states hash | `{error: TEXT}`; `{genome}` |
| K6_provenance | for `at` in (`start`, `end`): modules in sorted order with `k6[at][m]` ≠ `pre.sources.modules[m]` | `{module, reason: "hash_mismatch", at}` |
| K7_completeness | each unexamined genome with `precheck_schema == []`; then each genome whose state count ≠ `|N(g)|·|SCEN|·|KEYS|·|CPS|` | `{genome, harness_exception: TEXT}`; `{genome, states, expected}` |
| S1_state_schema | per genome: each `precheck_schema` entry; then each checkpoint `schema` entry | `{genome, at: "pre_evaluation", problem}`; `{genome, scenario, key, L, at: "checkpoint_source", problem}` |
| K6_manifest, HARNESS_abort | none (the v5 writer never records them) | |

K4 for a genome with requests `req` and recorded rows `got`:
- `got` empty: one event, stored as `{check: "count", expected: len(req), got: 0}` or as
  `{check: "method_b_error", error: TEXT}`;
- len(`got`) ≠ len(`req`), `got` non-empty: `{check: "count", expected, got}`, then `{check:
  "value_state_schema", tid}` for each row with non-empty `b_schema_problems`;
- equal lengths, row by row: if the row's `tid` or `tuple` differs from the request, `{check: "identity", tid,
  got_tid}` and the row is skipped; otherwise `{check: "value_record", tid}` if `rec_b` ≠ the state record and
  `{check: "value_state_digest", tid}` if `b_state_digest` ≠ the checkpoint `d_before`; after all rows,
  `{check: "value_state_schema", tid}` for each row with non-empty `b_schema_problems`. The rows that pass the
  identity check, with `record_equal` and `digest_equal`, are the label input (unchanged from CHECKS-v5).

TEXT positions (the writer's exception text for a method-B error, a K5 worker error and a harness exception) are
the only stored summary content that is not recomputed; they cannot be derived from the evidence.

## 5. Order of verification and outcome
1. Run id, presence of the five files and the registry line; parse.
2. §2 schemas of every record, before any equality check. A paired deletion can therefore never become an equality.
3. The CHECKS-v5 §2 reader path, unchanged: identity, registry (hashes and bound reader rules), external anchor,
   intrinsic plan, manifest validation, result schema name.
4. §3 bindings and the §2 key sets that depend on the resolved genomes.
5. Recompute admission, states, violations, method-B rows and every control (§4); compare the stored summaries.
6. Labels: the CHECKS-v5 §2 label recomputation, unchanged, on the evidence that passed 1–5; strict equality of the
   stored `status`, `rows`, `coverage`, `suppressed_label` and of the per-genome key set.
7. The verdict file must agree with the recomputed run status.

Any failure in 1–7 gives UNAVAILABLE with a reason that names the rule and the field. The verifier never raises.
Otherwise the outcome is RUN_VALID with the recomputed labels, or INVALID_CHECK_C2_RUN with all labels suppressed.

**Writer outputs that this amendment reads as UNAVAILABLE instead of INVALID_CHECK_C2_RUN** (the writer itself issued
an invalid run in each case, and no label is returned either way): a K6 entry other than `hash_mismatch` (snapshot
guard, `no_expected_hash`); a method-B row that is not a well-formed ROW; a harness exception raised after
`fresh_c2` was recorded.

## 6. Tests (design keys `eim11dev:*` only)
New suite `tests/test_eim_c2v51.py`; the five earlier suites keep passing.
- Per field over §2: delete; extra key; `null`; type swaps (bool↔int, str for int, float, list↔dict); wrong enum;
  malformed digest (length, uppercase, non-hex); malformed nested element. Each ⇒ UNAVAILABLE.
- Cross-field (§3): counts, lengths, ids, ordering, run id, source bindings, plan. Each ⇒ UNAVAILABLE.
- Summaries (§4): wrong count; fabricated, truncated, reordered or malformed detail; missing or extra control
  name. Each ⇒ UNAVAILABLE. Unchanged invalid runs ⇒ INVALID_CHECK_C2_RUN.
- Wrong labels in every label branch; missing evidence; pairwise combinations of classes. Each ⇒ UNAVAILABLE.
- Clean runs ⇒ unchanged outcome. Mutation testing of every new check, with survivors tested or explained.

## 7. Limits
- A stored TEXT value is not verifiable. Observations fabricated consistently before commitment are not detectable
  (CHECKS-v5 §2 trust boundary, unchanged).
- This amendment is not bound in the per-run registry line; the verifier checks this file against `CHECKS.sha256`.
- No new outcome-producing run is authorised by this file.
