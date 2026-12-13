
"""Environment-driven settings. Nothing here reads Fabric credentials or keys."""

from __future__ import annotations

import os

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT_ROOT = BACKEND_DIR.parents[1] / "millet-fabric-prototype"


@dataclass(frozen=True)
class Settings:
    project_root: Path
    cc_script: Path
    db_path: Path
    cors_origins: Tuple[str, ...]
    fabric_timeout_s: int
    recovery_seed_file: Path
    allow_partial_writes: bool
    allow_partial_registrations: bool


def _flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in (
        "1", "true", "yes", "on"
    )


def load_settings() -> Settings:
    root = Path(
        os.environ.get("MILLET_PROJECT_ROOT", str(DEFAULT_PROJECT_ROOT))
    ).expanduser().resolve()

    cc = Path(
        os.environ.get("FABRIC_CC_SCRIPT", str(root / "scripts" / "cc.sh"))
    ).expanduser()

    db = Path(
        os.environ.get("DB_PATH", str(BACKEND_DIR / "data" / "dashboard.sqlite3"))
    ).expanduser()

    seeds = Path(
        os.environ.get(
            "RECOVERY_SEED_FILE",
            str(BACKEND_DIR / "data" / "recovery_seed.json")
        )
    ).expanduser()

    origins = tuple(
        o.strip()
        for o in os.environ.get(
            "CORS_ORIGINS", "http://localhost:5173"
        ).split(",")
        if o.strip()
    )

    return Settings(
        root,
        cc,
        db,
        origins,
        int(os.environ.get("FABRIC_TIMEOUT_S", "120")),
        seeds,
        _flag("ALLOW_PARTIAL_WRITES", False),
        _flag("ALLOW_PARTIAL_REGISTRATIONS", False),
    )

