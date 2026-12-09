import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Cpu, Database, ShieldAlert } from "lucide-react";
import {
  fetchAdminCompanies,
  fetchAuditLogs,
  fetchPermissions,
  fetchPlatformOverview,
  fetchRoles,
  fetchSubscriptionPlans,
  updateAdminCompany,
  updateRolePermissions,
} from "@/api/admin";
import { extractApiError } from "@/api/client";
import {
  ActionNotice,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  LoadingSkeleton,
  Select,
  StatCard,
} from "@/components/ui/Primitives";
import {
  PREVIEW_AUDIT_LOGS,
  PREVIEW_COMPANIES,
  PREVIEW_DATASETS,
  PREVIEW_JOBS,
} from "@/data/previewData";
import { formatBytes } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";

export default function AdminDashboardPage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode, permissions } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);
  const isSuperAdmin = !liveMode || permissions.includes("admin:platform");

  const [tab, setTab] = useState<"companies" | "audit" | "permissions">("companies");
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const overviewQuery = useQuery({
    queryKey: ["admin-overview"],
    queryFn: fetchPlatformOverview,
    enabled: liveMode && isSuperAdmin,
    retry: false,
  });

  const companiesQuery = useQuery({
    queryKey: ["admin-companies"],
    queryFn: fetchAdminCompanies,
    enabled: liveMode && isSuperAdmin,
    retry: false,
  });

  const plansQuery = useQuery({
    queryKey: ["admin-plans"],
    queryFn: fetchSubscriptionPlans,
    enabled: liveMode && isSuperAdmin,
    retry: false,
  });

  const auditQuery = useQuery({
    queryKey: ["admin-audit-logs"],
    queryFn: () => fetchAuditLogs(40),
    enabled: liveMode,
    retry: false,
  });

  const rolesQuery = useQuery({
    queryKey: ["admin-roles"],
    queryFn: fetchRoles,
    enabled: liveMode,
    retry: false,
  });

  const permsQuery = useQuery({
    queryKey: ["admin-permissions"],
    queryFn: fetchPermissions,
    enabled: liveMode,
    retry: false,
  });

  const handleCompanyChange = async (
    companyId: string,
    patch: { plan_id?: string; status?: "onboarding" | "active" | "suspended" }
  ) => {
    try {
      await updateAdminCompany(companyId, patch);
      setNotice({ tone: "success", msg: "Updated tenant company subscription/status." });
      await queryClient.invalidateQueries({ queryKey: ["admin-companies"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  const handleTogglePermission = async (
    roleId: string,
    currentCodes: string[],
    targetCode: string
  ) => {
    const next = currentCodes.includes(targetCode)
      ? currentCodes.filter((c) => c !== targetCode)
      : [...currentCodes, targetCode];
    try {
      await updateRolePermissions(roleId, next);
      setNotice({ tone: "success", msg: `Updated permissions for role.` });
      await queryClient.invalidateQueries({ queryKey: ["admin-roles"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  const totalStorageText =
    liveMode && overviewQuery.data
      ? formatBytes(overviewQuery.data.total_storage_bytes)
      : `${PREVIEW_COMPANIES.reduce((s, c) => s + c.storageUsedMb, 0)} MB`;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {isSuperAdmin ? "Platform Super-Admin Console" : "Tenant Governance & Audit Console"}
          </h1>
          <p className="text-xs text-muted-foreground">
            Manage companies, subscription quotas, RBAC permissions, and immutable security audit logs.
          </p>
        </div>
        <div className="flex gap-2">
          {isSuperAdmin ? (
            <Button
              size="sm"
              variant={tab === "companies" ? "primary" : "outline"}
              onClick={() => setTab("companies")}
            >
              Companies &amp; Plans
            </Button>
          ) : null}
          <Button
            size="sm"
            variant={tab === "audit" ? "primary" : "outline"}
            onClick={() => setTab("audit")}
          >
            Audit Logs
          </Button>
          <Button
            size="sm"
            variant={tab === "permissions" ? "primary" : "outline"}
            onClick={() => setTab("permissions")}
          >
            Permissions Matrix
          </Button>
        </div>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Admin Action" message={notice.msg} /> : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          title="Tenant Organizations"
          value={String(
            liveMode && overviewQuery.data ? overviewQuery.data.total_companies : PREVIEW_COMPANIES.length
          )}
          delta={
            liveMode && overviewQuery.data
              ? `${overviewQuery.data.active_companies} Active`
              : "Active"
          }
          deltaTone="success"
          icon={<Building2 className="h-4 w-4" />}
        />
        <StatCard
          title="Global Datasets"
          value={String(
            liveMode && overviewQuery.data ? overviewQuery.data.total_datasets : PREVIEW_DATASETS.length
          )}
          delta={totalStorageText}
          deltaTone="info"
          icon={<Database className="h-4 w-4" />}
        />
        <StatCard
          title="Active Processing Jobs"
          value={String(
            liveMode && overviewQuery.data ? overviewQuery.data.active_jobs : PREVIEW_JOBS.length
          )}
          delta="Cluster Ready"
          deltaTone="success"
          icon={<Cpu className="h-4 w-4" />}
        />
        <StatCard
          title="Audit Events"
          value={String(
            liveMode && overviewQuery.data
              ? overviewQuery.data.total_audit_logs
              : (auditQuery.data?.length ?? PREVIEW_AUDIT_LOGS.length)
          )}
          delta="Append-Only"
          deltaTone="neutral"
          icon={<ShieldAlert className="h-4 w-4" />}
        />
      </div>

      {tab === "companies" && isSuperAdmin ? (
        <Card>
          <CardHeader>
            <CardTitle>Tenant Companies &amp; Subscriptions</CardTitle>
            <CardDescription>Manage tenant status and assign subscription plans</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {liveMode && companiesQuery.isLoading ? (
              <LoadingSkeleton rows={3} />
            ) : liveMode && companiesQuery.data ? (
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Company</th>
                    <th className="py-2 pr-3">Industry</th>
                    <th className="py-2 pr-3">Plan</th>
                    <th className="py-2 pr-3">Users / Datasets</th>
                    <th className="py-2 pr-3">Storage</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {companiesQuery.data.map((c) => (
                    <tr key={c.id} className="border-b last:border-0">
                      <td className="py-3 pr-3 font-semibold">{c.name}</td>
                      <td className="py-3 pr-3 font-mono">{c.industry}</td>
                      <td className="py-3 pr-3">
                        <Select
                          className="h-7 text-xs"
                          value={c.plan_id}
                          onChange={(e) =>
                            void handleCompanyChange(c.id, { plan_id: e.target.value })
                          }
                        >
                          {(plansQuery.data ?? []).map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name}
                            </option>
                          ))}
                        </Select>
                      </td>
                      <td className="py-3 pr-3 font-mono">
                        {c.user_count} / {c.dataset_count}
                      </td>
                      <td className="py-3 pr-3 font-mono">{formatBytes(c.storage_bytes)}</td>
                      <td className="py-3">
                        <Select
                          className="h-7 text-xs"
                          value={c.status}
                          onChange={(e) =>
                            void handleCompanyChange(c.id, {
                              status: e.target.value as "onboarding" | "active" | "suspended",
                            })
                          }
                        >
                          <option value="active">active</option>
                          <option value="onboarding">onboarding</option>
                          <option value="suspended">suspended</option>
                        </Select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Company</th>
                    <th className="py-2 pr-3">Industry</th>
                    <th className="py-2 pr-3">Plan</th>
                    <th className="py-2 pr-3">Users</th>
                    <th className="py-2 pr-3">Storage</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {PREVIEW_COMPANIES.map((c) => (
                    <tr key={c.id} className="border-b last:border-0">
                      <td className="py-3 pr-3 font-semibold">{c.name}</td>
                      <td className="py-3 pr-3 font-mono">{c.industry}</td>
                      <td className="py-3 pr-3">
                        <Badge tone="info">{c.planName}</Badge>
                      </td>
                      <td className="py-3 pr-3 font-mono">{c.userCount}</td>
                      <td className="py-3 pr-3 font-mono">{c.storageUsedMb} MB</td>
                      <td className="py-3">
                        <Badge tone="success">{c.status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      ) : null}

      {tab === "audit" || !isSuperAdmin ? (
        <Card>
          <CardHeader>
            <CardTitle>Security &amp; Compliance Audit Logs</CardTitle>
            <CardDescription>
              {isSuperAdmin
                ? "Platform-wide append-only security events"
                : "Company-scoped security and operational audit events"}
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {liveMode && auditQuery.isLoading ? (
              <LoadingSkeleton rows={4} />
            ) : liveMode && auditQuery.data ? (
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Actor</th>
                    <th className="py-2 pr-3">Company</th>
                    <th className="py-2 pr-3">Action</th>
                    <th className="py-2 pr-3">IP</th>
                    <th className="py-2">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {auditQuery.data.map((log) => (
                    <tr key={log.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-3 font-mono">{log.created_at.slice(0, 19)}</td>
                      <td className="py-2.5 pr-3">{log.actor_email ?? "system"}</td>
                      <td className="py-2.5 pr-3">{log.company_name ?? "Platform"}</td>
                      <td className="py-2.5 pr-3 font-mono text-primary">{log.action}</td>
                      <td className="py-2.5 pr-3 font-mono">{log.ip_address ?? "—"}</td>
                      <td className="py-2.5 font-mono text-[11px] text-muted-foreground">
                        {JSON.stringify(log.details_json)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Timestamp</th>
                    <th className="py-2 pr-3">Actor</th>
                    <th className="py-2 pr-3">Company</th>
                    <th className="py-2 pr-3">Action</th>
                    <th className="py-2 pr-3">IP</th>
                    <th className="py-2">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {PREVIEW_AUDIT_LOGS.map((log) => (
                    <tr key={log.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-3 font-mono">{log.timestamp}</td>
                      <td className="py-2.5 pr-3">{log.actorEmail}</td>
                      <td className="py-2.5 pr-3">{log.companyName}</td>
                      <td className="py-2.5 pr-3 font-mono text-primary">{log.action}</td>
                      <td className="py-2.5 pr-3 font-mono">{log.ipAddress}</td>
                      <td className="py-2.5 text-muted-foreground">{log.details}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      ) : null}

      {tab === "permissions" ? (
        <Card>
          <CardHeader>
            <CardTitle>RBAC Role &amp; Permission Configuration</CardTitle>
            <CardDescription>
              {isSuperAdmin
                ? "Click any permission badge to toggle capability for that role"
                : "Inspect active RBAC role capabilities (SuperAdmin required to mutate system roles)"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {liveMode && rolesQuery.data && permsQuery.data ? (
              rolesQuery.data.map((role) => (
                <div key={role.id} className="rounded-xl border p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="text-sm font-bold uppercase">{role.name}</span>
                      <p className="text-xs text-muted-foreground">{role.description}</p>
                    </div>
                    <Badge tone="info">{role.permission_codes.length} permissions</Badge>
                  </div>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {permsQuery.data.map((perm) => {
                      const active = role.permission_codes.includes(perm.code);
                      return (
                        <button
                          key={perm.id}
                          type="button"
                          disabled={!isSuperAdmin}
                          onClick={() =>
                            void handleTogglePermission(role.id, role.permission_codes, perm.code)
                          }
                          className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] transition-colors ${
                            active
                              ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                              : "border-border bg-muted/40 text-muted-foreground"
                          }`}
                        >
                          {perm.code}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))
            ) : (
              <p className="text-xs text-muted-foreground">
                Sign in with a live Admin or SuperAdmin session to inspect and configure database-backed RBAC permissions.
              </p>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
