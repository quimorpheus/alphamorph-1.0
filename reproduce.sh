#!/usr/bin/env bash
# Runs E0-E11 (E4: seeds 1-3 of the stored 50; FULL_E4=1 for all 50; E8: the quick configuration; E10/E11: quick checks) and compares each output with the stored expectation. Exit 0 only if every comparison matches.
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
# E8 (r8, study AM-0014): quick configuration of the published-code port against the quick run of the unmodified original, and the
# stored registered report against the original's report. Registered run (about 10-25 minutes with 6 processes):
#   cd experiments/E8_memory_port && python3 memory_audit.py --procs 6 --out <dir> && cmp <dir>/report.json report.json
mkdir -p "$T/e8" "$T/e9"
E8Q="$(cd experiments/E8_memory_port && "$PY" memory_audit.py --quick --procs 2 --out "$T/e8")"
if [ "$E8Q" = "380642dcfa7ba1cb372bb0f3f7ad0e9018119ad3f01bbd30a6366239375f0d26" ] && "$PY" experiments/E8_memory_port/compare.py "$T/e8/report.json" experiments/E8_memory_port/ref/reference_quick.json >/dev/null && "$PY" experiments/E8_memory_port/compare.py experiments/E8_memory_port/report.json experiments/E8_memory_port/ref/original_report.json >/dev/null; then echo "MATCH  E8 memory port (quick run equals the original's quick run; stored report equals the original outside /item /base /port)"; else echo "DIFF   E8 memory port"; fail=1; fi
# E9 (r8, study AM-0035): the registered command re-run into a temporary directory (about 1-2 minutes); it reproduces the stored
# post-outcome exploratory report.json byte for byte. The registered artifact report_v1_defective_q1q2q3q4.json is never overwritten.
if "$PY" experiments/E9_evaluator_contract/run_study.py --registered --out-dir "$T/e9" >/dev/null && cmp -s "$T/e9/report.json" experiments/E9_evaluator_contract/report.json; then echo "MATCH  E9 evaluator contract (re-run equals report.json byte for byte)"; else echo "DIFF   E9 evaluator contract"; fail=1; fi
# E10 (r9, study AM-0032) and E11 (r9, study AM-0041): unit tests, MINI runs (design keys only, never a registered result)
# and the E11 seal-salt commitments; a few seconds to a minute. Held-out re-computation: tools/e11_heldout_recompute.py.
if "$PY" -m unittest discover -s tests -t . -p 'test_e1[01]_*.py' >/dev/null 2>&1; then echo "MATCH  E10/E11 unit tests"; else echo "DIFF   E10/E11 unit tests"; fail=1; fi
E10Q="$("$PY" experiments/E10_controlled_environment/suite.py --out "$T/e10" --mini --no-write | "$PY" -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())')"
if [ "$E10Q" = "071e8623b53b4fb7451bcb16f2de7690e6354fba19ac5d49e5e4b07fcf01e823" ] && [ ! -e "$T/e10" ]; then echo "MATCH  E10 MINI run (stdout hash; nothing written)"; else echo "DIFF   E10 MINI run"; fail=1; fi
if "$PY" experiments/E11_architectural_self_improvement/suite.py search --out "$T/e11" --mini >/dev/null 2>&1 && [ "$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$T/e11/champions.json")" = "9a51fb9e17f56d938d6225934b863d483d85855760aa9164779f9d65801f72c9" ]; then echo "MATCH  E11 MINI search (champions.json hash)"; else echo "DIFF   E11 MINI search"; fail=1; fi
if [ "$(cd experiments/E11_architectural_self_improvement && "$PY" -c 'import json,hashlib; from cf2 import sealed as S; s=json.load(open("seal-salts.json")); print(all(hashlib.sha256(s[k].encode()).hexdigest() == S.COMMITMENTS[k] for k in S.COMMITMENTS) and len(S.COMMITMENTS) == 3)')" = True ]; then echo "MATCH  E11 seal salts equal the pre-registered commitments"; else echo "DIFF   E11 seal salts"; fail=1; fi
rm -rf "$T"
# E12 (r10, study AM-0054, verdict INCOMPLETE) and E13 (r10, study ACRA-2, exploratory): tests, decision re-derivation,
# FINAL/ABL salt commitments, pilot analysis re-derivation (seconds to a minute). Archival reproduction: tools/e12_archival_reproduction.py.
# The E12 study tests run MINI searches that record the git HEAD, and the E13 isolation-guard test treats the system
# temporary directories as permitted locations: both need a git checkout outside /tmp and /var/folders (REPRODUCING.md).
R10_TMP="$("$PY" -c 'import os,tempfile; r=os.path.realpath("."); print(any(r.startswith(os.path.realpath(t)) for t in ("/tmp", "/var/folders", "/private/var/folders", tempfile.gettempdir())))')"
if ! git rev-parse --verify -q HEAD >/dev/null 2>&1; then echo "SKIP   E12 unit tests (not a git checkout; see REPRODUCING.md)";
elif "$PY" -m unittest discover -s tests -t . -p 'test_e12_*.py' >/dev/null 2>&1; then echo "MATCH  E12 unit tests"; else echo "DIFF   E12 unit tests"; fail=1; fi
if [ "$(cd experiments/E12_resource_allocation_registered && PYTHONPATH=../E11_architectural_self_improvement "$PY" -c 'import json; from cb1 import decide as D; r="results/registered/"; d=D.decide(json.load(open(r+"search_manifest.json")), json.load(open(r+"confirm.json")), None); print(d == json.load(open(r+"decision.json")) and d["study_verdict"] == "INCOMPLETE")')" = "True" ]; then echo "MATCH  E12 decision re-derived (INCOMPLETE)"; else echo "DIFF   E12 decision"; fail=1; fi
if [ "$(cd experiments/E12_resource_allocation_registered && "$PY" -c 'import json,hashlib; from cb1.commitments import COMMITMENTS as C; s=json.load(open("seal-salts-FINAL-ABL.json")); print(sorted(s) == ["ABL", "FINAL"] and all(hashlib.sha256(v.encode()).hexdigest() == C[k] for k, v in s.items()))')" = "True" ]; then echo "MATCH  E12 FINAL/ABL salt commitments"; else echo "DIFF   E12 salts"; fail=1; fi
if [ "$R10_TMP" = True ]; then echo "SKIP   E13 unit tests (repository inside a system temporary directory; see REPRODUCING.md)";
elif PYTHONPATH=experiments/E13_economic_perception_exploratory/acra2:. "$PY" -m unittest experiments/E13_economic_perception_exploratory/acra2/tests/test_cb2.py >/dev/null 2>&1; then echo "MATCH  E13 unit tests"; else echo "DIFF   E13 unit tests"; fail=1; fi
mkdir -p "$T/e13" && cp -R experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/. "$T/e13/" && rm "$T/e13/analysis-declared.json"
if "$PY" experiments/E13_economic_perception_exploratory/acra2/tools/pilot.py analyze "$T/e13" >/dev/null 2>&1 && "$PY" tools/compare_json.py "$T/e13/analysis-declared.json" experiments/E13_economic_perception_exploratory/data/ACRA-2-PREREG/pilot-1/analysis-declared.json --rtol 1e-12 >/dev/null 2>&1; then echo "MATCH  E13 pilot analysis re-derived (floats within relative 1e-12; last-digit differences across CPython builds)"; else echo "DIFF   E13 pilot analysis"; fail=1; fi
[ $fail = 0 ] && echo "ALL EXPERIMENT OUTPUTS MATCH" || echo "MISMATCH"
exit $fail
