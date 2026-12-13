#!/usr/bin/env bash
# Invoke or query the milletcc chaincode on the Fabric test network (Org1 identity).
#
# Usage:
#   bash scripts/cc.sh invoke RegisterBatch '{"batchId":"B-RAW-001",...}'
#   bash scripts/cc.sh query  ReadBatch    '{"batchId":"B-RAW-001"}'
#
# The chaincode takes one JSON payload argument. Fabric's CLI needs that wrapped
# as {"function":..., "Args":[...]}; python3 does the JSON quoting here.
set -eo pipefail

MODE="${1:?usage: cc.sh invoke|query <Function> '<json>'}"
FN="${2:?missing function name}"
PAYLOAD="${3:?missing JSON payload}"
NET="$HOME/fabric/fabric-samples/test-network"

cd "$NET"
export PATH="$NET/../bin:$PATH"
export FABRIC_CFG_PATH="$NET/../config/"
OVERRIDE_ORG=""
. scripts/envVar.sh >/dev/null
setGlobals 1

ARGS=$(python3 -c 'import json,sys; print(json.dumps({"function":"org.millet.genealogy:"+sys.argv[1],"Args":[sys.argv[2]]}))' "$FN" "$PAYLOAD")

if [ "$MODE" = "invoke" ]; then
  peer chaincode invoke \
    -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com \
    -C mychannel -n milletcc \
    --tls --cafile "$ORDERER_CA" \
    --peerAddresses localhost:7051 --tlsRootCertFiles "$PEER0_ORG1_CA" \
    --peerAddresses localhost:9051 --tlsRootCertFiles "$PEER0_ORG2_CA" \
    -c "$ARGS" --waitForEvent
elif [ "$MODE" = "query" ]; then
  peer chaincode query -C mychannel -n milletcc -c "$ARGS"
else
  echo "mode must be invoke or query" >&2
  exit 1
fi
