import { describe, expect, it } from "vitest";
import { layoutLineage } from "../src/lib/lineageLayout.js";
import lineage from "./fixtures/backend_live/lineage-B-RAW-001.json";

describe("lineage layout", () => {
  it("lays out a single raw batch with no edges", () => {
    const out = layoutLineage(lineage);
    expect(out.nodes.map((n) => n.batchId)).toEqual(["B-RAW-001"]);
    expect(out.edges).toEqual([]);
  });

  it("draws only the edges the backend returned", () => {
    const synthetic = {
      root: "P-1",
      nodes: [
        { batchId: "R-1", onLedger: true, inIndex: true },
        { batchId: "R-2", onLedger: true, inIndex: true },
        { batchId: "P-1", onLedger: true, inIndex: true },
      ],
      edges: [
        { from: "R-1", to: "P-1" },
        { from: "R-2", to: "P-1" },
      ],
    };
    const out = layoutLineage(synthetic);
    expect(out.edges).toHaveLength(2);
    const depth = Object.fromEntries(out.nodes.map((n) => [n.batchId, n.depth]));
    expect(depth).toEqual({ "P-1": 0, "R-1": 1, "R-2": 1 });
  });

  it("ignores edges that point to nodes not in the response", () => {
    const out = layoutLineage({ root: "A", nodes: [{ batchId: "A" }], edges: [{ from: "GHOST", to: "A" }] });
    expect(out.edges).toEqual([]);
  });
});
