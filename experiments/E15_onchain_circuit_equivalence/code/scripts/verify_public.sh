#!/bin/bash
# E15 public verification (local only). Needs: Foundry (forge/anvil/cast; tested with 1.8.3), solc 0.8.28 available to
# forge, Python >= 3.9 (standard library only). Run from anywhere inside a checkout of the AlphaMorph research
# repository that contains this experiment folder. Contacts NO public chain: an ephemeral anvil devnet is started on
# 127.0.0.1:${E15_PORT:-18779}; the only transaction is the local deployment by anvil's publicly known dev account #0.
#  1. builds code/src/AlphaCircuit.sol (the MIT-licensed public copy) and compares its runtime and creation bytecode
#     with code/build/AlphaCircuit.artifact.json
#  1b. relicensing check: the public copy differs from the byte-exact study record
#     records/original-2026-11-23/AlphaCircuit.sol (sha256 853d7e6b...77a5, SPDX UNLICENSED) ONLY in line 1 (the SPDX
#     line), and its executable runtime bytecode (CBOR metadata stripped) equals the recorded 23 Nov study artifact's
#  2. re-checks every synthetic decision vector against the public Python reference (degenbrain/circuits)
#  3. re-executes every synthetic decision vector and memory-retrieval vector on the local EVM
#  4. recomputes the vector file digests from vectors_manifest.json
#  5. supplementary public checks (added 6 Dec 2026; NOT part of the study's 47,239 cases): the veto-only guard on
#     its 4,000 synthetic cases, and the input-domain/overflow procedure on a synthetic base case
# Passing shows agreement on these tested cases only; it is not a formal proof of equivalence.
set -euo pipefail
CODE="$(cd "$(dirname "$0")/.." && pwd)"
E15="$(cd "$CODE/.." && pwd)"
PY="${PY:-python3}"
export AM_REPO="${AM_REPO:-$(cd "$CODE/../../.." && pwd)}"
PORT="${E15_PORT:-18779}"
RPC="http://127.0.0.1:$PORT"
KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80   # anvil default dev account #0 (public)
pyrun() { env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTHONNOUSERSITE=1 "$PY" -B -W ignore "$@"; }
cd "$CODE"
echo "oracle repo: $AM_REPO"
for f in engine memory model evolve learning; do shasum -a 256 "$AM_REPO/degenbrain/circuits/$f.py"; done
echo "== 1. build + bytecode comparison"
forge build >/dev/null 2>&1 || forge build
pyrun - "$CODE" "$E15" <<'EOF'
import json, sys, hashlib
c, e15 = sys.argv[1], sys.argv[2]
new = json.load(open(c + "/out/AlphaCircuit.sol/AlphaCircuit.json"))
old = json.load(open(c + "/build/AlphaCircuit.artifact.json"))
rec = json.load(open(e15 + "/records/original-2026-11-23/AlphaCircuit.artifact.json"))
rt = new["deployedBytecode"]["object"]
def strip(h):
    b = bytes.fromhex(h[2:]); n = int.from_bytes(b[-2:], "big"); return b[: -(n + 2)]
print("runtime bytes", (len(rt) - 2) // 2, "sha256", hashlib.sha256(bytes.fromhex(rt[2:])).hexdigest())
same_rt = rt == old["deployedBytecode"]["object"]
same_cr = new["bytecode"]["object"] == old["bytecode"]["object"]
print("runtime identical to shipped artifact:", same_rt)
print("creation identical to shipped artifact:", same_cr)
if not (same_rt and same_cr):
    sys.exit(3)
print("== 1b. relicensing check against the byte-exact study record")
src = open(c + "/src/AlphaCircuit.sol", "rb").read().split(b"\n")
orig_b = open(e15 + "/records/original-2026-11-23/AlphaCircuit.sol", "rb").read()
orig = orig_b.split(b"\n")
diff = [i + 1 for i in range(max(len(src), len(orig))) if i >= len(src) or i >= len(orig) or src[i] != orig[i]]
rec_sha = hashlib.sha256(orig_b).hexdigest()
print("record sha256:", rec_sha)
print("differing source lines:", diff, "| public line 1:", src[0].decode(), "| record line 1:", orig[0].decode())
exec_same = strip(rt) == strip(rec["deployedBytecode"]["object"])
print("executable runtime (CBOR metadata stripped) identical to the 23 Nov study artifact:", exec_same)
ok = diff == [1] and exec_same and rec_sha == "853d7e6bbe3f430f76774a42eeaa2e3f18dddf811598c1249197c5e2006977a5"
sys.exit(0 if ok else 3)
EOF
echo "== 2-3. vectors (Python reference + local EVM)"
anvil --port "$PORT" --hardfork cancun --gas-limit 32000000 --silent >/dev/null 2>&1 &
APID=$!
trap 'kill $APID 2>/dev/null || true' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do cast chain-id --rpc-url "$RPC" >/dev/null 2>&1 && break; sleep 1; done
A=$(forge create src/AlphaCircuit.sol:AlphaCircuit --rpc-url "$RPC" --private-key $KEY --broadcast 2>&1 | awk '/Deployed to/{print $3}')
echo "local devnet contract: $A"
pyrun tools/verify_vectors.py "$E15/vectors" --rpc "$RPC" --addr "$A"
echo "== 4. vector file digests"
pyrun - "$E15/vectors" <<'EOF'
import json, sys, hashlib, os
d = sys.argv[1]
m = json.load(open(os.path.join(d, "vectors_manifest.json")))
ok = True
for f, h in m["files"].items():
    p = os.path.join(d, f)
    if not os.path.exists(p):
        print(f, "not shipped (listed for provenance)")
        continue
    got = hashlib.sha256(open(p, "rb").read()).hexdigest()
    print(f, "OK" if got == h else "MISMATCH")
    ok &= got == h
sys.exit(0 if ok else 4)
EOF
echo "== 5. supplementary public checks (veto-only guard, 4,000 synthetic; domain/overflow, synthetic base)"
pyrun tools/public_supplementary.py "$RPC" "$A" > "${TMPDIR:-/tmp}/e15-supp.$$.json" || { cat "${TMPDIR:-/tmp}/e15-supp.$$.json"; exit 5; }
pyrun - "${TMPDIR:-/tmp}/e15-supp.$$.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1])); v = d["veto_synthetic"]
print("veto-only guard (synthetic):", v["match"], "/", v["n"], "match;", v["expected_vetoes"], "expected vetoes", v["by_expected"])
print("domain first-revert exponents (synthetic base):", {k: x["first_revert_at_2^"] for k, x in d["domain_synthetic_base"].items()})
print("equal to the study's (withheld real base):", d["domain_first_revert_equal_to_study_real_base"])
print("domain mismatches below the revert point:", d["domain_mismatches_below_revert"])
EOF
rm -f "${TMPDIR:-/tmp}/e15-supp.$$.json"
echo "E15 public verification: PASS"
