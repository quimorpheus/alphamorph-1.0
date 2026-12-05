#!/usr/bin/env bash
# Regenerate SHA256SUMS over every file of the package (except SHA256SUMS itself and Python bytecode caches).
set -euo pipefail
cd "$(dirname "$0")"
if command -v sha256sum >/dev/null 2>&1; then SUM="sha256sum"; else SUM="shasum -a 256"; fi
find . -type f ! -name SHA256SUMS ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '.DS_Store' | sed 's|^\./||' | LC_ALL=C sort \
  | while read -r f; do $SUM "$f"; done > SHA256SUMS
wc -l < SHA256SUMS | tr -d ' '
