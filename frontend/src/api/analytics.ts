import { apiClient } from "@/api/client";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

export interface LiveDashboardData {
  kpis: {
    total_records_processed: number;
    total_datasets: number;
    active_processing_jobs: number;
    processing_speed_rows_per_sec: number;
    data_quality_score: number;
    business_revenue: number;
  };
  revenue_trend: Array<{ month: string; revenue: number; forecast: number }>;
  customer_growth: Array<{ month: string; customers: number }>;
  system_performance: Array<{ time: string; rowsPerSec: number; cpuPct: number; kafkaLag: number }>;
  ml_models: Array<{
    id: string;
    name: string;
    taskType: string;
    algorithm: string;
    version: number;
    metrics: Record<string, number>;
  }>;
  recent_alerts: Array<{
    id: string;
    timestamp: string;
    eventType: string;
    department: string;
    amount: number;
    status: string;
    summary: string;
    isSimulated: boolean;
  }>;
  cached: boolean;
}

export interface DescriptiveResponse {
  dataset_id: string;
  dataset_name: string;
  row_count: number;
  column_count: number;
  numeric_stats: Record<string, Record<string, number>>;
  categorical_top: Record<string, Array<{ value: string; count: number }>>;
}

export interface DiagnosticResponse {
  dataset_id: string;
  dataset_name: string;
  outlier_summary: Array<{
    column: string;
    iqr_outliers: number;
    zscore_outliers: number;
    lower_fence: number;
    upper_fence: number;
  }>;
  null_hotspots: Array<{ column: string; null_count: number; null_pct: number }>;
  drivers: string[];
}

export interface CorrelationResponse {
  dataset_id: string;
  dataset_name: string;
  columns: string[];
  matrix: number[][];
  top_pairs: Array<{ feature_a: string; feature_b: string; pearson_r: number; abs_r: number }>;
  scatter_points: Array<{ spend: number; revenue: number; dept: string }>;
  x_label: string | null;
  y_label: string | null;
}

export interface TrendPredictiveResponse {
  dataset_id: string;
  dataset_name: string;
  date_column: string | null;
  metric_column: string | null;
  historical_and_forecast: Array<{
    month: string;
    revenue: number;
    forecast: number;
    is_forecast: boolean;
  }>;
  slope_per_period: number;
}

export interface ComparativePrescriptiveResponse {
  dataset_id: string;
  dataset_name: string;
  group_column: string | null;
  metric_column: string | null;
  groups: Array<{
    group: string;
    count: number;
    total_metric?: number;
    avg_metric?: number;
    share_pct?: number;
  }>;
  recommendations: Array<{ title: string; impact: string; confidence: string }>;
}

export async function fetchDashboardOverview(params: {
  date_range: string;
  department: string;
  dataset_id: string;
}) {
  const res = await apiClient.get<ApiEnvelope<LiveDashboardData>>("/analytics/dashboard", {
    params,
  });
  return res.data.data;
}

export async function fetchDescriptiveAnalytics(datasetId: string) {
  const res = await apiClient.get<ApiEnvelope<DescriptiveResponse>>(
    `/analytics/descriptive/${datasetId}`
  );
  return res.data.data;
}

export async function fetchDiagnosticAnalytics(datasetId: string) {
  const res = await apiClient.get<ApiEnvelope<DiagnosticResponse>>(
    `/analytics/diagnostic/${datasetId}`
  );
  return res.data.data;
}

export async function fetchCorrelationAnalytics(datasetId: string) {
  const res = await apiClient.get<ApiEnvelope<CorrelationResponse>>(
    `/analytics/correlations/${datasetId}`
  );
  return res.data.data;
}

export async function fetchTrendAnalytics(datasetId: string) {
  const res = await apiClient.get<ApiEnvelope<TrendPredictiveResponse>>(
    `/analytics/trends/${datasetId}`
  );
  return res.data.data;
}

export async function fetchComparativePrescriptive(datasetId: string) {
  const res = await apiClient.get<ApiEnvelope<ComparativePrescriptiveResponse>>(
    `/analytics/compare/${datasetId}`
  );
  return res.data.data;
}
