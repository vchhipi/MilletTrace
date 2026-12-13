import { AlertTriangle, Inbox, Loader2 } from "lucide-react";

export function LoadingState({ label = "Loading from the backend…" }) {
  return (
    <div role="status" className="flex items-center gap-3 rounded-lg border border-line bg-surface p-6 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-sage-dark" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorState({ error, onRetry }) {
  return (
    <div role="alert" className="flex flex-col gap-3 rounded-lg border border-danger/30 bg-danger-soft p-5 text-sm text-danger sm:flex-row sm:items-start">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="flex-1">
        <p className="font-medium">Data could not be loaded.</p>
        <p className="mt-1 break-words text-danger/90">{error?.message || "Unknown error"}</p>
        {error?.code && <p className="mt-1 text-xs text-danger/70">Code: {error.code}</p>}
      </div>
      {onRetry && (
        <button onClick={onRetry} className="self-start rounded-md border border-danger/40 bg-surface px-3 py-1.5 text-xs font-medium text-danger hover:bg-danger-soft">
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-line bg-surface p-8 text-center">
      <Inbox className="h-5 w-5 text-muted" aria-hidden="true" />
      <p className="text-sm font-medium text-ink">{title}</p>
      {children && <div className="max-w-xl text-xs leading-relaxed text-muted">{children}</div>}
    </div>
  );
}
