# Building the Go lineage reproducibly

> **STATUS: prepared; becomes operational only after the AlphaMorph key ceremony and publication.**

## Pinned inputs

| Input | Value |
|---|---|
| Go toolchain | go1.27.4 (`go.mod`: `go 1.27.4`, `toolchain go1.27.4`; the build uses `GOTOOLCHAIN=local` and refuses any other version) |
| Dependencies | `github.com/cloudflare/circl v1.6.5` `h1:O64F26HEqNhznd/hrC5KZXVKYuKM2rx4deZDTc4ihQA=` and its indirect requirements, all in `go/go.sum` (checked against sum.golang.org on download; `go mod verify` runs before every build) |
| Flags | `CGO_ENABLED=0`, `-mod=readonly -trimpath -buildvcs=false`, `-ldflags="-s -w -buildid="` |
| Targets | linux/amd64, linux/arm64 (statically linked), darwin/arm64 (links libSystem as macOS requires; the Go linker adds a deterministic ad-hoc code signature) |

## Build

    ./build.sh            # writes bin/alphamorph-verify-{linux-amd64,linux-arm64,darwin-arm64} and bin/SHA256SUMS
    ./build.sh --check    # builds every target twice and compares; exits 1 on any difference

`--check` builds once from `go/` with an empty build cache, and once from a copy of `go/` at a different absolute path with
a second empty cache, then compares both results with each other and with the files in `bin/`.

Offline build: on a networked machine run `go -C go mod download` with the pinned Go, copy the module cache
(`go env GOMODCACHE`) to the offline machine and set `GOMODCACHE` and `GOFLAGS=-mod=readonly GOPROXY=off` there.

Manual equivalent for one target:

    cd go && GOTOOLCHAIN=local CGO_ENABLED=0 GOOS=linux GOARCH=amd64 \
      go build -mod=readonly -trimpath -buildvcs=false -ldflags="-s -w -buildid=" -o alphamorph-verify-linux-amd64 .

## Recorded result (preparation machine, 2026-12-04, policy 2.2 build: `paper:v1` statements + `paper` subcommand; before: a build with the discontinuity-declaration schema + `checkpoint --envelope` (69d751b8… / fac40aee… / 93fa40a6…); earlier: policy v2.1 point-release tags, strict integers, ledger HF identifier paths)

Host: macOS 27.0.1 arm64, go1.27.4 darwin/arm64.

| Binary | sha256 | Build 1 = build 2 | Executed |
|---|---|---|---|
| `alphamorph-verify-linux-amd64` | `51e627eae647dfab4711d7a593a87a7d7e20236c2bcd5a3ae0446e2079b86493` | identical | not re-executed for this build (the previous build 922717da… ran 125/125 vectors and 23/23 state steps in a Linux 6.8 x86_64 VM) |
| `alphamorph-verify-linux-arm64` | `577ea189cd2ff1b39996dc7578cd6574215d2da336b3cbb362e4fc7d0bb6afaa` | identical | not executed (no linux-arm64 machine available) |
| `alphamorph-verify-darwin-arm64` | `166e286ba70c30e330d9b8054f54400933979ceb9ae1c4b497a51b9a6956ea44` | identical | macOS arm64: full test suite (154 vectors, 23 state steps) and acceptance |

Limits of this record: both builds ran on the same host and the same Go installation. Reproduction on a different
operating system or by a different party has not been done yet; it is the check a third party should run
(`./build.sh --check` with go1.27.4 must print `REPRODUCIBLE: yes` and match `bin/SHA256SUMS`).
