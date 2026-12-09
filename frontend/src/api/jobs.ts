import { apiClient } from "@/api/client";
import type { JobStatus, ProcessingJobItem } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: { page: number; limit: number; total: number } | null;
}

interface BackendJob {
  id: string;
  company_id: string;
  dataset_id: string | null;
  dataset_name: string | null;
  job_type: ProcessingJobItem["jobType"];
  engine: string;
  status: JobStatus;
  records_in: number;
  records_out: number;
  records_dropped: number;
  duration_ms: number | null;
  started_at: string | null;
  error_message: string | null;
}

function mapBackendJob(j: BackendJob): ProcessingJobItem {
  return {
    id: j.id,
    companyId: j.company_id,
    datasetId: j.dataset_id ?? "",
    datasetName: j.dataset_name ?? "Streaming / System Job",
    jobType: j.job_type,
    engine: j.engine,
    status: j.status,
    recordsIn: j.records_in,
    recordsOut: j.records_out,
    recordsDropped: j.records_dropped,
    durationMs: j.duration_ms,
    startedAt: j.started_at ?? "",
    errorMessage: j.error_message,
  };
}

export async function fetchProcessingJobs(status?: string) {
  const res = await apiClient.get<ApiEnvelope<BackendJob[]>>("/jobs", {
    params: status && status !== "All" ? { status } : undefined,
  });
  return res.data.data.map(mapBackendJob);
}

export async function triggerSparkBatchJob(
  datasetId: string,
  payload: { missing_strategy: "auto" | "drop" | "keep"; deduplicate: boolean; run_inline?: boolean }
) {
  const res = await apiClient.post<ApiEnvelope<BackendJob>>(
    `/jobs/trigger/${datasetId}`,
    payload
  );
  return mapBackendJob(res.data.data);
}

export async function cancelProcessingJob(jobId: string) {
  const res = await apiClient.post<ApiEnvelope<BackendJob>>(`/jobs/${jobId}/cancel`);
  return mapBackendJob(res.data.data);
}
