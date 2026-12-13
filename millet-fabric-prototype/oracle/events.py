"""Batch data model and event types for the millet genealogy oracle.

Quantities are wet mass in kg. Moisture is wet-basis, in percent.
Dry matter (DM) is computed as DM = m * (1 - w / 100).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Tuple


def parse_ts(value: str) -> datetime:
    """Parse an ISO 8601 timestamp (timezone-naive, as used throughout the prototype)."""
    return datetime.fromisoformat(value)


def dry_matter_kg(wet_kg: float, moisture_pct: float) -> float:
    """Dry matter in kg for a wet mass and wet-basis moisture percent."""
    return wet_kg * (1.0 - moisture_pct / 100.0)


@dataclass
class Batch:
    """Millet batch as held in the oracle's replayed state."""

    batch_id: str
    crop: str
    origin: str
    quantity_kg: float          # total wet mass, kg
    moisture_pct: float         # wet-basis moisture, percent (most recent measurement)
    parent_ids: Tuple[str, ...]
    timestamp: datetime         # creation time
    owner: str                  # current owner
    last_timestamp: datetime    # most recent event touching this batch
    consumed: bool = False      # True once used as a transformation input

    @property
    def dry_matter_kg(self) -> float:
        return dry_matter_kg(self.quantity_kg, self.moisture_pct)


@dataclass(frozen=True)
class RegisterBatch:
    batch_id: str
    crop: str
    origin: str
    quantity_kg: float
    moisture_pct: float
    owner: str
    timestamp: str


@dataclass(frozen=True)
class OutputSpec:
    batch_id: str
    crop: str
    origin: str
    quantity_kg: float
    moisture_pct: float
    owner: str


@dataclass(frozen=True)
class RecordTransformation:
    """A transformation consumes input batches and produces output batches.

    declared_loss_dm_kg is the dry matter the operator declares as lost
    (cleaning waste, dust, by-product not captured as an output).
    """

    transformation_id: str
    operator: str
    timestamp: str
    input_ids: Tuple[str, ...]
    outputs: Tuple[OutputSpec, ...]
    declared_loss_dm_kg: float = 0.0


@dataclass(frozen=True)
class TransferBatch:
    batch_id: str
    from_owner: str
    to_owner: str
    timestamp: str


@dataclass(frozen=True)
class QualityEvent:
    batch_id: str
    moisture_pct: float
    reporter: str
    timestamp: str
