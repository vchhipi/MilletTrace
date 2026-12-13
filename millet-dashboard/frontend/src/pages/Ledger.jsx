import { api } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { Badge, Card, DataTable, StatCard } from "../components/ui.jsx";
import { EmptyState, ErrorState, LoadingState } from "../components/States.jsx";
import { useAsync } from "../hooks/useAsync.js";
import { useBatchDetails } from "../hooks/useBatchDetails.js";
import { fmtLedgerTime, shortId, UNAVAILABLE } from "../lib/format.js";

const TONE = { COMMITTED: "sage", PENDING: "mustard", UNCERTAIN: "mustard", REJECTED: "danger", FAILED: "danger" };

export default function Ledger() {
  const attempts = useAsync(() => api.attempts(), "attempts");
  const summaries = useAsync(() => api.batchSummaries(), "summaries");
  const ids = (summaries.data?.batches || []).map((b) => b.batchId);
  const details = useBatchDetails(ids);

  const rows = attempts.data?.attempts || [];
  const counts = attempts.data?.counts || {};
  const txRows = ids.flatMap((id) =>
    (details.data?.[id]?.data?.ledgerHistory || []).map((h) => ({ batchId: id, ...h }))
  );

  return (
    <Layout title="Ledger" subtitle="Backend submission record and transaction IDs read from the ledger.">
      <Card title="Backend submission record" subtitle="Rejected requests and failed writes are kept here. Nothing here is a committed ledger transaction unless its status says COMMITTED.">
        {attempts.loading && <LoadingState />}
        {attempts.error && <ErrorState error={attempts.error} onRetry={attempts.reload} />}
        {attempts.data && (
          <>
            <div className="mb-4 grid gap-4 sm:grid-cols-3">
              <StatCard label="Committed" value={counts.COMMITTED ?? 0} tone="sage" hint="Backend status COMMITTED" />
              <StatCard label="Unresolved" value={(counts.UNCERTAIN ?? 0) + (counts.PENDING ?? 0)} tone="mustard" hint="Timed out or still pending. Reconcile before relying on them." />
              <StatCard label="Rejected or failed" value={(counts.REJECTED ?? 0) + (counts.FAILED ?? 0)} tone="danger" hint="Not written to the ledger" />
            </div>
            {rows.length === 0 ? (
              <EmptyState title="No submission attempts recorded.">
                Attempts are created only by write requests, and writes are disabled by default. Recovered batches do not create attempts.
              </EmptyState>
            ) : (
              <DataTable
                columns={[
                  { key: "created_at", label: "Created", render: (r) => fmtLedgerTime(r.created_at) },
                  { key: "kind", label: "Kind" },
                  { key: "subject", label: "Subject" },
                  { key: "status", label: "Status", render: (r) => <Badge tone={TONE[r.status] || "neutral"}>{r.status}</Badge> },
                  { key: "txid", label: "Transaction ID", render: (r) => (r.txid ? <span title={r.txid} className="font-mono text-xs">{shortId(r.txid, 16)}</span> : UNAVAILABLE) },
                  { key: "message", label: "Message", render: (r) => r.message || UNAVAILABLE },
                ]}
                rows={rows}
                rowKey={(r) => r.attempt_id}
                empty="No attempts."
              />
            )}
          </>
        )}
      </Card>

      <Card title="Ledger transaction IDs" subtitle="From GetBatchHistory. These show that a version was written. They do not show the submitting operation.">
        {details.loading && <LoadingState label="Reading history for each indexed batch…" />}
        {details.error && <ErrorState error={details.error} onRetry={details.reload} />}
        {details.data && (txRows.length === 0 ? (
          <EmptyState title="No transaction history returned." />
        ) : (
          <DataTable
            columns={[
              { key: "batchId", label: "Batch" },
              { key: "txId", label: "Transaction ID", render: (h) => <span title={h.txId} className="font-mono text-xs">{shortId(h.txId, 22)}</span> },
              { key: "lastEventAt", label: "Last event (ledger)", render: (h) => fmtLedgerTime(h.state?.lastEventAt) },
              { key: "isDelete", label: "Delete flag", render: (h) => (h.isDelete ? "Yes" : "No") },
            ]}
            rows={txRows}
            rowKey={(h) => `${h.batchId}-${h.txId}`}
            empty="No transactions."
          />
        ))}
      </Card>
    </Layout>
  );
}
