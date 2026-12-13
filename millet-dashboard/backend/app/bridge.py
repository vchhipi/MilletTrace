"""Makes the existing Python oracle importable. The oracle files are not modified."""
from __future__ import annotations

import sys

from .config import load_settings

_ROOT = str(load_settings().project_root)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from oracle import (Batch, Oracle, OutputSpec, QualityEvent,  # noqa: E402
                    RecordTransformation, RegisterBatch, TransferBatch, dry_matter_kg)
from oracle.events import parse_ts  # noqa: E402

__all__ = ["Batch", "Oracle", "OutputSpec", "QualityEvent", "RecordTransformation",
           "RegisterBatch", "TransferBatch", "dry_matter_kg", "parse_ts"]
