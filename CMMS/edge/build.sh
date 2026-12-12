#!/usr/bin/env bash
# Compila o app edge para Windows, Linux e macOS (universal) sem CGO.
# Uso: ./build.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DIST="$ROOT/dist"
SLICES="$DIST/.slices"

# --- toolchain -----------------------------------------------------------------
if command -v go >/dev/null 2>&1; then
    GO_EXE="$(command -v go)"
    DETECTED_GOROOT="$(env -u GOROOT "$GO_EXE" env GOROOT)"
else
    candidate="$ROOT/../.tools/go/go/bin/go"
    if [ -x "$candidate" ]; then
        GO_EXE="$candidate"
        DETECTED_GOROOT="$(cd "$(dirname "$GO_EXE")/.." && pwd)"
    else
        echo "Go não encontrado. Instale o Go 1.22+ ou extraia o toolchain em CMMS/.tools/go." >&2
        exit 1
    fi
fi

TOOLS_ROOT="$(cd "$ROOT/../.tools" 2>/dev/null && pwd || echo "$ROOT/../.tools")"
mkdir -p "$TOOLS_ROOT/tmp"
export GOROOT="$DETECTED_GOROOT"
export GOPATH="$TOOLS_ROOT/gopath"
export GOCACHE="$TOOLS_ROOT/gocache"
export GOTMPDIR="$TOOLS_ROOT/tmp"
export TMPDIR="$TOOLS_ROOT/tmp"
export GOFLAGS="-mod=mod"
export GOTOOLCHAIN="local"
export CGO_ENABLED=0
export PATH="$(dirname "$GO_EXE"):$PATH"

echo "Go: $("$GO_EXE" version)"
echo "GOROOT: $GOROOT"

cd "$ROOT"

echo
echo "== go test ./... =="
"$GO_EXE" test ./...

mkdir -p "$DIST" "$SLICES"

build() {
    local target_os="$1"
    local target_arch="$2"
    local output="$3"
    echo
    echo "== go build $target_os/$target_arch -> $output =="
    GOOS="$target_os" GOARCH="$target_arch" "$GO_EXE" build \
        -trimpath -buildvcs=false -ldflags "-s -w" -o "$output" .
}

cleanup() {
    rm -rf "$SLICES"
}
trap cleanup EXIT

build windows amd64 "$DIST/cmms-edge-windows-amd64.exe"
build linux amd64 "$DIST/cmms-edge-linux-amd64"
build darwin arm64 "$SLICES/cmms-edge-darwin-arm64"
build darwin amd64 "$SLICES/cmms-edge-darwin-amd64"

# go run precisa do toolchain nativo.
unset GOOS GOARCH

echo
echo "== unindo slices darwin/arm64 + darwin/amd64 (Mach-O fat) =="
"$GO_EXE" run ./cmd/fat \
    -arm64 "$SLICES/cmms-edge-darwin-arm64" \
    -amd64 "$SLICES/cmms-edge-darwin-amd64" \
    -out "$DIST/cmms-edge-macos-universal"

echo
echo "Binários gerados:"
for name in cmms-edge-windows-amd64.exe cmms-edge-linux-amd64 cmms-edge-macos-universal; do
    ls -lh "$DIST/$name"
done
