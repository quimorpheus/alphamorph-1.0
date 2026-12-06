#!/bin/bash
# Mutation check: each mutant of the Solidity port must be DETECTED (mismatch>0) by the quick differential suite.
# Shows the differential tests are not vacuous. Uses a scratch copy; the real src/ is never modified.
set -u
POC="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PY:-python3}"
RPC=http://127.0.0.1:18777
KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
OUT="$POC/results/mutants"
mkdir -p "$OUT"
: > "$OUT/summary.tsv"
mutants=(
  "fdiv_to_trunc_in_sensory|s/return _clamp(_fdiv(3 \* flow/return _clamp((3 * flow/; s/+ prov, 10), 0, PPM);/+ prov) \/ 10, 0, PPM);/"
  "noisy_or_unsorted|s/while (j > 0 && v\[j - 1\] > k)/while (false)/"
  "route_tie_prefers_later_channel|s/if (sal\[c\] > best) {/if (sal[c] >= best \&\& sal[c] > 0) {/"
  "hippo_threshold_off_by_one|s/if (neff < 2 \* PPM) return;/if (neff <= 2 * PPM) return;/"
  "shunting_inhibition_removed|s/_fdiv(_clamp(e + exc\[n\], 0, PPM) \* PPM, PPM + inh\[n\])/_clamp(e + exc[n], 0, PPM)/"
  "acc_gate_strict|s/else if (act\[6\] >= x\[I_G + 11\]) why = 3;/else if (act[6] > x[I_G + 11]) why = 3;/"
  "settle_no_early_exit|s/if (moved <= CONVERGE) break;/if (false) break;/"
  "settle_ignores_iter_cap|s/uint256 it = iters > int256(MAX_ITERS) ? MAX_ITERS : uint256(iters);/uint256 it = MAX_ITERS;/"
  "lookahead_ts_off_by_one|s/|| e\[off + 3\] > q\[11\]) continue;/|| e[off + 3] >= q[11]) continue;/"
  "memory_tie_break_dropped|s/|| (dd\[pos - 1\] == d && ii\[pos - 1\] > id)//"
)
for m in "${mutants[@]}"; do
  name="${m%%|*}"; expr="${m#*|}"
  W="${TMPDIR:-/tmp}/e15-mut-$name"
  rm -rf "$W"; mkdir -p "$W/src"; cp "$POC/foundry.toml" "$W/"
  sed "$expr" "$POC/src/AlphaCircuit.sol" > "$W/src/AlphaCircuit.sol"
  if cmp -s "$POC/src/AlphaCircuit.sol" "$W/src/AlphaCircuit.sol"; then echo -e "$name\tNOT_APPLIED" >> "$OUT/summary.tsv"; continue; fi
  (cd "$W" && forge build >/dev/null 2>&1) || { echo -e "$name\tBUILD_FAIL" >> "$OUT/summary.tsv"; continue; }
  A=$(cd "$W" && forge create src/AlphaCircuit.sol:AlphaCircuit --rpc-url $RPC --private-key $KEY --broadcast 2>&1 | awk '/Deployed to/{print $3}')
  env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTHONNOUSERSITE=1 "$PY" -W ignore "$POC/py/diff_test.py" $RPC "$A" "$OUT/$name" --quick >/dev/null 2>&1
  det=$(python3 -c "import json;d=json.load(open('$OUT/$name/diff_results.json'))['summary'];print(sum(v.get('mismatch',0)+v.get('revert',0) for v in d.values()))")
  echo -e "$name\t$det" >> "$OUT/summary.tsv"
done
cat "$OUT/summary.tsv"
