import { type FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Server } from "lucide-react";
import { updateCurrentCompany } from "@/api/auth";
import { extractApiError, fetchSystemHealth } from "@/api/client";
import {
  ActionNotice,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Select,
} from "@/components/ui/Primitives";
import { INDUSTRIES } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";
import type { IndustryType } from "@/types/platform";

export default function CompanySettingsPage() {
  const { accessToken, previewMode, company } = useAppStore();
  const [companyName, setCompanyName] = useState(company?.name || "Apex Retail Corp");
  const [industry, setIndustry] = useState<IndustryType>(company?.industry || "retail_ecommerce");
  const [savedMsg, setSavedMsg] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const healthQuery = useQuery({
    queryKey: ["settings-backend-health"],
    queryFn: fetchSystemHealth,
    retry: false,
  });

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    if (!accessToken || previewMode) {
      setSavedMsg({
        tone: "info",
        msg: `Settings validated locally for ${companyName}. Sign in to update PostgreSQL directly.`,
      });
      return;
    }

    try {
      await updateCurrentCompany({ name: companyName, industry });
      setSavedMsg({ tone: "success", msg: `Updated company profile for ${companyName}.` });
    } catch (err) {
      setSavedMsg({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Company Settings & Infrastructure Diagnostics</h1>
        <p className="text-xs text-muted-foreground">
          Configure tenant preferences and verify live Phase 2 backend connectivity.
        </p>
      </div>

      {savedMsg ? <ActionNotice tone={savedMsg.tone} title="Settings" message={savedMsg.msg} /> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Tenant Profile</CardTitle>
            <CardDescription>Organization identity and industry template configuration</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium">Company Name</label>
                <Input value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Industry Template</label>
                <Select
                  className="w-full"
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value as IndustryType)}
                >
                  {INDUSTRIES.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.label}
                    </option>
                  ))}
                </Select>
              </div>
              <Button type="submit">Save Settings</Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Server className="h-4 w-4 text-primary" /> Live Backend Health (`/api/v1/health`)
              </CardTitle>
              <CardDescription>Real HTTP check against FastAPI, Postgres, Mongo, Redis & MinIO</CardDescription>
            </div>
            <Button size="sm" variant="outline" onClick={() => healthQuery.refetch()}>
              <RefreshCw className="h-3.5 w-3.5" /> Re-check
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {healthQuery.isLoading ? (
              <p className="text-muted-foreground">Checking FastAPI health endpoint...</p>
            ) : healthQuery.isError ? (
              <ActionNotice
                tone="warning"
                title="FastAPI Unreachable"
                message="Start FastAPI (`uvicorn app.main:app --reload`) and Docker services from Phase 2 to see live health telemetry here."
              />
            ) : (
              Object.entries(healthQuery.data?.data.services ?? {}).map(([svc, state]) => (
                <div key={svc} className="flex items-center justify-between rounded-lg border p-2.5">
                  <span className="font-mono font-semibold uppercase">{svc}</span>
                  <Badge tone={state === "up" ? "success" : "danger"}>{state}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
