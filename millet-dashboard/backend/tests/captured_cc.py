"""Replays the user's live captures through the real FabricClient code path.

Only `subprocess.run` is replaced. Command construction, output parsing, NotFound/Unavailable
mapping and recovery logic all run unchanged. Any invoke is a hard failure, so these tests can
never submit a transaction."""
import json
import subprocess
from pathlib import Path

LIVE = Path(__file__).resolve().parent / "fixtures" / "live"
SYNTH_NOTFOUND = 'Error: endorsement failure during query. response: status:500 message:"batch {bid} does not exist"'


def completed(stdout="", stderr="", code=0):
    return subprocess.CompletedProcess(args=[], returncode=code, stdout=stdout, stderr=stderr)


class CapturedCC:
    def __init__(self):
        self.manifest = json.loads((LIVE / "manifest.json").read_text())["captures"]
        self.invokes = []
        self.synthesized_notfound = []     # IDs answered by the source-derived missing-batch template
        self.connection_down = False

    def __call__(self, cmd, capture_output=True, text=True, timeout=None):
        mode, fn, payload = cmd[2], cmd[3], json.loads(cmd[4])
        if mode == "invoke":
            self.invokes.append((fn, payload))
            raise AssertionError("a Fabric invoke was attempted; these tests must never submit")
        if self.connection_down:
            return completed(stderr="Error: could not connect to peer localhost:7051", code=1)
        bid = payload.get("batchId")
        for cap in self.manifest:
            if cap["fn"] == fn and cap["batchId"] == bid:
                body = (LIVE / cap["file"]).read_text(encoding="utf-8").strip()
                if cap["stream"] == "stdout":
                    return completed(stdout=body, code=cap["exit"])
                return completed(stderr=body, code=cap["exit"])
        if fn == "ReadBatch":
            # Only the missing-batch template is reused, for IDs with no capture (for example the
            # health probe). It is the captured error with the ID substituted.
            self.synthesized_notfound.append(bid)
            return completed(stderr=SYNTH_NOTFOUND.format(bid=bid), code=1)
        raise AssertionError(f"no captured response for {fn} {bid}")
