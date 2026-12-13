"""Fabric access through the existing scripts/cc.sh (peer CLI). No SDK is used.

Outcome rules for invoke (the important part for safety):
  COMMITTED  peer printed 'committed with status (VALID)'. Only this is a success.
  FAILED     ordered and committed with a non-VALID code (e.g. MVCC conflict). Not applied.
  REJECTED   refused at endorsement. Never ordered, so not applied.
  UNCERTAIN  anything else: timeout, orderer error, no commit line. It may or may not be applied.
             Callers must query the ledger before retrying or changing any state.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional

COMMIT_RE = re.compile(r"txid \[([0-9a-f]+)\] committed with status \((\w+)\)")
ENDORSE_FAIL = "endorsement failure"


class Outcome(str, Enum):
    COMMITTED = "COMMITTED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class InvokeResult:
    outcome: Outcome
    txid: Optional[str]
    message: str


class FabricQueryError(Exception):
    """Base class for query failures."""


class NotFound(FabricQueryError):
    """The chaincode reported that the key does not exist. A definite answer."""


class FabricUnavailable(FabricQueryError):
    """The query could not be answered. Says nothing about the ledger state."""


def _summary(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return (lines[-1] if lines else "")[:300]


def classify_invoke(returncode: int, text: str) -> InvokeResult:
    commits = COMMIT_RE.findall(text)
    if commits:
        txid, status = commits[0]
        if status == "VALID":
            return InvokeResult(Outcome.COMMITTED, txid, "committed with status VALID")
        return InvokeResult(Outcome.FAILED, txid, f"committed with status {status}; not applied")
    if ENDORSE_FAIL in text:
        return InvokeResult(Outcome.REJECTED, None, _summary(text) or "refused at endorsement")
    return InvokeResult(Outcome.UNCERTAIN, None,
                        _summary(text) or f"exit code {returncode} with no commit line")


def parse_query_output(stdout: str) -> Any:
    """Chaincode returns one JSON string. Peer CLI prints it as-is, so the whole output is tried
    first. The last JSON line is a fallback for CLI noise printed before the payload."""
    text = stdout.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise FabricUnavailable("query output was not JSON")


class FabricClient:
    def __init__(self, cc_script: Path, timeout_s: int = 120) -> None:
        self.cc_script = Path(cc_script)
        self.timeout_s = timeout_s

    def invoke(self, fn: str, payload: dict) -> InvokeResult:
        cmd = ["bash", str(self.cc_script), "invoke", fn, json.dumps(payload)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return InvokeResult(Outcome.UNCERTAIN, None,
                                f"no answer within {self.timeout_s}s; outcome unknown")
        return classify_invoke(proc.returncode, proc.stdout + proc.stderr)

    def query(self, fn: str, payload: dict) -> Any:
        cmd = ["bash", str(self.cc_script), "query", fn, json.dumps(payload)]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise FabricUnavailable("query timed out") from exc
        if proc.returncode != 0:
            text = proc.stdout + proc.stderr
            if "does not exist" in text:
                raise NotFound(_summary(text))
            raise FabricUnavailable(_summary(text) or f"exit code {proc.returncode}")
        return parse_query_output(proc.stdout)
