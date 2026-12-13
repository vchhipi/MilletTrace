"""Translates a request into (a) the oracle event and (b) the chaincode payload.

Pure functions. The oracle event carries the crop and origin of each output,
as the oracle expects. The chaincode payload omits them, because the chaincode
takes output crop and origin from the first input instead (see README).
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, Mapping, NamedTuple, Set

from .bridge import Batch, OutputSpec, QualityEvent, RecordTransformation, RegisterBatch, TransferBatch

KINDS = ("register", "transform", "transfer", "quality")


class Build(NamedTuple):
    event: Any
    fn: str
    cc_payload: Dict[str, Any]
    touched: Set[str]
    subject: str


def prepare(kind: str, req: Dict[str, Any], batches: Mapping[str, Batch]) -> None:
    """Fields the backend decides before the attempt is recorded. Mutates req."""
    if kind == "quality":
        req.setdefault("eventId", "EV-" + uuid.uuid4().hex[:16])
        bid = req["batchId"]
        req["previousMoisturePct"] = batches[bid].moisture_pct if bid in batches else 0.0


def build(kind: str, req: Mapping[str, Any], batches: Mapping[str, Batch]) -> Build:
    if kind == "register":
        bid = str(req["batchId"])
        qty, moist = float(req["quantityKg"]), float(req["moisturePct"])
        ev = RegisterBatch(bid, req["crop"], req["origin"], qty, moist, req["owner"], req["timestamp"])
        cc = {"batchId": bid, "crop": req["crop"], "origin": req["origin"], "quantityKg": qty,
              "moisturePct": moist, "owner": req["owner"], "timestamp": req["timestamp"]}
        return Build(ev, "RegisterBatch", cc, {bid}, bid)

    if kind == "transform":
        tid = str(req["transformationId"])
        inputs = [str(i) for i in req["inputIds"]]
        outs = list(req["outputs"])
        loss = float(req.get("declaredLossDmKg", 0.0))
        ev = RecordTransformation(
            tid, req["operator"], req["timestamp"], tuple(inputs),
            tuple(OutputSpec(o["batchId"], o["crop"], o["origin"], float(o["quantityKg"]),
                             float(o["moisturePct"]), o["owner"]) for o in outs),
            loss,
        )
        cc = {"transformationId": tid, "operator": req["operator"], "timestamp": req["timestamp"],
              "inputIds": inputs,
              "outputs": [{"batchId": o["batchId"], "owner": o["owner"],
                           "quantityKg": float(o["quantityKg"]), "moisturePct": float(o["moisturePct"])}
                          for o in outs],
              "declaredLossDmKg": loss}
        touched = set(inputs) | {o["batchId"] for o in outs} | {"TX:" + tid}
        return Build(ev, "RecordTransformation", cc, touched, tid)

    if kind == "transfer":
        bid = req["batchId"]
        ev = TransferBatch(bid, req["fromOwner"], req["toOwner"], req["timestamp"])
        cc = {"batchId": bid, "fromOwner": req["fromOwner"], "toOwner": req["toOwner"],
              "timestamp": req["timestamp"]}
        return Build(ev, "TransferBatch", cc, {bid}, bid)

    if kind == "quality":
        bid = req["batchId"]
        new, prev = float(req["newMoisturePct"]), float(req["previousMoisturePct"])
        ev = QualityEvent(bid, new, req["reporter"], req["timestamp"])
        cc = {"eventId": req["eventId"], "batchId": bid, "timestamp": req["timestamp"],
              "eventType": "MOISTURE", "previousMoisturePct": prev, "newMoisturePct": new,
              "changePp": new - prev}
        return Build(ev, "RecordQualityEvent", cc, {bid}, bid)

    raise ValueError(f"unknown kind {kind}")
