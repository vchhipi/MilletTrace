import { FlaskConical, Info } from "lucide-react";
import { api } from "../api/client.js";
import { Layout } from "../components/Layout.jsx";
import { Badge, Card, DataTable } from "../components/ui.jsx";
import { EmptyState, ErrorState, LoadingState } from "../components/States.jsx";
import { useAsync } from "../hooks/useAsync.js";
import { fmtNumber, UNAVAILABLE } from "../lib/format.js";

const RULES = [
  "Dry matter of each batch = quantity × (1 − moisture / 100).",
  "Mass balance: input dry matter − output dry matter − declared loss must fall within 2% of input dry matter.",
  "A moisture increase of more than 5 percentage points is rejected.",
];

export default function Validation() {
  const { data, error, loading, reload } = useAsync(() => api.transformations(), "transformations");
  const groups = data?.transformations || [];

  return (
    <Layout title="Manufacturing validation" subtitle="Transformations grouped from indexed outputs. Inputs are read from the ledger.">
      <Card title="Oracle rules" subtitle="From the existing Python Oracle. Shown for reference, not re-implemented in the browser.">
        <ul className="list-disc space-y-1 pl-5 text-sm text-ink">
          {RULES.map((r) => <li key={r}>{r}</li>)}
        </ul>
      </Card>

      <div role="note" className="flex gap-2 rounded-md border border-mustard/40 bg-mustard-soft px-4 py-3 text-xs leading-relaxed text-[#6b5320]">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        The declared loss is stored in TRANSFORMATION:&lt;id&gt;, which has no query function. The full Oracle verdict therefore cannot be replayed from the ledger. The figures below are arithmetic on the readable quantities only.
      </div>

      {loading && <LoadingState />}
      {error && <ErrorState error={error} onRetry={reload} />}
      {data && groups.length === 0 && (
        <EmptyState title="No transformations are indexed by this backend.">
          Transformations appear only when their outputs are indexed. Recovery does not discover them.
        </EmptyState>
      )}

      {groups.map((g) => {
        const v = g.validation;
        const within = v.withinToleranceWithoutDeclaredLoss;
        return (
          <Card
            key={g.transformationId}
            title={<span className="inline-flex items-center gap-2"><FlaskConical className="h-4 w-4 text-sage-dark" aria-hidden="true" />{g.transformationId}</span>}
            subtitle="Inputs from ledger ReadBatch. Outputs from the backend index."
            action={<Badge tone={within === true ? "sage" : within === false ? "danger" : "neutral"}>{within === true ? "Within tolerance if no loss declared" : within === false ? "Outside tolerance if no loss declared" : "Cannot evaluate"}</Badge>}
          >
            <div className="grid gap-6 xl:grid-cols-2">
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Inputs</h3>
                <DataTable
                  columns={[
                    { key: "batchId", label: "Batch" },
                    { key: "quantityKg", label: "Quantity", render: (i) => (i.available ? fmtNumber(i.quantityKg) + " kg" : UNAVAILABLE) },
                    { key: "moisturePct", label: "Moisture", render: (i) => (i.available ? `${i.moisturePct}%` : UNAVAILABLE) },
                    { key: "dryMatterKg", label: "Dry matter", render: (i) => (i.available ? fmtNumber(i.dryMatterKg, 3) + " kg" : i.reason) },
                  ]}
                  rows={g.inputs}
                  rowKey={(i) => i.batchId}
                  empty="No inputs."
                />
              </div>
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Outputs</h3>
                <DataTable
                  columns={[
                    { key: "batchId", label: "Batch" },
                    { key: "quantityKg", label: "Quantity", render: (o) => fmtNumber(o.quantityKg) + " kg" },
                    { key: "moisturePct", label: "Moisture", render: (o) => `${o.moisturePct}%` },
                    { key: "dryMatterKg", label: "Dry matter", render: (o) => fmtNumber(o.dryMatterKg, 3) + " kg" },
                  ]}
                  rows={g.outputs}
                  rowKey={(o) => o.batchId}
                  empty="No outputs."
                />
              </div>
            </div>
            <dl className="mt-5 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div><dt className="text-xs text-muted">Input dry matter</dt><dd>{v.inputDryMatterKg == null ? UNAVAILABLE : fmtNumber(v.inputDryMatterKg, 3) + " kg"}</dd></div>
              <div><dt className="text-xs text-muted">Output dry matter</dt><dd>{fmtNumber(v.outputDryMatterKg, 3)} kg</dd></div>
              <div><dt className="text-xs text-muted">Unexplained dry matter</dt><dd>{v.unexplainedDryMatterKg == null ? UNAVAILABLE : fmtNumber(v.unexplainedDryMatterKg, 3) + " kg"}</dd></div>
              <div><dt className="text-xs text-muted">Tolerance (2% of input)</dt><dd>{v.toleranceKg == null ? UNAVAILABLE : fmtNumber(v.toleranceKg, 3) + " kg"}</dd></div>
            </dl>
            <p className="mt-4 text-xs text-muted">
              Declared loss: {g.declaredLossAvailable ? "available" : "not readable from the ledger"}. Oracle replayed: {v.oracleReplayed ? "yes" : "no"}. {v.reason}
            </p>
          </Card>
        );
      })}
    </Layout>
  );
}
