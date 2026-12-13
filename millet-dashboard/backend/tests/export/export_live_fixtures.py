"""Writes backend responses computed from the LIVE captures into the frontend test folder.
Run from backend/: python3 tests/export/export_live_fixtures.py <frontend/tests/fixtures/backend_live dir>
No Fabric invoke can happen: CapturedCC raises on invoke."""
import json, sys, tempfile
from pathlib import Path
from unittest import mock
BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND)); sys.path.insert(0, str(BACKEND / "tests"))
from app.fabric_client import FabricClient
from app.index_store import IndexStore
from app.service import OracleService
from captured_cc import CapturedCC

out_dir = Path(sys.argv[1]); out_dir.mkdir(parents=True, exist_ok=True)
tmp = tempfile.TemporaryDirectory()
store = IndexStore(Path(tmp.name) / "e.sqlite3")
seed = Path(tmp.name) / "seed.json"; seed.write_text(json.dumps({"seedBatchIds": ["B-RAW-001"]}))
cc = CapturedCC()
with mock.patch("app.fabric_client.subprocess.run", side_effect=cc):
    svc = OracleService(store, FabricClient(Path("/fake/cc.sh"), 5), allow_partial_writes=False, seed_file=seed)
    svc.startup()
    payloads = {
        "health.json": svc.health(),
        "overview.json": svc.overview(),
        "batch-summaries.json": svc.batch_summaries(),
        "transformations.json": svc.transformation_groups(),
        "lineage-B-RAW-001.json": svc.lineage("B-RAW-001"),
        "batch-detail-B-RAW-001.json": svc.batch_detail("B-RAW-001"),
    }
assert cc.invokes == [], "an invoke was attempted"
for name, body in payloads.items():
    (out_dir / name).write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")
    print("wrote", name)
