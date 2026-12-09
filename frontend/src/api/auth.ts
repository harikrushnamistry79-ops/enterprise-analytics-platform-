import { apiClient } from "@/api/client";
import type { ActiveCompany } from "@/store/useAppStore";
import type { IndustryType, RoleName, UserProfile } from "@/types/platform";

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: { page: number; limit: number; total: number } | null;
  error: { code: string; message: string } | null;
}

interface BackendUser {
  id: string;
  company_id: string;
  email: string;
  full_name: string;
  department: string;
  role: RoleName;
  is_verified: boolean;
  is_active: boolean;
  last_login_at: string | null;
  permissions?: string[];
}

export function mapBackendUser(u: BackendUser): UserProfile {
  return {
    id: u.id,
    companyId: u.company_id,
    email: u.email,
    fullName: u.full_name,
    department: u.department,
    role: u.role,
    isVerified: u.is_verified,
    isActive: u.is_active,
    lastLoginAt: u.last_login_at ?? "",
  };
}

export async function loginAccount(payload: { email: string; password: string }) {
  const res = await apiClient.post<
    ApiEnvelope<{
      tokens: { access_token: string; refresh_token: string; expires_in: number };
      user: BackendUser;
      company: ActiveCompany;
    }>
  >("/auth/login", payload);
  return res.data.data;
}

export async function registerAccount(payload: {
  full_name: string;
  email: string;
  password: string;
  company_name: string;
  industry: IndustryType;
}) {
  const res = await apiClient.post<
    ApiEnvelope<{
      user: BackendUser;
      company: ActiveCompany;
      verification_email_sent: boolean;
      message: string;
    }>
  >("/auth/register", payload);
  return res.data.data;
}

export async function verifyEmailToken(token: string) {
  const res = await apiClient.post<ApiEnvelope<{ message: string }>>("/auth/verify-email", {
    token,
  });
  return res.data.data;
}

export async function forgotPassword(email: string) {
  const res = await apiClient.post<ApiEnvelope<{ message: string }>>("/auth/forgot-password", {
    email,
  });
  return res.data.data;
}

export async function resetPassword(payload: { token: string; new_password: string }) {
  const res = await apiClient.post<ApiEnvelope<{ message: string }>>(
    "/auth/reset-password",
    payload
  );
  return res.data.data;
}

export async function logoutAccount(refreshToken: string | null) {
  await apiClient.post("/auth/logout", refreshToken ? { refresh_token: refreshToken } : undefined);
}

export async function completeCompanyOnboarding(payload: {
  name?: string;
  industry: IndustryType;
  currency: string;
  timezone: string;
  departments: string[];
}) {
  const res = await apiClient.post<ApiEnvelope<ActiveCompany>>("/companies/onboard", payload);
  return res.data.data;
}

export async function updateCurrentCompany(payload: {
  name?: string;
  industry?: IndustryType;
}) {
  const res = await apiClient.patch<ApiEnvelope<ActiveCompany>>("/companies/current", payload);
  return res.data.data;
}

export async function fetchCompanyUsers(page = 1, limit = 25) {
  const res = await apiClient.get<ApiEnvelope<BackendUser[]>>("/users", {
    params: { page, limit },
  });
  return res.data.data.map(mapBackendUser);
}

export async function inviteCompanyUser(payload: {
  email: string;
  full_name: string;
  department: string;
  role: "admin" | "manager" | "analyst" | "employee";
}) {
  const res = await apiClient.post<ApiEnvelope<BackendUser>>("/users/invite", payload);
  return mapBackendUser(res.data.data);
}
