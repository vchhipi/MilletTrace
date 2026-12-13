import { describe, expect, it } from "vitest";
import { ApiError, describeFailure, request } from "../src/api/client.js";

describe("api client", () => {
  it("returns parsed JSON on success", async () => {
    const fetchImpl = async () => new Response('{"ok":true}', { status: 200 });
    await expect(request("/api/health", { fetchImpl })).resolves.toEqual({ ok: true });
  });

  it("reports an unreachable backend with a clear message", async () => {
    const fetchImpl = async () => { throw new TypeError("Failed to fetch"); };
    const err = await request("/api/health", { fetchImpl }).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("network");
    expect(err.message).toMatch(/Cannot reach the backend/);
  });

  it("maps a backend error body to ApiError with status and message", async () => {
    const fetchImpl = async () => new Response('{"detail":"batch B-X not found"}', { status: 404 });
    const err = await request("/api/batches/B-X", { fetchImpl }).catch((e) => e);
    expect(err.status).toBe(404);
    expect(err.message).toBe("batch B-X not found");
  });

  it("rejects non-JSON success bodies", async () => {
    const fetchImpl = async () => new Response("<html></html>", { status: 200 });
    const err = await request("/api/health", { fetchImpl }).catch((e) => e);
    expect(err.code).toBe("invalid_response");
  });

  it("formats FastAPI validation detail lists", () => {
    expect(describeFailure({ detail: [{ msg: "field required" }, { msg: "bad value" }] }, 422)).toBe("field required; bad value");
  });
});
