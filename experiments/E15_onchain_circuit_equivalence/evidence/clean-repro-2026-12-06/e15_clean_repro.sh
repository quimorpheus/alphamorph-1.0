#!/bin/bash
# Clean-environment reproduction of the E15 package from a fresh anonymous public clone (Mac, with Foundry)
S=$HOME/.hermes/cache/scratch/e15-clean; rm -rf $S; mkdir -p $S/home
P=$HOME/.hermes/profiles/forge/workspace/pubinit-2026-12-06/03-onchain/package/experiments/E15_onchain_circuit_equivalence
cd $S
env -i PATH=/usr/bin:/bin HOME=$S/home git clone -q https://github.com/quimorpheus/alphamorph-1.0 am
cd am && env -i PATH=/usr/bin:/bin HOME=$S/home git checkout -q r11.1 && git rev-parse HEAD
cp -R $P experiments/
cd experiments/E15_onchain_circuit_equivalence
shasum -a 256 -c SHA256SUMS | grep -vc ': OK$' | sed 's/^/sha_not_ok=/'
for f in engine memory model evolve learning; do shasum -a 256 ../../degenbrain/circuits/$f.py; done
for PY in /Library/Developer/CommandLineTools/usr/bin/python3 $HOME/.local/bin/python3.12; do
  echo "=== $PY"; env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME=$S/home PY=$PY bash code/scripts/verify_public.sh 2>&1 | tail -8
done
echo "=== mutation control"
SOL=$(find . -name AlphaCircuit.sol | head -1); cp $SOL /tmp/sol.bak
perl -0pi -e 's/<=/</' $SOL
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME=$S/home PY=/Library/Developer/CommandLineTools/usr/bin/python3 bash code/scripts/verify_public.sh >/dev/null 2>&1; echo "mutant rc=$? (expect nonzero)"
cp /tmp/sol.bak $SOL
