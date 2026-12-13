"""Automated tests for the Python verification oracle.

These tests exercise the oracle only. They are NOT blockchain transaction
results. Run with: python3 -m unittest discover -s tests -v
"""
import unittest

from oracle import (Oracle, OutputSpec, QualityEvent, RecordTransformation,
                    RegisterBatch, TransferBatch, dry_matter_kg)

T0 = "2026-01-10T08:00:00"
T1 = "2026-01-10T09:00:00"
T2 = "2026-01-10T10:00:00"
T3 = "2026-01-10T11:00:00"


def reg(batch_id, qty=1000.0, moist=0.0, owner="CoopA", ts=T0):
    return RegisterBatch(batch_id, "finger millet", "Koraput", qty, moist, owner, ts)


def out(batch_id, qty, moist=0.0, owner="CoopA"):
    return OutputSpec(batch_id, "finger millet", "Koraput", qty, moist, owner)


def transform(tid, inputs, outputs, loss=0.0, operator="CoopA", ts=T1):
    return RecordTransformation(tid, operator, ts, tuple(inputs), tuple(outputs), loss)


class DryMatterTests(unittest.TestCase):
    def test_dry_matter_formula(self):
        self.assertAlmostEqual(dry_matter_kg(1000.0, 12.0), 880.0)

    def test_same_wet_mass_different_moisture_gives_different_dry_matter(self):
        self.assertNotAlmostEqual(dry_matter_kg(1000.0, 10.0), dry_matter_kg(1000.0, 14.0))


class RegistrationTests(unittest.TestCase):
    def test_valid_registration_accepted(self):
        o = Oracle()
        v = o.submit(reg("B-RAW-001", moist=12.0))
        self.assertTrue(v.accepted)
        self.assertAlmostEqual(o.batches["B-RAW-001"].dry_matter_kg, 880.0)

    def test_duplicate_batch_id_rejected(self):
        o = Oracle()
        o.submit(reg("B-RAW-001"))
        v = o.submit(reg("B-RAW-001"))
        self.assertFalse(v.accepted)
        self.assertIn("GEN-004", v.violations[0])

    def test_non_positive_quantity_rejected(self):
        v = Oracle().submit(reg("B-RAW-001", qty=0.0))
        self.assertIn("MB-001", v.violations[0])

    def test_moisture_at_100_rejected(self):
        v = Oracle().submit(reg("B-RAW-001", moist=100.0))
        self.assertIn("Q-001", v.violations[0])

    def test_negative_moisture_rejected(self):
        v = Oracle().submit(reg("B-RAW-001", moist=-1.0))
        self.assertIn("Q-001", v.violations[0])


class MassBalanceTests(unittest.TestCase):
    def setUp(self):
        # rel_tolerance 0.125 keeps the tolerance boundary exact in binary floats.
        self.o = Oracle(rel_tolerance=0.125)
        self.o.submit(reg("B-RAW-001", qty=800.0, moist=0.0))

    def test_residual_exactly_at_tolerance_accepted(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 700.0)]))
        self.assertTrue(v.accepted, v.describe())

    def test_residual_just_beyond_tolerance_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 699.5)]))
        self.assertFalse(v.accepted)
        self.assertIn("MB-002", v.violations[0])

    def test_declared_loss_closes_balance(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 600.0)], loss=200.0))
        self.assertTrue(v.accepted, v.describe())

    def test_outputs_exceeding_input_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 950.0)]))
        self.assertIn("MB-002", v.violations[0])

    def test_negative_declared_loss_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 800.0)], loss=-1.0))
        self.assertIn("MB-003", v.violations[0])

    def test_loss_exceeding_input_dry_matter_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-1", 0.5)], loss=900.0))
        self.assertIn("MB-003", v.violations[0])

    def test_moisture_adjusted_balance(self):
        # Input 1000 kg at 10% moisture has DM 900 kg. Output 1000 kg at 10% moisture
        # has the same DM, so the balance closes. Output at 0% moisture would not.
        o = Oracle(rel_tolerance=0.0)
        o.submit(reg("B-W", qty=1000.0, moist=10.0))
        ok = o.submit(transform("T-A", ["B-W"], [out("B-DRY-OK", 1000.0, moist=10.0)]))
        self.assertTrue(ok.accepted, ok.describe())
        o2 = Oracle(rel_tolerance=0.0)
        o2.submit(reg("B-W", qty=1000.0, moist=10.0))
        bad = o2.submit(transform("T-B", ["B-W"], [out("B-DRY-BAD", 1000.0, moist=0.0)]))
        self.assertIn("MB-002", bad.violations[0])


class GenealogyTests(unittest.TestCase):
    def setUp(self):
        self.o = Oracle()
        self.o.submit(reg("B-RAW-001", qty=1000.0, moist=12.0))
        self.o.submit(reg("B-RAW-002", qty=500.0, moist=10.0))

    def test_valid_merge_accepted_and_inputs_consumed(self):
        v = self.o.submit(transform(
            "T-MERGE-001", ["B-RAW-001", "B-RAW-002"],
            [out("B-MIX-001", 1475.0, moist=10.0)], loss=2.5))
        self.assertTrue(v.accepted, v.describe())
        self.assertTrue(self.o.batches["B-RAW-001"].consumed)
        self.assertEqual(self.o.batches["B-MIX-001"].parent_ids, ("B-RAW-001", "B-RAW-002"))

    def test_unknown_parent_rejected(self):
        v = self.o.submit(transform("T-X", ["B-MISSING"], [out("B-OUT", 10.0)]))
        self.assertFalse(v.accepted)
        self.assertIn("GEN-001", v.violations[0])
        self.assertNotIn("MB-002", " ".join(v.violations))

    def test_consumed_input_rejected(self):
        self.o.submit(transform("T-1", ["B-RAW-002"], [out("B-OUT-A", 500.0, moist=10.0)]))
        v = self.o.submit(transform("T-2", ["B-RAW-002"], [out("B-OUT-B", 500.0, moist=10.0)]))
        self.assertIn("GEN-002", " ".join(v.violations))

    def test_input_listed_twice_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001", "B-RAW-001"],
                                    [out("B-OUT", 1000.0, moist=12.0)]))
        self.assertIn("GEN-002", " ".join(v.violations))

    def test_duplicate_output_id_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-002"],
                                    [out("B-RAW-001", 400.0, moist=10.0)]))
        self.assertIn("GEN-003", " ".join(v.violations))

    def test_duplicate_transformation_rejected(self):
        self.o.submit(transform("T-1", ["B-RAW-002"], [out("B-OUT-A", 450.0, moist=10.0)], loss=45.0))
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT-B", 880.0)]))
        self.assertIn("SEQ-002", " ".join(v.violations))

    def test_no_outputs_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], []))
        self.assertIn("SEQ-006", v.violations[0])

    def test_rejected_transformation_leaves_inputs_unconsumed(self):
        self.o.submit(transform("T-BAD", ["B-RAW-001"], [out("B-OUT", 5000.0)]))
        self.assertFalse(self.o.batches["B-RAW-001"].consumed)

    def test_ancestors_and_descendants(self):
        self.o.submit(transform("T-MERGE-001", ["B-RAW-001", "B-RAW-002"],
                                [out("B-MIX-001", 1475.0, moist=10.0)], loss=2.5))
        self.o.submit(transform("T-SPLIT-001", ["B-MIX-001"],
                                [out("B-PROC-001", 1400.0, moist=10.0)], loss=67.5))
        self.assertEqual(self.o.ancestors("B-PROC-001"), {"B-MIX-001", "B-RAW-001", "B-RAW-002"})
        self.assertEqual(self.o.descendants("B-RAW-001"), {"B-MIX-001", "B-PROC-001"})


class OwnershipAndSequenceTests(unittest.TestCase):
    def setUp(self):
        self.o = Oracle()
        self.o.submit(reg("B-RAW-001", qty=1000.0, moist=12.0, owner="CoopA", ts=T0))

    def test_transfer_by_current_owner_accepted(self):
        v = self.o.submit(TransferBatch("B-RAW-001", "CoopA", "ProcessorB", T1))
        self.assertTrue(v.accepted, v.describe())
        self.assertEqual(self.o.batches["B-RAW-001"].owner, "ProcessorB")

    def test_transfer_by_non_owner_rejected(self):
        v = self.o.submit(TransferBatch("B-RAW-001", "Mallory", "Mallory", T1))
        self.assertIn("SEQ-004", v.violations[0])

    def test_transformation_by_non_owner_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT", 880.0)], operator="Mallory"))
        self.assertIn("SEQ-003", " ".join(v.violations))

    def test_event_earlier_than_last_event_rejected(self):
        self.o.submit(TransferBatch("B-RAW-001", "CoopA", "ProcessorB", T2))
        v = self.o.submit(TransferBatch("B-RAW-001", "ProcessorB", "CoopA", T1))
        self.assertIn("SEQ-001", v.violations[0])

    def test_transfer_of_consumed_batch_rejected(self):
        self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT", 880.0)], ts=T1))
        v = self.o.submit(TransferBatch("B-RAW-001", "CoopA", "ProcessorB", T2))
        self.assertIn("SEQ-005", v.violations[0])

    def test_transformation_earlier_than_registration_rejected(self):
        v = self.o.submit(transform("T-1", ["B-RAW-001"], [out("B-OUT", 880.0)], ts="2026-01-10T07:00:00"))
        self.assertIn("SEQ-001", " ".join(v.violations))


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.o = Oracle(max_moisture_jump_pp=5.0)
        self.o.submit(reg("B-RAW-001", qty=1000.0, moist=12.0, ts=T0))

    def test_quality_event_within_limit_accepted_and_updates_moisture(self):
        v = self.o.submit(QualityEvent("B-RAW-001", 11.0, "QA-1", T1))
        self.assertTrue(v.accepted, v.describe())
        self.assertEqual(self.o.batches["B-RAW-001"].moisture_pct, 11.0)

    def test_moisture_jump_beyond_limit_rejected(self):
        v = self.o.submit(QualityEvent("B-RAW-001", 20.0, "QA-1", T1))
        self.assertFalse(v.accepted)
        self.assertIn("Q-002", v.violations[0])
        self.assertEqual(self.o.batches["B-RAW-001"].moisture_pct, 12.0)

    def test_quality_event_out_of_range_rejected(self):
        v = self.o.submit(QualityEvent("B-RAW-001", 120.0, "QA-1", T1))
        self.assertIn("Q-001", v.violations[0])

    def test_quality_event_unknown_batch_rejected(self):
        v = self.o.submit(QualityEvent("B-NONE", 12.0, "QA-1", T1))
        self.assertIn("GEN-001", v.violations[0])


class LogTests(unittest.TestCase):
    def test_history_lists_accepted_events_touching_batch_in_order(self):
        o = Oracle()
        o.submit(reg("B-RAW-001", moist=12.0))
        o.submit(QualityEvent("B-RAW-001", 11.0, "QA-1", T1))
        o.submit(TransferBatch("B-RAW-001", "CoopA", "ProcessorB", T2))
        kinds = [e["event_type"] for e in o.history("B-RAW-001")]
        self.assertEqual(kinds, ["RegisterBatch", "QualityEvent", "TransferBatch"])

    def test_rejected_events_are_logged_not_applied(self):
        o = Oracle()
        o.submit(reg("B-RAW-001", moist=12.0))
        o.submit(QualityEvent("B-RAW-001", 99.0, "QA-1", T1))
        self.assertEqual(len(o.rejected_log), 1)
        self.assertEqual(len(o.history("B-RAW-001")), 1)


if __name__ == "__main__":
    unittest.main()
