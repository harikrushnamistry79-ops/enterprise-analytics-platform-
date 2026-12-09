export type IndustryType =
  | "banking_finance"
  | "healthcare"
  | "retail_ecommerce"
  | "manufacturing"
  | "education"
  | "logistics_supply_chain"
  | "it_companies"
  | "telecommunications";

export type RoleName = "super_admin" | "admin" | "manager" | "analyst" | "employee";

export type DatasetStatus = "raw" | "processing" | "ready" | "failed";

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export type MLTaskType =
  | "sales_forecast"
  | "churn"
  | "fraud_anomaly"
  | "segmentation"
  | "demand_forecast"
  | "recommendation"
  | "employee_performance";

export interface Company {
  id: string;
  name: string;
  slug: string;
  industry: IndustryType;
  planName: "Starter" | "Growth" | "Enterprise";
  status: "onboarding" | "active" | "suspended";
  datasetCount: number;
  userCount: number;
  storageUsedMb: number;
}

export interface UserProfile {
  id: string;
  companyId: string;
  email: string;
  fullName: string;
  department: string;
  role: RoleName;
  isVerified: boolean;
  isActive: boolean;
  lastLoginAt: string;
}

export interface DatasetItem {
  id: string;
  companyId: string;
  name: string;
  department: string;
  fileFormat: string;
  rowCount: number;
  columnCount: number;
  sizeBytes: number;
  qualityScore: number | null;
  status: DatasetStatus;
  isSimulated: boolean;
  createdAt: string;
  columns: Array<{ name: string; dtype: string; nullPct: number }>;
}

export interface ProcessingJobItem {
  id: string;
  companyId: string;
  datasetId: string;
  datasetName: string;
  jobType: "batch_clean" | "batch_aggregate" | "external_sync" | "streaming" | "ml_train";
  engine: string;
  status: JobStatus;
  recordsIn: number;
  recordsOut: number;
  recordsDropped: number;
  durationMs: number | null;
  startedAt: string;
  errorMessage: string | null;
}

export interface MLModelItem {
  id: string;
  companyId: string;
  name: string;
  taskType: MLTaskType;
  algorithm: string;
  version: number;
  metrics: Record<string, number>;
  features: string[];
  isActive: boolean;
  createdAt: string;
}

export interface StreamEventItem {
  id: string;
  timestamp: string;
  companyId: string;
  eventType: "order" | "payment" | "anomaly" | "sensor" | "login";
  department: string;
  amount: number;
  status: "normal" | "flagged";
  summary: string;
  isSimulated: boolean;
}

export interface ReportItem {
  id: string;
  title: string;
  reportType: "daily" | "weekly" | "monthly" | "adhoc";
  format: "pdf" | "xlsx";
  cronExpression: string | null;
  recipients: string[];
  status: "ready" | "scheduled" | "generating";
  lastRunAt: string | null;
}

export interface AuditLogItem {
  id: string;
  timestamp: string;
  actorEmail: string;
  companyName: string;
  action: string;
  resourceType: string;
  ipAddress: string;
  details: string;
}

export interface DashboardFilters {
  dateRange: "7d" | "30d" | "90d" | "1y";
  department: string;
  companyId: string;
  datasetId: string;
}

export interface HealthResponse {
  success: boolean;
  data: {
    status: "healthy" | "degraded";
    environment: string;
    services: Record<string, string>;
  };
}
