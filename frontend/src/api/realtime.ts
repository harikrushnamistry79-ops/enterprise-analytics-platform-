import { apiClient } from "@/api/client";
import type { StreamEventItem } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

export interface RealtimeStatusData {
  kafka_connected: boolean;
  topic: string;
  total_events: number;
  anomaly_count: number;
  total_amount: number;
}

export interface AnomalyAlertItem {
  id: string;
  severity: "info" | "warning" | "critical";
  title: string;
  message: string;
  is_read: boolean;
  is_simulated: boolean;
  created_at: string;
}

export async function fetchRealtimeStatus() {
  const res = await apiClient.get<ApiEnvelope<RealtimeStatusData>>("/realtime/status");
  return res.data.data;
}

export async function fetchRecentStreamEvents(limit = 30, onlyFlagged = false) {
  const res = await apiClient.get<ApiEnvelope<StreamEventItem[]>>("/realtime/events", {
    params: { limit, only_flagged: onlyFlagged },
  });
  return res.data.data;
}

export async function fetchAnomalyAlerts(limit = 20) {
  const res = await apiClient.get<ApiEnvelope<AnomalyAlertItem[]>>("/realtime/alerts", {
    params: { limit },
  });
  return res.data.data;
}

export async function markAlertRead(alertId: string) {
  await apiClient.post(`/realtime/alerts/${alertId}/read`);
}

export async function triggerSimulatedBurst(count = 8) {
  const res = await apiClient.post<
    ApiEnvelope<{
      accepted_count: number;
      flagged_count: number;
      transport: string;
      events: StreamEventItem[];
    }>
  >("/realtime/simulator/burst", { count });
  return res.data.data;
}
