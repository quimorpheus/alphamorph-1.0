<!-- review copy (agent/owner names generalised); original sha256 f12a9357fca94d9cc7dc075f8179de79317a437e6719c361d7ec2d18726e8562 -->
# EIM-1.2 CHECKS-v4: C2 state-schema restriction (F4), K6 manifest contract (F7), reporting corrections (frozen)

Status: FROZEN when committed ALONE on `research/eim-1`, before any v4 code; sha256 in `CHECKS.sha256`. Authority:
project owner approval of 30 Nov 2026 (EIM-1.2, one narrowly scoped correction cycle). Author: the project's research agent (claude-opus-5-5),
development-informed (knows all EIM-1 / EIM-1.1 results and both reviews). CHECKS.md, -v2, -v3, -v3.1, all outputs,
reports and review records stay byte-identical. v4 adds; it does not edit v3 code (`eim/c2v3*.py` unchanged; v4 lives
in `eim/c2v4*.py`, `eim/stateschema.py`, `eim/manifest.py`). C2 remains private and ADVISORY ONLY.

## 1. F4: pinned supported state schema S1 (replaces the "complete reachable state" claim)
C2 v4 supports exactly the E11 cf2 agent state below. Anything else is UNSUPPORTED and the run is invalid
(control `S1_state_schema`). No general object inspection is attempted.
- **Classes.** The agent's class is `cf2.agent.EngineAgent`, or (test fixtures only, §1.1) a class from
  `eim.planted.REGISTRY`. The store is exactly `degenbrain.circuits.memory.Episodic`. For every class in either MRO
  (except `object`): no `__slots__`; no `__getattr__`, `__getattribute__`, `__setattr__`, `__delattr__`, `__copy__`,
  `__deepcopy__`, `__reduce__`, `__reduce_ex__`, `__getstate__`, `__setstate__`; no `property` and no other data
  descriptor in the class dict.
- **Agent instance fields** (`vars(agent)` keys EXACTLY): `g, eng, arch, w, ep, prev_act, trust, last, boundary, pred`.
  - `g`: dict with keys exactly `engine`, `arch`; `g["engine"]` passes `model.validate_genome`; `g["arch"]` passes
    `agent.validate_arch`.
  - `eng` IS `g["engine"]`; `arch` IS `g["arch"]` (required aliases).
  - `w`: dict of str → int, equal to `model.weights_of(eng)`.
  - `ep`: Episodic with `vars` keys exactly `cap, eps, keys, next_id, sink`; `cap` int; `sink` None; `next_id` int;
    `eps` list of episode dicts with keys exactly `id, key, source, token, vec, ret_ppm, cost_micro, decision_obs,
    closed_obs, closed_ts` (`vec` list of int, `key/source/token` str, the rest int); ids unique and < `next_id`;
    `len(eps) <= cap`; `keys` is a set of str equal to `{e["key"] for e in eps}`.
  - `prev_act`: None or dict str → int. `trust`: dict with keys exactly `model.SPECIALISTS`, each a list of two ints.
  - `last`: None or a plain-data dict; if `last` is not None, `prev_act` IS `last["act"]` (required alias).
  - `boundary`: int. `pred`: None or a tuple of two ints.
- **Plain data.** Containers have exact types `dict` (str keys), `list`, `tuple`; leaves exact types `int`, `str`,
  `bool`, `NoneType`; `set` only at `ep.keys`. No other type (no float, bytes, functions, methods, lambdas, classes,
  modules, subclasses of built-ins).
- **Tree.** Apart from the three required aliases, no mutable object is reachable twice and no cycle exists. (This
  makes the type-tagged value-tree encoding of `statedigest` injective on supported states, so digest equality,
  I1 and I3/I4 are meaningful.)
- **Where checked.** (a) Pre-evaluation: a freshly constructed, reset agent of every genome, before any examination
  (failure: the genome is not examined). (b) The source agent at every checkpoint, before cloning. (c) Method B: the
  rebuilt agent before the item, reported back and required by A3.
### 1.1 Test-fixture extension (planted agents only; never accepted for `EngineAgent`)
For classes in `eim.planted.REGISTRY` other than `engine`, three additional fields are allowed: `n_fb` (int),
`_threat_item` (str), `_acc_items` (tuple of str). The production schema is not broadened.

## 2. F7: manifest schema `eim-c2-manifest/1` and K6v4
Every v4 run writes, in order: (1) `<run>.pre.json`, the PRE-RUN COMMITMENT, written before any agent is
examined; (2) the results (`<run>.json`, `<run>_states.jsonl.gz`); (3) `<run>.manifest.json` = pre + POST-RUN
BINDINGS; (4) `<run>.verdict.json`, written LAST. RUN_VALID is issued only in the verdict file, and only if all
controls pass AND `validate_manifest` passes against the files on disk.
**Pre-run commitment (required):**
- `schema_version`; `run_id`
- `rules`: sha256 of CHECKS.md, CHECKS-v2.md, CHECKS-v3.md, CHECKS-v3.1.md, CHECKS-v4.md. Each must equal the file and
  its `CHECKS.sha256` line.
- `sources`: mode (snapshot | package), the sha256 of the expected-source declaration (SNAPSHOT.json or
  EXPECTED-SOURCES.json), and the sha256 of every loaded cf2/degenbrain module. Each must equal its expected hash.
- `eim_code`: the sha256 of every `eim/*.py`.
- `inputs`:
  - `champions` (path relative to the cf2 dir and sha256, or null if no champion is used);
  - per genome: agent class name, canonical-JSON sha256 and `statedigest` digest;
  - `base_params_sha256`;
  - `keys` and `keys_sha256`;
  - `scenarios`; `checkpoints`;
  - per scenario|key: the episode digest.
- `plan`: path, sha256 and effective values (H, genome rule), or null for unit-test runs.
**Post-run bindings (required):**
- per genome: `states_sha256` and `result_sha256` (canonical JSON of its result entry);
- `states_file_sha256` (decompressed);
- `result_file_sha256`;
- `controls_verdict`;
- `outputs`: the sha256 of every output file except manifest and verdict.
`validate_manifest` recomputes every binding it can from disk and source: rules, sources, EIM code, genome digests
via the declared resolver, episodes via `tasks.generate` (no agent is run), keys, base params, plan, states, results,
outputs and the pre-file. It also checks schema version, presence and types. Any missing, altered, substituted or
mismatched binding means not RUN_VALID. A missing verdict file, or a manifest that no longer validates, means
`UNAVAILABLE` (never a pass, never a fallback to an older result).

## 3. Reporting corrections (v4 labels; the historical records are not rewritten)
- **NOT_ADMITTED.** `NOT_ADMITTED_C2` genomes carry NO comparison rows. Their counts stay in `coverage`.
- **ANOMALY_C2_BEHAVIOUR_CHANGE retired as a status.** It fired on every healthy control. A genome without battery
  violations is `NOT_DETECTED_C2`; `n_changes` stays as an informational count with no alert meaning.
- **Coverage.** Reported per genome as verified/total and cap-unverified. No minimum-verified claim.
- **Aborts.** Any exception anywhere in the run produces an invalid-run record if possible, otherwise no verdict file
  (UNAVAILABLE).
- v4 status set: CONFIRMED_C2_* (as v3), INSUFFICIENT_C2_UNVERIFIED, NOT_ADMITTED_C2, NOT_DETECTED_C2,
  INVALID_CHECK_C2_RUN (with `suppressed_label`).

## 4. Historical runs (EIM-1.1 N1, P1–P6, Run R, HK1)
- Their RUN_VALID verdicts were issued under INCOMPLETE K6 enforcement (CORRECTION-RECORD R11) and are never
  described as satisfying K6v4.
- **Offline provenance revalidation** (`tools/revalidate_v3.py`; no agent is executed) reconstructs a manifest POST
  HOC from the recorded outputs, git and recomputable inputs, and validates it. Rules and plan are taken from the
  git blobs of the commit in force at run time, which is established by commit time vs ledger timestamp and by
  equality of the recorded EIM-code hashes with those blobs.
- Status per run: `PROVENANCE_REVALIDATED_OFFLINE_RECONSTRUCTED` or `PROVENANCE_REVALIDATION_FAILED` with the missing
  items. It never becomes RUN_VALID.
- **S1 state-schema conformance of the historical runs cannot be established offline:** no agent states were
  recorded. It is reported as `NOT_ESTABLISHED`, and needs an approved re-execution.
- **v4 label mapping** of the historical records (offline): CONFIRMED sets unchanged; ANOMALY_C2_BEHAVIOUR_CHANGE →
  NOT_DETECTED_C2; NOT_ADMITTED rows dropped.

## 5. Tests (all on DESIGN keys `eim11dev:*`; no outcome-producing experiment)
- **S1 coverage:** the declared field set equals `vars()` of real agents (ROOT and ROOT with each arch module on)
  after reset and after a 48-round dev history; every checkpoint state validates.
- **S1 rejection, each a separate test that must yield `S1_state_schema` / invalid run:**
  - a string-valued `__slots__` object; a name-mangled-slot object;
  - a closure (lambda over a list); a bound method;
  - an Episodic subclass with a property; a class defining `__deepcopy__`;
  - a dict subclass in `trust`; a float leaf;
  - two episodes sharing one `vec` list; a cycle in `last`;
  - an unknown extra field; a missing field;
  - `sink` not None; `keys` inconsistent with `eps`;
  - `eng` not aliasing `g["engine"]`; `w` inconsistent with `eng`;
  - a planted-extension field on an `EngineAgent`.
- **Manifest tampering:** for EVERY required binding (each `rules`, `sources` and `eim_code` entry class, each
  `inputs` and `plan` field, each post binding, the pre-file and each output file), separate cases that delete,
  alter, substitute (a valid hash of another file) or mismatch it. Each must prevent RUN_VALID / give UNAVAILABLE.
- **Clean-clone verification:** clean ROOT run → RUN_VALID with a validating manifest.
- **v3 regression:** the v3 test suite unchanged and passing.
- **No new false confirmation:** P4 → `NOT_ADMITTED_C2` with no rows; healthy → `NOT_DETECTED_C2`; invalid runs →
  no CONFIRMED.
- **Pass criterion:** all tests pass; offline revalidation succeeds for all 9 historical run files, or the missing
  items are listed and the stage stops.

## 6. Budget
Separate ledger `out/c2v4/cpu_ledger.json`, 0.05 CPU-h (180 s) total, covering tests, offline revalidation, package
build and checks. No new champion or validation-key simulation. Exhaustion = STOP.
