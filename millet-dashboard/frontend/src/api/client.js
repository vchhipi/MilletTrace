// Central API client. Every endpoint used by the dashboard is listed here.
// Responses are used as returned by the backend. Nothing is filled in or invented.

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(code, message, status = null, body = null) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.body = body;
  }
}

export function describeFailure(body, status) {
  if (body && typeof body.message === "string") return body.message;
  if (body && Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join("; ");
  if (body && typeof body.detail === "string") return body.detail;
  return "The backend returned HTTP " + status + ".";
}

export async function request(path, { fetchImpl, method = "GET", body } = {}) {
  const doFetch = fetchImpl || globalThis.fetch;
  let res;
  const headers = { Accept: "application/json" };

  if (body !== undefined) headers["Content-Type"] = "application/json";

  try {
    res = await doFetch(API_BASE + path, {
      method,
      headers,
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch {
    throw new ApiError("network", "Cannot reach the backend at " + API_BASE + ". Check that it is running.");
  }

  const text = await res.text();
  let parsed = null;

  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }

  if (!res.ok) {
    throw new ApiError(
      parsed?.error || ("http_" + res.status),
      describeFailure(parsed, res.status),
      res.status,
      parsed
    );
  }

  if (parsed === null) {
    throw new ApiError("invalid_response", "The backend returned a response that is not JSON.", res.status);
  }

  return parsed;
}

export const api = {
  health: () => request("/api/health"),
  overview: () => request("/api/overview"),
  batchSummaries: () => request("/api/batch-summaries"),
  batchDetail: (id) => request("/api/batches/" + encodeURIComponent(id)),
  lineage: (id) => request("/api/batches/" + encodeURIComponent(id) + "/lineage"),
  transformations: () => request("/api/transformations"),
  attempts: () => request("/api/attempts"),
  registerBatch: (payload) => request("/api/batches", { method: "POST", body: payload }),
};
