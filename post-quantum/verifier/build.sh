#!/usr/bin/env bash
# Reproducible build of the Go lineage (alphamorph-verify-go). See BUILD.md.
#
#   ./build.sh            build linux-amd64, linux-arm64, darwin-arm64 into bin/ and write bin/SHA256SUMS
#   ./build.sh --check    build every target TWICE (separate empty build caches, second build from a copy of the sources
#                         at another absolute path) and require identical bytes; then compare
#                         with the committed bin/ files (exit 1 on any difference)
#
# Pinned inputs: Go toolchain go1.27.4 (GOTOOLCHAIN=local: a different local Go is refused, never auto-downloaded),
# go.mod / go.sum (CIRCL v1.6.5, checked against sum.golang.org when downloaded). Flags: CGO_ENABLED=0 -trimpath
# -buildvcs=false -ldflags="-s -w -buildid=". Linux binaries are statically linked; darwin binaries link libSystem
# (Apple requires it) and carry the linker's deterministic ad-hoc signature.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GO_PINNED="go1.27.4"
TARGETS="linux/amd64 linux/arm64 darwin/arm64"
export GOTOOLCHAIN=local CGO_ENABLED=0 GOFLAGS="-mod=readonly -trimpath -buildvcs=false"
export GOPROXY="${GOPROXY:-https://proxy.golang.org}" GOSUMDB="${GOSUMDB:-sum.golang.org}"
v="$(go env GOVERSION)"
[ "$v" = "$GO_PINNED" ] || { echo "Go $GO_PINNED required, found $v (install it, e.g. 'go install golang.org/dl/$GO_PINNED@latest')" >&2; exit 2; }
if command -v sha256sum >/dev/null 2>&1; then SUM="sha256sum"; else SUM="shasum -a 256"; fi
SCR="$(mktemp -d "${TMPDIR:-/tmp}/amv-build-XXXXXX")"; trap 'chmod -R u+w "$SCR" 2>/dev/null; rm -rf "$SCR"' EXIT

build() {  # outdir cachedir [srcdir]
  mkdir -p "$1"
  for t in $TARGETS; do
    GOOS="${t%/*}" GOARCH="${t#*/}" GOCACHE="$2" go -C "${3:-$HERE/go}" build -ldflags="-s -w -buildid=" \
      -o "$1/alphamorph-verify-${t%/*}-${t#*/}" .
  done
}

(cd "$HERE/go" && go mod verify >/dev/null)
if [ "${1:-}" = "--check" ]; then
  # build 2 uses a copy of the sources at a different absolute path and a separate empty cache
  mkdir -p "$SCR/elsewhere/src" && cp -R "$HERE/go" "$SCR/elsewhere/src/go"
  build "$SCR/a" "$SCR/cache-a"; build "$SCR/b" "$SCR/cache-b" "$SCR/elsewhere/src/go"
  bad=0
  for t in $TARGETS; do
    n="alphamorph-verify-${t%/*}-${t#*/}"
    ha="$($SUM "$SCR/a/$n" | cut -c1-64)"; hb="$($SUM "$SCR/b/$n" | cut -c1-64)"
    hc="$( [ -f "$HERE/bin/$n" ] && $SUM "$HERE/bin/$n" | cut -c1-64 || echo missing)"
    st="identical"; [ "$ha" = "$hb" ] || { st="DIFFERENT"; bad=1; }
    cm="matches bin/"; [ "$ha" = "$hc" ] || { cm="DIFFERS from bin/ ($hc)"; bad=1; }
    echo "$n  build1 $ha  build2 $hb  $st; $cm"
  done
  echo "go $(go env GOVERSION) $(go env GOHOSTOS)/$(go env GOHOSTARCH); flags CGO_ENABLED=0 $GOFLAGS -ldflags=-s -w -buildid="
  [ $bad = 0 ] && echo "REPRODUCIBLE: yes" || echo "REPRODUCIBLE: NO"
  exit $bad
fi
build "$HERE/bin" "$SCR/cache"
(cd "$HERE/bin" && $SUM alphamorph-verify-* > SHA256SUMS && cat SHA256SUMS)
