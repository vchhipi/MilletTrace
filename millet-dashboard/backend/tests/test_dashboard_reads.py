"""Tests for the read-only dashboard endpoints. Live-capture tests replay the user's captures;
transformation tests use the fake ledger (the live ledger has no transformations to read).
No test here can submit a Fabric transaction: CapturedCC fails on invoke, and the fake's
writes are only used to build the in-memory fixture ledger."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

from app.fabric_client import FabricClient                   # noqa: E402
from app.index_store import IndexStore                       # noqa: E402
from app.service import OracleService, ServiceError          # noqa: E402
from captured_cc import CapturedCC                           # noqa: E402
from fake_fabric import FakeFabric                           # noqa: E402


class LiveDashboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = IndexStore(self.dir / "t.sqlite3")
        self.cc = CapturedCC()
        p = mock.patch("app.fabric_client.subprocess.run", side_effect=self.cc)
        p.start(); self.addCleanup(p.stop)
        self.fab = FabricClient(Path("/fake/cc.sh"), timeout_s=5)
        seed = self.dir / "seed.json"
        seed.write_text(json.dumps({"seedBatchIds": ["B-RAW-001"]}))
        self.svc = OracleService(self.store, self.fab, allow_partial_writes=False, seed_file=seed)
        self.svc.startup()

    def tearDown(self):
        self.store.conn.close(); self.tmp.cleanup()

    def test_summaries_come_from_the_live_record(self):
        out = self.svc.batch_summaries()
        self.assertEqual(out["indexedBatches"], 1)
        b = out["batches"][0]
        self.assertIsNone(b["ledgerError"])
        self.assertEqual((b["batchId"], b["crop"], b["origin"], b["owner"]),
                         ("B-RAW-001", "finger millet", "Koraput", "CoopA"))
        self.assertEqual((b["quantityKg"], b["moisturePct"]), (1000, 12))
        self.assertEqual(b["kind"], "raw")          # no transformationId
        self.assertEqual(b["status"], "active")     # consumed=false
        self.assertEqual(b["parentIds"], [])

    def test_overview_counts_are_indexed_only_and_labelled(self):
        o = self.svc.overview()
        self.assertEqual((o["indexedBatches"], o["readFromLedger"], o["raw"], o["processed"]), (1, 1, 1, 0))
        self.assertEqual(o["quantityKg"], {"raw": 1000.0, "processed": 0.0})
        self.assertFalse(o["writesEnabled"])
        self.assertEqual(o["recovery"]["status"], "PARTIAL")
        self.assertIn("not a complete ledger inventory", o["scope"])

    def test_lineage_of_the_live_raw_batch(self):
        g = self.svc.lineage("B-RAW-001")
        self.assertEqual(len(g["nodes"]), 1)
        self.assertTrue(g["nodes"][0]["onLedger"])
        self.assertEqual(g["edges"], [])
        self.assertTrue(g["ancestorsReadable"])
        self.assertFalse(g["descendants"]["available"])
        self.assertIn("consumed=false", g["childrenFromConsumedFlag"])

    def test_lineage_of_a_missing_batch_is_404(self):
        with self.assertRaises(ServiceError) as cm:
            self.svc.lineage("B-NOT-THERE")
        self.assertEqual(cm.exception.status, 404)

    def test_no_transformations_exist_for_the_live_batch(self):
        self.assertEqual(self.svc.transformation_groups()["transformations"], [])

    def test_ledger_down_is_reported_per_item_not_hidden(self):
        self.cc.connection_down = True
        b = self.svc.batch_summaries()["batches"][0]
        self.assertIsNotNone(b["ledgerError"])
        self.assertTrue(b["ledgerError"].startswith("unavailable"))
        o = self.svc.overview()
        self.assertEqual((o["readFromLedger"], o["unavailableOnLedger"]), (0, 1))

    def test_no_invoke_happened(self):
        self.svc.overview(); self.svc.batch_summaries(); self.svc.lineage("B-RAW-001")
        self.assertEqual(self.cc.invokes, [])


class FixtureTransformations(unittest.TestCase):
    """Fake ledger with one balanced and one unbalanced transformation. Fixture data only."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = IndexStore(Path(self.tmp.name) / "t.sqlite3")
        self.fab = FakeFabric()
        self.svc = OracleService(self.store, self.fab, allow_partial_writes=True)
        self.svc.startup()
        reg = lambda bid, q: {"batchId": bid, "crop": "Finger millet", "origin": "Karnataka",
                              "quantityKg": q, "moisturePct": 12.0, "owner": "FPO-A",
                              "timestamp": "2026-02-01T10:00:00"}
        self.svc.submit("register", reg("B1", 1000.0))
        self.svc.submit("register", reg("B2", 500.0))
        out = lambda bid, q: {"batchId": bid, "crop": "Finger millet", "origin": "Karnataka",
                              "quantityKg": q, "moisturePct": 12.0, "owner": "FPO-A"}
        self.svc.submit("transform", {"transformationId": "T1", "operator": "FPO-A",
                        "timestamp": "2026-02-02T10:00:00", "inputIds": ["B1", "B2"],
                        "outputs": [out("O1", 1500.0)], "declaredLossDmKg": 0.0})

    def tearDown(self):
        self.store.conn.close(); self.tmp.cleanup()

    def test_balanced_transformation_is_within_tolerance_without_declared_loss(self):
        tx = self.svc.transformation_groups()["transformations"][0]
        self.assertEqual(tx["transformationId"], "T1")
        self.assertFalse(tx["declaredLossAvailable"])
        self.assertFalse(tx["validation"]["oracleReplayed"])
        self.assertAlmostEqual(tx["validation"]["inputDryMatterKg"], 1320.0)
        self.assertAlmostEqual(tx["validation"]["outputDryMatterKg"], 1320.0)
        self.assertAlmostEqual(tx["validation"]["unexplainedDryMatterKg"], 0.0)
        self.assertAlmostEqual(tx["validation"]["toleranceKg"], 26.4)
        self.assertTrue(tx["validation"]["withinToleranceWithoutDeclaredLoss"])

    def test_unbalanced_transformation_is_flagged_not_hidden(self):
        # Second step: O1 (1500 kg, 12%) -> O2 (1400 kg, 12%). DM 1320 -> 1232, difference 88 > 26.4.
        self.svc.submit("transform", {"transformationId": "T2", "operator": "FPO-A",
                        "timestamp": "2026-02-03T10:00:00", "inputIds": ["O1"],
                        "outputs": [{"batchId": "O2", "crop": "Finger millet", "origin": "Karnataka",
                                     "quantityKg": 1400.0, "moisturePct": 12.0, "owner": "FPO-A"}],
                        "declaredLossDmKg": 88.0})
        groups = {g["transformationId"]: g for g in self.svc.transformation_groups()["transformations"]}
        v = groups["T2"]["validation"]
        self.assertAlmostEqual(v["unexplainedDryMatterKg"], 88.0)
        self.assertFalse(v["withinToleranceWithoutDeclaredLoss"])
        self.assertFalse(groups["T2"]["declaredLossAvailable"])   # loss is not readable, even though it was declared

    def test_lineage_walks_parents_and_marks_descendants_unavailable(self):
        g = self.svc.lineage("O1")
        ids = sorted(n["batchId"] for n in g["nodes"])
        self.assertEqual(ids, ["B1", "B2", "O1"])
        self.assertEqual(sorted((e["from"], e["to"]) for e in g["edges"]), [("B1", "O1"), ("B2", "O1")])
        self.assertTrue(g["ancestorsReadable"])
        o1 = next(n for n in g["nodes"] if n["batchId"] == "O1")
        self.assertEqual(o1["record"]["transformationId"], "T1")
        self.assertEqual(o1["record"]["kind"], "processed")
        b1 = self.svc.lineage("B1")
        self.assertIn("at least one transformation child", b1["childrenFromConsumedFlag"])
        self.assertFalse(b1["descendants"]["available"])


if __name__ == "__main__":
    unittest.main()
