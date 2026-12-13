export const UNAVAILABLE = "Unavailable";

export function fmtKg(v) {
  return typeof v === "number" && Number.isFinite(v)
    ? `${v.toLocaleString("en-IN", { maximumFractionDigits: 2 })} kg`
    : UNAVAILABLE;
}

export function fmtNumber(v, digits = 2) {
  return typeof v === "number" && Number.isFinite(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: digits }) : UNAVAILABLE;
}

export function fmtPct(v) {
  return typeof v === "number" && Number.isFinite(v) ? `${v}%` : UNAVAILABLE;
}

// Ledger timestamps are shown exactly as recorded. They are not converted to another time zone.
export function fmtLedgerTime(iso) {
  if (!iso || typeof iso !== "string") return UNAVAILABLE;
  return iso.replace("T", " ").slice(0, 16);
}

export function kindLabel(kind) {
  if (kind === "processed") return "Processed";
  if (kind === "raw") return "Raw";
  return UNAVAILABLE;
}

export function statusLabel(status) {
  if (status === "consumed") return "Consumed";
  if (status === "active") return "Active";
  return UNAVAILABLE;
}

export function recoveryLabel(status) {
  const map = {
    PARTIAL: "Partial recovery",
    UNVERIFIED: "Unverified",
    FAILED: "Recovery failed",
    RUNNING: "Recovering",
    NOT_STARTED: "Not started",
  };
  return map[status] || UNAVAILABLE;
}

export function shortId(id, n = 12) {
  if (!id) return UNAVAILABLE;
  return id.length > n ? `${id.slice(0, n)}…` : id;
}
