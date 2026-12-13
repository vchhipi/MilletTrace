import { Lock, ShieldAlert, ShieldCheck } from "lucide-react";
import { useHealth } from "./HealthProvider.jsx";
import { Badge } from "./ui.jsx";
import { recoveryLabel } from "../lib/format.js";

// Shows the recovery state on every page. PARTIAL is never presented as a complete ledger.
export function RecoveryBanner() {
  const { data, error, loading } = useHealth();
  if (loading) return <div className="text-xs text-muted">Checking backend…</div>;
  if (error) {
    return (
      <div role="alert" className="flex items-center gap-2 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-xs text-danger">
        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
        Backend unreachable. Data pages cannot load.
      </div>
    );
  }
  const r = data.recovery || {};
  const partial = r.status === "PARTIAL" || r.status === "UNVERIFIED";
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      <Badge tone={partial ? "mustard" : r.status === "FAILED" ? "danger" : "sage"} title="Recovery state reported by the backend">
        {recoveryLabel(r.status)}
      </Badge>
      <Badge tone={data.backendReady ? "sage" : "danger"}>{data.backendReady ? "Backend ready" : "Backend not ready"}</Badge>
      <Badge tone={data.fabricReachable ? "sage" : "danger"}>{data.fabricReachable ? "Fabric reachable" : "Fabric unreachable"}</Badge>
      <Badge tone="neutral" title="Writes are refused unless ALLOW_PARTIAL_WRITES=true">
        <span className="inline-flex items-center gap-1">
          {data.writesEnabled ? <ShieldCheck className="h-3 w-3" aria-hidden="true" /> : <Lock className="h-3 w-3" aria-hidden="true" />}
          {data.writesEnabled ? "Writes enabled" : "Writes disabled"}
        </span>
      </Badge>
      {partial && (
        <span className="text-muted">Only batches recovered by this backend are shown. The ledger cannot be listed.</span>
      )}
    </div>
  );
}
