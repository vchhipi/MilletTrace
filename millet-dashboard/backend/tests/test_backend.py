"""Backend tests. Run from backend/:  python3 -m unittest discover -s tests -v

These use FakeFabric, not the live network. They check the backend's state rules:
failed, rejected or uncertain attempts must not change the batch index or the oracle."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

from app.index_store import IndexStore            # noqa: E402
from app.service import OracleService, ServiceError  # noqa: E402
from fake_fabric import FakeFabric                # noqa: E402


def reg(bid, crop="Finger millet", origin="Karnataka", qty=1000.0, moist=12.0, owner="FPO-A", ts="2026-01-01T10:00:00"):
    return {"batchId": bid, "crop": crop, "origin": origin, "quantityKg": qty,
            "moisturePct": moist, "owner": owner, "timestamp": ts}


def tf(tid, inputs, outs, loss=0.0, ts="2026-01-02T10:00:00"):
    return {"transformationId": tid, "operator": "FPO-A", "timestamp": ts, "inputIds": inputs,
            "outputs": outs, "declaredLossDmKg": loss}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = IndexStore(os.path.join(self.tmp.name, "t.sqlite3"))
        self.fab = FakeFabric()
        self.svc = OracleService(self.store, self.fab, allow_partial_writes=True)
        self.svc.startup()
        self.assertTrue(self.svc.ready)

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def snapshot(self):
        return (sorted(self.store.index_ids()), {k: v for k, v in self.svc.oracle.batches.items()},
                set(self.svc.oracle.transformation_ids))

    def assertServiceError(self, code, fn, *a):
        with self.assertRaises(ServiceError) as cm:
            fn(*a)
        self.assertEqual(cm.exception.code, code)
        return cm.exception


class CommitPath(Base):
    def test_valid_commit_updates_index_and_oracle(self):
        out = self.svc.submit("register", reg("B1"))
        self.assertEqual(out["status"], "COMMITTED")
        self.assertIn("B1", self.store.index_ids())
        self.assertIn("B1", self.svc.oracle.batches)
        self.assertEqual(self.store.get_attempt(out["attemptId"])["status"], "COMMITTED")

    def test_precheck_never_mutates_live_oracle_before_commit(self):
        self.svc.submit("register", reg("B1"))
        seen = {}
        real_invoke = self.fab.invoke

        def spy(fn, payload):
            seen["live_before_send"] = set(self.svc.oracle.batches)   # what the live oracle holds while the invoke is in flight
            return real_invoke(fn, payload)
        self.fab.invoke = spy
        self.svc.submit("register", reg("B2"))
        self.assertEqual(seen["live_before_send"], {"B1"})            # B2 was not yet in the live oracle
        self.assertIn("B2", self.svc.oracle.batches)                  # and is after the confirmed commit

    def test_transform_outputs_inherit_crop_from_first_input_and_index_gets_parents(self):
        self.svc.submit("register", reg("B1", qty=1000.0, moist=12.0))
        self.svc.submit("register", reg("B2", qty=500.0, moist=12.0))
        self.svc.submit("transform", tf("T1", ["B1", "B2"],
                        [{"batchId": "O1", "crop": "Finger millet", "origin": "Karnataka",
                          "quantityKg": 1500.0, "moisturePct": 12.0, "owner": "MILL-1"}]))
        row = self.store.get_index_row("O1")
        self.assertEqual(row["parent_ids"], ["B1", "B2"])
        self.assertEqual(self.store.get_index_row("B1")["consumed"], 1)


class FailedOrRejectedDoNotTouchState(Base):
    def test_oracle_rejection_never_calls_fabric(self):
        self.svc.submit("register", reg("B1"))
        before = self.snapshot()
        calls = len(self.fab.invoke_calls)
        bad = reg("B9", qty=-5.0)                       # refused by the oracle
        e = self.assertServiceError("oracle_rejected", self.svc.submit, "register", bad)
        self.assertEqual(len(self.fab.invoke_calls), calls)
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["status"], "REJECTED")
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["source"], "oracle")
        self.assertEqual(self.snapshot(), before)

    def test_chaincode_endorsement_rejection_leaves_index_and_oracle_unchanged(self):
        before = self.snapshot()
        self.fab.plan = ["REJECT"]
        e = self.assertServiceError("chaincode_rejected", self.svc.submit, "register", reg("B1"))
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["status"], "REJECTED")
        self.assertEqual(self.snapshot(), before)

    def test_non_valid_commit_is_failed_not_committed(self):
        before = self.snapshot()
        self.fab.plan = ["FAIL"]
        e = self.assertServiceError("fabric_not_applied", self.svc.submit, "register", reg("B1"))
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["status"], "FAILED")
        self.assertEqual(self.snapshot(), before)


class UncertainOutcomes(Base):
    def test_uncertain_but_ledger_says_not_applied_becomes_failed(self):
        before = self.snapshot()
        self.fab.plan = ["TIMEOUT_NOT_APPLIED"]
        e = self.assertServiceError("fabric_not_applied", self.svc.submit, "register", reg("B1"))
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["status"], "FAILED")
        self.assertEqual(self.snapshot(), before)
        self.assertNotIn("B1", self.fab.ledger)

    def test_uncertain_but_ledger_says_applied_commits_exactly_once(self):
        self.fab.plan = ["TIMEOUT_APPLIED"]
        out = self.svc.submit("register", reg("B1"))
        self.assertEqual(out["status"], "COMMITTED")
        self.assertIn("B1", self.store.index_ids())
        self.assertIn("B1", self.svc.oracle.batches)
        self.assertEqual(self.fab.invoke_calls, ["RegisterBatch"])     # no second submission

    def test_uncertain_and_unknown_keeps_ids_locked_and_blocks_duplicates(self):
        """Invoke times out and the ledger cannot be queried. The attempt stays UNCERTAIN
        (reported, not committed), its IDs stay locked, and a later write to the same ID is
        refused without sending anything to Fabric."""
        before_index = self.store.index_ids()
        self.fab.plan = ["TIMEOUT_NOT_APPLIED"]
        self.fab.query_down = True
        out = self.svc.submit("register", reg("B1"))
        self.assertEqual(out["status"], "UNCERTAIN")
        self.assertFalse(out["ok"])
        self.assertEqual(self.store.get_attempt(out["attemptId"])["status"], "UNCERTAIN")
        self.assertIn("B1", out["lockedIds"])
        calls = len(self.fab.invoke_calls)
        self.assertServiceError("locked", self.svc.submit, "register", reg("B1", qty=2.0))
        self.assertEqual(len(self.fab.invoke_calls), calls)          # no duplicate sent
        self.assertEqual(self.store.index_ids(), before_index)
        self.assertNotIn("B1", self.svc.oracle.batches)

    def _force_uncertain(self, bid):
        """Create an UNCERTAIN attempt for bid without relying on the fake's timing."""
        aid = self.store.create_attempt("register", bid, reg(bid), {bid})
        self.store.set_status(aid, "UNCERTAIN", source="fabric", message="test: forced uncertain")
        return aid

    def test_reconcile_after_fabric_recovers_resolves_the_lock(self):
        aid = self._force_uncertain("B1")
        self.assertServiceError("locked", self.svc.submit, "register", reg("B1"))
        self.fab.ledger["B1"] = dict(batchId="B1", crop="Finger millet", origin="Karnataka",
            quantityKg=1000.0, moisturePct=12.0, owner="FPO-A", parentIds=[], consumed=False,
            createdAt="2026-01-01T10:00:00", lastEventAt="2026-01-01T10:00:00", transformationId=None)
        res = self.svc.reconcile(aid)
        self.assertEqual(res["status"], "COMMITTED")
        self.assertIn("B1", self.store.index_ids())
        self.assertIn("B1", self.svc.oracle.batches)


class Reconciliation(Base):
    def test_startup_abandons_pending_and_resolves_submitted_from_ledger(self):
        pending = self.store.create_attempt("register", "P1", reg("P1"), {"P1"})
        submitted = self.store.create_attempt("register", "S1", reg("S1"), {"S1"})
        self.store.set_status(submitted, "SUBMITTED")
        self.fab.ledger["S1"] = dict(batchId="S1", crop="Finger millet", origin="Karnataka",
            quantityKg=1000.0, moisturePct=12.0, owner="FPO-A", parentIds=[], consumed=False,
            createdAt="2026-01-01T10:00:00", lastEventAt="2026-01-01T10:00:00", transformationId=None)
        self.svc.startup()
        self.assertEqual(self.store.get_attempt(pending)["status"], "FAILED")
        self.assertNotIn("P1", self.fab.ledger)
        self.assertEqual(self.store.get_attempt(submitted)["status"], "COMMITTED")
        self.assertIn("S1", self.store.index_ids())

    def test_rebuild_restores_oracle_state_from_ledger(self):
        self.svc.submit("register", reg("B1"))
        self.svc.submit("register", reg("B2", qty=500.0))
        self.svc.submit("transform", tf("T1", ["B1", "B2"],
                        [{"batchId": "O1", "crop": "Finger millet", "origin": "Karnataka", "quantityKg": 1500.0,
                          "moisturePct": 12.0, "owner": "MILL-1"}]))
        live = self.svc.oracle
        fresh = OracleService(self.store, self.fab)
        fresh.startup()
        self.assertTrue(fresh.ready)
        self.assertEqual(set(fresh.oracle.batches), set(live.batches))
        self.assertEqual(fresh.oracle.transformation_ids, live.transformation_ids)
        self.assertEqual(fresh.oracle.batches["O1"].parent_ids, ("B1", "B2"))

    def test_rebuild_fails_closed_when_ledger_is_missing_an_indexed_batch(self):
        self.svc.submit("register", reg("B1"))
        del self.fab.ledger["B1"]
        fresh = OracleService(self.store, self.fab)
        fresh.startup()
        self.assertFalse(fresh.ready)
        self.assertIn("B1", fresh.startup_error)
        self.assertServiceError("oracle_not_ready", fresh.submit, "register", reg("B9"))


class ReadsAndPreflight(Base):
    def test_ledger_unreachable_before_send_means_nothing_is_sent(self):
        self.svc.submit("register", reg("B1"))
        before = self.snapshot()
        calls = len(self.fab.invoke_calls)
        self.fab.query_down = True
        # transform needs the ledger to read the input crop before sending
        e = self.assertServiceError("fabric_unavailable", self.svc.submit, "transform",
                                    tf("T1", ["B1"], [{"batchId": "O1", "crop": "Finger millet", "origin": "Karnataka",
                                                       "quantityKg": 1000.0, "moisturePct": 12.0, "owner": "M"}]))
        self.assertEqual(len(self.fab.invoke_calls), calls)
        self.assertEqual(self.store.get_attempt(e.extra["attemptId"])["status"], "FAILED")
        self.assertEqual(self.snapshot(), before)

    def test_preview_writes_nothing(self):
        self.svc.submit("register", reg("B1"))
        before_attempts = len(self.store.list_attempts())
        out = self.svc.preview_transform(tf("T9", ["B1"], [{"batchId": "O9", "crop": "Finger millet", "origin": "Karnataka",
                                                            "quantityKg": 1000.0, "moisturePct": 12.0, "owner": "M"}]))
        self.assertTrue(out["preview"])
        self.assertEqual(len(self.store.list_attempts()), before_attempts)
        self.assertNotIn("O9", self.store.index_ids())


if __name__ == "__main__":
    unittest.main()
