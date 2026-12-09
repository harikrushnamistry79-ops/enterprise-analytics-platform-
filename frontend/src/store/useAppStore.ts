import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { DashboardFilters, IndustryType, RoleName, UserProfile } from "@/types/platform";

export interface ActiveCompany {
  id: string;
  name: string;
  slug: string;
  industry: IndustryType;
  status: "onboarding" | "active" | "suspended";
}

interface AppState {
  theme: "light" | "dark";
  sidebarCollapsed: boolean;
  previewMode: boolean;
  accessToken: string | null;
  refreshToken: string | null;
  permissions: string[];
  company: ActiveCompany | null;
  user: UserProfile;
  filters: DashboardFilters;
  toggleTheme: () => void;
  setTheme: (theme: "light" | "dark") => void;
  toggleSidebar: () => void;
  setPreviewMode: (enabled: boolean) => void;
  setRolePreview: (role: RoleName) => void;
  setAuthSession: (payload: {
    accessToken: string;
    refreshToken: string;
    user: UserProfile;
    company: ActiveCompany;
    permissions: string[];
  }) => void;
  setTokens: (accessToken: string, refreshToken: string) => void;
  clearAuthSession: () => void;
  updateFilters: (partial: Partial<DashboardFilters>) => void;
}

const DEFAULT_PREVIEW_USER: UserProfile = {
  id: "u-demo-admin",
  companyId: "comp-apex",
  email: "admin@apexdemo.local",
  fullName: "Aarav Sharma",
  department: "Executive",
  role: "admin",
  isVerified: true,
  isActive: true,
  lastLoginAt: "2026-12-09T16:15:00Z",
};

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      theme: "dark",
      sidebarCollapsed: false,
      previewMode: true,
      accessToken: null,
      refreshToken: null,
      permissions: [],
      company: null,
      user: DEFAULT_PREVIEW_USER,
      filters: {
        dateRange: "30d",
        department: "All",
        companyId: "comp-apex",
        datasetId: "All",
      },
      toggleTheme: () =>
        set((state) => {
          const next = state.theme === "dark" ? "light" : "dark";
          document.documentElement.classList.toggle("dark", next === "dark");
          return { theme: next };
        }),
      setTheme: (theme) => {
        document.documentElement.classList.toggle("dark", theme === "dark");
        set({ theme });
      },
      toggleSidebar: () =>
        set((state) => ({ sidebarCollapsed: !state.sidebarCollapsed })),
      setPreviewMode: (previewMode) => set({ previewMode }),
      setRolePreview: (role) =>
        set((state) => ({
          user: { ...state.user, role },
        })),
      setAuthSession: ({ accessToken, refreshToken, user, company, permissions }) =>
        set({
          accessToken,
          refreshToken,
          user,
          company,
          permissions,
          previewMode: false,
          filters: {
            dateRange: "30d",
            department: "All",
            companyId: company.id,
            datasetId: "All",
          },
        }),
      setTokens: (accessToken, refreshToken) => set({ accessToken, refreshToken }),
      clearAuthSession: () =>
        set({
          accessToken: null,
          refreshToken: null,
          permissions: [],
          company: null,
          user: DEFAULT_PREVIEW_USER,
          previewMode: true,
        }),
      updateFilters: (partial) =>
        set((state) => ({
          filters: { ...state.filters, ...partial },
        })),
    }),
    {
      name: "datapulse-ui-store-v1",
      partialize: (state) => ({
        theme: state.theme,
        sidebarCollapsed: state.sidebarCollapsed,
        previewMode: state.previewMode,
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        permissions: state.permissions,
        company: state.company,
        user: state.user,
        filters: state.filters,
      }),
    }
  )
);
