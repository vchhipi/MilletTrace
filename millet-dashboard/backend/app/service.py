"""Write path, uncertainty handling, recovery from the ledger, and reads.

Invariants:
  1. The live Oracle changes only after Fabric confirms VALID (or a ledger query confirms an
     uncertain attempt was applied). Validation runs on a copy.
  2. The lookup index changes only in the same SQLite transaction that marks an attempt
     COMMITTED. Failed, rejected and uncertain attempts never touch it.
  3. An attempt with unknown outcome locks every ID it touched. Writes touching a locked ID are
     refused without contacting Fabric.
  4. Recovery never reports a complete rebuild. The chaincode cannot list batches, so the backend
     only knows (a) batches in its index and (b) batches reachable from a seed list by parentIds.
     Recovery is therefore PARTIAL (or UNVERIFIED with no seed list), and writes are refused
     unless the operator sets ALLOW_PARTIAL_WRITES=true.
"""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .bridge import Batch, Oracle, dry_matter_kg, parse_ts
from .codec import build, prepare
from .fabric_client import (FabricClient, FabricQueryError, FabricUnavailable,
                            InvokeResult, NotFound, Outcome)
from .index_store import UNRESOLVED, IndexStore

HEALTHCHECK_ID = "__healthcheck__"

# Capabilities the ledger does not provide. Reported in every recovery state.
LIMITATIONS: List[str] = [
    "The chaincode has no query-all function, so the backend cannot enumerate batches on the ledger.",
    "Records store parentIds only, so descendants of a recovered batch cannot be discovered.",
    "Transformation records (TRANSFORMATION:<id>: operator, inputIds, declaredLossDmKg) have no query "
    "function. Only transformationId on each output is available.",
    "The oracle's duplicate-transformation check covers only transformations reachable from the recovered set.",
    "Oracle accepted_log and rejected_log cannot be rebuilt from the ledger.",
]
NO_SEED_NOTE = ("No seed list is configured. Batches are recovered only from the backend's own index, so "
                "the backend cannot show what the ledger holds.")

REQUIRED_FIELDS: Dict[str, Any] = {
    "batchId": str, "crop": str, "origin": str, "quantityKg": "num", "moisturePct": "num",
    "owner": str, "parentIds": list, "consumed": bool, "createdAt": str, "lastEventAt": str,
}


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra


class RecoveryError(Exception):
    """Recovery cannot be completed safely. The backend stays not-ready."""


def validate_record(bid: str, rec: Any) -> None:
    """Checks a ReadBatch response against the shape written by RegisterBatch and
    RecordTransformation in chaincode/index.js."""
    if not isinstance(rec, dict):
        raise RecoveryError(f"{bid}: ledger returned a non-object record")
    if rec.get("docType") != "batch":
        raise RecoveryError(f"{bid}: docType is {rec.get('docType')!r}, expected 'batch'")
    if rec.get("batchId") != bid:
        raise RecoveryError(f"{bid}: ledger record names batchId {rec.get('batchId')!r}")
    for key, kind in REQUIRED_FIELDS.items():
        val = rec.get(key)
        if kind == "num":
            ok = isinstance(val, (int, float)) and not isinstance(val, bool)
        else:
            ok = isinstance(val, kind)
        if not ok:
            raise RecoveryError(f"{bid}: field {key} is missing or has the wrong type ({val!r})")
    tid = rec.get("transformationId")
    if tid is not None and not isinstance(tid, str):
        raise RecoveryError(f"{bid}: transformationId has the wrong type ({tid!r})")


class OracleService:
    def __init__(self, store: IndexStore, fabric: FabricClient, allow_partial_writes: bool = False,
                 allow_partial_registrations: bool = False,
                 seed_file: Optional[Path] = None) -> None:
        self.store = store
        self.fabric = fabric
        self.allow_partial_writes = allow_partial_writes
        self.allow_partial_registrations = allow_partial_registrations
        self.seed_file = Path(seed_file) if seed_file else None
        self.lock = threading.RLock()
        self.oracle: Oracle = Oracle()
        self.ready = False
        self.startup_error: Optional[str] = None
        self.recovery: Dict[str, Any] = self._blank_recovery("NOT_STARTED")

    @staticmethod
    def _blank_recovery(status: str) -> Dict[str, Any]:
        return {"status": status, "seedsConfigured": False, "seedCount": 0, "closureSize": 0,
                "importedRows": 0, "indexedBatches": 0, "unresolvedAttempts": [], "notes": [],
                "limitations": list(LIMITATIONS)}

    @property
    def writes_enabled(self) -> bool:
        return self.ready and self.allow_partial_writes

    @property
    def registration_enabled(self) -> bool:
        return self.ready and (
            self.allow_partial_writes or self.allow_partial_registrations
        )

    # ================================================================ startup
    def startup(self) -> None:
        with self.lock:
            self.ready = False
            self.startup_error = None
            self.recovery = self._blank_recovery("RUNNING")
            try:
                self._resolve_unfinished()
                self._recover()
            except Exception as exc:
                self.ready = False
                self.startup_error = str(exc)
                self.recovery = self._blank_recovery("FAILED")
                self.recovery["notes"].append(str(exc))

    def _resolve_unfinished(self) -> None:
        # PENDING: never sent to Fabric, so nothing can have been applied.
        for row in self.store.list_attempts(status="PENDING"):
            self.store.set_status(row["attempt_id"], "FAILED", source="backend",
                                  message="abandoned at restart: never sent to Fabric")
        # SUBMITTED / UNCERTAIN: ask the ledger. A failure leaves the attempt unresolved.
        for row in self.store.list_attempts_in(UNRESOLVED):
            try:
                self._resolve(row["attempt_id"], apply_to_oracle=False)
            except Exception:
                pass

    def _load_seeds(self) -> Optional[List[str]]:
        if self.seed_file is None or not self.seed_file.exists():
            return None
        try:
            data = json.loads(self.seed_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RecoveryError(f"seed file {self.seed_file} is unreadable: {exc}") from exc
        ids = data.get("seedBatchIds") if isinstance(data, dict) else None
        if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
            raise RecoveryError('seed file must contain {"seedBatchIds": ["<batch id>", ...]}')
        return sorted(set(ids))

    def _recover(self) -> None:
        seeds = self._load_seeds()
        report = self._blank_recovery("PARTIAL" if seeds is not None else "UNVERIFIED")
        report["seedsConfigured"] = seeds is not None
        report["seedCount"] = len(seeds or [])
        if seeds is None:
            report["notes"].append(NO_SEED_NOTE)

        if seeds is not None:
            closure = self._fetch_closure(seeds)
            report["closureSize"] = len(closure)
            existing = set(self.store.index_ids())
            rows = [{"batch_id": bid, "origin_kind": "seed" if bid in seeds else "ancestor",
                     "crop": rec["crop"], "parent_ids": rec["parentIds"], "consumed": rec["consumed"]}
                    for bid, rec in closure.items() if bid not in existing]
            report["importedRows"] = self.store.import_rows(rows)

        records = {bid: self._fetch_strict(bid) for bid in self.store.index_ids()}
        self.oracle = self._build_oracle(records)
        self.ready = True
        report["indexedBatches"] = len(records)
        report["unresolvedAttempts"] = [r["attempt_id"] for r in self.store.list_attempts_in(UNRESOLVED)]
        if report["unresolvedAttempts"]:
            report["notes"].append("Unresolved attempts exist; their IDs are locked and their effect "
                                   "may be missing from recovered state.")
        self.recovery = report

    def _fetch_strict(self, bid: str) -> Dict[str, Any]:
        try:
            rec = self.fabric.query("ReadBatch", {"batchId": bid})
        except NotFound as exc:
            raise RecoveryError(f"{bid} is in the backend index or seed list but does not exist on the ledger") from exc
        except FabricQueryError as exc:
            raise RecoveryError(f"could not read {bid} from Fabric: {exc}") from exc
        validate_record(bid, rec)
        return rec

    def _fetch_closure(self, seeds: List[str]) -> Dict[str, Dict[str, Any]]:
        """Seeds plus every ancestor reachable through parentIds. Fails if any ancestor is missing."""
        records: Dict[str, Dict[str, Any]] = {}
        stack = list(seeds)
        while stack:
            bid = stack.pop()
            if bid in records:
                continue
            rec = self._fetch_strict(bid)
            records[bid] = rec
            stack.extend(rec["parentIds"])
        return records

    def _build_oracle(self, records: Dict[str, Dict[str, Any]]) -> Oracle:
        oracle = Oracle()
        for bid, rec in records.items():
            for parent in rec["parentIds"]:
                if parent not in records:
                    raise RecoveryError(f"{bid} lists parent {parent}, which is not in the recovered set")
                if not records[parent]["consumed"]:
                    raise RecoveryError(f"parent {parent} of {bid} is not marked consumed on the ledger")
            try:
                oracle.batches[bid] = Batch(
                    batch_id=bid, crop=rec["crop"], origin=rec["origin"],
                    quantity_kg=float(rec["quantityKg"]), moisture_pct=float(rec["moisturePct"]),
                    parent_ids=tuple(rec["parentIds"]), timestamp=parse_ts(rec["createdAt"]),
                    owner=rec["owner"], last_timestamp=parse_ts(rec["lastEventAt"]),
                    consumed=bool(rec["consumed"]),
                )
            except ValueError as exc:
                raise RecoveryError(f"{bid}: timestamp cannot be parsed: {exc}") from exc
            if rec.get("transformationId"):
                oracle.transformation_ids.add(rec["transformationId"])
        return oracle

    # ================================================================ writes
    def submit(self, kind: str, req: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            self._require_writable(kind)
            try:
                prepare(kind, req, self.oracle.batches)
                b = build(kind, req, self.oracle.batches)
            except (KeyError, ValueError, TypeError) as exc:
                raise ServiceError(422, "malformed", f"request is missing or has an invalid field: {exc}") from exc

            busy = sorted(b.touched & self.store.locked_ids())
            if busy:
                raise ServiceError(409, "locked",
                                   "one or more IDs have an unresolved earlier attempt; reconcile it first",
                                   lockedIds=busy)

            aid = self.store.create_attempt(kind, b.subject, req, b.touched)

            candidate = copy.deepcopy(self.oracle)
            try:
                verdict = candidate.submit(b.event)
            except Exception as exc:
                self.store.set_status(aid, "REJECTED", source="oracle", message=f"oracle error: {exc}")
                raise ServiceError(422, "oracle_error", f"oracle could not evaluate the request: {exc}",
                                   attemptId=aid) from exc
            if not verdict.accepted:
                self.store.set_status(aid, "REJECTED", source="oracle", message="; ".join(verdict.violations))
                raise ServiceError(422, "oracle_rejected",
                                   "rejected by the Python oracle; nothing was sent to Fabric",
                                   attemptId=aid, violations=list(verdict.violations))

            try:
                plan = self._index_plan(kind, req)
            except FabricQueryError as exc:
                self.store.set_status(aid, "FAILED", source="backend",
                                      message=f"could not read the ledger before sending; nothing sent: {exc}")
                raise ServiceError(503, "fabric_unavailable", "could not read the ledger; nothing was sent",
                                   attemptId=aid) from exc

            self.store.set_status(aid, "SUBMITTED", source="backend", message=f"sending to chaincode {b.fn}")
            result = self.fabric.invoke(b.fn, b.cc_payload)
            return self._finish(aid, candidate, result, plan)

    def _finish(self, aid: str, candidate: Oracle, result: InvokeResult,
                plan: Tuple[List[Dict[str, Any]], List[str]]) -> Dict[str, Any]:
        rows, consumed = plan
        if result.outcome is Outcome.COMMITTED:
            self.store.set_status(aid, "SUBMITTED", source="fabric", txid=result.txid,
                                  message="Fabric returned VALID; recording locally")
            return self._record_commit(aid, result.txid, "committed by Fabric with status VALID",
                                       rows, consumed, candidate)
        if result.outcome is Outcome.REJECTED:
            self.store.set_status(aid, "REJECTED", source="chaincode", message=result.message)
            raise ServiceError(422, "chaincode_rejected",
                               "refused by the chaincode at endorsement; nothing was committed",
                               attemptId=aid, detail=result.message)
        if result.outcome is Outcome.FAILED:
            self.store.set_status(aid, "FAILED", source="fabric", txid=result.txid, message=result.message)
            raise ServiceError(502, "fabric_not_applied", "ordered but not applied (non-VALID status)",
                               attemptId=aid, txid=result.txid, detail=result.message)
        self.store.set_status(aid, "UNCERTAIN", source="fabric", message=result.message)
        outcome = self._resolve(aid, apply_to_oracle=True)
        if outcome == "COMMITTED":
            row = self.store.get_attempt(aid)
            return {"ok": True, "status": "COMMITTED", "attemptId": aid, "txid": row["txid"],
                    "message": "outcome was uncertain; the ledger confirms it was applied"}
        if outcome == "FAILED":
            raise ServiceError(502, "fabric_not_applied",
                               "outcome was uncertain; the ledger confirms it was NOT applied", attemptId=aid)
        return {"ok": False, "status": "UNCERTAIN", "attemptId": aid,
                "message": "outcome could not be confirmed; the IDs stay locked until reconcile succeeds",
                "lockedIds": sorted(build_locked(self.store, aid))}

    def _record_commit(self, aid: str, txid: Optional[str], msg: str, rows: List[Dict[str, Any]],
                       consumed: List[str], candidate: Optional[Oracle]) -> Dict[str, Any]:
        try:
            self.store.commit_attempt(aid, txid, msg, rows, consumed)
        except Exception as exc:
            raise ServiceError(500, "local_index_failed",
                               "Fabric committed the transaction, but the local index could not be updated. "
                               "The IDs stay locked until reconcile succeeds.",
                               attemptId=aid, txid=txid, detail=str(exc)) from exc
        if candidate is not None:
            self.oracle = candidate
        return {"ok": True, "status": "COMMITTED", "attemptId": aid, "txid": txid, "message": msg}

    # ================================================================ reconcile
    def reconcile(self, aid: str) -> Dict[str, Any]:
        with self.lock:
            self._require_ready()
            row = self.store.get_attempt(aid)
            if row is None:
                raise ServiceError(404, "not_found", f"no attempt {aid}")
            if row["status"] not in UNRESOLVED:
                return {"ok": True, "attemptId": aid, "status": row["status"], "message": "nothing to reconcile"}
            outcome = self._resolve(aid, apply_to_oracle=True)
            return {"ok": outcome != "UNCERTAIN", "attemptId": aid, "status": outcome,
                    "message": "reconciled against the ledger"}

    def _resolve(self, aid: str, apply_to_oracle: bool) -> str:
        """Decide an unresolved attempt from ledger state. Returns COMMITTED, FAILED or UNCERTAIN."""
        row = self.store.get_attempt(aid)
        assert row is not None
        kind = row["kind"]
        req = json.loads(row["request_json"])
        state = self._effect_state(kind, req)
        if state == "UNKNOWN":
            return "UNCERTAIN"
        if state == "NOT_APPLIED":
            self.store.set_status(aid, "FAILED", source="fabric", message="checked on the ledger: not applied")
            return "FAILED"
        candidate: Optional[Oracle] = None
        if apply_to_oracle:
            b = build(kind, req, self.oracle.batches)
            candidate = copy.deepcopy(self.oracle)
            verdict = candidate.submit(b.event)
            if not verdict.accepted:
                self.store.set_status(aid, "UNCERTAIN", source="backend",
                                      message="ledger shows it applied, but the oracle refuses to replay it: "
                                              + "; ".join(verdict.violations))
                return "UNCERTAIN"
        try:
            rows, consumed = self._index_plan(kind, req)
            self._record_commit(aid, row["txid"], "confirmed on the ledger after an uncertain response",
                                rows, consumed, candidate)
        except ServiceError as exc:
            self.store.set_status(aid, "UNCERTAIN", source="backend", message=exc.message)
            return "UNCERTAIN"
        except FabricQueryError as exc:
            self.store.set_status(aid, "UNCERTAIN", source="backend",
                                  message=f"ledger shows it applied, but a read failed: {exc}")
            return "UNCERTAIN"
        return "COMMITTED"

    def _effect_state(self, kind: str, req: Dict[str, Any]) -> str:
        """APPLIED / NOT_APPLIED / UNKNOWN for the effect this attempt would have had."""
        try:
            if kind == "register":
                rec = self._read(req["batchId"])
                if rec is None:
                    return "NOT_APPLIED"
                same = (rec.get("crop") == req["crop"] and rec.get("origin") == req["origin"]
                        and float(rec.get("quantityKg")) == float(req["quantityKg"])
                        and float(rec.get("moisturePct")) == float(req["moisturePct"])
                        and rec.get("owner") == req["owner"] and rec.get("createdAt") == req["timestamp"])
                return "APPLIED" if same else "NOT_APPLIED"

            if kind == "transform":
                found = [self._read(o["batchId"]) for o in req["outputs"]]
                if all(f is None for f in found):
                    return "NOT_APPLIED"
                matches = [
                    f is not None and f.get("transformationId") == req["transformationId"]
                    and float(f["quantityKg"]) == float(o["quantityKg"])
                    and float(f["moisturePct"]) == float(o["moisturePct"])
                    and f.get("owner") == o["owner"]
                    for f, o in zip(found, req["outputs"])
                ]
                return "APPLIED" if all(matches) else "UNKNOWN"

            if kind == "transfer":
                rec = self._read(req["batchId"])
                if rec is None:
                    return "NOT_APPLIED"
                # Owner-only comparison: the stored timestamp format is not verified.
                if req["fromOwner"] == req["toOwner"]:
                    return "UNKNOWN"
                if rec.get("owner") == req["toOwner"]:
                    return "APPLIED"
                if rec.get("owner") == req["fromOwner"]:
                    return "NOT_APPLIED"
                return "UNKNOWN"

            if kind == "quality":
                events = self.fabric.query("GetQualityHistory", {"batchId": req["batchId"]})["events"]
                for e in events:
                    if e.get("eventId") == req["eventId"]:
                        return "APPLIED" if float(e["newMoisturePct"]) == float(req["newMoisturePct"]) else "UNKNOWN"
                return "NOT_APPLIED"
        except FabricUnavailable:
            return "UNKNOWN"
        raise ValueError(f"unknown kind {kind}")

    # ================================================================ helpers
    def _read(self, bid: str) -> Optional[Dict[str, Any]]:
        try:
            return self.fabric.query("ReadBatch", {"batchId": bid})
        except NotFound:
            return None

    def _ledger_record(self, bid: str) -> Dict[str, Any]:
        """Used before a write. A failure here means nothing has been sent yet."""
        try:
            rec = self.fabric.query("ReadBatch", {"batchId": bid})
        except NotFound as exc:
            raise FabricQueryError(f"batch {bid} does not exist on the ledger") from exc
        try:
            validate_record(bid, rec)
        except RecoveryError as exc:
            raise FabricQueryError(str(exc)) from exc
        return rec

    def _index_plan(self, kind: str, req: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
        if kind == "register":
            return [{"batch_id": req["batchId"], "origin_kind": "registered",
                     "crop": req["crop"], "parent_ids": [], "consumed": False}], []
        if kind == "transform":
            crop = self._ledger_record(req["inputIds"][0])["crop"]
            rows = [{"batch_id": o["batchId"], "origin_kind": "output", "crop": crop,
                     "parent_ids": list(req["inputIds"]), "consumed": False} for o in req["outputs"]]
            return rows, list(req["inputIds"])
        return [], []

    def _require_ready(self) -> None:
        if not self.ready:
            raise ServiceError(503, "oracle_not_ready",
                               "recovery did not complete; the backend is not ready",
                               reason=self.startup_error)

    def _require_writable(self, kind: str) -> None:
        self._require_ready()

        if self.allow_partial_writes:
            return

        if kind == "register" and self.allow_partial_registrations:
            return

        if kind == "register":
            message = (
                "batch registration is disabled. Set ALLOW_PARTIAL_REGISTRATIONS=true "
                "to permit registration only while recovery is partial."
            )
        else:
            message = (
                f"{kind} writes are disabled while recovery is "
                f"{self.recovery.get('status')}. Set ALLOW_PARTIAL_WRITES=true "
                "to explicitly permit all write operations."
            )

        raise ServiceError(
            423,
            "writes_disabled",
            message,
            recoveryStatus=self.recovery.get("status"),
        )

    # ================================================================ reads
    def preview_transform(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Explanatory only. Nothing is written or sent. Submission is validated again."""
        with self.lock:
            try:
                b = build("transform", req, self.oracle.batches)
            except (KeyError, ValueError, TypeError) as exc:
                raise ServiceError(422, "malformed", f"invalid transformation: {exc}") from exc
            candidate = copy.deepcopy(self.oracle)
            verdict = candidate.submit(b.event)
            known = [self.oracle.batches[i] for i in req["inputIds"] if i in self.oracle.batches]
            unknown = [i for i in req["inputIds"] if i not in self.oracle.batches]
            psi = sum(x.dry_matter_kg for x in known)
            out_dm = sum(dry_matter_kg(float(o["quantityKg"]), float(o["moisturePct"])) for o in req["outputs"])
            loss = float(req.get("declaredLossDmKg", 0.0))
            return {
                "ok": True, "preview": True,
                "inputDryMatterKg": psi, "outputDryMatterKg": out_dm, "declaredLossKg": loss,
                "residualKg": psi - out_dm - loss, "toleranceKg": self.oracle.rel_tolerance * psi,
                "unknownInputs": unknown, "oracleAccepted": verdict.accepted,
                "violations": list(verdict.violations),
                "note": "Preview from the backend's recovered state. Nothing is written. Submission is "
                        "validated again by the oracle and by Fabric.",
            }

    def batch_detail(self, bid: str) -> Dict[str, Any]:
        try:
            ledger = self.fabric.query("ReadBatch", {"batchId": bid})
        except NotFound as exc:
            raise ServiceError(404, "not_found", f"batch {bid} is not on the ledger") from exc
        except FabricUnavailable as exc:
            raise ServiceError(503, "fabric_unavailable", str(exc)) from exc
        validate_record(bid, ledger)
        return {
            "ok": True,
            "ledger": ledger,                                                   # authoritative
            "ledgerHistory": self.fabric.query("GetBatchHistory", {"batchId": bid})["versions"],
            "qualityEvents": self.fabric.query("GetQualityHistory", {"batchId": bid})["events"],
            "backendIndex": self.store.get_index_row(bid),                      # backend record only
            "childrenInIndex": self.store.children_of(bid),
            "childrenNote": "Only children known to the backend index. The ledger cannot list descendants.",
        }

    # ================================================================ dashboard reads (read-only)
    @staticmethod
    def _summarize(rec: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "batchId": rec["batchId"], "crop": rec["crop"], "origin": rec["origin"],
            "quantityKg": rec["quantityKg"], "moisturePct": rec["moisturePct"], "owner": rec["owner"],
            "parentIds": list(rec["parentIds"]), "consumed": rec["consumed"],
            "createdAt": rec["createdAt"], "lastEventAt": rec["lastEventAt"],
            "transformationId": rec.get("transformationId"),
            # raw = registered (no transformationId); processed = produced by RecordTransformation
            "kind": "processed" if rec.get("transformationId") else "raw",
            "status": "consumed" if rec["consumed"] else "active",
        }

    def batch_summaries(self) -> Dict[str, Any]:
        """One ReadBatch per indexed batch. Rows that cannot be read are returned with ledgerError."""
        items = []
        for row in self.store.list_index():
            bid = row["batch_id"]
            base = {"batchId": bid, "indexOrigin": row["origin_kind"], "indexedAt": row["indexed_at"]}
            try:
                rec = self.fabric.query("ReadBatch", {"batchId": bid})
                validate_record(bid, rec)
                items.append({**base, **self._summarize(rec), "ledgerError": None})
            except NotFound:
                items.append({**base, "ledgerError": "not_on_ledger"})
            except (FabricQueryError, RecoveryError) as exc:
                items.append({**base, "ledgerError": f"unavailable: {exc}"})
        return {"source": "Fabric ReadBatch for each indexed batch (indexed batches only)",
                "indexedBatches": len(items), "batches": items}

    def overview(self) -> Dict[str, Any]:
        summ = self.batch_summaries()
        ok = [b for b in summ["batches"] if b["ledgerError"] is None]
        raw = [b for b in ok if b["kind"] == "raw"]
        proc = [b for b in ok if b["kind"] == "processed"]
        return {
            "recovery": self.recovery,
            "ready": self.ready,
            "writesEnabled": self.writes_enabled,
            "indexedBatches": summ["indexedBatches"],
            "readFromLedger": len(ok),
            "unavailableOnLedger": summ["indexedBatches"] - len(ok),
            "raw": len(raw),
            "processed": len(proc),
            "consumed": sum(1 for b in ok if b["consumed"]),
            "active": sum(1 for b in ok if not b["consumed"]),
            "quantityKg": {"raw": round(sum(b["quantityKg"] for b in raw), 3),
                           "processed": round(sum(b["quantityKg"] for b in proc), 3)},
            "scope": "Indexed batches only. This is not a complete ledger inventory.",
            "recentSubmissions": self.store.list_attempts(limit=10),
            "recentSubmissionsNote": "Backend submission record only. Not a blockchain audit trail.",
        }

    def transformation_groups(self) -> Dict[str, Any]:
        """Groups indexed outputs by transformationId. Inputs come from the outputs' parentIds.
        Declared loss is not on the ledger, so the Oracle's full check cannot be replayed here."""
        tol_rate = self.oracle.rel_tolerance
        groups: Dict[str, Dict[str, Any]] = {}
        for b in self.batch_summaries()["batches"]:
            if b["ledgerError"] is None and b.get("transformationId"):
                g = groups.setdefault(b["transformationId"], {"inputIds": sorted(b["parentIds"]), "outputs": []})
                g["outputs"].append(b)
        result = []
        for tid, g in sorted(groups.items()):
            inputs = []
            for iid in g["inputIds"]:
                try:
                    rec = self._read(iid)
                    if rec is None:
                        inputs.append({"batchId": iid, "available": False, "reason": "not on ledger"})
                        continue
                    validate_record(iid, rec)
                    inputs.append({"batchId": iid, "available": True, "crop": rec["crop"],
                                   "owner": rec["owner"], "quantityKg": rec["quantityKg"],
                                   "moisturePct": rec["moisturePct"],
                                   "dryMatterKg": dry_matter_kg(float(rec["quantityKg"]), float(rec["moisturePct"]))})
                except (FabricQueryError, RecoveryError) as exc:
                    inputs.append({"batchId": iid, "available": False, "reason": str(exc)})
            outputs = [{"batchId": o["batchId"], "owner": o["owner"], "quantityKg": o["quantityKg"],
                        "moisturePct": o["moisturePct"],
                        "dryMatterKg": dry_matter_kg(float(o["quantityKg"]), float(o["moisturePct"]))}
                       for o in g["outputs"]]
            complete = all(i["available"] for i in inputs)
            psi = sum(i["dryMatterKg"] for i in inputs if i["available"])
            out_dm = sum(o["dryMatterKg"] for o in outputs)
            residual = (psi - out_dm) if complete else None
            tolerance = (tol_rate * psi) if complete else None
            result.append({
                "transformationId": tid,
                "inputs": inputs,
                "outputs": outputs,
                "declaredLossAvailable": False,
                "validation": {
                    "oracleReplayed": False,
                    "reason": "The declared loss is stored in TRANSFORMATION:<id>, which has no query "
                              "function. The Oracle's full check cannot be replayed from the ledger.",
                    "inputDryMatterKg": psi if complete else None,
                    "outputDryMatterKg": out_dm,
                    "unexplainedDryMatterKg": residual,
                    "toleranceKg": tolerance,
                    "withinToleranceWithoutDeclaredLoss": (abs(residual) <= tolerance) if complete else None,
                },
            })
        return {"source": "indexed outputs grouped by transformationId; inputs read from the ledger",
                "transformations": result}

    def lineage(self, bid: str) -> Dict[str, Any]:
        """Ancestors of a batch through parentIds. Descendants cannot be listed (no reverse query)."""
        try:
            root = self.fabric.query("ReadBatch", {"batchId": bid})
        except NotFound as exc:
            raise ServiceError(404, "not_found", f"batch {bid} is not on the ledger") from exc
        except FabricQueryError as exc:
            raise ServiceError(503, "fabric_unavailable", str(exc)) from exc
        nodes: Dict[str, Dict[str, Any]] = {}
        edges: List[Dict[str, str]] = []
        index_ids = set(self.store.index_ids())
        stack = [bid]
        while stack:
            cur = stack.pop()
            if cur in nodes:
                continue
            try:
                rec = root if cur == bid else self.fabric.query("ReadBatch", {"batchId": cur})
                validate_record(cur, rec)
            except NotFound:
                nodes[cur] = {"batchId": cur, "onLedger": False, "inIndex": cur in index_ids, "record": None}
                continue
            except (FabricQueryError, RecoveryError) as exc:
                nodes[cur] = {"batchId": cur, "onLedger": None, "inIndex": cur in index_ids,
                              "record": None, "error": str(exc)}
                continue
            nodes[cur] = {"batchId": cur, "onLedger": True, "inIndex": cur in index_ids,
                          "record": self._summarize(rec)}
            for p in rec["parentIds"]:
                edges.append({"from": p, "to": cur})
                stack.append(p)
        root_consumed = bool(root["consumed"])
        return {
            "root": bid,
            "nodes": list(nodes.values()),
            "edges": edges,
            "ancestorsReadable": all(n["onLedger"] is True for n in nodes.values()),
            "childrenFromConsumedFlag": ("at least one transformation child exists on the ledger; "
                                         "the children are not listed") if root_consumed else
                                        ("no transformation child exists on the ledger (consumed=false)"),
            "descendants": {"available": False,
                            "reason": "The chaincode has no reverse-descendant query. Children are known "
                                      "only if this backend indexed them."},
            "limitations": [x for x in LIMITATIONS if "descendants" in x or "TRANSFORMATION" in x or "query-all" in x],
        }

    def health(self) -> Dict[str, Any]:
        """Health payload. `indexedBatches` is the live index count; `recovery.indexedBatches` is the
        count at the last startup. They differ after a commit, by design."""
        return {
            "backendReady": self.ready,
            "startupError": self.startup_error,
            "fabricReachable": self.fabric_reachable(),
            "indexedBatches": len(self.store.index_ids()),
            "writesEnabled": self.writes_enabled,
            "registrationEnabled": self.registration_enabled,
            "allowPartialWrites": self.allow_partial_writes,
            "allowPartialRegistrations": self.allow_partial_registrations,
            "recovery": self.recovery,
        }

    def fabric_reachable(self) -> bool:
        try:
            self.fabric.query("ReadBatch", {"batchId": HEALTHCHECK_ID})
            return True
        except NotFound:
            return True
        except FabricQueryError:
            return False


def build_locked(store: IndexStore, aid: str) -> Set[str]:
    row = store.get_attempt(aid)
    return set(json.loads(row["touched_ids_json"])) if row else set()
