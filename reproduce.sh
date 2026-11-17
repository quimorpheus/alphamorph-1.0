#!/usr/bin/env bash
# Runs E0-E3 and compares each output with the stored expectation. Exit 0 only if every comparison matches.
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
rm -rf "$T"
[ $fail = 0 ] && echo "ALL EXPERIMENT OUTPUTS MATCH" || echo "MISMATCH"
exit $fail
