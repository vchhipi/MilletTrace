"""SQLite store with two tables. Neither one is the source of truth for the ledger.

batch_index           IDs that Fabric has confirmed as committed. Lookup only.
submission_attempts   Every write request the backend has made, with its status.
                      This is the BACKEND'S record of what it sent. It is not a
                      blockchain audit trail.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

UNRESOLVED: Tuple[str, ...] = ("SUBMITTED", "UNCERTAIN")

SCHEMA = """
CREATE TABLE IF NOT EXISTS submission_attempts (
    attempt_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    request_json TEXT NOT NULL,
    touched_ids_json TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT,
    txid TEXT,
    message TEXT
);
CREATE TABLE IF NOT EXISTS batch_index (
    batch_id TEXT PRIMARY KEY,
    origin_kind TEXT NOT NULL,
    attempt_id TEXT NOT NULL,
    txid TEXT,
    indexed_at TEXT NOT NULL,
    crop TEXT,
    parent_ids_json TEXT NOT NULL,
    consumed INTEGER NOT NULL DEFAULT 0
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class IndexStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            else:
                self.conn.execute("COMMIT")

    def _rows(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    # ---------------------------------------------------------- attempts
    def create_attempt(self, kind: str, subject: str, request: Dict[str, Any], touched: Set[str]) -> str:
        aid = uuid.uuid4().hex
        ts = _now()
        with self.transaction() as c:
            c.execute(
                "INSERT INTO submission_attempts (attempt_id, created_at, updated_at, kind, subject, "
                "request_json, touched_ids_json, status) VALUES (?,?,?,?,?,?,?,'PENDING')",
                (aid, ts, ts, kind, subject, json.dumps(request, sort_keys=True), json.dumps(sorted(touched))),
            )
        return aid

    def set_status(self, aid: str, status: str, source: Optional[str] = None,
                   txid: Optional[str] = None, message: Optional[str] = None) -> None:
        with self.transaction() as c:
            c.execute(
                "UPDATE submission_attempts SET status=?, updated_at=?, "
                "source=COALESCE(?, source), txid=COALESCE(?, txid), message=COALESCE(?, message) "
                "WHERE attempt_id=?",
                (status, _now(), source, txid, message, aid),
            )

    def commit_attempt(self, aid: str, txid: Optional[str], message: str,
                       index_rows: List[Dict[str, Any]], consumed_ids: List[str]) -> None:
        """One SQLite transaction: mark COMMITTED, add index rows, mark inputs consumed.
        If any step fails, all of them roll back and the attempt stays where it was."""
        ts = _now()
        with self.transaction() as c:
            c.execute(
                "UPDATE submission_attempts SET status='COMMITTED', source='fabric', "
                "txid=COALESCE(?, txid), message=?, updated_at=? WHERE attempt_id=?",
                (txid, message, ts, aid),
            )
            for r in index_rows:
                c.execute(
                    "INSERT INTO batch_index (batch_id, origin_kind, attempt_id, txid, indexed_at, crop, "
                    "parent_ids_json, consumed) VALUES (?,?,?,?,?,?,?,0)",
                    (r["batch_id"], r["origin_kind"], aid, txid, ts, r.get("crop"),
                     json.dumps(list(r.get("parent_ids", [])))),
                )
            for bid in consumed_ids:
                cur = c.execute("UPDATE batch_index SET consumed=1 WHERE batch_id=?", (bid,))
                if cur.rowcount != 1:
                    raise RuntimeError(f"input {bid} is not in the lookup index; commit not recorded")

    def import_rows(self, rows: List[Dict[str, Any]]) -> int:
        """Adds batches read from the ledger during recovery. Existing rows are kept as they are."""
        ts = _now()
        added = 0
        with self.transaction() as c:
            for r in rows:
                cur = c.execute(
                    "INSERT OR IGNORE INTO batch_index (batch_id, origin_kind, attempt_id, txid, indexed_at, "
                    "crop, parent_ids_json, consumed) VALUES (?,?,?,?,?,?,?,?)",
                    (r["batch_id"], r["origin_kind"], "ledger-import", None, ts, r.get("crop"),
                     json.dumps(list(r["parent_ids"])), 1 if r["consumed"] else 0),
                )
                added += cur.rowcount
        return added

    def get_attempt(self, aid: str) -> Optional[Dict[str, Any]]:
        rows = self._rows("SELECT * FROM submission_attempts WHERE attempt_id=?", (aid,))
        return rows[0] if rows else None

    def list_attempts(self, status: Optional[str] = None, kind: Optional[str] = None,
                      limit: int = 200) -> List[Dict[str, Any]]:
        sql, params = "SELECT * FROM submission_attempts WHERE 1=1", []
        if status:
            sql += " AND status=?"
            params.append(status)
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        return self._rows(sql, params)

    def list_attempts_in(self, statuses: Sequence[str]) -> List[Dict[str, Any]]:
        marks = ",".join("?" for _ in statuses)
        return self._rows(f"SELECT * FROM submission_attempts WHERE status IN ({marks})", list(statuses))

    def locked_ids(self) -> Set[str]:
        out: Set[str] = set()
        for r in self.list_attempts_in(UNRESOLVED):
            out.update(json.loads(r["touched_ids_json"]))
        return out

    def counts(self) -> Dict[str, Dict[str, int]]:
        result: Dict[str, Dict[str, int]] = {}
        for r in self._rows("SELECT kind, status, COUNT(*) AS n FROM submission_attempts GROUP BY kind, status"):
            result.setdefault(r["kind"], {})[r["status"]] = r["n"]
        return result

    # ---------------------------------------------------------- index
    def index_ids(self) -> List[str]:
        return [r["batch_id"] for r in self._rows("SELECT batch_id FROM batch_index ORDER BY batch_id")]

    def get_index_row(self, bid: str) -> Optional[Dict[str, Any]]:
        rows = self._rows("SELECT * FROM batch_index WHERE batch_id=?", (bid,))
        if not rows:
            return None
        rows[0]["parent_ids"] = json.loads(rows[0].pop("parent_ids_json"))
        return rows[0]

    def list_index(self, q: Optional[str] = None, crop: Optional[str] = None,
                   status: Optional[str] = None) -> List[Dict[str, Any]]:
        sql, params = "SELECT * FROM batch_index WHERE 1=1", []
        if q:
            sql += " AND batch_id LIKE ?"
            params.append(f"%{q}%")
        if crop:
            sql += " AND crop=?"
            params.append(crop)
        if status == "consumed":
            sql += " AND consumed=1"
        elif status == "active":
            sql += " AND consumed=0"
        sql += " ORDER BY indexed_at, batch_id"
        rows = self._rows(sql, params)
        for r in rows:
            r["parent_ids"] = json.loads(r.pop("parent_ids_json"))
        return rows

    def children_of(self, bid: str) -> List[str]:
        return [r["batch_id"] for r in self.list_index() if bid in r["parent_ids"]]
