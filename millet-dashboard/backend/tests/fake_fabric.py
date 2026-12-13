"""In-memory stand-in for the chaincode, used only by tests.

Record shapes follow chaincode/index.js (RegisterBatch, RecordTransformation, TransferBatch,
RecordQualityEvent). Outcomes of invoke are scripted, to imitate what cc.sh can return.
This checks the backend's state rules. It is not evidence of live chaincode behaviour."""
from __future__ import annotations

import copy
from typing import Any, Dict, List

from app.fabric_client import FabricClient, FabricUnavailable, InvokeResult, NotFound, Outcome


class FakeFabric(FabricClient):
    def __init__(self) -> None:
        super().__init__(cc_script="/nonexistent")
        self.ledger: Dict[str, Dict[str, Any]] = {}
        self.quality: Dict[str, List[dict]] = {}
        self.invoke_calls: List[str] = []
        self.plan: List[str] = []   # VALID, REJECT, FAIL, TIMEOUT_APPLIED, TIMEOUT_NOT_APPLIED
        self.query_down = False

    def _apply(self, fn: str, p: Dict[str, Any]) -> None:
        if fn == "RegisterBatch":
            self.ledger[p["batchId"]] = {
                "docType": "batch", "batchId": p["batchId"], "crop": p["crop"], "origin": p["origin"],
                "quantityKg": p["quantityKg"], "moisturePct": p["moisturePct"], "owner": p["owner"],
                "parentIds": [], "consumed": False, "createdAt": p["timestamp"], "lastEventAt": p["timestamp"]}
        elif fn == "RecordTransformation":
            first = self.ledger[p["inputIds"][0]]
            for i in p["inputIds"]:
                self.ledger[i]["consumed"] = True
                self.ledger[i]["lastEventAt"] = p["timestamp"]
            for o in p["outputs"]:
                self.ledger[o["batchId"]] = {
                    "docType": "batch", "batchId": o["batchId"], "crop": first["crop"], "origin": first["origin"],
                    "quantityKg": o["quantityKg"], "moisturePct": o["moisturePct"], "owner": o["owner"],
                    "parentIds": list(p["inputIds"]), "consumed": False, "createdAt": p["timestamp"],
                    "lastEventAt": p["timestamp"], "transformationId": p["transformationId"]}
        elif fn == "TransferBatch":
            r = self.ledger[p["batchId"]]
            r["owner"], r["lastEventAt"] = p["toOwner"], p["timestamp"]
        elif fn == "RecordQualityEvent":
            rec = {"docType": "quality", "eventId": p["eventId"], "batchId": p["batchId"],
                   "previousMoisturePct": p["previousMoisturePct"], "newMoisturePct": p["newMoisturePct"],
                   "changePp": p["changePp"], "timestamp": p["timestamp"], "eventType": p["eventType"],
                   "verificationStatus": "CHAINCODE_CHECKED"}
            self.quality.setdefault(p["batchId"], []).append(rec)
            r = self.ledger[p["batchId"]]
            r["moisturePct"], r["lastEventAt"] = p["newMoisturePct"], p["timestamp"]

    def invoke(self, fn: str, payload: Dict[str, Any]) -> InvokeResult:
        self.invoke_calls.append(fn)
        mode = self.plan.pop(0) if self.plan else "VALID"
        if mode == "VALID":
            self._apply(fn, payload)
            return InvokeResult(Outcome.COMMITTED, "tx" + str(len(self.invoke_calls)), "committed with status VALID")
        if mode == "REJECT":
            return InvokeResult(Outcome.REJECTED, None, "endorsement failure (fake)")
        if mode == "FAIL":
            return InvokeResult(Outcome.FAILED, "txf", "committed with status MVCC_READ_CONFLICT (fake)")
        if mode == "TIMEOUT_APPLIED":
            self._apply(fn, payload)
            return InvokeResult(Outcome.UNCERTAIN, None, "no answer within 120s (fake)")
        if mode == "TIMEOUT_NOT_APPLIED":
            return InvokeResult(Outcome.UNCERTAIN, None, "no answer within 120s (fake)")
        raise AssertionError(mode)

    def query(self, fn: str, payload: Dict[str, Any]) -> Any:
        if self.query_down:
            raise FabricUnavailable("fake: fabric down")
        bid = payload.get("batchId")
        if fn == "ReadBatch":
            if bid not in self.ledger:
                raise NotFound(f"batch {bid} does not exist (fake)")
            return copy.deepcopy(self.ledger[bid])
        if fn == "GetQualityHistory":
            return {"batchId": bid, "events": copy.deepcopy(self.quality.get(bid, []))}
        if fn == "GetBatchHistory":
            return {"batchId": bid, "versions": [{"txId": "fake", "isDelete": False,
                                                 "state": copy.deepcopy(self.ledger[bid])}]
                    if bid in self.ledger else []}
        raise AssertionError(fn)
