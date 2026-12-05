#!/usr/bin/env bash
# AlphaMorph post-quantum verifiers: end-to-end demo with FRESH DISPOSABLE keys.
# TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION. Nothing produced here is, or can be verified as, an AlphaMorph attestation.
#
#   ./run-demo.sh [--save DIR]
#
# 1. generates disposable TEST keys in a private temporary directory (SLH-DSA-SHA2-256s root + recovery via the OpenSSL
#    command line; Ed25519 + ML-DSA-65 release and operational key sets in memory) and signs a synthetic TEST release
#    pair, a TEST ledger and a TEST checkpoint log (make_demo.py); every private key is deleted before step 2;
# 2. verifies everything with BOTH verifier lineages (Python, Go) and runs the tamper and downgrade negatives
#    (../verifier/acceptance.sh --require-all: payload flip, signature flips, strip ML-DSA -> classical-only FAIL,
#    strip Ed25519 -> pq-only FAIL, wrong root, wrong role, expired delegation, revoked key, rollback, ...);
# 3. proves the demo cannot pass as an AlphaMorph attestation (demo_checks.py: pin required, any other root pin FAILS,
#    a urn:alphamorph:test-only statement FAILS in every mode, every payload marked TEST-ONLY, no private key on disk);
# 4. prints the tables and a summary; deletes the temporary directory (with --save DIR, first copies the PUBLIC test
#    output: public keys, envelopes, synthetic trees/tarballs, proofs, reports).
#
# Requirements: Python >= 3.9 with pyca/cryptography >= 48 (pip install --require-hashes -r ../verifier/python/requirements.txt);
# OpenSSL >= 3.5 on the command line (SLH-DSA key generation; set PQR_OPENSSL to its path if `openssl` is older);
# the Go verifier for this host (../verifier/bin/alphamorph-verify-<os>-<arch>, or AMV_GO). Env: PYTHON (default python3).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; VER="$HERE/../verifier"
PY="${PYTHON:-python3}"
SAVE=""
if [ "${1:-}" = "--save" ]; then SAVE="${2:?--save DIR}"; mkdir -p "$SAVE"; SAVE="$(cd "$SAVE" && pwd)"; fi
case "$(uname -s)" in Linux) OS=linux;; Darwin) OS=darwin;; *) echo "unsupported OS" >&2; exit 2;; esac
case "$(uname -m)" in x86_64|amd64) ARCH=amd64;; aarch64|arm64) ARCH=arm64;; *) echo "unsupported arch" >&2; exit 2;; esac
GOBIN="${AMV_GO:-$VER/bin/alphamorph-verify-$OS-$ARCH}"
[ -x "$GOBIN" ] || { echo "Go verifier not found: $GOBIN (see ../verifier/BUILD.md)" >&2; exit 2; }
if [ -z "${PQR_OPENSSL:-}" ]; then
  for c in openssl /opt/homebrew/opt/openssl@3/bin/openssl /usr/local/opt/openssl@3/bin/openssl; do
    if command -v "$c" >/dev/null 2>&1 && "$c" list -signature-algorithms 2>/dev/null | grep -qi 'SLH-DSA-SHA2-256s'; then
      PQR_OPENSSL="$(command -v "$c")"; break; fi
  done
fi
[ -n "${PQR_OPENSSL:-}" ] || { echo "OpenSSL >= 3.5 with SLH-DSA not found (set PQR_OPENSSL)" >&2; exit 2; }
export PQR_OPENSSL PYTHONDONTWRITEBYTECODE=1
"$PY" -c 'import cryptography.hazmat.primitives.asymmetric.mldsa' 2>/dev/null \
  || { echo "$PY lacks pyca/cryptography with ML-DSA" >&2; exit 2; }

T="$(mktemp -d "${TMPDIR:-/tmp}/amv-demo-XXXXXX")"; chmod 700 "$T"
trap 'rm -rf "$T"; echo "demo directory removed: $([ -e "$T" ] && echo NO || echo yes)"' EXIT
echo "== TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION"
echo "== 1. fresh disposable keys + synthetic TEST material"
"$PY" "$HERE/make_demo.py" "$T/demo" --keydir-parent "$T"
left="$(find "$T" -name '*.key' | wc -l | tr -d ' ')"
echo "private key files left on disk after signing: $left"; [ "$left" = 0 ]
R="$(awk '/^root_keyid/{print $2}' "$T/demo/PINS.txt")"; RC="$(awk '/^recovery_keyid/{print $2}' "$T/demo/PINS.txt")"
AT="$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["verify_at"])' "$T/demo/DEMO.json")"

echo "== 2. both lineages: positives, tamper and downgrade negatives (acceptance.sh --require-all)"
set +e
PYTHON="$PY" AMV_GO="$GOBIN" "$VER/acceptance.sh" --root-keyid "$R" --recovery-keyid "$RC" --published "$T/demo/published" \
  --adversarial "$T/demo/adversarial" --require-all --at "$AT" --report "$T/demo/acceptance-report.txt"
ACC=$?
{ printf 'TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION\n\n'; cat "$T/demo/acceptance-report.txt"; } > "$T/demo/acceptance-report.tmp" \
  && mv "$T/demo/acceptance-report.tmp" "$T/demo/acceptance-report.txt"
echo "== 3. demo isolation: the verifiers never accept demo output as an AlphaMorph attestation"
"$PY" "$HERE/demo_checks.py" "$T/demo" --python "$PY $VER/python/alphamorph_verify.py" --go "$GOBIN" \
  --report "$T/demo/demo-checks-report.txt"
ISO=$?
set -e

echo "== 4. summary (TEST-ONLY)"
"$PY" - "$T/demo/acceptance-report.txt" "$T/demo/demo-checks-report.txt" <<'EOF'
import re, sys
acc = open(sys.argv[1]).read().splitlines()
iso = open(sys.argv[2]).read().splitlines()
def res(prefix, lines):
    rows = [l for l in lines if re.match(re.escape(prefix) + r"(\s|:)", l)]
    if not rows:
        return "not run"
    bad = [l for l in rows if not l.rstrip().endswith("PASS")]
    return "%s (%d row%s)" % ("PASS" if not bad else "FAIL", len(rows), "s" if len(rows) > 1 else "")
want = [("vectors (154 conformance + 23 state steps)", "vectors", acc),
        ("TEST release r900/r901 verified (tarball, tree)", "release", acc),
        ("TEST ledger verified", "ledger", acc), ("TEST checkpoint log verified", "checkpoint-log", acc),
        ("payload byte flip -> FAIL", "payload-byte-flip", acc), ("ML-DSA signature flip -> FAIL", "sig-flip-mldsa", acc),
        ("Ed25519 signature flip -> FAIL", "sig-flip-ed25519", acc),
        ("strip ML-DSA -> classical-only FAIL", "strip-mldsa", acc), ("strip Ed25519 -> pq-only FAIL", "strip-ed25519", acc),
        ("wrong root pin -> FAIL", "wrong-root", acc), ("wrong role -> FAIL", "wrong-role", acc),
        ("wrong-role signer (OPS signs release) -> FAIL", "wrong-role-signer", acc),
        ("expired delegation -> FAIL", "expired-delegation", acc), ("revoked key -> FAIL", "revoked-key", acc),
        ("root revoked -> FAIL", "root-revoked", acc), ("revocation rollback -> FAIL", "trust-rollback", acc),
        ("replayed old release -> FAIL", "replayed-old-release", acc),
        ("no pin -> refused", "pin-required", iso), ("any other root pin -> FAIL", "other-pin", iso),
        ("urn:alphamorph:test-only predicate -> FAIL (all modes)", "test-only-predicate", iso),
        ("all payloads marked TEST-ONLY", "markers", iso), ("no private key material left", "no-private-keys", iso)]
w = max(len(a) for a, _, _ in want)
print("%-*s  %s" % (w, "check (both lineages: Python and Go)", "result"))
print("-" * (w + 20))
for a, p, src in want:
    print("%-*s  %s" % (w, a, res(p, src)))
EOF
if [ -n "$SAVE" ]; then
  cp -R "$T/demo/." "$SAVE/"
  cat > "$SAVE/README.md" <<EOF
# TEST-ONLY / NOT AN ALPHAMORPH ATTESTATION

Public output of one run of \`post-quantum/demo/run-demo.sh\` (generated $("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["generated_at"])' "$T/demo/DEMO.json")).
Every key that signed these files was a fresh disposable test key and was deleted during the run; only public keys,
envelopes, synthetic trees and tarballs, proofs and reports are here. The root key id in PINS.txt / DEMO.json identifies
nothing but this test output. It is not, and will never be, the AlphaMorph Research root; the real root key id is
published separately after the offline key ceremony (Milestone B), out of band, never from this directory.

- \`published/\`: TEST trust files (ROOT.json label TEST-ONLY), TEST releases r900/r901, TEST ledger, TEST checkpoint log
- \`adversarial/\`: signer-side negatives (revoked key set, pre-signed root revocation, operational key set signing a release)
- \`extra/\`: statements with predicateType \`urn:alphamorph:test-only\` (every verifier mode rejects them)
- \`acceptance-report.txt\`, \`demo-checks-report.txt\`: tables of this run (both verifier lineages)

Re-check (validity is evaluated at DEMO.json \`verify_at\`, so the expired TEST delegations do not matter):

    python3 post-quantum/demo/tests/test_sample_output.py -v      # needs pyca/cryptography >= 48 and the Go verifier
EOF
  echo "public TEST output saved to $SAVE (no private keys: $(find "$SAVE" -name '*.key' | wc -l | tr -d ' ') key files)"
fi
[ $ACC = 0 ] && [ $ISO = 0 ] && echo "DEMO: PASS (TEST-ONLY)" || { echo "DEMO: FAIL"; exit 1; }
