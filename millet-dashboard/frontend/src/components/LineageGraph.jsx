import { layoutLineage, NODE_H, NODE_W } from "../lib/lineageLayout.js";
import { fmtKg } from "../lib/format.js";

// Traceability graph. Edges are drawn only where the backend returned parentIds.
// A node that is not on the ledger is drawn dashed. Descendants are not drawn: the chaincode cannot list them.
export function LineageGraph({ lineage, selectedId, onSelect }) {
  const layout = layoutLineage(lineage);
  const rootDepth = Math.max(...layout.nodes.map((n) => n.depth), 0);
  const root = layout.nodes.find((n) => n.batchId === lineage.root);
  const showDescendantPlaceholder = !!root;
  const width = layout.width + (showDescendantPlaceholder ? NODE_W + 84 : 0);

  return (
    <div className="overflow-x-auto">
      <svg
        role="img"
        aria-label={`Ancestors of ${lineage.root}`}
        viewBox={`0 0 ${width} ${layout.height}`}
        width={width}
        height={layout.height}
        className="min-w-full"
      >
        {layout.edges.map((e) => (
          <path key={`${e.from}->${e.to}`} d={e.d} fill="none" stroke="#8b9a8c" strokeWidth="1.5" />
        ))}
        {layout.nodes.map((n) => {
          const onLedger = n.onLedger === true;
          const unknown = n.onLedger === null;
          const stroke = onLedger ? "#6f8f72" : unknown ? "#8a8d86" : "#a9863a";
          const selected = n.batchId === selectedId;
          const dash = onLedger ? undefined : "5 4";
          const isRoot = n.batchId === lineage.root;
          return (
            <g
              key={n.batchId}
              transform={`translate(${n.x}, ${n.y})`}
              onClick={onSelect ? () => onSelect(n.batchId) : undefined}
              className={onSelect ? "cursor-pointer" : undefined}
            >
              <rect
                width={NODE_W}
                height={NODE_H}
                rx="6"
                fill={isRoot ? "#e8efe6" : "#ffffff"}
                stroke={selected ? "#4f6e53" : stroke}
                strokeWidth={selected || isRoot ? 2 : 1.25}
                strokeDasharray={dash}
              />
              <text x="10" y="20" fontSize="12" fontWeight="600" fill="#2a2d29">{n.batchId}</text>
              <text x="10" y="37" fontSize="11" fill="#6a6e66">
                {n.record ? `${n.record.crop} · ${fmtKg(n.record.quantityKg)}` : onLedger ? "" : "Not on ledger"}
              </text>
              <text x="10" y="53" fontSize="11" fill="#6a6e66">
                {n.record ? `Owner ${n.record.owner}${n.inIndex ? " · indexed" : ""}` : unknown ? "Ledger read failed" : ""}
              </text>
            </g>
          );
        })}
        {showDescendantPlaceholder && root && (
          <g transform={`translate(${root.x + NODE_W + 84}, ${root.y})`}>
            <rect width={NODE_W} height={NODE_H} rx="6" fill="#ffffff" stroke="#b9bcb5" strokeDasharray="4 4" />
            <text x="10" y="22" fontSize="11" fontWeight="600" fill="#6a6e66">Descendants</text>
            <text x="10" y="38" fontSize="11" fill="#6a6e66">Not listed</text>
            <text x="10" y="53" fontSize="10" fill="#6a6e66">No reverse-lookup query</text>
          </g>
        )}
      </svg>
      <p className="mt-2 text-xs text-muted">
        Solid borders: read from the ledger. Dashed: not on the ledger or unreadable. Depth reflects parent links only.
        {rootDepth === 0 && " This batch has no parents on the ledger."}
      </p>
    </div>
  );
}
