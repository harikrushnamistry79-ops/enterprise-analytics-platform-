import axios, { type AxiosError } from "axios";
import { useAppStore } from "@/store/useAppStore";
import type { HealthResponse } from "@/types/platform";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

apiClient.interceptors.request.use((config) => {
  const token = useAppStore.getState().accessToken;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as (typeof error.config & { _retry?: boolean }) | undefined;
    const refreshToken = useAppStore.getState().refreshToken;

    if (
      error.response?.status === 401 &&
      refreshToken &&
      originalRequest &&
      !originalRequest._retry &&
      !originalRequest.url?.includes("/auth/refresh") &&
      !originalRequest.url?.includes("/auth/login")
    ) {
      originalRequest._retry = true;
      try {
        const res = await axios.post(`${API_BASE_URL}/auth/refresh`, {
          refresh_token: refreshToken,
        });
        const tokens = res.data?.data;
        if (tokens?.access_token && tokens?.refresh_token) {
          useAppStore.getState().setTokens(tokens.access_token, tokens.refresh_token);
          originalRequest.headers.Authorization = `Bearer ${tokens.access_token}`;
          return apiClient(originalRequest);
        }
      } catch {
        useAppStore.getState().clearAuthSession();
      }
    }
    return Promise.reject(error);
  }
);

export function extractApiError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { error?: { message?: string }; detail?: string } | undefined;
    if (data?.error?.message) return data.error.message;
    if (data?.detail) return data.detail;
    if (err.code === "ERR_NETWORK" || !err.response) {
      return "Unable to reach backend API. Verify FastAPI is running on port 8000.";
    }
    return err.message;
  }
  return err instanceof Error ? err.message : "Unexpected error occurred.";
}

export async function fetchSystemHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>("/health");
  return response.data;
}
