#!/bin/bash
# E15 mutation control (added 6 Dec 2026; replaces the invalid automated mutation step of the first clean-room run,
# whose `find` picked the build-output DIRECTORY code/out/AlphaCircuit.sol, mutated nothing and returned rc 0; that
# log is preserved in evidence/clean-repro-2026-12-06/).
#
# For each named mutation in code/tools/mutations.json (>= 5, different code regions):
#   1. canonical source = code/src/AlphaCircuit.sol by EXACT path; must be a regular file (not a dir/symlink) and
#      match the expected sha256 (E15_SRC_SHA256, default below) before anything is touched;
#   2. apply the mutation by exact-string replacement (the old string must occur exactly once);
#      require the source sha256 to have CHANGED;
#   3. CLEAN recompile (rm -rf out cache); require the runtime bytecode to differ from code/build artifact, and
#      report separately whether the EXECUTABLE part (CBOR metadata stripped) differs;
#   4. run verify_public.sh on the mutated tree: it must FAIL (records the rc)        -> "detects modified bytecode";
#   5. deploy the mutant on a local anvil next to the original; run code/tools/mutation_behaviour.py on TARGETED
#      inputs that reach the mutated comparison, comparing original-vs-Python and mutant-vs-Python
#                                                                                    -> "detects changed behaviour";
#      and re-execute all public vectors (17,670 + 400) on the mutant (verify_vectors.py, EVM side);
#   6. restore the file; require sha256 == expected again; clean build output.
# Finally verify_public.sh must PASS on the restored tree.
# LOCAL ONLY: anvil on 127.0.0.1:${E15_MUT_PORT:-18781}; no public chain is contacted.
# usage: PY=python3 bash code/scripts/mutation_control.sh [results_dir]
set -u
CODE="$(cd "$(dirname "$0")/.." && pwd)"
E15="$(cd "$CODE/.." && pwd)"
PY="${PY:-python3}"
export AM_REPO="${AM_REPO:-$(cd "$CODE/../../.." && pwd)}"
SRC="$CODE/src/AlphaCircuit.sol"
EXPECT="${E15_SRC_SHA256:-3e5a7ea854a993b78e193a09365c7ccb5bc31664c5201a1f29495b084e3c765e}"
PORT="${E15_MUT_PORT:-18781}"
RPC="http://127.0.0.1:$PORT"
KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80   # anvil default dev account #0 (public)
OUT="${1:-$E15/evidence/mutation-control-run}"
mkdir -p "$OUT"
BK="$(mktemp -d "${TMPDIR:-/tmp}/e15-mutctl.XXXXXX")"
pyrun() { env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTHONNOUSERSITE=1 "$PY" -B -W ignore "$@"; }
sha() { shasum -a 256 "$1" | awk '{print $1}'; }
die() { echo "MUTATION CONTROL ABORT: $*" >&2; [ -f "$BK/orig.sol" ] && cp "$BK/orig.sol" "$SRC"; exit 9; }

[ -f "$SRC" ] && [ ! -L "$SRC" ] || die "$SRC is not a regular file"
[ "$(sha "$SRC")" = "$EXPECT" ] || die "canonical source sha256 $(sha "$SRC") != expected $EXPECT"
cp "$SRC" "$BK/orig.sol"
echo "canonical source: code/src/AlphaCircuit.sol sha256 $EXPECT (regular file)"

anvil --port "$PORT" --hardfork cancun --gas-limit 32000000 --silent >/dev/null 2>&1 &
APID=$!
trap 'kill $APID 2>/dev/null || true; [ -f "$BK/orig.sol" ] && cmp -s "$BK/orig.sol" "$SRC" || cp "$BK/orig.sol" "$SRC"; rm -rf "$BK"' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do cast chain-id --rpc-url "$RPC" >/dev/null 2>&1 && break; sleep 1; done

cd "$CODE"
rm -rf out cache
forge build >/dev/null 2>&1 || die "clean build of original failed"
OA=$(forge create src/AlphaCircuit.sol:AlphaCircuit --rpc-url "$RPC" --private-key $KEY --broadcast 2>&1 | awk '/Deployed to/{print $3}')
[ -n "$OA" ] || die "deploy of original failed"
echo "original deployed (local devnet): $OA"

NAMES=$(pyrun -c "import json;print(' '.join(m['name'] for m in json.load(open('$CODE/tools/mutations.json'))['mutations']))")
printf "mutation\tsrc_sha_changed\tbytecode_changed\texec_bytecode_changed\tverify_public_rc\tdetects_modified_bytecode\ttargeted_n\treach\torig_match\tmut_diverge\tbehaviour_verdict\texpect\tas_expected\tpublic_vectors_failures\trestored\n" > "$OUT/summary.tsv"
for NAME in $NAMES; do
  echo "== mutation $NAME"
  pyrun - "$CODE/tools/mutations.json" "$NAME" "$SRC" <<'EOF' || die "could not apply $NAME"
import json, sys
m = {x["name"]: x for x in json.load(open(sys.argv[1]))["mutations"]}[sys.argv[2]]
s = open(sys.argv[3]).read()
n = s.count(m["old"])
if n != 1:
    sys.exit("old string occurs %d times" % n)
open(sys.argv[3], "w").write(s.replace(m["old"], m["new"]))
EOF
  [ -f "$SRC" ] && [ ! -L "$SRC" ] || die "source no longer a regular file"
  S1=$(sha "$SRC"); CH=no; [ "$S1" != "$EXPECT" ] && CH=yes
  [ "$CH" = yes ] || die "$NAME did not change the source"
  rm -rf out cache
  if ! forge build >/dev/null 2>&1; then
    printf "%s\t%s\tBUILD_FAIL\t-\t-\t-\t-\t-\t-\t-\t-\t-\tno\t-\t-\n" "$NAME" "$CH" >> "$OUT/summary.tsv"
    cp "$BK/orig.sol" "$SRC"; continue
  fi
  BC=$(pyrun - "$CODE" <<'EOF'
import json, sys
c = sys.argv[1]
def strip(h):
    b = bytes.fromhex(h[2:]); n = int.from_bytes(b[-2:], "big"); return b[: -(n + 2)]
new = json.load(open(c + "/out/AlphaCircuit.sol/AlphaCircuit.json"))["deployedBytecode"]["object"]
old = json.load(open(c + "/build/AlphaCircuit.artifact.json"))["deployedBytecode"]["object"]
print("yes" if new != old else "no", "yes" if strip(new) != strip(old) else "no")
EOF
)
  set -- $BC; BCH=$1; ECH=$2
  [ "$BCH" = yes ] || die "$NAME: bytecode unchanged after clean rebuild"
  # 4. the public verification must reject the mutated tree (bytecode comparison stage)
  E15_PORT=$((PORT + 1)) PY="$PY" bash "$CODE/scripts/verify_public.sh" > "$OUT/$NAME.verify_public.log" 2>&1
  VRC=$?
  DET=no; [ $VRC -ne 0 ] && DET=yes
  # 5. behaviour
  MA=$(forge create src/AlphaCircuit.sol:AlphaCircuit --rpc-url "$RPC" --private-key $KEY --broadcast 2>&1 | awk '/Deployed to/{print $3}')
  [ -n "$MA" ] || die "$NAME: deploy of mutant failed"
  pyrun "$CODE/tools/mutation_behaviour.py" "$E15/vectors" "$NAME" "$RPC" "$OA" "$MA" > "$OUT/$NAME.behaviour.json" 2> "$OUT/$NAME.behaviour.err"
  BJ=$(pyrun -c "import json;d=json.load(open('$OUT/$NAME.behaviour.json'));print(d['n'],d['reach'],d['orig_match'],d['mut_diverge'],d['behaviour_verdict'],d['expect'],d['as_expected'])" 2>/dev/null || echo "- - - - ERROR - False")
  pyrun "$CODE/tools/verify_vectors.py" "$E15/vectors" --rpc "$RPC" --addr "$MA" > "$OUT/$NAME.public_vectors.json" 2>&1
  PVF=$(pyrun -c "import json;print(json.load(open('$OUT/$NAME.public_vectors.json'))['n_failures'])" 2>/dev/null || echo "?")
  # 6. restore
  cp "$BK/orig.sol" "$SRC"
  RS=no; [ "$(sha "$SRC")" = "$EXPECT" ] && RS=yes
  [ "$RS" = yes ] || die "$NAME: restore failed"
  rm -rf out cache
  set -- $BJ
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$NAME" "$CH" "$BCH" "$ECH" "$VRC" "$DET" \
    "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$PVF" "$RS" >> "$OUT/summary.tsv"
  tail -1 "$OUT/summary.tsv"
done
echo "== restored tree: verify_public.sh must PASS"
[ "$(sha "$SRC")" = "$EXPECT" ] || die "final source sha256 mismatch"
E15_PORT=$((PORT + 1)) PY="$PY" bash "$CODE/scripts/verify_public.sh" > "$OUT/final.verify_public.log" 2>&1
FRC=$?
echo "final verify_public rc=$FRC"
tail -3 "$OUT/final.verify_public.log"
column -t -s $'\t' "$OUT/summary.tsv" 2>/dev/null || cat "$OUT/summary.tsv"
pyrun - "$OUT/summary.tsv" "$FRC" <<'EOF'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
ok = int(sys.argv[2]) == 0 and len(rows) >= 5
for r in rows:
    ok &= r["src_sha_changed"] == "yes" and r["bytecode_changed"] == "yes" and r["detects_modified_bytecode"] == "yes"
    ok &= r["as_expected"] == "True" and r["restored"] == "yes"
print("MUTATION CONTROL:", "PASS" if ok else "FAIL",
      "| mutations=%d | bytecode-detected=%d | behaviour-diverged=%d | equivalent-controls=%d" % (
          len(rows), sum(r["detects_modified_bytecode"] == "yes" for r in rows),
          sum(r["behaviour_verdict"] == "DIVERGES" for r in rows), sum(r["expect"] == "EQUIVALENT" for r in rows)))
sys.exit(0 if ok else 1)
EOF
