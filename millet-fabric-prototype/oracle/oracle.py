"""Python verification oracle.

The oracle validates each event BEFORE it is submitted to the Fabric ledger.
It maintains its own replayed view of batch state. It is not the authoritative
ledger, and its verdicts are not blockchain transactions.

Mass-balance rule (prototype scope):
    residual = DM_in - DM_out - declared_loss_dm
    accept only if |residual| <= rel_tolerance * DM_in
This implements the relative-tolerance component only. The measurement-variance
component of the v0.7.4 threshold is NOT implemented in this prototype.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Set, Tuple, Union

from .events import (Batch, QualityEvent, RecordTransformation, RegisterBatch,
                     TransferBatch, dry_matter_kg, parse_ts)

Event = Union[RegisterBatch, RecordTransformation, TransferBatch, QualityEvent]

RULES: Dict[str, str] = {
    "GEN-001": "referenced batch does not exist",
    "GEN-002": "input batch already consumed, or listed more than once",
    "GEN-003": "output batch id already exists or is duplicated",
    "GEN-004": "batch id already registered",
    "MB-001": "quantity must be positive",
    "MB-002": "dry-matter residual exceeds the tolerance",
    "MB-003": "declared loss outside [0, input dry matter]",
    "Q-001": "moisture outside [0, 100) percent",
    "Q-002": "moisture change exceeds the configured limit",
    "SEQ-001": "event timestamp precedes the last event on a batch",
    "SEQ-002": "transformation id already recorded",
    "SEQ-003": "operator is not the current owner of an input",
    "SEQ-004": "transfer sender is not the current owner",
    "SEQ-005": "operation on a consumed batch",
    "SEQ-006": "transformation needs at least one input and one output",
}


@dataclass
class Verdict:
    accepted: bool
    event_type: str
    subject: str
    violations: List[str] = field(default_factory=list)

    def describe(self) -> str:
        status = "ACCEPTED" if self.accepted else "REJECTED"
        lines = [f"{status}  {self.event_type}  [{self.subject}]"]
        lines += [f"    - {v}" for v in self.violations]
        return "\n".join(lines)


class Oracle:
    def __init__(self, rel_tolerance: float = 0.02, max_moisture_jump_pp: float = 5.0) -> None:
        if not 0.0 <= rel_tolerance < 1.0:
            raise ValueError("rel_tolerance must be in [0, 1)")
        if max_moisture_jump_pp < 0:
            raise ValueError("max_moisture_jump_pp must be non-negative")
        self.rel_tolerance = rel_tolerance
        self.max_moisture_jump_pp = max_moisture_jump_pp
        self.batches: Dict[str, Batch] = {}
        self.transformation_ids: Set[str] = set()
        self.accepted_log: List[dict] = []
        self.rejected_log: List[dict] = []

    # ------------------------------------------------------------------ API
    def submit(self, event: Event) -> Verdict:
        """Validate an event; apply it only if every rule passes."""
        check, apply = self._handlers(event)
        violations = check(event)
        verdict = Verdict(
            accepted=not violations,
            event_type=type(event).__name__,
            subject=self._subject(event),
            violations=violations,
        )
        entry = {
            "event_type": verdict.event_type,
            "subject": verdict.subject,
            "touches": self._touches(event),
            "event": event,
            "violations": list(violations),
        }
        if verdict.accepted:
            apply(event)
            entry["seq"] = len(self.accepted_log) + 1
            self.accepted_log.append(entry)
        else:
            entry["seq"] = len(self.rejected_log) + 1
            self.rejected_log.append(entry)
        return verdict

    def history(self, batch_id: str) -> List[dict]:
        """Accepted events that touch a batch, in acceptance order."""
        return [e for e in self.accepted_log if batch_id in e["touches"]]

    def ancestors(self, batch_id: str) -> Set[str]:
        """All upstream batch ids reachable through parent links."""
        result: Set[str] = set()
        stack = list(self.batches[batch_id].parent_ids) if batch_id in self.batches else []
        while stack:
            current = stack.pop()
            if current in result:
                continue
            result.add(current)
            if current in self.batches:
                stack.extend(self.batches[current].parent_ids)
        return result

    def descendants(self, batch_id: str) -> Set[str]:
        """All downstream batch ids reachable through child links."""
        children: Dict[str, List[str]] = {}
        for b in self.batches.values():
            for p in b.parent_ids:
                children.setdefault(p, []).append(b.batch_id)
        result: Set[str] = set()
        stack = list(children.get(batch_id, []))
        while stack:
            current = stack.pop()
            if current in result:
                continue
            result.add(current)
            stack.extend(children.get(current, []))
        return result

    # -------------------------------------------------------------- helpers
    def _handlers(self, event: Event) -> Tuple[Callable, Callable]:
        if isinstance(event, RegisterBatch):
            return self._check_register, self._apply_register
        if isinstance(event, RecordTransformation):
            return self._check_transform, self._apply_transform
        if isinstance(event, TransferBatch):
            return self._check_transfer, self._apply_transfer
        if isinstance(event, QualityEvent):
            return self._check_quality, self._apply_quality
        raise TypeError(f"unsupported event type: {type(event).__name__}")

    @staticmethod
    def _subject(event: Event) -> str:
        if isinstance(event, RecordTransformation):
            return event.transformation_id
        if isinstance(event, RegisterBatch):
            return event.batch_id
        if isinstance(event, TransferBatch):
            return event.batch_id
        return event.batch_id

    @staticmethod
    def _touches(event: Event) -> List[str]:
        if isinstance(event, RecordTransformation):
            return list(event.input_ids) + [o.batch_id for o in event.outputs]
        return [event.batch_id]

    @staticmethod
    def _moisture_range(moisture_pct: float, label: str = "moisture") -> List[str]:
        if not 0.0 <= moisture_pct < 100.0:
            return [f"Q-001: {label} {moisture_pct} outside [0, 100)"]
        return []

    # ------------------------------------------------------------ register
    def _check_register(self, e: RegisterBatch) -> List[str]:
        v: List[str] = []
        if e.batch_id in self.batches:
            v.append(f"GEN-004: batch {e.batch_id} already registered")
        if e.quantity_kg <= 0:
            v.append(f"MB-001: quantity {e.quantity_kg} kg must be positive")
        v += self._moisture_range(e.moisture_pct)
        return v

    def _apply_register(self, e: RegisterBatch) -> None:
        ts = parse_ts(e.timestamp)
        self.batches[e.batch_id] = Batch(
            batch_id=e.batch_id, crop=e.crop, origin=e.origin,
            quantity_kg=e.quantity_kg, moisture_pct=e.moisture_pct,
            parent_ids=(), timestamp=ts, owner=e.owner, last_timestamp=ts,
        )

    # ----------------------------------------------------------- transform
    def _check_transform(self, e: RecordTransformation) -> List[str]:
        v: List[str] = []
        if e.transformation_id in self.transformation_ids:
            v.append(f"SEQ-002: transformation {e.transformation_id} already recorded")
        if not e.input_ids or not e.outputs:
            v.append("SEQ-006: transformation needs at least one input and one output")
            return v

        ts = parse_ts(e.timestamp)
        unknown = False
        psi = 0.0
        seen: Set[str] = set()
        for bid in e.input_ids:
            if bid in seen:
                v.append(f"GEN-002: input {bid} listed more than once")
                continue
            seen.add(bid)
            b = self.batches.get(bid)
            if b is None:
                v.append(f"GEN-001: input batch {bid} does not exist")
                unknown = True
                continue
            if b.consumed:
                v.append(f"GEN-002: input batch {bid} already consumed")
            if b.owner != e.operator:
                v.append(f"SEQ-003: operator {e.operator} is not current owner of {bid} ({b.owner})")
            if ts < b.last_timestamp:
                v.append(f"SEQ-001: event {e.timestamp} precedes last event on {bid}")
            psi += b.dry_matter_kg

        out_ids: Set[str] = set()
        out_dm = 0.0
        for o in e.outputs:
            if o.batch_id in self.batches or o.batch_id in out_ids:
                v.append(f"GEN-003: output id {o.batch_id} already exists or is duplicated")
            out_ids.add(o.batch_id)
            if o.quantity_kg <= 0:
                v.append(f"MB-001: output {o.batch_id} quantity must be positive")
            v += self._moisture_range(o.moisture_pct, label=f"output {o.batch_id} moisture")
            out_dm += dry_matter_kg(o.quantity_kg, o.moisture_pct)

        if not unknown:
            loss = e.declared_loss_dm_kg
            if loss < 0 or loss > psi:
                v.append(f"MB-003: declared loss {loss:.3f} kg DM outside [0, {psi:.3f}]")
            residual = psi - out_dm - loss
            tol = self.rel_tolerance * psi
            if abs(residual) > tol:
                v.append(
                    f"MB-002: dry-matter residual {residual:+.3f} kg exceeds "
                    f"tolerance +/-{tol:.3f} kg (input DM {psi:.3f} kg, output DM {out_dm:.3f} kg)"
                )
        return v

    def _apply_transform(self, e: RecordTransformation) -> None:
        ts = parse_ts(e.timestamp)
        for bid in e.input_ids:
            b = self.batches[bid]
            b.consumed = True
            b.last_timestamp = ts
        parents = tuple(e.input_ids)
        for o in e.outputs:
            self.batches[o.batch_id] = Batch(
                batch_id=o.batch_id, crop=o.crop, origin=o.origin,
                quantity_kg=o.quantity_kg, moisture_pct=o.moisture_pct,
                parent_ids=parents, timestamp=ts, owner=o.owner, last_timestamp=ts,
            )
        self.transformation_ids.add(e.transformation_id)

    # ------------------------------------------------------------ transfer
    def _check_transfer(self, e: TransferBatch) -> List[str]:
        b = self.batches.get(e.batch_id)
        if b is None:
            return [f"GEN-001: batch {e.batch_id} does not exist"]
        v: List[str] = []
        if b.consumed:
            v.append(f"SEQ-005: batch {e.batch_id} already consumed")
        if b.owner != e.from_owner:
            v.append(f"SEQ-004: sender {e.from_owner} is not current owner ({b.owner})")
        if parse_ts(e.timestamp) < b.last_timestamp:
            v.append(f"SEQ-001: event {e.timestamp} precedes last event on {e.batch_id}")
        return v

    def _apply_transfer(self, e: TransferBatch) -> None:
        b = self.batches[e.batch_id]
        b.owner = e.to_owner
        b.last_timestamp = parse_ts(e.timestamp)

    # ------------------------------------------------------------- quality
    def _check_quality(self, e: QualityEvent) -> List[str]:
        v: List[str] = self._moisture_range(e.moisture_pct)
        b = self.batches.get(e.batch_id)
        if b is None:
            v.append(f"GEN-001: batch {e.batch_id} does not exist")
            return v
        if b.consumed:
            v.append(f"SEQ-005: batch {e.batch_id} already consumed")
        if parse_ts(e.timestamp) < b.last_timestamp:
            v.append(f"SEQ-001: event {e.timestamp} precedes last event on {e.batch_id}")
        jump = abs(e.moisture_pct - b.moisture_pct)
        if jump > self.max_moisture_jump_pp:
            v.append(
                f"Q-002: moisture jump {jump:.2f} pp from {b.moisture_pct} to "
                f"{e.moisture_pct} exceeds limit {self.max_moisture_jump_pp} pp"
            )
        return v

    def _apply_quality(self, e: QualityEvent) -> None:
        b = self.batches[e.batch_id]
        b.moisture_pct = e.moisture_pct
        b.last_timestamp = parse_ts(e.timestamp)
