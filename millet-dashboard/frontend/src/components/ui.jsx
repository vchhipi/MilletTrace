const TONES = {
  sage: "bg-[#e1e9dc] text-[#294b35] border-[#b9cbb7]",
  mustard: "bg-[#f2e7ce] text-[#79591f] border-[#dfc997]",
  danger: "bg-[#f4e2dc] text-[#963f33] border-[#e4bdb3]",
  neutral: "bg-[#efede5] text-[#55594f] border-[#d9d5c9]",
};

export function Badge({ tone = "neutral", children, title }) {
  return (
    <span title={title} className={`inline-flex items-center rounded-sm border px-2.5 py-1 text-[11px] font-semibold tracking-wide ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function Card({ title, subtitle, action, children, className = "" }) {
  return (
    <section className={`border border-line bg-surface ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4">
          <div>
            {title && <h2 className="section-heading text-ink">{title}</h2>}
            {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function StatCard({ label, value, hint, tone = "neutral" }) {
  const accents = {
    sage: { border: "border-l-[#52765b]", value: "text-[#294b35]" },
    mustard: { border: "border-l-[#bd8b36]", value: "text-[#79591f]" },
    danger: { border: "border-l-[#a64d3f]", value: "text-[#963f33]" },
    neutral: { border: "border-l-[#343c33]", value: "text-ink" },
  };

  return (
    <div className={`border border-line border-l-[4px] ${accents[tone].border} bg-surface p-5`}>
      <p className="eyebrow text-muted">{label}</p>
      <p className={`mt-3 text-[2rem] font-semibold tracking-tight tabular-nums ${accents[tone].value}`}>{value}</p>
      {hint && <p className="mt-2 text-xs leading-relaxed text-muted">{hint}</p>}
    </div>
  );
}

export function DataTable({ columns, rows, rowKey, onRowClick, empty }) {
  return (
    <div className="overflow-x-auto border border-line bg-surface">
      <table className="min-w-full divide-y divide-line text-sm">
        <thead className="bg-[#eae7dd] text-left">
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" className="whitespace-nowrap px-4 py-3 text-[11px] font-bold uppercase tracking-wider text-[#5e6258]">
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length} className="px-4 py-10 text-center text-sm text-muted">{empty}</td>
            </tr>
          )}
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={onRowClick ? () => onRowClick(row) : undefined}
              onKeyDown={onRowClick ? (e) => e.key === "Enter" && onRowClick(row) : undefined}
              tabIndex={onRowClick ? 0 : undefined}
              className={`align-middle ${onRowClick ? "cursor-pointer hover:bg-[#f0f1e9] focus:bg-[#f0f1e9] focus:outline-none" : ""}`}
            >
              {columns.map((column) => (
                <td key={column.key} className="whitespace-nowrap px-4 py-3 text-ink">
                  {column.render ? column.render(row) : row[column.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
