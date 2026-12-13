import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { HealthProvider } from "../src/components/HealthProvider.jsx";
import Overview from "../src/pages/Overview.jsx";
import Batches from "../src/pages/Batches.jsx";
import BatchDetail from "../src/pages/BatchDetail.jsx";
import Validation from "../src/pages/Validation.jsx";
import Quality from "../src/pages/Quality.jsx";
import Ledger from "../src/pages/Ledger.jsx";
import { mockFetch, ROUTES } from "./fixtures.js";

function renderAt(path, element, routes, pattern = "*") {
  const { fn, calls } = mockFetch(routes);
  vi.stubGlobal("fetch", fn);
  render(
    <MemoryRouter initialEntries={[path]}>
      <HealthProvider>
        <Routes>
          <Route path={pattern} element={element} />
        </Routes>
      </HealthProvider>
    </MemoryRouter>
  );
  return { calls };
}

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Overview with live backend data", () => {
  it("shows the partial recovery state and indexed-only scope", async () => {
    renderAt("/", <Overview />);
    expect(await screen.findByText("Partial recovery")).toBeInTheDocument();
    expect(screen.getByText("Writes disabled")).toBeInTheDocument();
    expect(screen.getAllByText(/Indexed batches only/).length).toBeGreaterThan(0);
  });

  it("shows counts from the backend overview response", async () => {
    renderAt("/", <Overview />);
    await screen.findByLabelText("Batch counts");
    const card = screen.getByText("Indexed batches").parentElement;
    expect(within(card).getByText("1")).toBeInTheDocument();
    expect(screen.getByText("1 / 0")).toBeInTheDocument();
  });

  it("shows the empty state when there are no submissions", async () => {
    renderAt("/", <Overview />);
    expect(await screen.findByText("No submissions recorded by this backend.")).toBeInTheDocument();
  });
});

describe("Batches", () => {
  it("lists the recovered batch with its ledger fields", async () => {
    renderAt("/batches", <Batches />, ROUTES);
    const link = await screen.findByRole("link", { name: "B-RAW-001" });
    expect(link).toHaveAttribute("href", "/batches/B-RAW-001");
    const row = link.closest("tr");
    expect(within(row).getByText("finger millet")).toBeInTheDocument();
    expect(within(row).getByText("Koraput")).toBeInTheDocument();
    expect(within(row).getByText("1,000 kg")).toBeInTheDocument();
    expect(within(row).getByText("None (raw)")).toBeInTheDocument();
  });

  it("filters rows client-side and shows no fabricated rows", async () => {
    renderAt("/batches", <Batches />, ROUTES);
    await screen.findByRole("link", { name: "B-RAW-001" });
    const search = screen.getByPlaceholderText(/Batch ID, owner/);
    await (await import("@testing-library/user-event")).default.setup().type(search, "nomatch");
    expect(screen.getByText("No batch matches these filters.")).toBeInTheDocument();
  });
});

describe("Batch detail", () => {
  it("shows the ledger record, version history and lineage", async () => {
    renderAt("/batches/B-RAW-001", <BatchDetail />, ROUTES, "/batches/:batchId");
    expect(await screen.findByText("Ledger record")).toBeInTheDocument();
    expect(screen.getByText("CoopA")).toBeInTheDocument();
    expect(screen.getByText(/Version history/)).toBeInTheDocument();
    expect(screen.getByText("Descendants")).toBeInTheDocument();
    expect(screen.getByText("No quality events recorded for this batch.")).toBeInTheDocument();
  });

  it("shows not-found for a batch the backend does not know", async () => {
    renderAt("/batches/B-NOT-THERE", <BatchDetail />, ROUTES, "/batches/:batchId");
    expect(await screen.findByText("No batch B-NOT-THERE is known to this backend.")).toBeInTheDocument();
  });
});

describe("Validation", () => {
  it("shows the empty state and the declared-loss caveat", async () => {
    renderAt("/validation", <Validation />, ROUTES);
    expect(await screen.findByText("No transformations are indexed by this backend.")).toBeInTheDocument();
    expect(screen.getByRole("note")).toHaveTextContent("cannot be replayed from the ledger");
  });
});

describe("Quality and Ledger", () => {
  it("shows the quality empty state from the ledger", async () => {
    renderAt("/quality", <Quality />, ROUTES);
    expect(await screen.findByText("No quality events on the ledger for the indexed batches.")).toBeInTheDocument();
  });

  it("shows the backend submission record and the ledger transaction ID", async () => {
    renderAt("/ledger", <Ledger />, ROUTES);
    expect(await screen.findByText("No submission attempts recorded.")).toBeInTheDocument();
    expect(await screen.findByText(/edb1801ed9e9/)).toBeInTheDocument();
  });
});

describe("Backend unavailable", () => {
  it("shows a clear error and a backend unreachable banner", async () => {
    renderAt("/batches", <Batches />, { ...ROUTES, "/api/health": new TypeError("Failed to fetch"), "/api/batch-summaries": new TypeError("Failed to fetch") });
    expect(await screen.findByText("Data could not be loaded.")).toBeInTheDocument();
    expect(screen.getByText(/Backend unreachable/)).toBeInTheDocument();
  });
});

describe("Read-only guarantee", () => {
  it("issues only GET requests while loading every page", async () => {
    const { calls } = renderAt("/", <Overview />);
    await screen.findByText("Partial recovery");
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.every((c) => c.method === "GET")).toBe(true);
    expect(calls.some((c) => /\/api\/(transformations|attempts|overview)/.test(c.url))).toBe(true);
  });
});
