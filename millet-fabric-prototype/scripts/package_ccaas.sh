#!/usr/bin/env bash
# Builds chaincode/milletcc_ccaas.tar.gz for `peer lifecycle chaincode install`.
# Run from anywhere: bash scripts/package_ccaas.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

cp "$ROOT/chaincode/ccaas/connection.json" "$WORK/connection.json"
(cd "$WORK" && tar czf code.tar.gz connection.json)

cp "$ROOT/chaincode/ccaas/metadata.json" "$WORK/metadata.json"
(cd "$WORK" && tar czf "$ROOT/chaincode/milletcc_ccaas.tar.gz" metadata.json code.tar.gz)

echo "Wrote $ROOT/chaincode/milletcc_ccaas.tar.gz"
tar tzf "$ROOT/chaincode/milletcc_ccaas.tar.gz"
