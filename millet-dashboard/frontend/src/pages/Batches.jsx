import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { Badge, DataTable } from "../components/ui.jsx";
import { EmptyState, ErrorState, LoadingState } from "../components/States.jsx";
import { useAsync } from "../hooks/useAsync.js";
import {
  fmtLedgerTime,
  fmtKg,
  fmtPct,
  kindLabel,
  statusLabel,
  UNAVAILABLE,
} from "../lib/format.js";

const inputClass =
  "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted/70 focus:border-sage focus:outline-none";

function localTimestamp() {
  const now = new Date();
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 16);
}

const initialForm = () => ({
  batchId: "",
  crop: "finger millet",
  origin: "",
  quantityKg: "",
  moisturePct: "",
  owner: "",
  timestamp: localTimestamp(),
});

export default function Batches() {
  const navigate = useNavigate();
  const { data, error, loading, reload } = useAsync(
    () => api.batchSummaries(),
    "summaries"
  );

  const [q, setQ] = useState("");
  const [kind, setKind] = useState("all");
  const [status, setStatus] = useState("all");

  const [form, setForm] = useState(initialForm);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [submission, setSubmission] = useState(null);

  const rows = data?.batches || [];

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return rows.filter((b) => {
      if (needle) {
        const hay = [b.batchId, b.owner, b.crop, b.origin]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(needle)) return false;
      }
      if (kind !== "all" && b.kind !== kind) return false;
      if (status !== "all" && b.status !== status) return false;
      return true;
    });
  }, [rows, q, kind, status]);

  function updateField(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function handleRegister(event) {
    event.preventDefault();
    setSubmitError("");
    setSubmission(null);

    const quantity = Number(form.quantityKg);
    const moisture = Number(form.moisturePct);

    if (!form.batchId.trim() || !form.crop.trim() || !form.origin.trim() || !form.owner.trim()) {
      setSubmitError("Please complete all required fields.");
      return;
    }
    if (!Number.isFinite(quantity) || quantity <= 0) {
      setSubmitError("Quantity must be greater than 0 kg.");
      return;
    }
    if (!Number.isFinite(moisture) || moisture < 0 || moisture >= 100) {
      setSubmitError("Moisture must be at least 0 and less than 100 percent.");
      return;
    }
    if (!form.timestamp || Number.isNaN(Date.parse(form.timestamp))) {
      setSubmitError("Please enter a valid registration date and time.");
      return;
    }

    const payload = {
      batchId: form.batchId.trim(),
      crop: form.crop.trim(),
      origin: form.origin.trim(),
      quantityKg: quantity,
      moisturePct: moisture,
      owner: form.owner.trim(),
      timestamp: form.timestamp,
    };

    setSubmitting(true);
    try {
      const response = await api.registerBatch(payload);
      setSubmission(response);

      if (response.status === "COMMITTED") {
        setForm(initialForm());
        await reload();
      } else {
        setSubmitError(
          "The backend did not confirm a committed transaction. Check the attempt before retrying."
        );
      }
    } catch (err) {
      setSubmitError(err.message || "Batch registration failed.");
      if (err.body?.attemptId || err.body?.status) {
        setSubmission(err.body);
      }
    } finally {
      setSubmitting(false);
    }
  }

  const columns = [
    {
      key: "batchId",
      label: "Batch ID",
      render: (b) => (
        <Link
          to={`/batches/${encodeURIComponent(b.batchId)}`}
          className="font-medium text-sage-dark hover:underline"
          onClick={(e) => e.stopPropagation()}
        >
          {b.batchId}
        </Link>
      ),
    },
    { key: "crop", label: "Crop", render: (b) => b.crop ?? UNAVAILABLE },
    { key: "origin", label: "Origin", render: (b) => b.origin ?? UNAVAILABLE },
    { key: "quantityKg", label: "Quantity", render: (b) => fmtKg(b.quantityKg) },
    { key: "moisturePct", label: "Moisture", render: (b) => fmtPct(b.moisturePct) },
    { key: "owner", label: "Owner", render: (b) => b.owner ?? UNAVAILABLE },
    {
      key: "parentIds",
      label: "Parents",
      render: (b) =>
        b.parentIds
          ? b.parentIds.length
            ? b.parentIds.join(", ")
            : "None (raw)"
          : UNAVAILABLE,
    },
    {
      key: "createdAt",
      label: "Created (ledger)",
      render: (b) => fmtLedgerTime(b.createdAt),
    },
    {
      key: "status",
      label: "Status",
      render: (b) =>
        b.ledgerError ? (
          <Badge tone="danger" title={b.ledgerError}>
            {b.ledgerError === "not_on_ledger" ? "Not on ledger" : "Unavailable"}
          </Badge>
        ) : (
          <span className="inline-flex gap-1.5">
            <Badge tone={b.kind === "processed" ? "mustard" : "sage"}>
              {kindLabel(b.kind)}
            </Badge>
            <Badge tone="neutral">{statusLabel(b.status)}</Badge>
          </span>
        ),
    },
  ];

  return (
    <Layout
      title="Batches"
      subtitle="Register and explore millet batches recorded on the ledger."
    >
      <section className="mb-8 rounded-2xl border border-line bg-surface p-5 shadow-sm">
        <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-sage-dark">
              Batch registration
            </p>
            <h2 className="mt-1 text-xl font-semibold text-ink">
              Register a new batch
            </h2>
            <p className="mt-1 text-sm text-muted">
              Submit a raw millet batch for Oracle validation and Fabric recording.
            </p>
          </div>
          <Badge tone="mustard">Demo / sample data</Badge>
        </div>

        <div className="mb-5 rounded-lg border border-line bg-background px-4 py-3 text-sm text-muted">
          Use sample values only. The system validates the submitted fields, but
          does not independently verify the real-world origin, owner or measurements.
        </div>

        <form onSubmit={handleRegister} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Batch ID *</span>
              <input
                className={inputClass}
                name="batchId"
                value={form.batchId}
                onChange={updateField}
                placeholder="e.g. B-DEMO-001"
                required
              />
            </label>

            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Crop *</span>
              <select
                className={inputClass}
                name="crop"
                value={form.crop}
                onChange={updateField}
                required
              >
                <option value="finger millet">Finger millet (Ragi)</option>
                <option value="pearl millet">Pearl millet (Bajra)</option>
                <option value="sorghum">Sorghum (Jowar)</option>
                <option value="small millets">Small millets</option>
              </select>
            </label>

            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Origin *</span>
              <input
                className={inputClass}
                name="origin"
                value={form.origin}
                onChange={updateField}
                placeholder="e.g. Koraput"
                required
              />
            </label>

            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Quantity (kg) *</span>
              <input
                className={inputClass}
                type="number"
                name="quantityKg"
                value={form.quantityKg}
                onChange={updateField}
                min="0.01"
                step="any"
                placeholder="e.g. 500"
                required
              />
            </label>

            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Moisture (%) *</span>
              <input
                className={inputClass}
                type="number"
                name="moisturePct"
                value={form.moisturePct}
                onChange={updateField}
                min="0"
                max="99.99"
                step="any"
                placeholder="e.g. 12"
                required
              />
            </label>

            <label className="flex flex-col gap-1.5 text-sm">
              <span className="font-medium text-ink">Owner *</span>
              <input
                className={inputClass}
                name="owner"
                value={form.owner}
                onChange={updateField}
                placeholder="e.g. CoopA"
                required
              />
            </label>

            <label className="flex flex-col gap-1.5 text-sm sm:col-span-2 lg:col-span-1">
              <span className="font-medium text-ink">Registration date & time *</span>
              <input
                className={inputClass}
                type="datetime-local"
                name="timestamp"
                value={form.timestamp}
                onChange={updateField}
                required
              />
            </label>
          </div>

          {submitError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
              {submitError}
            </div>
          )}

          {submission && (
            <div
              className={`rounded-lg border px-4 py-3 text-sm ${
                submission.status === "COMMITTED"
                  ? "border-green-200 bg-green-50 text-green-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              <p className="font-semibold">
                {submission.status === "COMMITTED"
                  ? "Fabric transaction committed"
                  : `Transaction status: ${submission.status || "Not confirmed"}`}
              </p>
              {submission.message && <p className="mt-1">{submission.message}</p>}
              {submission.txid && (
                <p className="mt-2 break-all">
                  <span className="font-medium">Transaction ID: </span>
                  {submission.txid}
                </p>
              )}
              {submission.attemptId && (
                <p className="mt-1 break-all">
                  <span className="font-medium">Attempt ID: </span>
                  {submission.attemptId}
                </p>
              )}
              {submission.status !== "COMMITTED" && (
                <p className="mt-2">
                  Do not retry with a new ID until this attempt has been checked.
                </p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-sage-dark px-5 py-2.5 text-sm font-semibold text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? "Submitting..." : "Register batch"}
            </button>
            <span className="text-xs text-muted">
              Registration is enabled; other ledger writes remain disabled.
            </span>
          </div>
        </form>
      </section>

      {loading && <LoadingState />}
      {error && <ErrorState error={error} onRetry={reload} />}

      {data && (
        <>
          <div className="mb-4 flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-xs text-muted">
              Search
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Batch ID, owner, crop or origin"
                className="w-64 rounded-md border border-line bg-surface px-3 py-1.5 text-sm text-ink placeholder:text-muted/70 focus:border-sage focus:outline-none"
              />
            </label>

            <label className="flex flex-col gap-1 text-xs text-muted">
              Type
              <select
                value={kind}
                onChange={(e) => setKind(e.target.value)}
                className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-sm text-ink"
              >
                <option value="all">All</option>
                <option value="raw">Raw</option>
                <option value="processed">Processed</option>
              </select>
            </label>

            <label className="flex flex-col gap-1 text-xs text-muted">
              Status
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="rounded-md border border-line bg-surface px-2.5 py-1.5 text-sm text-ink"
              >
                <option value="all">All</option>
                <option value="active">Active</option>
                <option value="consumed">Consumed</option>
              </select>
            </label>

            <p className="ml-auto text-xs text-muted">
              Showing {filtered.length} of {rows.length} indexed batch(es)
            </p>
          </div>

          {rows.length === 0 ? (
            <EmptyState title="No batches are indexed by this backend.">
              The ledger may hold batches this backend has not recovered. Add
              their IDs to the recovery seed file to show them here.
            </EmptyState>
          ) : (
            <DataTable
              columns={columns}
              rows={filtered}
              rowKey={(b) => b.batchId}
              onRowClick={(b) =>
                navigate(`/batches/${encodeURIComponent(b.batchId)}`)
              }
              empty="No batch matches these filters."
            />
          )}
        </>
      )}
    </Layout>
  );
}
