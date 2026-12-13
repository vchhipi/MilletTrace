import { createContext, useContext } from "react";
import { api } from "../api/client.js";
import { useAsync } from "../hooks/useAsync.js";

const HealthContext = createContext(null);

export function HealthProvider({ children }) {
  const health = useAsync(() => api.health(), "health");
  return <HealthContext.Provider value={health}>{children}</HealthContext.Provider>;
}

export function useHealth() {
  const ctx = useContext(HealthContext);
  if (!ctx) throw new Error("useHealth must be used inside HealthProvider");
  return ctx;
}
