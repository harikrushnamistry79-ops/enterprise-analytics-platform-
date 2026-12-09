import { apiClient } from "@/api/client";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
}

export interface PlatformOverview {
  total_companies: number;
  active_companies: number;
  total_users: number;
  total_datasets: number;
  total_storage_bytes: number;
  active_jobs: number;
  total_ml_models: number;
  total_audit_logs: number;
}

export interface AdminCompany {
  id: string;
  name: string;
  slug: string;
  industry: string;
  plan_id: string;
  plan_name: string;
  status: "onboarding" | "active" | "suspended";
  user_count: number;
  dataset_count: number;
  storage_bytes: number;
}

export interface SubscriptionPlan {
  id: string;
  name: string;
  max_storage_mb: number;
  max_rows_per_dataset: number;
  max_users: number;
  ai_queries_per_day: number;
  price_monthly: number;
}

export interface RoleItem {
  id: string;
  name: string;
  description: string;
  is_system: boolean;
  permission_codes: string[];
}

export interface PermissionItem {
  id: string;
  code: string;
  resource: string;
  action: string;
  description: string;
}

export interface AuditLogRow {
  id: string;
  company_name: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  ip_address: string | null;
  details_json: Record<string, unknown>;
  created_at: string;
}

export async function fetchPlatformOverview() {
  const res = await apiClient.get<ApiEnvelope<PlatformOverview>>("/admin/overview");
  return res.data.data;
}

export async function fetchAdminCompanies() {
  const res = await apiClient.get<ApiEnvelope<AdminCompany[]>>("/admin/companies");
  return res.data.data;
}

export async function updateAdminCompany(
  companyId: string,
  payload: { plan_id?: string; status?: "onboarding" | "active" | "suspended" }
) {
  const res = await apiClient.patch<ApiEnvelope<AdminCompany>>(
    `/admin/companies/${companyId}`,
    payload
  );
  return res.data.data;
}

export async function fetchSubscriptionPlans() {
  const res = await apiClient.get<ApiEnvelope<SubscriptionPlan[]>>("/admin/plans");
  return res.data.data;
}

export async function fetchRoles() {
  const res = await apiClient.get<ApiEnvelope<RoleItem[]>>("/admin/roles");
  return res.data.data;
}

export async function fetchPermissions() {
  const res = await apiClient.get<ApiEnvelope<PermissionItem[]>>("/admin/permissions");
  return res.data.data;
}

export async function updateRolePermissions(roleId: string, permissionCodes: string[]) {
  const res = await apiClient.put<ApiEnvelope<RoleItem>>(`/admin/roles/${roleId}/permissions`, {
    permission_codes: permissionCodes,
  });
  return res.data.data;
}

export async function fetchAuditLogs(limit = 40) {
  const res = await apiClient.get<ApiEnvelope<AuditLogRow[]>>("/admin/audit-logs", {
    params: { limit },
  });
  return res.data.data;
}
