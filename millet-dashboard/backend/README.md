# Backend (Stage 2)

FastAPI service that sits in front of the existing Fabric prototype. It reuses the
Python oracle directly and calls the existing `scripts/cc.sh` for Fabric access.
Fabric is the source of truth. SQLite holds only a lookup index and this backend's
submission record.

## Folder structure

    backend/
      app/
        bridge.py          imports the existing oracle package (not modified)
        config.py          environment-driven settings
        fabric_client.py   cc.sh wrapper; classifies each invoke outcome
        codec.py           request -> oracle event + chaincode payload
        index_store.py     SQLite: batch_index and submission_attempts
        service.py         write path, uncertainty handling, reconcile, rebuild
        api.py             FastAPI routes (thin)
      tests/
        fake_fabric.py     in-memory chaincode stand-in for tests only
        test_backend.py    state-rule tests
      requirements.txt
      .env.example

## Transaction flow

1. Create a `submission_attempts` row with status PENDING.
2. Check the request on a deep copy of the live oracle. The live oracle is not changed.
   - Oracle refuses: status REJECTED (source oracle). Fabric is not called.
3. Read any ledger data the index needs. If the read fails: FAILED, nothing sent.
4. Mark SUBMITTED, then call `cc.sh invoke`.
5. Classify the result:
   - COMMITTED (commit status VALID): one SQLite transaction marks the attempt
     COMMITTED, writes the index rows and marks consumed inputs. Then the live oracle
     is replaced by the validated copy.
   - REJECTED (refused at endorsement, never ordered): status REJECTED. Nothing changes.
   - FAILED (ordered, non-VALID code): status FAILED. Nothing changes.
   - UNCERTAIN (timeout, orderer error, no commit line): status UNCERTAIN. The backend
     queries the ledger for the effect.
     - Applied on the ledger: treated as COMMITTED, exactly once.
     - Not applied: FAILED.
     - Cannot tell: stays UNCERTAIN. Every ID the attempt touched is locked, and any
       new write touching those IDs gets HTTP 409 without contacting Fabric.
       `POST /api/attempts/{id}/reconcile` retries the check.

## Startup

1. PENDING attempts are set to FAILED. They were never sent.
2. SUBMITTED and UNCERTAIN attempts are checked against the ledger, as above.
3. The live oracle is rebuilt from the ledger, reading `ReadBatch` for each indexed
   batch. Parent integrity is checked and the rebuild fails closed (writes refused)
   if anything is missing.

## What is and is not authoritative

- Fabric ledger values are authoritative. The API returns them as `ledger`.
- `backendIndex` and `/api/attempts` are the backend's own record. They are not a
  blockchain audit trail. Losing `dashboard.sqlite3` loses the lookup index and this
  submission record. Recovery from Fabric is not claimed: the chaincode has no
  query-all function.
- Oracle and chaincode validation are not identical. The oracle takes an output's crop
  and origin from the output spec. The chaincode takes them from the first input. The
  oracle also checks rules the chaincode does not, and the chaincode skips ordering on
  unparseable timestamps. The oracle and chaincode are not changed in this stage.

## Run

    cd backend
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env        # then edit paths if needed
    # Oracle tests (existing project, must stay at 35 passing)
    (cd ../../millet-fabric-prototype && python3 -m unittest discover -s tests)
    # Backend tests (no Fabric needed)
    python3 -m unittest discover -s tests -v
    # Server (needs the Fabric test network running for live use)
    uvicorn app.api:make_app --factory --port 8000
