import { apiClient } from "@/api/client";
import type { DatasetItem, DatasetStatus } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: { page: number; limit: number; total: number } | null;
}

interface BackendDataset {
  id: string;
  company_id: string;
  name: string;
  department: string;
  file_format: string;
  row_count: number;
  column_count: number;
  size_bytes: number;
  quality_score: number | null;
  schema_json: {
    columns?: Array<{ name: string; dtype: string; null_pct?: number; nullPct?: number }>;
  };
  status: DatasetStatus;
  is_simulated: boolean;
  created_at: string;
}

export interface DataSourceItem {
  id: string;
  name: string;
  source_type: string;
  sync_schedule: string | null;
  is_active: boolean;
  last_synced_at: string | null;
  masked_target: string;
  created_at: string;
}

export interface DatasetPreviewData {
  dataset_id: string;
  name: string;
  columns: Array<{ name: string; dtype: string; null_count: number; null_pct: number }>;
  rows: Array<Record<string, unknown>>;
  total_rows: number;
}

export function mapBackendDataset(d: BackendDataset): DatasetItem {
  return {
    id: d.id,
    companyId: d.company_id,
    name: d.name,
    department: d.department,
    fileFormat: d.file_format,
    rowCount: d.row_count,
    columnCount: d.column_count,
    sizeBytes: d.size_bytes,
    qualityScore: d.quality_score,
    status: d.status,
    isSimulated: d.is_simulated,
    createdAt: d.created_at,
    columns: (d.schema_json?.columns ?? []).map((c) => ({
      name: c.name,
      dtype: c.dtype,
      nullPct: c.null_pct ?? c.nullPct ?? 0,
    })),
  };
}

export async function uploadDatasetFile(payload: {
  file: File;
  name?: string;
  department: string;
  isSimulated?: boolean;
}) {
  const form = new FormData();
  form.append("file", payload.file);
  if (payload.name) form.append("name", payload.name);
  form.append("department", payload.department);
  form.append("is_simulated", String(Boolean(payload.isSimulated)));

  const res = await apiClient.post<ApiEnvelope<BackendDataset>>("/ingest/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return mapBackendDataset(res.data.data);
}

export async function fetchUploadHistory() {
  const res = await apiClient.get<ApiEnvelope<BackendDataset[]>>("/ingest/history");
  return res.data.data.map(mapBackendDataset);
}

export async function createDataSource(payload: {
  name: string;
  source_type: "postgres" | "rest_api" | "kafka_stream";
  sync_schedule?: string;
  config: Record<string, unknown>;
}) {
  const res = await apiClient.post<ApiEnvelope<DataSourceItem>>("/ingest/sources", payload);
  return res.data.data;
}

export async function fetchDataSources() {
  const res = await apiClient.get<ApiEnvelope<DataSourceItem[]>>("/ingest/sources");
  return res.data.data;
}

export async function syncDataSource(sourceId: string) {
  const res = await apiClient.post<ApiEnvelope<BackendDataset>>(`/ingest/sources/${sourceId}/sync`);
  return mapBackendDataset(res.data.data);
}

export async function fetchDatasets(params?: { search?: string; department?: string }) {
  const res = await apiClient.get<ApiEnvelope<BackendDataset[]>>("/datasets", { params });
  return res.data.data.map(mapBackendDataset);
}

export async function fetchDatasetPreview(datasetId: string, limit = 20) {
  const res = await apiClient.get<ApiEnvelope<DatasetPreviewData>>(`/datasets/${datasetId}/preview`, {
    params: { limit },
  });
  return res.data.data;
}

export async function deleteDatasetById(datasetId: string) {
  const res = await apiClient.delete<ApiEnvelope<{ message: string }>>(`/datasets/${datasetId}`);
  return res.data.data;
}
