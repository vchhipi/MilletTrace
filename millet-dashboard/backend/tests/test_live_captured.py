"""Tests against the user's LIVE captures (tests/fixtures/live), replayed through the real
FabricClient and OracleService. Only subprocess is replaced. No invoke can succeed here."""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

from app.fabric_client import FabricClient, FabricQueryError, FabricUnavailable, NotFound  # noqa: E402
from app.index_store import IndexStore                                                    # noqa: E402
from app.service import OracleService, ServiceError                                        # noqa: E402
from captured_cc import CapturedCC, LIVE                                                  # noqa: E402

SRC_DERIVED = BACKEND / "tests" / "fixtures" / "source_derived"

try:  # only when FastAPI is installed in this interpreter
    from fastapi.testclient import TestClient
    from app.api import create_app
    from app.config import Settings
    HAVE_HTTP = True
except Exception:
    HAVE_HTTP = False


def live(name):
    return (LIVE / name).read_text(encoding="utf-8").strip()


class LiveBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = IndexStore(self.dir / "t.sqlite3")
        self.cc = CapturedCC()
        patcher = mock.patch("app.fabric_client.subprocess.run", side_effect=self.cc)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fab = FabricClient(Path("/fake/scripts/cc.sh"), timeout_s=5)
        self.seed = self.dir / "seed.json"

    def tearDown(self):
        self.store.conn.close()
        self.tmp.cleanup()

    def service(self, seeds=None, allow=False):
        if seeds is not None:
            self.seed.write_text(json.dumps({"seedBatchIds": seeds}))
        return OracleService(self.store, self.fab, allow_partial_writes=allow, seed_file=self.seed)


class LiveParsing(unittest.TestCase):
    def test_live_readbatch_matches_the_capture_exactly(self):
        from app.fabric_client import parse_query_output
        rec = parse_query_output(live("readbatch_B-RAW-001.json"))
        self.assertEqual(rec["crop"], "finger millet")
        self.assertEqual(rec["origin"], "Koraput")
        self.assertEqual(rec["owner"], "CoopA")
        self.assertEqual(rec["quantityKg"], 1000)
        self.assertEqual(rec["parentIds"], [])
        self.assertFalse(rec["consumed"])
        self.assertNotIn("transformationId", rec)

    def test_live_record_passes_backend_validation(self):
        from app.fabric_client import parse_query_output
        from app.service import validate_record
        validate_record("B-RAW-001", parse_query_output(live("readbatch_B-RAW-001.json")))

    def test_live_history_has_one_version_identical_to_readbatch(self):
        from app.fabric_client import parse_query_output
        hist = parse_query_output(live("history_B-RAW-001.json"))
        read = parse_query_output(live("readbatch_B-RAW-001.json"))
        self.assertEqual(hist["batchId"], "B-RAW-001")
        self.assertEqual(len(hist["versions"]), 1)
        self.assertEqual(len(hist["versions"][0]["txId"]), 64)
        self.assertFalse(hist["versions"][0]["isDelete"])
        self.assertEqual(hist["versions"][0]["state"], read)

    def test_live_quality_history_is_empty(self):
        from app.fabric_client import parse_query_output
        self.assertEqual(parse_query_output(live("quality_B-RAW-001.json")), {"batchId": "B-RAW-001", "events": []})

    def test_live_readbatch_has_the_same_keys_as_the_source_derived_shape(self):
        from app.fabric_client import parse_query_output
        live_keys = set(parse_query_output(live("readbatch_B-RAW-001.json")))
        src_keys = set(parse_query_output((SRC_DERIVED / "readbatch_registered.json").read_text()))
        self.assertEqual(live_keys, src_keys)

    def test_live_missing_batch_text_matches_the_captured_error_template(self):
        self.assertIn('does not exist"', live("readbatch_B-NOT-THERE.txt"))


class LiveNotFoundMapping(LiveBase):
    def test_missing_batch_is_notfound_not_unavailable(self):
        with self.assertRaises(NotFound) as cm:
            self.fab.query("ReadBatch", {"batchId": "B-NOT-THERE"})
        self.assertNotIsInstance(cm.exception, FabricUnavailable)
        self.assertIsInstance(cm.exception, FabricQueryError)

    def test_unreachable_peer_is_unavailable_not_notfound(self):
        self.cc.connection_down = True
        with self.assertRaises(FabricUnavailable) as cm:
            self.fab.query("ReadBatch", {"batchId": "B-RAW-001"})
        self.assertNotIsInstance(cm.exception, NotFound)

    def test_seed_naming_a_missing_batch_stops_recovery(self):
        svc = self.service(seeds=["B-NOT-THERE"])
        svc.startup()
        self.assertFalse(svc.ready)
        self.assertEqual(svc.recovery["status"], "FAILED")
        self.assertIn("does not exist on the ledger", svc.startup_error)
        with self.assertRaises(ServiceError):
            svc.submit("register", {"batchId": "X", "crop": "c", "origin": "o", "quantityKg": 1,
                                    "moisturePct": 1, "owner": "o", "timestamp": "2026-01-01T00:00:00"})
        self.assertEqual(self.cc.invokes, [])


class LiveSeededRecovery(LiveBase):
    def setUp(self):
        super().setUp()
        self.svc = self.service(seeds=["B-RAW-001"])
        self.svc.startup()

    def test_recovery_is_partial_never_complete(self):
        self.assertTrue(self.svc.ready, self.svc.startup_error)
        self.assertEqual(self.svc.recovery["status"], "PARTIAL")
        self.assertNotEqual(self.svc.recovery["status"], "COMPLETE")
        self.assertEqual(self.svc.recovery["seedCount"], 1)
        self.assertEqual(self.svc.recovery["closureSize"], 1)
        self.assertEqual(self.svc.recovery["importedRows"], 1)

    def test_index_row_matches_the_live_record(self):
        row = self.store.get_index_row("B-RAW-001")
        self.assertEqual(row["origin_kind"], "seed")
        self.assertEqual(row["crop"], "finger millet")
        self.assertEqual(row["parent_ids"], [])
        self.assertEqual(row["consumed"], 0)
        self.assertEqual(self.store.index_ids(), ["B-RAW-001"])

    def test_oracle_state_matches_the_live_record(self):
        b = self.svc.oracle.batches["B-RAW-001"]
        self.assertEqual(b.crop, "finger millet")
        self.assertEqual(b.origin, "Koraput")
        self.assertEqual(b.owner, "CoopA")
        self.assertEqual(b.quantity_kg, 1000.0)
        self.assertEqual(b.moisture_pct, 12.0)
        self.assertEqual(b.parent_ids, ())
        self.assertFalse(b.consumed)
        self.assertEqual(b.timestamp, datetime(2026, 1, 10, 8, 0, 0))
        self.assertEqual(b.last_timestamp, datetime(2026, 1, 10, 8, 0, 0))
        self.assertEqual(self.svc.oracle.transformation_ids, set())

    def test_only_the_seeded_batch_is_visible(self):
        self.assertEqual(set(self.svc.oracle.batches), {"B-RAW-001"})

    def test_limitations_are_declared(self):
        text = " ".join(self.svc.recovery["limitations"])
        self.assertIn("descendants", text)
        self.assertIn("TRANSFORMATION", text)
        self.assertIn("query-all", text)

    def test_writes_refused_and_nothing_is_sent(self):
        with self.assertRaises(ServiceError) as cm:
            self.svc.submit("register", {"batchId": "B-NEW", "crop": "finger millet", "origin": "Koraput",
                                         "quantityKg": 10, "moisturePct": 12, "owner": "CoopA",
                                         "timestamp": "2026-02-01T10:00:00"})
        self.assertEqual(cm.exception.status, 423)
        self.assertEqual(cm.exception.code, "writes_disabled")
        self.assertEqual(self.cc.invokes, [])

    def test_read_path_returns_live_data_with_index_and_lineage_labels(self):
        d = self.svc.batch_detail("B-RAW-001")
        self.assertEqual(d["ledger"]["owner"], "CoopA")
        self.assertEqual(len(d["ledgerHistory"]), 1)
        self.assertEqual(d["qualityEvents"], [])
        self.assertEqual(d["backendIndex"]["origin_kind"], "seed")
        self.assertEqual(d["childrenInIndex"], [])
        self.assertIn("cannot list descendants", d["childrenNote"])

    def test_second_startup_imports_nothing_new(self):
        svc = self.service(seeds=["B-RAW-001"])
        svc.startup()
        self.assertTrue(svc.ready)
        self.assertEqual(svc.recovery["importedRows"], 0)

    def test_health_payload_reports_partial_recovery_and_writes_off(self):
        h = self.svc.health()
        self.assertTrue(h["backendReady"])
        self.assertIsNone(h["startupError"])
        self.assertTrue(h["fabricReachable"])
        self.assertEqual(h["indexedBatches"], 1)
        self.assertFalse(h["writesEnabled"])
        self.assertFalse(h["allowPartialWrites"])
        self.assertEqual(h["recovery"]["status"], "PARTIAL")
        self.assertEqual(h["recovery"]["indexedBatches"], 1)
        self.assertEqual(self.cc.invokes, [])


class LiveNoSeed(LiveBase):
    def test_without_a_seed_the_ledger_batch_is_not_visible_and_status_is_unverified(self):
        svc = self.service(seeds=None)
        svc.startup()
        self.assertTrue(svc.ready)
        self.assertEqual(svc.recovery["status"], "UNVERIFIED")
        self.assertEqual(svc.oracle.batches, {})
        h = svc.health()
        self.assertEqual(h["indexedBatches"], 0)
        self.assertFalse(h["writesEnabled"])
        self.assertIn("cannot show what the ledger holds", " ".join(h["recovery"]["notes"]))


@unittest.skipUnless(HAVE_HTTP, "fastapi and httpx are not installed in this interpreter")
class LiveHealthRoute(LiveBase):
    def test_http_health_route_reports_recovery_and_write_state(self):
        self.seed.write_text(json.dumps({"seedBatchIds": ["B-RAW-001"]}))
        settings = Settings(
            project_root=self.dir,
            cc_script=Path("/fake/cc.sh"),
            db_path=self.dir / "route.sqlite3",
            cors_origins=(),
            fabric_timeout_s=5,
            recovery_seed_file=self.seed,
            allow_partial_writes=False,
            allow_partial_registrations=False,
        )
        app = create_app(settings)
        with TestClient(app) as client:
            body = client.get("/api/health").json()
        self.assertTrue(body["backendReady"])
        self.assertEqual(body["recovery"]["status"], "PARTIAL")
        self.assertEqual(body["indexedBatches"], 1)
        self.assertFalse(body["writesEnabled"])
        self.assertEqual(self.cc.invokes, [])


if __name__ == "__main__":
    unittest.main()
