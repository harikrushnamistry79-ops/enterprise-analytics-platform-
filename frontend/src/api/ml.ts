import { apiClient } from "@/api/client";
import type { MLModelItem, MLTaskType } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

interface BackendMLModel {
  id: string;
  company_id: string;
  dataset_id: string | null;
  name: string;
  task_type: MLTaskType;
  algorithm: string;
  version: number;
  artifact_uri: string;
  metrics_json: Record<string, unknown>;
  feature_columns: string[];
  is_active: boolean;
  created_at: string;
}

export interface PredictionRecord {
  id: string;
  model_id: string;
  input_summary: Record<string, unknown>;
  prediction_output: Record<string, unknown>;
  confidence_score: number | null;
  is_simulated: boolean;
  created_at: string;
}

function mapBackendModel(m: BackendMLModel): MLModelItem {
  const numericMetrics: Record<string, number> = {};
  for (const [k, v] of Object.entries(m.metrics_json ?? {})) {
    if (typeof v === "number") {
      numericMetrics[k] = v;
    }
  }
  return {
    id: m.id,
    companyId: m.company_id,
    name: m.name,
    taskType: m.task_type,
    algorithm: m.algorithm,
    version: m.version,
    metrics: numericMetrics,
    features: m.feature_columns ?? [],
    isActive: m.is_active,
    createdAt: m.created_at,
  };
}

export async function fetchMLModels() {
  const res = await apiClient.get<ApiEnvelope<BackendMLModel[]>>("/ml/models");
  return res.data.data.map(mapBackendModel);
}

export async function trainMLModel(payload: {
  dataset_id: string;
  task_type: MLTaskType;
  name?: string;
  target_column?: string;
}) {
  const res = await apiClient.post<ApiEnvelope<BackendMLModel>>("/ml/train", payload);
  return mapBackendModel(res.data.data);
}

export async function activateMLModel(modelId: string) {
  const res = await apiClient.post<ApiEnvelope<BackendMLModel>>(`/ml/models/${modelId}/activate`);
  return mapBackendModel(res.data.data);
}

export async function predictWithMLModel(modelId: string, records: Array<Record<string, unknown>>) {
  const res = await apiClient.post<ApiEnvelope<PredictionRecord[]>>(
    `/ml/models/${modelId}/predict`,
    { records }
  );
  return res.data.data;
}

export async function fetchPredictionHistory(limit = 15) {
  const res = await apiClient.get<ApiEnvelope<PredictionRecord[]>>("/ml/predictions", {
    params: { limit },
  });
  return res.data.data;
}
