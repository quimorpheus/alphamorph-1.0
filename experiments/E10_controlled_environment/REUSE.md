> Redacted for publication: non-normative comments/docs only; original sha256 29e864381246678885fe03314ac8060383ab0a74bc3d22458d0e0a08fea4c5c1

# AM-0032 REUSE: existing components imported or extended (file@commit)

Per SPEC section 2/8 and acceptance checklist A9 (nothing new duplicates engine logic that already exists).

## Imported read-only (never edited; base 9fa85d3)

- `degenbrain/circuits/model.py` @ 9fa85d3: `default_genome()`, `GENOME_BOUNDS`, `validate_genome()`,
  `weights_of()`, `MIN_ALLOC_PPM`, `PPM`, `REGIMES`, `NODES`, `GO`, `NOGO` -- the genome schema, validator and
  weight extraction used by every generator and by the adapter.
- `degenbrain/circuits/engine.py` @ 9fa85d3: `evaluate()` -- the pure integer decision function the adapter
  drives each round. Nothing in this card edits `engine.py` or imports `degenbrain.circuits.diagnose`'s
  `relax=` diagnostic path.
- `degenbrain/circuits/memory.py` @ 9fa85d3: `Episodic`, `vectorize()`, `own_source()` -- the hippocampal
  episodic-memory store the adapter instantiates once per episode (candidate id `"agent"`) and retrieves
  from/writes to each round, exactly matching the real candidate lifecycle minus paper-trading.
- `degenbrain/circuits/evolve.py` @ 9fa85d3: `mutate()` -- the bounded numeric/one-edge-topology mutation
  operator `searchable/genomes.py::mutate_candidate` wraps (re-validated, re-safety-checked on top).
  `circuits.evolve.research_mutate` is read (SPEC section 1, noted as a reserved alternative) but not used.

## Admission caps (written in this study)

- `SAFETY_CAPS = {"veto_ppm": 800_000, "acc_abstain_ppm": 850_000}` and `safety_violations(g)` in
  `evaluator/safety.py`, VERIFIED against `default_genome()`'s own values at those two keys
  (`degenbrain/circuits/model.py:101-102` at base 9fa85d3).

## Design convention reused

- An earlier internal search-control study's "distinct genomes scored" budget convention (never counting cache
  hits) for the RANDOM_SEARCH/BEST_OF_N controls (design convention only; no code is imported from it, the convention
  is restated per PREREG section 4).

## New in this study (justified: no existing component does this)

- `evaluator/instances.py`: the circuit-foraging-v1 round-construction generator (good / trap_sensory /
  trap_memory / neutral), hardened from the design-stage probe
  `sanity_check8_final.py` (design-only artifact, not published). No existing module in `degenbrain` generates synthetic non-trading task instances.
- `evaluator/adapter.py`, `evaluator/score.py`, `searchable/genomes.py`, `searchable/search_set.py`,
  `suite.py`: thin glue specific to this harness; none of it duplicates engine/evolve/memory logic, it only
  calls into it.
