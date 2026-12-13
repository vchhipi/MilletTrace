// Places the lineage returned by GET /api/batches/{id}/lineage. The root sits on the right and
// ancestors to its left. Only the edges the backend returned are drawn. Nothing is inferred.
export const NODE_W = 184;
export const NODE_H = 66;
const COL_GAP = 84;
const ROW_GAP = 26;
const PAD = 16;

export function layoutLineage(lineage) {
  const nodes = lineage?.nodes || [];
  const edges = lineage?.edges || [];
  const root = lineage?.root;
  const ids = new Set(nodes.map((n) => n.batchId));

  // depth = longest path from the root back through parents
  const depth = new Map([[root, 0]]);
  for (let pass = 0; pass < nodes.length + 1; pass++) {
    for (const e of edges) {
      if (depth.has(e.to) && (!depth.has(e.from) || depth.get(e.from) < depth.get(e.to) + 1)) {
        depth.set(e.from, depth.get(e.to) + 1);
      }
    }
  }
  for (const n of nodes) if (!depth.has(n.batchId)) depth.set(n.batchId, 0);

  const maxDepth = Math.max(0, ...depth.values());
  const columns = new Map();
  for (const n of nodes) {
    const d = depth.get(n.batchId);
    if (!columns.has(d)) columns.set(d, []);
    columns.get(d).push(n);
  }
  const rows = Math.max(1, ...[...columns.values()].map((c) => c.length));
  const width = PAD * 2 + (maxDepth + 1) * NODE_W + maxDepth * COL_GAP;
  const height = PAD * 2 + rows * NODE_H + (rows - 1) * ROW_GAP;

  const placed = [];
  for (const [d, col] of columns) {
    col.sort((a, b) => a.batchId.localeCompare(b.batchId));
    const x = PAD + (maxDepth - d) * (NODE_W + COL_GAP);
    const colHeight = col.length * NODE_H + (col.length - 1) * ROW_GAP;
    const top = PAD + (height - PAD * 2 - colHeight) / 2;
    col.forEach((n, i) => {
      placed.push({ ...n, x, y: top + i * (NODE_H + ROW_GAP), depth: d });
    });
  }
  const byId = new Map(placed.map((p) => [p.batchId, p]));
  const drawn = edges
    .filter((e) => ids.has(e.from) && ids.has(e.to))
    .map((e) => {
      const a = byId.get(e.from);
      const b = byId.get(e.to);
      const x1 = a.x + NODE_W;
      const y1 = a.y + NODE_H / 2;
      const x2 = b.x;
      const y2 = b.y + NODE_H / 2;
      const mid = (x1 + x2) / 2;
      return { from: e.from, to: e.to, d: `M ${x1} ${y1} C ${mid} ${y1}, ${mid} ${y2}, ${x2} ${y2}` };
    });
  return { nodes: placed, edges: drawn, width, height };
}
