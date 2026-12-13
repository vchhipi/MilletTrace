import health from "./fixtures/backend_live/health.json";
import overview from "./fixtures/backend_live/overview.json";
import summaries from "./fixtures/backend_live/batch-summaries.json";
import transformations from "./fixtures/backend_live/transformations.json";
import detail from "./fixtures/backend_live/batch-detail-B-RAW-001.json";
import lineage from "./fixtures/backend_live/lineage-B-RAW-001.json";

// Route table used by the tests. Keys are request paths. Any other path returns 404.
export const ROUTES = {
  "/api/health": health,
  "/api/overview": overview,
  "/api/batch-summaries": summaries,
  "/api/transformations": transformations,
  "/api/batches/B-RAW-001": detail,
  "/api/batches/B-RAW-001/lineage": lineage,
  "/api/attempts": { source: "backend submission record; not a blockchain audit trail", attempts: [], counts: {} },
};

// Fake fetch. It records every call so tests can confirm that the UI only issues GET requests.
export function mockFetch(routes = ROUTES) {
  const calls = [];
  const fn = async (url, init = {}) => {
    calls.push({ url: String(url), method: init.method || "GET" });
    const path = new URL(String(url), "http://localhost:8000").pathname;
    if (!(path in routes)) {
      return new Response(JSON.stringify({ detail: "Batch not found" }), { status: 404 });
    }
    const body = routes[path];
    if (body instanceof Error) throw body;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  return { fn, calls };
}
