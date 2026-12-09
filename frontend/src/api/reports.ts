import { apiClient } from "@/api/client";
import type { ReportItem } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

interface BackendReport {
  id: string;
  title: string;
  report_type: ReportItem["reportType"];
  format: ReportItem["format"];
  cron_expression: string | null;
  recipient_emails: string[];
  status: ReportItem["status"];
  last_run_at: string | null;
}

function mapReport(r: BackendReport): ReportItem {
  return {
    id: r.id,
    title: r.title,
    reportType: r.report_type,
    format: r.format,
    cronExpression: r.cron_expression,
    recipients: r.recipient_emails ?? [],
    status: r.status,
    lastRunAt: r.last_run_at,
  };
}

export async function fetchReports() {
  const res = await apiClient.get<ApiEnvelope<BackendReport[]>>("/reports");
  return res.data.data.map(mapReport);
}

export async function createReport(payload: {
  title: string;
  report_type: "daily" | "weekly" | "monthly" | "adhoc";
  format: "pdf" | "xlsx";
  recipient_emails: string[];
  run_now: boolean;
}) {
  const res = await apiClient.post<ApiEnvelope<BackendReport>>("/reports/generate", payload);
  return mapReport(res.data.data);
}

export async function downloadReportBlob(reportId: string, format: "pdf" | "xlsx") {
  const res = await apiClient.get<Blob>(`/reports/${reportId}/download`, {
    responseType: "blob",
  });
  const url = URL.createObjectURL(res.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = `report_${reportId.slice(0, 8)}.${format}`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export async function deleteReportById(reportId: string) {
  await apiClient.delete(`/reports/${reportId}`);
}
