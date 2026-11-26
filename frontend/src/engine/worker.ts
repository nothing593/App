/// <reference lib="webworker" />
import type { HistoricalStats, SimulateRequest } from "../api";
import { simulateLocal } from "./simulate";

self.onmessage = (e: MessageEvent<{ id: number; req: SimulateRequest; historical: HistoricalStats }>) => {
  const { id, req, historical } = e.data;
  try {
    (self as DedicatedWorkerGlobalScope).postMessage({ id, result: simulateLocal(req, historical) });
  } catch (err) {
    (self as DedicatedWorkerGlobalScope).postMessage({ id, error: err instanceof Error ? err.message : String(err) });
  }
};
