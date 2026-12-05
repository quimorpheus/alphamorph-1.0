#!/usr/bin/env bash
# alphamorph-verify post-ceremony acceptance (STATUS: prepared; operational only after the AlphaMorph key ceremony and publication).
#
#   ./acceptance.sh --root-keyid sha256:<ROOT> [--recovery-keyid sha256:<RECOVERY> ...] [--recovery-threshold N] \
#                   --published DIR [--adversarial DIR] [--at YYYY-MM-DDTHH:MM:SSZ] [--require-all] [--report FILE]
#
# Obtain the pins OUT OF BAND (VERIFY.md section 2), never from DIR. The script:
#   1. checks this package against SHA256SUMS (sources, vectors, prebuilt binaries);
#   2. runs both implementations (Python lineage, Go lineage) over every published envelope;
#   3. runs tamper and signature-downgrade negatives on COPIES and requires each to FAIL in both, with the same code;
#   4. prints a table and exits 0 only if every row passed (with --require-all: and every required negative class ran).
# Environment: PYTHON (default python3, needs pyca/cryptography >= 48, see python/requirements.txt), AMV_GO (Go binary;
# default bin/alphamorph-verify-<os>-<arch>). Nothing in DIR is modified; scratch copies are deleted at the end.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"
case "$(uname -s)" in Linux) OS=linux;; Darwin) OS=darwin;; *) echo "unsupported OS $(uname -s)" >&2; exit 2;; esac
case "$(uname -m)" in x86_64|amd64) ARCH=amd64;; aarch64|arm64) ARCH=arm64;; *) echo "unsupported arch $(uname -m)" >&2; exit 2;; esac
GOBIN="${AMV_GO:-$HERE/bin/alphamorph-verify-$OS-$ARCH}"
if command -v sha256sum >/dev/null 2>&1; then SUM="sha256sum"; else SUM="shasum -a 256"; fi

echo "== 1. package integrity (SHA256SUMS)"
(cd "$HERE" && $SUM -c --quiet SHA256SUMS) || { echo "package does not match SHA256SUMS" >&2; exit 1; }
echo "OK: $(wc -l < "$HERE/SHA256SUMS" | tr -d ' ') files"
[ -x "$GOBIN" ] || { echo "Go verifier binary not found or not executable: $GOBIN (build it: BUILD.md)" >&2; exit 2; }
"$PY" -c 'import cryptography.hazmat.primitives.asymmetric.mldsa' 2>/dev/null \
  || { echo "$PY lacks pyca/cryptography with ML-DSA (pip install --require-hashes -r python/requirements.txt)" >&2; exit 2; }
echo "python: $("$PY" "$HERE/python/alphamorph_verify.py" version)"
echo "go:     $("$GOBIN" version)"

echo "== 2-4. acceptance"
exec "$PY" "$HERE/acceptance.py" --python "$PY $HERE/python/alphamorph_verify.py" --go "$GOBIN" "$@"
