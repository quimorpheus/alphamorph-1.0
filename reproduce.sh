#!/usr/bin/env bash
# Runs E0-E7 (E4: seeds 1-3 of the stored 50; FULL_E4=1 for all 50) and compares each output with the stored expectation. Exit 0 only if every comparison matches.
set -u
cd "$(dirname "${BASH_SOURCE[0]}")"
PY="${PYTHON:-python3}"
fail=0
check() { # name expected-file actual-file
  if cmp -s "$2" "$3"; then echo "MATCH  $1"; else echo "DIFF   $1 ($2 vs $3)"; fail=1; fi
}
T="$(mktemp -d)"
if "$PY" tools/make_synthetic_params.py --check >/dev/null && "$PY" experiments/E1_phantom_close/make_synthetic_stream.py --check >/dev/null; then echo "MATCH  synthetic files equal their generators"; else echo "DIFF   synthetic files differ from their generators"; fail=1; fi
"$PY" experiments/E0_ledger/ledger_demo.py > "$T/e0.json";            check "E0 ledger demo"            experiments/E0_ledger/expected_e0.json "$T/e0.json"
"$PY" experiments/E1_phantom_close/phantom_diagnostic.py > "$T/e1.json"; check "E1 phantom diagnostic"   experiments/E1_phantom_close/expected_e1.json "$T/e1.json"
"$PY" -m degenbrain.lab synth-check --seed 1 > "$T/e2.json"
if "$PY" tools/compare_json.py experiments/E2_lab_selfcheck/expected_e2_seed1.json "$T/e2.json" --rtol 1e-9 >/dev/null; then echo "MATCH  E2 lab synth-check (tolerance 1e-9; byte-identical on the interpreters tested)"; else echo "DIFF   E2 lab synth-check"; fail=1; fi
"$PY" experiments/E3_benchmark_results/verify_results.py > "$T/e3.json"; check "E3 benchmark integrity"  experiments/E3_benchmark_results/expected_e3.json "$T/e3.json"
E4S="1-3"; [ "${FULL_E4:-0}" = 1 ] && E4S="1-50"
if "$PY" experiments/E4_search_controls/run_e4.py --seeds "$E4S" --workers "${WORKERS:-1}" --check-against experiments/E4_search_controls/expected_e4_seeds1-50.json >/dev/null; then echo "MATCH  E4 search controls (seeds $E4S)"; else echo "DIFF   E4 search controls (seeds $E4S)"; fail=1; fi
if "$PY" experiments/E5_benchmark_tables/make_tables.py --check >/dev/null; then echo "MATCH  E5 benchmark tables"; else echo "DIFF   E5 benchmark tables"; fail=1; fi
if "$PY" experiments/E6_brain_core/run_e6.py --check >/dev/null; then echo "MATCH  E6 brain core (expected_e6.json and sample_traces.txt)"; else echo "DIFF   E6 brain core"; fail=1; fi
if "$PY" experiments/E7_interventions/run_e7.py --check >/dev/null; then echo "MATCH  E7 interventions (expected_e7.json and sample_interventions.txt)"; else echo "DIFF   E7 interventions"; fail=1; fi
if "$PY" experiments/E7_interventions/engine_acceptance.py --check --only brainfeed_s7_n60 --only corefeed_s5_n60 >/dev/null; then echo "MATCH  E7 engine acceptance, public side (2 of 9 inputs, both configurations)"; else echo "DIFF   E7 engine acceptance"; fail=1; fi
# E7 engine-driven (pre-registered): one (world, seed) unit, byte-identical with its stored block. Full run (20 units,
# about 10 minutes with 3 workers on CPython 3.14): "$PY" experiments/E7_interventions/run_e7_engine.py --full --workers 3
if "$PY" experiments/E7_interventions/run_e7_engine.py --check-unit planted:1 >/dev/null; then echo "MATCH  E7 engine-driven interventions, unit planted:1 (expected_e7_engine.json)"; else echo "DIFF   E7 engine-driven interventions"; fail=1; fi
if "$PY" experiments/E7_interventions/intervention_acceptance.py --check --only e6_null_s1 >/dev/null 2>&1; then echo "MATCH  E7 intervention acceptance, public side (null world)"; else echo "DIFF   E7 intervention acceptance"; fail=1; fi
if "$PY" tools/engine_replay.py record --n-tokens 40 --log "$T/log.json" --out "$T/rec.json" --every 200 >/dev/null && "$PY" tools/engine_replay.py replay "$T/rec.json" --log "$T/log.json" >/dev/null && ! "$PY" tools/engine_replay.py replay "$T/rec.json" --log "$T/log.json" --engine-seed 7 >/dev/null; then echo "MATCH  engine replay: identical replay accepted, changed seed detected"; else echo "DIFF   engine replay"; fail=1; fi
rm -rf "$T"
[ $fail = 0 ] && echo "ALL EXPERIMENT OUTPUTS MATCH" || echo "MISMATCH"
exit $fail
