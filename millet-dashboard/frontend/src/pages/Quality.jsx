import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { Badge, Card, DataTable } from "../components/ui.jsx";
import { EmptyState, ErrorState, LoadingState } from "../components/States.jsx";
import { useAsync } from "../hooks/useAsync.js";
import { useBatchDetails } from "../hooks/useBatchDetails.js";
import { fmtLedgerTime, UNAVAILABLE } from "../lib/format.js";

export default function Quality() {
  const summaries = useAsync(() => api.batchSummaries(), "summaries");
  const ids = (summaries.data?.batches || []).map((b) => b.batchId);
  const details = useBatchDetails(ids);

  const perBatch = ids.map((id) => ({ id, entry: details.data?.[id] })).filter((x) => x.entry);
  const allEvents = perBatch.flatMap(({ id, entry }) =>
    (entry.data?.qualityEvents || []).map((e) => ({ ...e, batchId: id }))
  );
  const chartBatch = perBatch.find((x) => x.entry.data?.qualityEvents?.length > 0);
  const chartData = (chartBatch?.entry.data.qualityEvents || []).map((e) => ({
    time: fmtLedgerTime(e.timestamp),
    moisture: e.newMoisturePct,
  }));

  return (
    <Layout title="Quality monitoring" subtitle="Quality events recorded on the ledger for indexed batches.">
      {summaries.loading && <LoadingState />}
      {summaries.error && <ErrorState error={summaries.error} onRetry={summaries.reload} />}
      {summaries.data && ids.length === 0 && (
        <EmptyState title="No indexed batches, so no quality events can be shown." />
      )}
      {details.loading && ids.length > 0 && <LoadingState label="Reading quality history for each batch…" />}
      {details.error && <ErrorState error={details.error} onRetry={details.reload} />}

      {ids.length > 0 && !details.loading && (
        <>
          <Card title="Moisture readings" subtitle={chartBatch ? `Recorded moisture after each event, batch ${chartBatch.id}` : "No moisture readings on the ledger yet."}>
            {chartData.length === 0 ? (
              <EmptyState title="No moisture readings to plot.">
                The chart appears when RecordQualityEvent has been used for an indexed batch. It is not filled with sample values.
              </EmptyState>
            ) : (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#e2e1da" />
                    <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#6a6e66" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#6a6e66" }} unit="%" width={48} />
                    <Tooltip />
                    <Line type="monotone" dataKey="moisture" name="Moisture" stroke="#a9863a" strokeWidth={2} dot={{ r: 3 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title="Events" subtitle="Each row is one quality event read from the ledger.">
            {allEvents.length === 0 ? (
              <EmptyState title="No quality events on the ledger for the indexed batches.">
                This is a result from the ledger, not a sign that quality monitoring is working.
              </EmptyState>
            ) : (
              <DataTable
                columns={[
                  { key: "batchId", label: "Batch" },
                  { key: "timestamp", label: "Time", render: (e) => fmtLedgerTime(e.timestamp) },
                  { key: "eventType", label: "Type", render: (e) => e.eventType ?? UNAVAILABLE },
                  { key: "moisture", label: "Moisture (prev → new)", render: (e) => `${e.previousMoisturePct ?? UNAVAILABLE} → ${e.newMoisturePct ?? UNAVAILABLE}` },
                  { key: "changePp", label: "Change (pp)", render: (e) => e.changePp ?? UNAVAILABLE },
                  { key: "verificationStatus", label: "Verification", render: (e) => <Badge tone="neutral">{e.verificationStatus ?? UNAVAILABLE}</Badge> },
                ]}
                rows={allEvents}
                rowKey={(e) => e.eventId}
                empty="No events."
              />
            )}
          </Card>
        </>
      )}
    </Layout>
  );
}
