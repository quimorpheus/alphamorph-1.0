#!/bin/bash
# Reproduce every PoC result from scratch on a LOCAL anvil devnet. Nothing is broadcast to any public chain.
# Optional: RH_RPC=https://rpc.mainnet.chain.robinhood.com ./scripts/run_all.sh  -> adds READ-ONLY eth_call /
# eth_estimateGas checks with a state override (no deployment, no transaction).
set -euo pipefail
POC="$(cd "$(dirname "$0")/.." && pwd)"
cd "$POC"
PY="${PY:-python3}"
export AM_REPO="${AM_REPO:-$(cd "$POC/../../.." && pwd)}"
RPC=http://127.0.0.1:18777
KEY=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80   # anvil default dev key (public)
pyrun() { env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTHONNOUSERSITE=1 "$PY" -W ignore "$@"; }

echo "AlphaMorph repo: $AM_REPO @ $(git -C "$AM_REPO" rev-parse --short HEAD)"
shasum -a 256 "$AM_REPO/degenbrain/circuits/engine.py" "$AM_REPO/degenbrain/circuits/memory.py" "$AM_REPO/degenbrain/circuits/model.py"
if ! cast chain-id --rpc-url $RPC >/dev/null 2>&1; then
  anvil --port 18777 --hardfork cancun --gas-limit 32000000 --silent > data/anvil.log 2>&1 &
  sleep 2
fi
forge build >/dev/null
forge build --sizes 2>/dev/null | grep "| AlphaCircuit" || true
OUT=$(forge create src/AlphaCircuit.sol:AlphaCircuit --rpc-url $RPC --private-key $KEY --broadcast 2>&1)
A=$(echo "$OUT" | awk '/Deployed to/{print $3}'); TX=$(echo "$OUT" | awk '/Transaction hash/{print $3}')
echo "$A" > data/local_addr
mkdir -p results results/full results/gas
echo "{\"address\":\"$A\",\"tx\":\"$TX\",\"deploy_gas\":$(cast receipt $TX gasUsed --rpc-url $RPC)}" | tee results/deploy.json
[ -f data/real_ctx.json ] || { echo "data/real_ctx.json missing: run py/capture_real.py on a LOCAL COPY of an observations DB"; exit 2; }
pyrun py/diff_test.py $RPC "$A" results/full > results/full/stdout.txt
python3 -c "import json;d=json.load(open('results/full/diff_results.json'));print(d['meta']);[print(k,{a:b for a,b in v.items() if a!='reasons'}) for k,v in d['summary'].items()]"
pyrun py/veto_check.py $RPC "$A" results
pyrun py/domain_check.py $RPC "$A"
pyrun py/gas_bench.py $RPC "$A" results/gas ${RH_RPC:-} > /dev/null && echo "gas -> results/gas/gas.json"
./scripts/mutation_check.sh
