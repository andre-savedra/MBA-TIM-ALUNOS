#!/usr/bin/env bash
# Gera os executáveis do detector edge em backend/apps/ml/edge_dist.
# Precisa apenas do Go instalado (sem bibliotecas externas). Os executáveis já
# vêm prontos no repositório; rode este script só se alterar o código do edge.
set -euo pipefail
cd "$(dirname "$0")"
OUT=../backend/apps/ml/edge_dist
VERSION=${VERSION:-$(date +%Y.%m.%d)}
FLAGS="-s -w -X main.version=$VERSION"
mkdir -p "$OUT" build
go vet ./...
go test ./...
CGO_ENABLED=0 GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "$FLAGS" -o "$OUT/cmms-edge-windows-amd64.exe" .
CGO_ENABLED=0 GOOS=darwin  GOARCH=arm64 go build -trimpath -ldflags "$FLAGS" -o build/edge-darwin-arm64 .
CGO_ENABLED=0 GOOS=darwin  GOARCH=amd64 go build -trimpath -ldflags "$FLAGS" -o build/edge-darwin-amd64 .
CGO_ENABLED=0 GOOS=linux   GOARCH=amd64 go build -trimpath -ldflags "$FLAGS" -o "$OUT/cmms-edge-linux-amd64" .
go run ./tools/makefat "$OUT/cmms-edge-darwin-universal" build/edge-darwin-arm64 build/edge-darwin-amd64
rm -rf build
ls -la "$OUT"
