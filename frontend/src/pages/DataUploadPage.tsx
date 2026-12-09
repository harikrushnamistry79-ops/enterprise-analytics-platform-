import { type ChangeEvent, type FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { DatabaseZap, FileUp, Globe, Radio, RefreshCw } from "lucide-react";
import { extractApiError } from "@/api/client";
import {
  createDataSource,
  fetchDataSources,
  fetchUploadHistory,
  syncDataSource,
  uploadDatasetFile,
} from "@/api/ingestion";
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
import { PREVIEW_DATASETS } from "@/data/previewData";
import { formatBytes } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";

const ALLOWED_EXT = [".csv", ".xlsx", ".json"];

export default function DataUploadPage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [activeTab, setActiveTab] = useState<"file" | "database" | "api" | "kafka">("file");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [department, setDepartment] = useState("Sales");
  const [isSimulated, setIsSimulated] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ tone: "info" | "warning" | "success"; msg: string } | null>(null);

  // External Connector form fields
  const [sourceName, setSourceName] = useState("ERP Sales Replica");
  const [dbHost, setDbHost] = useState("");
  const [dbPort, setDbPort] = useState("5432");
  const [dbName, setDbName] = useState("");
  const [dbUser, setDbUser] = useState("");
  const [dbPassword, setDbPassword] = useState("");
  const [dbTable, setDbTable] = useState("");
  const [apiUrl, setApiUrl] = useState("https://api.example.com/v1/orders");

  const historyQuery = useQuery({
    queryKey: ["ingest-history"],
    queryFn: fetchUploadHistory,
    enabled: liveMode,
    retry: false,
  });

  const sourcesQuery = useQuery({
    queryKey: ["ingest-sources"],
    queryFn: fetchDataSources,
    enabled: liveMode,
    retry: false,
  });

  const historyItems = liveMode && historyQuery.data ? historyQuery.data : PREVIEW_DATASETS;

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] ?? null;
    setFeedback(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!ALLOWED_EXT.some((ext) => lower.endsWith(ext))) {
      setFeedback({ tone: "warning", msg: "Unsupported format. Allowed extensions: CSV, XLSX, JSON." });
      setSelectedFile(null);
      return;
    }
    setSelectedFile(file);
  };

  const handleUploadSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setFeedback({ tone: "warning", msg: "Select a valid CSV, XLSX, or JSON file first." });
      return;
    }
    if (!liveMode) {
      setFeedback({
        tone: "info",
        msg: `Validated "${selectedFile.name}" (${formatBytes(selectedFile.size)}) locally. Sign in with an Analyst/Admin account to upload directly to MinIO Bronze & PostgreSQL.`,
      });
      return;
    }

    setSubmitting(true);
    setFeedback(null);
    try {
      const created = await uploadDatasetFile({
        file: selectedFile,
        department,
        isSimulated,
      });
      setFeedback({
        tone: "success",
        msg: `Uploaded "${created.name}" (${created.rowCount} rows, Quality ${created.qualityScore ?? "—"}%) to MinIO Bronze.`,
      });
      setSelectedFile(null);
      await queryClient.invalidateQueries({ queryKey: ["ingest-history"] });
      await queryClient.invalidateQueries({ queryKey: ["datasets-catalog"] });
    } catch (err) {
      setFeedback({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCreateSource = async (e: FormEvent, type: "postgres" | "rest_api") => {
    e.preventDefault();
    if (!liveMode) {
      setFeedback({
        tone: "info",
        msg: `${type.toUpperCase()} configuration validated locally. Sign in to encrypt and store connectors.`,
      });
      return;
    }

    setSubmitting(true);
    setFeedback(null);
    try {
      const config =
        type === "postgres"
          ? {
              host: dbHost,
              port: Number(dbPort || 5432),
              database: dbName,
              username: dbUser,
              password: dbPassword,
              table: dbTable,
              department,
            }
          : { url: apiUrl, department };

      const created = await createDataSource({
        name: sourceName,
        source_type: type,
        config,
      });
      setFeedback({ tone: "success", msg: `Saved encrypted connector "${created.name}".` });
      await queryClient.invalidateQueries({ queryKey: ["ingest-sources"] });
    } catch (err) {
      setFeedback({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSyncSource = async (sourceId: string) => {
    setFeedback(null);
    try {
      const ds = await syncDataSource(sourceId);
      setFeedback({
        tone: "success",
        msg: `Synced external snapshot "${ds.name}" (${ds.rowCount} rows).`,
      });
      await queryClient.invalidateQueries({ queryKey: ["ingest-history"] });
      await queryClient.invalidateQueries({ queryKey: ["ingest-sources"] });
    } catch (err) {
      setFeedback({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Ingestion Hub</h1>
        <p className="text-xs text-muted-foreground">
          Ingest structured files into MinIO Bronze, register encrypted DB/API connectors, or view Kafka event endpoints.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: "file", label: "CSV / Excel / JSON Upload", icon: FileUp },
          { id: "database", label: "PostgreSQL Connector", icon: DatabaseZap },
          { id: "api", label: "REST API Integration", icon: Globe },
          { id: "kafka", label: "Kafka Stream Endpoint", icon: Radio },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <Button
              key={tab.id}
              variant={activeTab === tab.id ? "primary" : "outline"}
              size="sm"
              onClick={() => {
                setActiveTab(tab.id as typeof activeTab);
                setFeedback(null);
              }}
            >
              <Icon className="h-4 w-4" /> {tab.label}
            </Button>
          );
        })}
      </div>

      {feedback ? <ActionNotice tone={feedback.tone} title="Ingestion Status" message={feedback.msg} /> : null}

      {activeTab === "file" ? (
        <Card>
          <CardHeader>
            <CardTitle>Upload Dataset File</CardTitle>
            <CardDescription>Max 200 MB per HTTP upload. Validated by extension, magic bytes, and schema profiling.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUploadSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">Department Owner</label>
                  <Select className="w-full" value={department} onChange={(e) => setDepartment(e.target.value)}>
                    <option value="Sales">Sales</option>
                    <option value="Marketing">Marketing</option>
                    <option value="Operations">Operations</option>
                    <option value="Risk">Risk</option>
                    <option value="HR">HR</option>
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Dataset File (CSV, XLSX, JSON)</label>
                  <Input type="file" accept=".csv,.xlsx,.json" onChange={handleFileChange} />
                </div>
              </div>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={isSimulated}
                  onChange={(e) => setIsSimulated(e.target.checked)}
                />
                Tag this dataset as simulated/synthetic test data
              </label>
              {selectedFile ? (
                <div className="rounded-lg border bg-muted/40 p-3 text-xs">
                  Ready: <span className="font-semibold">{selectedFile.name}</span> ({formatBytes(selectedFile.size)})
                </div>
              ) : null}
              <Button type="submit" disabled={submitting}>
                {submitting ? "Uploading & Profiling..." : "Upload & Profile Dataset"}
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {activeTab === "database" ? (
        <Card>
          <CardHeader>
            <CardTitle>External PostgreSQL Connector</CardTitle>
            <CardDescription>Credentials are encrypted at rest with Fernet AES before sync.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => handleCreateSource(e, "postgres")} className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium">Connector Name</label>
                <Input value={sourceName} onChange={(e) => setSourceName(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Host</label>
                <Input value={dbHost} onChange={(e) => setDbHost(e.target.value)} placeholder="db.company.com" required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Port</label>
                <Input value={dbPort} onChange={(e) => setDbPort(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Database</label>
                <Input value={dbName} onChange={(e) => setDbName(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Username</label>
                <Input value={dbUser} onChange={(e) => setDbUser(e.target.value)} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">Password</label>
                <Input type="password" value={dbPassword} onChange={(e) => setDbPassword(e.target.value)} required />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium">Table Name</label>
                <Input value={dbTable} onChange={(e) => setDbTable(e.target.value)} placeholder="orders" required />
              </div>
              <div className="flex items-end">
                <Button type="submit" className="w-full" disabled={submitting}>
                  Save Encrypted Connector
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {activeTab === "api" ? (
        <Card>
          <CardHeader>
            <CardTitle>REST API Data Integration</CardTitle>
            <CardDescription>SSRF-validated HTTPS JSON pull into the Bronze layer.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => handleCreateSource(e, "rest_api")} className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-xs font-medium">Connector Name</label>
                <Input value={sourceName} onChange={(e) => setSourceName(e.target.value)} required />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium">Endpoint URL</label>
                <Input value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} required />
              </div>
              <div className="sm:col-span-3">
                <Button type="submit" disabled={submitting}>Register API Pull Source</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {activeTab === "kafka" ? (
        <Card>
          <CardHeader>
            <CardTitle>Kafka Real-Time Event Ingestion</CardTitle>
            <CardDescription>Stream JSON events to Apache Kafka KRaft (wired in Phase 7).</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="rounded-lg border bg-muted/40 p-3 font-mono">
              POST /api/v1/ingest/events · Topic: tenant.events · Partition Key: company_id
            </div>
          </CardContent>
        </Card>
      ) : null}

      {liveMode && (sourcesQuery.data?.length ?? 0) > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Configured External Connectors</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {sourcesQuery.data?.map((src) => (
              <div key={src.id} className="flex items-center justify-between rounded-lg border p-3">
                <div>
                  <div className="font-semibold">{src.name}</div>
                  <div className="font-mono text-[11px] text-muted-foreground">{src.masked_target}</div>
                </div>
                <Button size="sm" variant="outline" onClick={() => handleSyncSource(src.id)}>
                  <RefreshCw className="h-3.5 w-3.5" /> Sync Now
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Recent Upload & Sync History</CardTitle>
          <CardDescription>
            {liveMode ? "Live tenant datasets from PostgreSQL & MinIO" : "Sample preview catalog"}
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="py-2 pr-4">Dataset</th>
                <th className="py-2 pr-4">Format</th>
                <th className="py-2 pr-4">Department</th>
                <th className="py-2 pr-4">Size</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {historyItems.map((ds) => (
                <tr key={ds.id} className="border-b last:border-0">
                  <td className="py-2.5 pr-4 font-medium">{ds.name}</td>
                  <td className="py-2.5 pr-4">{ds.fileFormat}</td>
                  <td className="py-2.5 pr-4">{ds.department}</td>
                  <td className="py-2.5 pr-4 font-mono">{formatBytes(ds.sizeBytes)}</td>
                  <td className="py-2.5">
                    <Badge tone={ds.status === "ready" ? "success" : "info"}>{ds.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
