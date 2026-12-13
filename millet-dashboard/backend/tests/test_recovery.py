"""Recovery tests. They show that recovery never claims completeness it cannot prove, and fails
closed when the ledger disagrees with the index or seed list."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

from app.index_store import IndexStore                  # noqa: E402
from app.service import OracleService, ServiceError     # noqa: E402
from fake_fabric import FakeFabric                      # noqa: E402


def reg(bid, qty=1000.0, moist=12.0, owner="FPO-A", ts="2026-02-01T10:00:00"):
    return {"batchId": bid, "crop": "Finger millet", "origin": "Karnataka", "quantityKg": qty,
            "moisturePct": moist, "owner": owner, "timestamp": ts}


def merge(tid, inputs, out_id, out_qty, owner="FPO-A"):
    return {"transformationId": tid, "operator": "FPO-A", "timestamp": "2026-02-01T11:00:00",
            "inputIds": inputs, "declaredLossDmKg": 0.0,
            "outputs": [{"batchId": out_id, "crop": "Finger millet", "origin": "Karnataka",
                         "quantityKg": out_qty, "moisturePct": 12.0, "owner": owner}]}


class RecoveryBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = IndexStore(self.dir / "t.sqlite3")
        self.fab = FakeFabric()
        self.seed = self.dir / "seed.json"

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def write_seeds(self, ids):
        self.seed.write_text(json.dumps({"seedBatchIds": ids}))

    def service(self, allow=False):
        return OracleService(self.store, self.fab, allow_partial_writes=allow, seed_file=self.seed)

    def seed_ledger(self):
        """Two raw batches merged into one output. Written the way the existing demo writes them."""
        self.fab.invoke("RegisterBatch", reg("B1", 1000.0))
        self.fab.invoke("RegisterBatch", reg("B2", 500.0))
        self.fab.invoke("RecordTransformation", merge("T1", ["B1", "B2"], "O1", 1500.0))


class Unverified(RecoveryBase):
    def test_no_seed_file_reports_unverified_and_recovers_only_the_index(self):
        self.seed_ledger()
        svc = self.service()
        svc.startup()
        self.assertTrue(svc.ready)
        self.assertEqual(svc.recovery["status"], "UNVERIFIED")
        self.assertFalse(svc.recovery["seedsConfigured"])
        self.assertEqual(svc.recovery["indexedBatches"], 0)            # the reason indexedBatches was zero
        self.assertEqual(svc.oracle.batches, {})
        self.assertNotEqual(svc.recovery["status"], "COMPLETE")        # never claimed complete

    def test_writes_are_refused_by_default(self):
        svc = self.service(allow=False)
        svc.startup()
        with self.assertRaises(ServiceError) as cm:
            svc.submit("register", reg("B9"))
        self.assertEqual(cm.exception.code, "writes_disabled")
        self.assertEqual(cm.exception.status, 423)
        self.assertNotIn("B9", self.fab.ledger)                        # nothing was sent


class SeededRecovery(RecoveryBase):
    def test_seed_recovers_the_ancestor_closure_with_consumed_and_lineage(self):
        self.seed_ledger()
        self.write_seeds(["O1"])
        svc = self.service()
        svc.startup()
        self.assertTrue(svc.ready, svc.startup_error)
        self.assertEqual(svc.recovery["status"], "PARTIAL")
        self.assertEqual(svc.recovery["closureSize"], 3)               # O1 plus parents B1 and B2
        self.assertEqual(sorted(self.store.index_ids()), ["B1", "B2", "O1"])
        self.assertEqual(self.store.get_index_row("B1")["consumed"], 1)
        self.assertEqual(self.store.get_index_row("O1")["parent_ids"], ["B1", "B2"])
        self.assertEqual(svc.oracle.batches["O1"].parent_ids, ("B1", "B2"))
        self.assertIn("T1", svc.oracle.transformation_ids)
        self.assertTrue(any("descendants" in x for x in svc.recovery["limitations"]))

    def test_seeded_state_matches_the_ledger_owner_and_quantity(self):
        self.seed_ledger()
        self.write_seeds(["O1"])
        svc = self.service()
        svc.startup()
        self.assertEqual(svc.oracle.batches["O1"].owner, "FPO-A")
        self.assertEqual(svc.oracle.batches["O1"].quantity_kg, 1500.0)

    def test_second_startup_does_not_duplicate_rows(self):
        self.seed_ledger()
        self.write_seeds(["O1"])
        self.service().startup()
        svc = self.service()
        svc.startup()
        self.assertTrue(svc.ready)
        self.assertEqual(svc.recovery["importedRows"], 0)
        self.assertEqual(len(self.store.index_ids()), 3)

    def test_empty_seed_list_is_partial_with_nothing_recovered(self):
        self.write_seeds([])
        svc = self.service()
        svc.startup()
        self.assertTrue(svc.ready)
        self.assertEqual(svc.recovery["status"], "PARTIAL")
        self.assertEqual(svc.recovery["indexedBatches"], 0)

    def test_writes_with_explicit_override_still_go_through_validation(self):
        self.seed_ledger()
        self.write_seeds(["O1"])
        svc = self.service(allow=True)
        svc.startup()
        out = svc.submit("register", reg("B9"))
        self.assertEqual(out["status"], "COMMITTED")
        self.assertIn("B9", self.fab.ledger)


class FailClosed(RecoveryBase):
    def test_seed_missing_on_ledger_stops_recovery(self):
        self.write_seeds(["NOPE"])
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertEqual(svc.recovery["status"], "FAILED")
        self.assertIn("NOPE", svc.startup_error)
        with self.assertRaises(ServiceError) as cm:
            svc.submit("register", reg("B9"))
        self.assertEqual(cm.exception.code, "oracle_not_ready")

    def test_malformed_ledger_record_stops_recovery(self):
        self.seed_ledger()
        self.fab.ledger["B1"]["docType"] = "quality"
        self.write_seeds(["O1"])
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertIn("docType", svc.startup_error)

    def test_parent_not_marked_consumed_stops_recovery(self):
        self.seed_ledger()
        self.fab.ledger["B2"]["consumed"] = False
        self.write_seeds(["O1"])
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertIn("not marked consumed", svc.startup_error)

    def test_index_row_missing_from_ledger_stops_recovery(self):
        self.seed_ledger()
        self.store.import_rows([{"batch_id": "GHOST", "origin_kind": "seed", "crop": "x",
                                 "parent_ids": [], "consumed": False}])
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertIn("GHOST", svc.startup_error)

    def test_corrupt_seed_file_stops_recovery(self):
        self.seed.write_text("{not json")
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertIn("seed file", svc.startup_error)

    def test_seed_file_with_wrong_shape_stops_recovery(self):
        self.seed.write_text(json.dumps({"ids": ["B1"]}))
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)

    def test_fabric_down_during_seed_read_stops_recovery(self):
        self.seed_ledger()
        self.write_seeds(["O1"])
        self.fab.query_down = True
        svc = self.service()
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertIn("could not read", svc.startup_error)


class Bookkeeping(RecoveryBase):
    def test_unresolved_attempt_is_reported_and_its_ids_stay_locked(self):
        aid = self.store.create_attempt("register", "B5", reg("B5"), {"B5"})
        self.store.set_status(aid, "UNCERTAIN", source="fabric", message="test")
        self.fab.query_down = True          # ledger cannot answer, so the attempt must stay unresolved
        svc = self.service(allow=True)
        svc.startup()
        self.assertIn(aid, svc.recovery["unresolvedAttempts"])
        with self.assertRaises(ServiceError) as cm:
            svc.submit("register", reg("B5"))
        self.assertEqual(cm.exception.code, "locked")

    def test_commit_refuses_a_consumed_input_that_is_not_in_the_index(self):
        self.store.create_attempt("transform", "T9", {}, {"X"})
        aid = self.store.list_attempts()[0]["attempt_id"]
        with self.assertRaises(RuntimeError):
            self.store.commit_attempt(aid, "tx", "msg",
                                      [{"batch_id": "O9", "origin_kind": "output", "crop": "c",
                                        "parent_ids": ["NOT-INDEXED"]}],
                                      ["NOT-INDEXED"])
        self.assertNotIn("O9", self.store.index_ids())               # rolled back together
        self.assertEqual(self.store.get_attempt(aid)["status"], "PENDING")


if __name__ == "__main__":
    unittest.main()
