
import { Link, useParams, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { LineageGraph } from "../components/LineageGraph.jsx";
import { useAsync } from "../hooks/useAsync.js";
import { fmtKg, fmtLedgerTime, fmtPct, UNAVAILABLE } from "../lib/format.js";
import { EmptyState, ErrorState, LoadingState } from "../components/States.jsx";

function Detail({ label, value }) {
  return (
    <div className="border-b border-[#e9e7df] py-3">
      <dt className="text-xs uppercase tracking-wider text-[#85877d]">
        {label}
      </dt>
      <dd className="mt-1 text-sm font-medium text-[#303b32]">
        {value ?? UNAVAILABLE}
      </dd>
    </div>
  );
}

function SectionTitle({ number, title, subtitle }) {
  return (
    <div className="mb-5 flex items-start gap-3">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#e8eee5] text-xs font-semibold text-[#526c56]">
        {number}
      </span>
      <div>
        <h2 className="text-lg font-semibold text-[#303b32]">{title}</h2>
        {subtitle && (
          <p className="mt-1 text-sm text-[#85877d]">{subtitle}</p>
        )}
      </div>
    </div>
  );
}

export default function BatchDetail() {
  const { batchId = "" } = useParams();
  const navigate = useNavigate();

  const detail = useAsync(() => api.batchDetail(batchId), batchId);
  const lineage = useAsync(() => api.lineage(batchId), batchId);

  const d = detail.data;
  const rec = d?.ledger;

  const notFound =
    detail.error instanceof ApiError && detail.error.status === 404;

  return (
    <Layout
      title="Batch details"
      subtitle="Explore the origin and recorded details of a millet batch."
    >
      <Link
        to="/batches"
        className="inline-flex items-center gap-2 text-sm text-[#607963] hover:text-[#354f3a]"
      >
        ← Back to batches
      </Link>

      {detail.loading && <LoadingState />}

      {notFound && (
        <EmptyState title="Batch not found">
          This batch is not currently available.
        </EmptyState>
      )}

      {detail.error && !notFound && (
        <ErrorState error={detail.error} onRetry={detail.reload} />
      )}

      {d && (
        <>
          {/* Batch introduction */}
          <section className="overflow-hidden rounded-2xl border border-[#e8e5dc] bg-[#f4f1e8]">
            <div className="grid gap-6 p-6 md:grid-cols-[1fr_auto] md:items-center md:p-9">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#71836d]">
                  Millet batch profile
                </p>

                <h1 className="mt-3 text-3xl font-semibold tracking-tight text-[#303b32] md:text-4xl">
                  {rec?.crop || "Millet"}
                </h1>

                <p className="mt-2 text-sm text-[#77796f]">
                  {rec?.origin || "Origin unavailable"}
                  {rec?.owner ? ` · ${rec.owner}` : ""}
                </p>

                <div className="mt-5 inline-flex rounded-full bg-white/80 px-4 py-2 text-xs font-medium text-[#526c56]">
                  {rec?.parentIds?.length ? "Processed batch" : "Raw grain batch"}
                </div>
              </div>

              <div className="rounded-xl border border-white/80 bg-white/80 p-5 md:min-w-48">
                <p className="text-xs text-[#85877d]">Recorded quantity</p>
                <p className="mt-2 text-3xl font-semibold text-[#303b32]">
                  {fmtKg(rec?.quantityKg)}
                </p>
                <p className="mt-1 text-xs text-[#85877d]">Batch ID: {batchId}</p>
              </div>
            </div>
          </section>

          {/* Important batch information */}
          {rec && (
            <section className="rounded-2xl border border-[#e8e5dc] bg-white p-5 md:p-7">
              <SectionTitle
                number="01"
                title="Batch information"
                subtitle="The essential details recorded for this batch."
              />

              <dl className="grid gap-x-10 md:grid-cols-2">
                <Detail label="Batch ID" value={rec.batchId} />
                <Detail label="Crop variety" value={rec.crop} />
                <Detail label="Origin" value={rec.origin} />
                <Detail label="Quantity" value={fmtKg(rec.quantityKg)} />
                <Detail label="Moisture content" value={fmtPct(rec.moisturePct)} />
                <Detail label="Farmer / Group" value={rec.owner} />
                <Detail label="Registration date" value={fmtLedgerTime(rec.createdAt)} />
                <Detail
                  label="Current status"
                  value={rec.consumed === true ? "Consumed in processing" : "Active"}
                />
              </dl>
            </section>
          )}

          {/* Traceability journey */}
          <section className="rounded-2xl border border-[#e8e5dc] bg-white p-5 md:p-7">
            <SectionTitle
              number="02"
              title="Traceability journey"
              subtitle="Follow the recorded origin and connections of this batch."
            />

            {lineage.loading && <LoadingState />}

            {lineage.error && (
              <ErrorState error={lineage.error} onRetry={lineage.reload} />
            )}

            {lineage.data && (
              <div className="mt-4">
                <LineageGraph
                  lineage={lineage.data}
                  selectedId={batchId}
                  onSelect={(id) =>
                    navigate(`/batches/${encodeURIComponent(id)}`)
                  }
                />
              </div>
            )}

            {!lineage.loading && !lineage.error && !lineage.data && (
              <p className="rounded-xl bg-[#f6f5f0] p-4 text-sm text-[#77796f]">
                Traceability information is not available for this batch.
              </p>
            )}
          </section>

          {/* Quality information */}
          <section className="rounded-2xl border border-[#e8e5dc] bg-white p-5 md:p-7">
            <SectionTitle
              number="03"
              title="Quality information"
              subtitle="Quality checks recorded for this batch."
            />

            {d.qualityEvents?.length ? (
              <div className="space-y-3">
                {d.qualityEvents.map((event) => (
                  <div
                    key={event.eventId}
                    className="rounded-xl bg-[#f5f6f0] p-4"
                  >
                    <div className="flex flex-wrap justify-between gap-2">
                      <p className="font-medium text-[#303b32]">
                        {event.eventType || "Quality check"}
                      </p>
                      <span className="text-xs text-[#85877d]">
                        {fmtLedgerTime(event.timestamp)}
                      </span>
                    </div>

                    <p className="mt-2 text-sm text-[#687267]">
                      Moisture: {event.previousMoisturePct ?? UNAVAILABLE}
                      {" → "}
                      {event.newMoisturePct ?? UNAVAILABLE}
                    </p>

                    <p className="mt-1 text-xs text-[#687267]">
                      Verification: {event.verificationStatus ?? UNAVAILABLE}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-xl bg-[#f6f5f0] p-5">
                <p className="text-sm font-medium text-[#526c56]">
                  No quality checks recorded yet.
                </p>
                <p className="mt-1 text-xs text-[#85877d]">
                  Quality information will appear here when events are recorded.
                </p>
              </div>
            )}
          </section>
        </>
      )}
    </Layout>
  );
}
