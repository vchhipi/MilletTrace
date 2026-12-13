import { useMemo } from "react";
import { api } from "../api/client.js";
import { useAsync } from "./useAsync.js";

// Each batch detail costs several Fabric queries on the backend, so results are cached per session.
const cache = new Map();

export function loadDetail(id) {
  if (!cache.has(id)) {
    cache.set(
      id,
      api.batchDetail(id).catch((e) => {
        cache.delete(id);
        throw e;
      })
    );
  }
  return cache.get(id);
}

// Returns { [batchId]: { data, error } } for the given IDs.
export function useBatchDetails(ids) {
  const key = useMemo(() => ids.join("|"), [ids]);
  return useAsync(async () => {
    const out = {};
    await Promise.all(
      ids.map(async (id) => {
        try {
          out[id] = { data: await loadDetail(id), error: null };
        } catch (error) {
          out[id] = { data: null, error };
        }
      })
    );
    return out;
  }, key);
}
