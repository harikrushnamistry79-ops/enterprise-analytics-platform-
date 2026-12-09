import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  BrainCircuit,
  Building2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileSpreadsheet,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldCheck,
  Sun,
  UploadCloud,
  Users,
  X,
} from "lucide-react";
import { logoutAccount } from "@/api/auth";
import { fetchSystemHealth } from "@/api/client";
import { ActionNotice, Badge, Button, Select } from "@/components/ui/Primitives";
import { PREVIEW_COMPANIES, PREVIEW_DATASETS } from "@/data/previewData";
import { cn } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import type { RoleName } from "@/types/platform";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  group: "Workspace" | "Intelligence" | "Governance";
}

const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Main Dashboard", icon: LayoutDashboard, group: "Workspace" },
  { to: "/ingest", label: "Data Upload", icon: UploadCloud, group: "Workspace" },
  { to: "/datasets", label: "Datasets", icon: Database, group: "Workspace" },
  { to: "/jobs", label: "Processing Monitor", icon: Cpu, group: "Workspace" },
  { to: "/analytics", label: "Analytics Studio", icon: BarChart3, group: "Intelligence" },
  { to: "/ml", label: "ML Studio", icon: BrainCircuit, group: "Intelligence" },
  { to: "/realtime", label: "Real-Time Stream", icon: Activity, group: "Intelligence" },
  { to: "/assistant", label: "AI BI Assistant", icon: Bot, group: "Intelligence" },
  { to: "/reports", label: "Reports", icon: FileSpreadsheet, group: "Governance" },
  { to: "/users", label: "User Management", icon: Users, group: "Governance" },
  { to: "/settings", label: "Company Settings", icon: Settings, group: "Governance" },
  { to: "/admin", label: "Admin Panel", icon: ShieldCheck, group: "Governance" },
];

export function AppShell() {
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const {
    theme,
    toggleTheme,
    sidebarCollapsed,
    toggleSidebar,
    previewMode,
    accessToken,
    refreshToken,
    company,
    user,
    setRolePreview,
    filters,
    updateFilters,
    clearAuthSession,
  } = useAppStore();

  const handleLogout = async () => {
    if (accessToken && !previewMode) {
      try {
        await logoutAccount(refreshToken);
      } catch {
        // Proceed with local sign-out even if server is unreachable
      }
    }
    clearAuthSession();
    navigate("/login");
  };

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: fetchSystemHealth,
    retry: false,
    refetchInterval: 30000,
  });

  const companyDatasets = PREVIEW_DATASETS.filter(
    (d) => filters.companyId === "All" || d.companyId === filters.companyId
  );

  const renderSidebarLinks = (compact: boolean) => (
    <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
      {(["Workspace", "Intelligence", "Governance"] as const).map((group) => (
        <div key={group}>
          {!compact ? (
            <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
              {group}
            </p>
          ) : null}
          <div className="space-y-1">
            {NAV_ITEMS.filter((item) => item.group === group).map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-3 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-primary/10 text-primary"
                        : "text-muted-foreground hover:bg-accent hover:text-accent-foreground",
                      compact && "justify-center px-2"
                    )
                  }
                  title={compact ? item.label : undefined}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {!compact ? <span>{item.label}</span> : null}
                </NavLink>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden border-r bg-card transition-all duration-200 lg:flex lg:flex-col",
          sidebarCollapsed ? "w-[68px]" : "w-64"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b px-4">
          {!sidebarCollapsed ? (
            <button
              type="button"
              onClick={() => navigate("/")}
              className="flex items-center gap-2 text-left"
            >
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-xs font-bold text-primary-foreground">
                DP
              </div>
              <div>
                <div className="text-sm font-bold leading-none">DataPulse</div>
                <div className="text-[10px] text-muted-foreground">Enterprise AI & Big Data</div>
              </div>
            </button>
          ) : (
            <div className="mx-auto flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-xs font-bold text-primary-foreground">
              DP
            </div>
          )}
          <button
            type="button"
            onClick={toggleSidebar}
            className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
            aria-label="Toggle sidebar"
          >
            {sidebarCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {renderSidebarLinks(sidebarCollapsed)}

        <div className="border-t p-3">
          {!sidebarCollapsed ? (
            <div className="space-y-2 rounded-lg bg-muted/50 p-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold truncate">{user.fullName}</span>
                <Badge tone="info">{user.role}</Badge>
              </div>
              {previewMode ? (
                <Select
                  aria-label="Preview role switcher"
                  value={user.role}
                  onChange={(e) => setRolePreview(e.target.value as RoleName)}
                  className="h-7 w-full text-xs"
                >
                  <option value="admin">Role: Admin</option>
                  <option value="manager">Role: Manager</option>
                  <option value="analyst">Role: Analyst</option>
                  <option value="employee">Role: Employee</option>
                  <option value="super_admin">Role: SuperAdmin</option>
                </Select>
              ) : (
                <div className="truncate text-[11px] text-muted-foreground">
                  {company?.name ?? "Authenticated Workspace"}
                </div>
              )}
              <div className="flex gap-1.5 pt-1">
                <Button
                  variant="outline"
                  size="sm"
                  className="h-7 flex-1 text-[11px]"
                  onClick={() => navigate("/onboarding")}
                >
                  <Building2 className="h-3 w-3" /> Onboard
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 text-[11px]"
                  onClick={handleLogout}
                >
                  <LogOut className="h-3 w-3" />
                </Button>
              </div>
            </div>
          ) : (
            <Button
              variant="ghost"
              size="sm"
              className="w-full"
              onClick={() => navigate("/login")}
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          )}
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenuOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileMenuOpen(false)} />
          <div className="relative z-10 flex w-64 flex-col bg-card shadow-xl">
            <div className="flex h-16 items-center justify-between border-b px-4">
              <span className="text-sm font-bold">DataPulse Enterprise</span>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderSidebarLinks(false)}
          </div>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b bg-card/95 px-4 py-3 backdrop-blur lg:px-6">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg p-1.5 hover:bg-accent lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>

            {/* Global Enterprise Filters (Company, Department, Dataset, Date Range) */}
            <div className="flex flex-wrap items-center gap-2">
              <Select
                aria-label="Company filter"
                value={filters.companyId}
                onChange={(e) =>
                  updateFilters({ companyId: e.target.value, datasetId: "All" })
                }
                className="h-8 text-xs"
              >
                {PREVIEW_COMPANIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
                <option value="All">All Tenants (Admin)</option>
              </Select>

              <Select
                aria-label="Department filter"
                value={filters.department}
                onChange={(e) => updateFilters({ department: e.target.value })}
                className="h-8 text-xs"
              >
                <option value="All">All Departments</option>
                <option value="Sales">Sales</option>
                <option value="Marketing">Marketing</option>
                <option value="Operations">Operations</option>
                <option value="Risk">Risk</option>
                <option value="HR">HR</option>
              </Select>

              <Select
                aria-label="Dataset filter"
                value={filters.datasetId}
                onChange={(e) => updateFilters({ datasetId: e.target.value })}
                className="hidden h-8 max-w-[180px] text-xs md:block"
              >
                <option value="All">All Datasets</option>
                {companyDatasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </Select>

              <Select
                aria-label="Date range filter"
                value={filters.dateRange}
                onChange={(e) =>
                  updateFilters({
                    dateRange: e.target.value as "7d" | "30d" | "90d" | "1y",
                  })
                }
                className="h-8 text-xs"
              >
                <option value="7d">Last 7 Days</option>
                <option value="30d">Last 30 Days</option>
                <option value="90d">Last 90 Days</option>
                <option value="1y">Last 12 Months</option>
              </Select>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Badge tone={healthQuery.data?.success ? "success" : "warning"}>
              {healthQuery.isLoading
                ? "Checking API..."
                : healthQuery.data?.success
                  ? "Backend Healthy"
                  : "API Offline (UI Preview)"}
            </Badge>

            <button
              type="button"
              onClick={() => navigate("/realtime")}
              className="relative rounded-lg border p-2 hover:bg-accent"
              title="Real-time anomaly alerts"
            >
              <Bell className="h-4 w-4" />
              <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-rose-500" />
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border p-2 hover:bg-accent"
              aria-label="Toggle color theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 space-y-5 p-4 lg:p-6">
          {previewMode ? (
            <ActionNotice
              tone="info"
              title="Phase 3 Interactive UI Preview Mode"
              message="Displaying clearly marked sample preview datasets while live Auth, Spark, ML, and AI endpoints are wired sequentially in Phases 4–12. Backend health status in the top bar checks /api/v1/health live."
            />
          ) : null}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
