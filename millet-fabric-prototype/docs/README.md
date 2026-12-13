# Quality-Aware Millet Genealogy: Fabric Prototype

This folder holds an end-to-end prototype of a genealogy ledger for millet batches.
It has three parts:

1. A **Python verification oracle** (`oracle/`). It checks each event before submission.
2. A **JavaScript chaincode** (`chaincode/index.js`) on Hyperledger Fabric 2.5.9. It records batches, transformations and moisture quality events, and it re-checks the same invariants.
3. A **terminal demo** (`scripts/demo.py`) that runs the oracle, submits only accepted events to Fabric, and sends invalid events directly to the chaincode to test its checks.

There is no dashboard, and no blockchain is simulated in Python. The oracle's verdicts are never reported as blockchain results. A transaction counts as committed only when Fabric prints a `VALID` commit line for it.

## Results

Every result below comes from a run on the author's Mac. Nothing is simulated.

| Check | Result | Source |
|---|---|---|
| Oracle unit tests | 35 tests, all OK (`python3 -m unittest discover -s tests -v`) | `outputs/oracle_tests.txt` |
| Test network | `mychannel` created; `peer0.org1` and `peer0.org2` joined; anchor peers set | network log |
| Chaincode package | `milletcc_1.0:0c5a4fbe1889f2b2f9d788cc043800924a409176dd8811f2c6ad7c60633233f0` | `peer lifecycle chaincode queryinstalled` |
| Chaincode definition | `milletcc` version 1.0, sequence 1, approved by Org1MSP and Org2MSP, committed on `mychannel` | `querycommitted` / commit output |
| Smoke test | `RegisterBatch`, `ReadBatch` and `GetBatchHistory` all worked; the history txId matched the registration txId | terminal output |
| End-to-end demo | 4 events accepted and committed; 3 rejected by the oracle; 3 bypass attempts rejected by the chaincode; batch and quality-event histories returned | `outputs/demo_run_quality_2.txt` |

Demo run highlights (run label `093636`, saved in `outputs/demo_run_quality_2.txt`):

- Valid registration, raw batch A: committed, txid `50fff9b8…19d3`, `VALID`.
- Valid registration, raw batch B: committed, txid `408e7134…4fe24`, `VALID`.
- Valid merge (A + B → 1100 kg mix, declared loss 164.0 kg DM): committed, txid `a72930bf…00e8fc`, `VALID`.
- Oversize transformation: rejected by the oracle (`MB-002`), not sent to Fabric.
- Unknown parent: rejected by the oracle (`GEN-001`), not sent to Fabric.
- Quality event, 10% → 60%: rejected by the oracle (`Q-002`), not sent to Fabric.
- Quality event, 10% → 11%: committed, txid `efc117ab…0139`, `VALID`.
- Bypass, oversize transformation: rejected by the chaincode after the quality event (residual −371.000 kg against an input of 979.000 kg DM).
- Bypass, unknown parent: rejected by the chaincode with the same not-found message.
- Bypass, quality event 11% → 60%: rejected by the chaincode (`moisture jump 49.00 pp exceeds limit 5 pp`).
- Raw batch A history: two versions (registration, then consumption by the merge), each with its txId.
- Quality history for the mix batch: one committed event, `Q-093636-2`, 10% → 11%, `changePp` 1, status `CHAINCODE_CHECKED`.

## Architecture

```
            +-------------------------+
 events --> |  Python oracle          |  rejects invalid events here
            |  (oracle/, in-process)  |  (not a blockchain component)
            +-----------+-------------+
                        | accepted events only
                        v
            +-------------------------+        +----------------------+
            | scripts/cc.sh           | -----> | Fabric test network  |
            | (peer CLI invoke/query) |        | 2 orgs, 1 orderer    |
            +-------------------------+        | channel: mychannel   |
                                               +----------+-----------+
                                                          | chaincode calls
                                                          v
                                               +----------------------+
                                               | milletcc (ccaas)     |
                                               | Node.js on the Mac,  |
                                               | port 9999            |
                                               +----------------------+
```

- **Oracle**: the Python gate. It keeps its own in-memory state, so it only knows batches it has seen in the current process. The demo therefore uses fresh batch IDs for each run.
- **Chaincode**: the on-ledger state. Each batch is stored under `BATCH:<id>`, each transformation under `TRANSFORMATION:<id>`, and each quality event under a composite key (`quality`, batch ID, event ID). History comes from Fabric's native key history.
- **Chaincode-as-a-service**: the chaincode runs as its own process on the Mac. The peers connect to it at `host.docker.internal:9999`. This replaces the Docker image build, which fails with the current Docker client (see *Known issues*).

## Project structure

```
millet-fabric-prototype/
  oracle/
    __init__.py        exports the oracle API
    events.py          batch model, event types, dry-matter formula
    oracle.py          validation rules (rule IDs: GEN-, MB-, Q-, SEQ-)
  tests/
    test_oracle.py     35 unit tests for the oracle only (not blockchain results)
  chaincode/
    index.js           the chaincode: RegisterBatch, RecordTransformation,
                       TransferBatch, ReadBatch, GetBatchHistory,
                       RecordQualityEvent, GetQualityHistory
    package.json       start script for the chaincode server
    ccaas/
      connection.json  where the peer finds the chaincode server
      metadata.json    package type and label
    milletcc_ccaas.tar.gz   built package (created by scripts/package_ccaas.sh)
  scripts/
    package_ccaas.sh   builds the ccaas package
    cc.sh              invoke or query the chaincode with JSON payloads
    demo.py            the end-to-end demo
  outputs/
    oracle_tests.txt   output of the unit tests
    demo_run.txt       output of the end-to-end demo (before quality events)
    demo_run_quality_2.txt   output of the demo with quality events (run 093636)
  docs/
    README.md          this file
```

## Setup

These steps assume macOS on Apple Silicon, Docker Desktop, Node.js 18 or later, and Python 3.

1. **Unit tests (no Fabric needed):**
   ```
   cd ~/mtech_dissertation/millet-fabric-prototype
   python3 -m unittest discover -s tests -v
   ```
2. **Fabric 2.5.9 binaries, images and samples:**
   ```
   mkdir -p ~/fabric && cd ~/fabric
   curl -sSLO https://raw.githubusercontent.com/hyperledger/fabric/main/scripts/install-fabric.sh
   chmod +x install-fabric.sh
   ./install-fabric.sh --fabric-version 2.5.9 binary docker samples
   ```
   The samples repo has no `v2.5` tag, so it stays on `main`. The network still ran with the 2.5.9 images.
3. **Test network with a channel:**
   ```
   cd ~/fabric/fabric-samples/test-network
   ./network.sh down
   ./network.sh up createChannel -c mychannel -ca
   ```
4. **Package the chaincode (chaincode-as-a-service):**
   ```
   cd ~/mtech_dissertation/millet-fabric-prototype
   bash scripts/package_ccaas.sh
   ```
5. **Install the package on both peers and get the package ID:**
   ```
   cd ~/fabric/fabric-samples/test-network
   export PATH=$PWD/../bin:$PATH
   export FABRIC_CFG_PATH=$PWD/../config/
   . scripts/envVar.sh
   setGlobals 1
   peer lifecycle chaincode install ~/mtech_dissertation/millet-fabric-prototype/chaincode/milletcc_ccaas.tar.gz
   setGlobals 2
   peer lifecycle chaincode install ~/mtech_dissertation/millet-fabric-prototype/chaincode/milletcc_ccaas.tar.gz
   setGlobals 1
   peer lifecycle chaincode queryinstalled
   ```
6. **Start the chaincode server** (leave this window open):
   ```
   cd ~/mtech_dissertation/millet-fabric-prototype/chaincode
   npm install
   export PACKAGE_ID=<package ID from step 5>
   CHAINCODE_ID=$PACKAGE_ID CHAINCODE_SERVER_ADDRESS=0.0.0.0:9999 npm start
   ```
7. **Approve and commit the definition** (back in the test-network window):
   ```
   export PACKAGE_ID=<package ID from step 5>
   peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com --channelID mychannel --name milletcc --version 1.0 --package-id $PACKAGE_ID --sequence 1 --tls --cafile $ORDERER_CA
   setGlobals 2
   peer lifecycle chaincode approveformyorg -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com --channelID mychannel --name milletcc --version 1.0 --package-id $PACKAGE_ID --sequence 1 --tls --cafile $ORDERER_CA
   peer lifecycle chaincode commit -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com --channelID mychannel --name milletcc --version 1.0 --sequence 1 --tls --cafile $ORDERER_CA --peerAddresses localhost:7051 --tlsRootCertFiles $PEER0_ORG1_CA --peerAddresses localhost:9051 --tlsRootCertFiles $PEER0_ORG2_CA
   ```
8. **Run the demo:**
   ```
   cd ~/mtech_dissertation/millet-fabric-prototype
   python3 scripts/demo.py | tee outputs/demo_run.txt
   ```
   Each run needs fresh batch IDs. The run label defaults to the clock time, or you can pass your own.

## Commands

| Command | What it does |
|---|---|
| `python3 -m unittest discover -s tests -v` | Oracle unit tests. Not blockchain results. |
| `bash scripts/cc.sh invoke <Function> '<json>'` | Submit a transaction to Fabric (Org1 identity). |
| `bash scripts/cc.sh query <Function> '<json>'` | Read from the ledger. |
| `python3 scripts/demo.py [label]` | Oracle first, then Fabric. Also runs the bypass attempts and history queries. |

## Limitations and known issues

**Blockchain and deployment**

- **Docker client mismatch.** The Fabric 2.5.9 peers build chaincode by calling Docker with API version 1.25. Docker Desktop 29.6.2 requires at least 1.40, so the normal `network.sh deployCC` path fails. Setting `DOCKER_API_VERSION=1.44` in the peer environment did not fix it. The workaround is chaincode-as-a-service. The variable is still set in `compose/compose-test-net.yaml` in the samples copy. It has no effect on the workaround.
- **Chaincode code changed without a version bump.** `RecordQualityEvent` and `GetQualityHistory` were added by restarting the chaincode server. The package, label, version and sequence did not change. On a real network, a code change like this needs a new chaincode version and sequence.
- **Test network only.** This is a two-org Fabric test network on one Mac, with the default majority endorsement policy. It is not a production deployment.
- **Chaincode runs on the developer's machine.** The chaincode server is a Node process started by hand. If it stops, the peers cannot invoke the chaincode.
- **Samples on `main`.** The `fabric-samples` repo has no 2.5 tag, so the test-network scripts come from `main`. The network worked with 2.5.9 images, but this is not a pinned configuration.

**Security and identity**

- **Owner and operator are plain strings.** The chaincode does not check which Fabric identity submitted an event. Any client that can reach the peers, using any valid Fabric identity, can name any owner. The demo submits everything as the Org1 admin. The ledger proves what was written, not who was authorised to write it.
- **Chaincode verification status is self-reported.** `verificationStatus` is set to `CHAINCODE_CHECKED` by the chaincode that applied the rules. It records that the checks passed; it is not an independent verification.
- **Quality event IDs are checked per batch.** The chaincode rejects a repeated event ID for the same batch. The oracle does not check event IDs, so a repeat is caught at Fabric submission, not before.
- **Clients supply timestamps.** Event timestamps come from the payload, not the peers' clocks. That keeps endorsement deterministic, but it means a client can backdate or forward-date an event. The chaincode only checks that timestamps don't go backwards for a given batch.
- **Bypass protection depends on duplicated rules.** The chaincode repeats the oracle's mass-balance rule and quality jump rule with the same constants (`REL_TOLERANCE = 0.02`, `MAX_MOISTURE_JUMP_PP = 5.0`). If the two drift apart, the oracle and the ledger will disagree. Nothing enforces that they match.

**Model coverage**

- **Quality events record moisture only.** `RecordQualityEvent` stores moisture measurements, with the range and 5 pp jump checks. It does not record other quality attributes such as purity or weight.
- **Measurement uncertainty is not implemented.** The oracle uses only the relative tolerance (`rel_tolerance`). The measurement-variance term in the v0.7.4 threshold is not in this prototype.
- **The oracle holds its own state.** It is an in-memory replay, so it does not survive a restart. It has no persistence and cannot rebuild its state from the ledger.
- **Demo status check.** The demo counts an event as committed only when Fabric reports `VALID`. The saved output in `outputs/demo_run.txt` came from a run of the current script (run label `091302`).

**Not yet done**

- Fabric endorsement policies beyond the default have not been tested.
- The v0.7.4 specification's Fabric v2.5 verification items (key-level endorsement, distributed key generation) have not been checked against this network.
- No benchmark or performance measurement has been run. Any figure for throughput or latency would be a new measurement, not a result from this prototype.
