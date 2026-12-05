#!/usr/bin/env bash
# Prove acceptance.sh with DISPOSABLE fixtures (before any real output exists).
#
#   selftest/run_selftest.sh [--ledger-template F --ls-remote F --tarball F ...]   (options are passed to make_fixtures.py)
#
# Generates a TEST root/recovery/release/operational identity whose private keys are deleted as soon as the fixtures are
# signed, runs ./acceptance.sh --require-all against the fixtures, then deletes every fixture. Env: PYTHON, AMV_GO,
# AMV_REPORT (write the acceptance table to this file).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; PKG="$(cd "$HERE/.." && pwd)"
PY="${PYTHON:-python3}"
W="$(mktemp -d "${TMPDIR:-/tmp}/amv-selftest-XXXXXX")"; trap 'rm -rf "$W"; echo "self-test directory removed: $W"' EXIT
"$PY" "$HERE/make_fixtures.py" "$W/fx" --keydir-parent "$W" "$@"
leftover="$(find "$W" -name '*.key' | wc -l | tr -d ' ')"
echo "private key files left after fixture generation: $leftover"; [ "$leftover" = 0 ]
R="$(awk '/^root_keyid/{print $2}' "$W/fx/PINS.txt")"; RC="$(awk '/^recovery_keyid/{print $2}' "$W/fx/PINS.txt")"
PYTHON="$PY" "$PKG/acceptance.sh" --root-keyid "$R" --recovery-keyid "$RC" --published "$W/fx/published" \
  --adversarial "$W/fx/adversarial" --require-all ${AMV_REPORT:+--report "$AMV_REPORT"}
