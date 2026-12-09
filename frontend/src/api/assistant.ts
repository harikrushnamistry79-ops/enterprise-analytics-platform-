import { apiClient } from "@/api/client";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

export interface AssistantChartSpec {
  chart_type: string;
  title: string;
  x_key: string;
  y_key: string;
  data: Array<Record<string, unknown>>;
}

export interface AssistantQueryResult {
  session_id: string;
  question: string;
  answer: string;
  generated_sql: string | null;
  rows: Array<Record<string, unknown>>;
  chart: AssistantChartSpec | null;
  provider_used: string;
}

export async function askAssistantQuestion(payload: {
  question: string;
  dataset_id?: string;
  session_id?: string;
}) {
  const res = await apiClient.post<ApiEnvelope<AssistantQueryResult>>("/assistant/query", payload);
  return res.data.data;
}

export async function fetchAssistantHistory() {
  const res = await apiClient.get<
    ApiEnvelope<Array<{ session_id: string; updated_at: string; messages: Array<Record<string, unknown>> }>>
  >("/assistant/history");
  return res.data.data;
}
