"""Parser and classifier tests against fixture responses shaped like the chaincode output.
See tests/fixtures/README.md: these are source-derived, not captured from the live network."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
FIX = Path(__file__).resolve().parent / "fixtures" / "source_derived"

from app.fabric_client import (FabricClient, FabricUnavailable, NotFound, Outcome,  # noqa: E402
                               classify_invoke, parse_query_output)
from app.service import validate_record, RecoveryError  # noqa: E402


def fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


def completed(stdout="", stderr="", code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


class ParseFixtures(unittest.TestCase):
    def test_readbatch_registered_passes_record_validation(self):
        rec = parse_query_output(fixture("readbatch_registered.json"))
        validate_record("B-RAW-001", rec)
        self.assertEqual(rec["parentIds"], [])
        self.assertFalse(rec["consumed"])
        self.assertNotIn("transformationId", rec)

    def test_output_record_carries_parents_and_transformation_id(self):
        rec = parse_query_output(fixture("readbatch_output.json"))
        validate_record("O-MIX-001", rec)
        self.assertEqual(rec["parentIds"], ["B-RAW-001", "B-RAW-002"])
        self.assertEqual(rec["transformationId"], "T-MERGE-001")

    def test_history_versions_are_full_batch_states(self):
        out = parse_query_output(fixture("history.json"))
        self.assertEqual(out["batchId"], "B-RAW-001")
        self.assertEqual([v["txId"] for v in out["versions"]], ["5c1f0a", "9e77b2"])
        for v in out["versions"]:
            validate_record("B-RAW-001", v["state"])
        self.assertTrue(out["versions"][-1]["state"]["consumed"])

    def test_quality_events_parse_with_chaincode_fields(self):
        out = parse_query_output(fixture("quality.json"))
        ev = out["events"][0]
        self.assertEqual(ev["docType"], "quality")
        self.assertEqual(ev["newMoisturePct"], 11)
        self.assertAlmostEqual(ev["changePp"], ev["newMoisturePct"] - ev["previousMoisturePct"])

    def test_multiline_stdout_is_parsed_as_one_document(self):
        pretty = json.dumps(json.loads(fixture("readbatch_registered.json")), indent=2)
        self.assertEqual(parse_query_output(pretty)["batchId"], "B-RAW-001")

    def test_noise_before_payload_is_skipped(self):
        text = "WARN some peer notice\n" + fixture("readbatch_registered.json")
        self.assertEqual(parse_query_output(text)["batchId"], "B-RAW-001")


class ClientMapping(unittest.TestCase):
    def setUp(self):
        self.client = FabricClient(Path("/nonexistent/cc.sh"), timeout_s=5)

    def test_missing_batch_maps_to_notfound(self):
        with mock.patch("app.fabric_client.subprocess.run",
                        return_value=completed(stderr=fixture("notfound_stderr.txt"), code=1)):
            with self.assertRaises(NotFound):
                self.client.query("ReadBatch", {"batchId": "B-NOT-THERE"})

    def test_other_query_failure_is_unavailable_not_notfound(self):
        with mock.patch("app.fabric_client.subprocess.run",
                        return_value=completed(stderr="Error: connection refused to localhost:7051", code=1)):
            with self.assertRaises(FabricUnavailable) as cm:
                self.client.query("ReadBatch", {"batchId": "B-RAW-001"})
            self.assertNotIsInstance(cm.exception, NotFound)

    def test_query_timeout_is_unavailable(self):
        with mock.patch("app.fabric_client.subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="cc.sh", timeout=5)):
            with self.assertRaises(FabricUnavailable):
                self.client.query("ReadBatch", {"batchId": "B-RAW-001"})

    def test_query_success_returns_parsed_record(self):
        with mock.patch("app.fabric_client.subprocess.run",
                        return_value=completed(stdout=fixture("readbatch_registered.json"))):
            rec = self.client.query("ReadBatch", {"batchId": "B-RAW-001"})
        self.assertEqual(rec["owner"], "FPO-A")


class InvokeClassification(unittest.TestCase):
    def test_valid_commit_line_is_committed_with_txid(self):
        r = classify_invoke(0, fixture("invoke_valid_stdout.txt"))
        self.assertEqual(r.outcome, Outcome.COMMITTED)
        self.assertTrue(r.txid.startswith("50fff9b8"))

    def test_endorsement_failure_is_rejected_without_txid(self):
        r = classify_invoke(1, fixture("invoke_rejected_stderr.txt"))
        self.assertEqual(r.outcome, Outcome.REJECTED)
        self.assertIsNone(r.txid)

    def test_no_commit_line_and_no_endorsement_text_is_uncertain(self):
        r = classify_invoke(1, "Error: orderer unreachable")
        self.assertEqual(r.outcome, Outcome.UNCERTAIN)

    def test_non_valid_commit_status_is_failed(self):
        text = fixture("invoke_valid_stdout.txt").replace("(VALID)", "(MVCC_READ_CONFLICT)")
        self.assertEqual(classify_invoke(0, text).outcome, Outcome.FAILED)


class ValidationRejectsMalformed(unittest.TestCase):
    def test_docType_must_be_batch(self):
        rec = json.loads(fixture("readbatch_registered.json"))
        rec["docType"] = "quality"
        with self.assertRaises(RecoveryError):
            validate_record("B-RAW-001", rec)

    def test_batchId_must_match_the_key_asked_for(self):
        rec = json.loads(fixture("readbatch_registered.json"))
        with self.assertRaises(RecoveryError):
            validate_record("B-OTHER", rec)

    def test_missing_owner_fails(self):
        rec = json.loads(fixture("readbatch_registered.json"))
        del rec["owner"]
        with self.assertRaises(RecoveryError):
            validate_record("B-RAW-001", rec)


if __name__ == "__main__":
    unittest.main()
