#!/usr/bin/env python3
"""Milestone 4 demo: the Python oracle validates each event, and only accepted
events are submitted to the Hyperledger Fabric test network.

Run from the project folder, with the Fabric test network and the chaincode
server (Window 2) both running:

    python3 scripts/demo.py            # fresh IDs, derived from the clock
    python3 scripts/demo.py RUN42      # or pass your own run label

Output rules:
  - An oracle verdict is not a blockchain result.
  - A transaction counts as committed only when Fabric prints a VALID commit
    line for it. This script reports the txid Fabric returns.
  - The bypass section sends invalid events directly to Fabric. It shows
    whether the chaincode's own checks reject them.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from oracle import (Oracle, OutputSpec, QualityEvent,  # noqa: E402
                    RecordTransformation, RegisterBatch)

CC = ROOT / "scripts" / "cc.sh"
COMMIT_RE = re.compile(r"txid \[([0-9a-f]+)\] committed with status \((\w+)\)")
RUN = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%H%M%S")
TS = "2026-02-01T"

oracle = Oracle(rel_tolerance=0.02, max_moisture_jump_pp=5.0)


def fabric(mode, fn, payload):
    proc = subprocess.run(
        ["bash", str(CC), mode, fn, json.dumps(payload)],
        capture_output=True, text=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def submit(event, fn, payload, label):
    """Oracle first. Send to Fabric only if the oracle accepts."""
    print(f"\n== {label}")
    verdict = oracle.submit(event)
    print(verdict.describe())
    if not verdict.accepted:
        print("    -> not sent to Fabric")
        return None
    code, text = fabric("invoke", fn, payload)
    commits = COMMIT_RE.findall(text)
    if code == 0 and commits and commits[0][1] == "VALID":
        txid, status = commits[0]
        print(f"    -> Fabric committed txid {txid} status {status}")
        return txid
    print("    -> Fabric did NOT commit this transaction:")
    print("       " + text.strip()[-600:].replace("\n", "\n       "))
    return None


def register(bid, qty, moist, ts, label):
    ev = RegisterBatch(bid, "finger millet", "Koraput", qty, moist, "CoopA", ts)
    payload = {"batchId": bid, "crop": "finger millet", "origin": "Koraput",
               "quantityKg": qty, "moisturePct": moist, "owner": "CoopA",
               "timestamp": ts}
    return submit(ev, "RegisterBatch", payload, label)


def transform_payload(tid, inputs, outs, loss, ts):
    return {
        "transformationId": tid, "operator": "CoopA", "timestamp": ts,
        "inputIds": list(inputs),
        "outputs": [{"batchId": b, "quantityKg": q, "moisturePct": m,
                     "owner": "CoopA"} for b, q, m in outs],
        "declaredLossDmKg": loss,
    }


def transform(tid, inputs, outs, loss, ts, label):
    ev = RecordTransformation(
        tid, "CoopA", ts, tuple(inputs),
        tuple(OutputSpec(b, "finger millet", "Koraput", q, m, "CoopA")
              for b, q, m in outs),
        loss,
    )
    payload = transform_payload(tid, inputs, outs, loss, ts)
    return submit(ev, "RecordTransformation", payload, label)


def quality_payload(event_id, bid, prev, new_moist, ts):
    return {"eventId": event_id, "batchId": bid,
            "previousMoisturePct": prev, "newMoisturePct": new_moist,
            "changePp": round(new_moist - prev, 6), "timestamp": ts,
            "eventType": "MOISTURE_MEASUREMENT"}


def record_quality(bid, new_moist, ts, label, event_no):
    """Oracle first, then Fabric. The previous value is read from the oracle's own state,
    before the event is applied."""
    prev = oracle.batches[bid].moisture_pct
    event_id = f"Q-{RUN}-{event_no}"
    payload = quality_payload(event_id, bid, prev, new_moist, ts)
    return submit(QualityEvent(bid, new_moist, "QA-1", ts), "RecordQualityEvent", payload, label)


def bypass(fn, payload, label):
    """Send an event straight to Fabric, skipping the oracle."""
    print(f"\n== {label}")
    code, text = fabric("invoke", fn, payload)
    commits = COMMIT_RE.findall(text)
    if code == 0 and commits and commits[0][1] == "VALID":
        print(f"    chaincode ACCEPTED (txid {commits[0][0]}, status {commits[0][1]})")
    else:
        msg = re.search(r"message:\"(.*?)\"", text)
        detail = msg.group(1) if msg else text.strip()[-300:]
        print(f"    chaincode REJECTED: {detail}")


def quality_history(bid, label):
    print(f"\n== {label}")
    code, text = fabric("query", "GetQualityHistory", {"batchId": bid})
    print(text.strip())


def history(bid, label):
    print(f"\n== {label}")
    code, text = fabric("query", "GetBatchHistory", {"batchId": bid})
    print(text.strip())


raw_a, raw_b = f"B-{RUN}-RAW-A", f"B-{RUN}-RAW-B"
mix = f"B-{RUN}-MIX"
over = f"B-{RUN}-OVER"
ghost = f"B-{RUN}-GHOST"
print(f"Run label: {RUN}")

register(raw_a, 800.0, 12.0, TS + "08:00:00", "1. Valid registration: raw batch A (800 kg, 12% moisture)")
register(raw_b, 500.0, 10.0, TS + "08:05:00", "2. Valid registration: raw batch B (500 kg, 10% moisture)")

# DM in: 800*0.88 + 500*0.90 = 1154.0 kg. DM out: 1100*0.90 = 990.0 kg. Loss 164.0 kg closes the balance.
transform("T-" + RUN + "-MERGE", [raw_a, raw_b], [(mix, 1100.0, 10.0)], 164.0, TS + "09:00:00",
          "3. Valid merge: A + B -> mix (1100 kg, 10%) with declared loss 164.0 kg DM")

transform("T-" + RUN + "-OVERSIZE", [mix], [(over, 1500.0, 10.0)], 0.0, TS + "10:00:00",
          "4. Invalid quantity: mix (DM 990 kg) -> output DM 1350 kg")

transform("T-" + RUN + "-GHOST", [ghost], [(f"B-{RUN}-X", 100.0, 10.0)], 0.0, TS + "10:00:00",
          "5. Invalid parent: input batch does not exist")

record_quality(mix, 60.0, TS + "11:00:00", "6a. Invalid quality event: mix moisture 10% -> 60%", 1)
record_quality(mix, 11.0, TS + "11:30:00", "6b. Valid quality event: mix moisture 10% -> 11%", 2)

print("\n### Bypass: invalid events sent straight to Fabric (oracle skipped)")
bypass("RecordTransformation", transform_payload("T-" + RUN + "-BYPASS1", [mix], [(over, 1500.0, 10.0)], 0.0, TS + "12:10:00"),
       "7a. Bypass: oversize transformation")
bypass("RecordTransformation", transform_payload("T-" + RUN + "-BYPASS2", [ghost], [(f"B-{RUN}-Y", 100.0, 10.0)], 0.0, TS + "10:30:00"),
       "7b. Bypass: unknown parent")

bypass("RecordQualityEvent", quality_payload("Q-" + RUN + "-3", mix, 11.0, 60.0, TS + "12:00:00"),
       "7c. Bypass: mix moisture 11% -> 60% sent straight to Fabric")

history(raw_a, "8a. Complete history: raw batch A")
history(mix, "8b. Complete history: mix batch")
quality_history(mix, "8c. Committed quality-event history: mix batch")
