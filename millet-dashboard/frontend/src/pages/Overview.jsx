
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Search, Sprout, FlaskConical, MapPin } from "lucide-react";

import { api } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { ErrorState, LoadingState } from "../components/States.jsx";
import { useAsync } from "../hooks/useAsync.js";
import { fmtKg, fmtPct, kindLabel, UNAVAILABLE } from "../lib/format.js";

const statStyles = [
  { bg: "bg-[#E8F0E7]", label: "text-[#617A60]", value: "text-[#405C43]" },
  { bg: "bg-[#F8EEDC]", label: "text-[#967B42]", value: "text-[#765F30]" },
  { bg: "bg-[#E9EDF6]", label: "text-[#697D9E]", value: "text-[#485D80]" },
  { bg: "bg-[#F4E8ED]", label: "text-[#956D7D]", value: "text-[#765363]" },
];

export default function Overview() {
  const { data: overview, loading, error, reload } =
    useAsync(() => api.overview(), "overview");

  const { data: summaries, error: batchError, reload: reloadBatches } =
    useAsync(() => api.batchSummaries(), "summaries");

  const [search, setSearch] = useState("");

  const batches = summaries?.batches || [];

  const filteredBatches = useMemo(() => {
    const query = search.trim().toLowerCase();

    if (!query) return batches;

    return batches.filter((batch) =>
      [
        batch.batchId,
        batch.crop,
        batch.origin,
        batch.owner,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(query)
    );
  }, [batches, search]);

  const totalQuantity =
    (overview?.quantityKg?.raw || 0) +
    (overview?.quantityKg?.processed || 0);

  const stats = [
    {
      label: "Total batches",
      value: overview?.indexedBatches ?? "—",
      hint: "Registered batches",
    },
    {
      label: "Raw grain",
      value: overview?.raw ?? "—",
      hint: "Original grain batches",
    },
    {
      label: "Processed",
      value: overview?.processed ?? "—",
      hint: "Processed batch records",
    },
    {
      label: "Total quantity",
      value: overview ? fmtKg(totalQuantity) : "—",
      hint: "Recorded batch quantity",
    },
  ];

  return (
    <Layout
      title="Home"
      subtitle="Explore millet batches and their details."
    >
      {loading && <LoadingState />}

      {error && <ErrorState error={error} onRetry={reload} />}

      {overview && (
        <>
          {/* Summary cards */}
          <section className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            {stats.map((stat, index) => (
              <div
                key={stat.label}
                className={`rounded-2xl p-5 ${statStyles[index].bg}`}
              >
                <p className={`text-xs font-semibold uppercase tracking-wide ${statStyles[index].label}`}>
                  {stat.label}
                </p>

                <p className={`mt-3 text-2xl font-semibold ${statStyles[index].value}`}>
                  {stat.value}
                </p>

                <p className={`mt-1 text-xs ${statStyles[index].label}`}>
                  {stat.hint}
                </p>
              </div>
            ))}
          </section>

          {/* Batch list */}
          <section className="overflow-hidden rounded-2xl border border-line bg-surface">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
              <div>
                <h2 className="font-semibold text-ink">
                  Explore batches
                </h2>
                <p className="mt-1 text-xs text-muted">
                  Select a batch to view its details.
                </p>
              </div>

              <Link
                to="/batches"
                className="flex items-center gap-2 text-sm font-medium text-sage-dark hover:underline"
              >
                View all <ArrowRight size={15} />
              </Link>
            </div>

            <div className="border-b border-line p-4">
              <div className="flex items-center gap-2 rounded-xl border border-line bg-canvas px-3">
                <Search size={17} className="text-muted" />
                <input
                  type="search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search by batch ID, crop, location or farmer..."
                  className="w-full bg-transparent py-3 text-sm text-ink outline-none placeholder:text-muted"
                />
              </div>
            </div>

            {batchError && (
              <div className="p-5">
                <ErrorState error={batchError} onRetry={reloadBatches} />
              </div>
            )}

            <div className="divide-y divide-line">
              {filteredBatches.length === 0 ? (
                <div className="p-8 text-center text-sm text-muted">
                  {batches.length === 0
                    ? "No batches are currently available."
                    : "No batches match your search."}
                </div>
              ) : (
                filteredBatches.map((batch) => (
                  <Link
                    key={batch.batchId}
                    to={`/batches/${encodeURIComponent(batch.batchId)}`}
                    className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 transition-colors hover:bg-[#F1F4EE]"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#E8F0E7]">
                        <Sprout size={21} className="text-[#617A60]" />
                      </div>

                      <div className="min-w-0">
                        <p className="font-semibold text-ink">
                          {batch.batchId}
                        </p>

                        <p className="mt-1 text-sm text-muted">
                          {batch.crop || UNAVAILABLE}
                        </p>

                        <p className="mt-1 flex items-center gap-1 text-xs text-muted">
                          <MapPin size={12} />
                          {batch.origin || UNAVAILABLE}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-5">
                      <div className="text-right">
                        <p className="font-semibold text-ink">
                          {fmtKg(batch.quantityKg)}
                        </p>

                        <p className="mt-1 text-xs text-muted">
                          Moisture: {fmtPct(batch.moisturePct)}
                        </p>
                      </div>

                      <span
                        className={`rounded-full px-3 py-1 text-xs font-medium ${
                          batch.kind === "processed"
                            ? "bg-[#F8EEDC] text-[#896D36]"
                            : "bg-[#E8F0E7] text-[#526F57]"
                        }`}
                      >
                        {kindLabel(batch.kind)}
                      </span>

                      <ArrowRight size={17} className="text-muted" />
                    </div>
                  </Link>
                ))
              )}
            </div>
          </section>

          {/* Demo mode */}
          <Link
            to="/demo"
            className="group flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#E8D9B9] bg-[#F8F1E5] p-5 transition-all hover:bg-[#F3E9D7]"
          >
            <div className="flex items-center gap-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#EDE0C9]">
                <FlaskConical size={23} className="text-[#8C7145]" />
              </div>

              <div>
                <h2 className="font-semibold text-[#665333]">
                  Explore interactive demo
                </h2>
                <p className="mt-1 text-sm text-[#8A7656]">
                  Explore sample millet batches and their traceability journeys.
                </p>
              </div>
            </div>

            <span className="flex items-center gap-2 text-sm font-semibold text-[#80683D]">
              Open demo
              <ArrowRight
                size={17}
                className="transition-transform group-hover:translate-x-1"
              />
            </span>
          </Link>
        </>
      )}
    </Layout>
  );
}
