import { type FormEvent, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, RefreshCw, Square } from "lucide-react";
import { extractApiError } from "@/api/client";
import { fetchDatasets } from "@/api/ingestion";
import { cancelProcessingJob, fetchProcessingJobs, triggerSparkBatchJob } from "@/api/jobs";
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
} from "@/components/ui/Primitives";
import { PREVIEW_DATASETS, PREVIEW_JOBS } from "@/data/previewData";
import { formatDurationMs, formatNumber } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";

export default function ProcessingMonitorPage() {
  const queryClient = useQueryClient();
  const { filters, accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [statusFilter, setStatusFilter] = useState("All");
  const [targetDatasetId, setTargetDatasetId] = useState("");
  const [missingStrategy, setMissingStrategy] = useState<"auto" | "drop" | "keep">("auto");
  const [deduplicate, setDeduplicate] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const jobsQuery = useQuery({
    queryKey: ["processing-jobs", statusFilter],
    queryFn: () => fetchProcessingJobs(statusFilter),
    enabled: liveMode,
    retry: false,
    refetchInterval: (query) => {
      const hasActive = query.state.data?.some((j) => j.status === "queued" || j.status === "running");
      return hasActive ? 4000 : false;
    },
  });

  const datasetsQuery = useQuery({
    queryKey: ["datasets-for-jobs"],
    queryFn: () => fetchDatasets(),
    enabled: liveMode,
    retry: false,
  });

  const availableDatasets = liveMode && datasetsQuery.data ? datasetsQuery.data : PREVIEW_DATASETS;
  const effectiveDatasetId = targetDatasetId || availableDatasets[0]?.id || "";

  const jobs = useMemo(() => {
    if (liveMode && jobsQuery.data) return jobsQuery.data;
    return PREVIEW_JOBS.filter((job) => {
      if (filters.companyId !== "All" && job.companyId !== filters.companyId) return false;
      if (statusFilter !== "All" && job.status !== statusFilter) return false;
      return true;
    });
  }, [liveMode, jobsQuery.data, filters.companyId, statusFilter]);

  const handleTrigger = async (e: FormEvent) => {
    e.preventDefault();
    if (!effectiveDatasetId) {
      setNotice({ tone: "warning", msg: "Upload a dataset first before running a PySpark batch job." });
      return;
    }
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `PySpark Bronze->Silver->Gold pipeline validated locally for dataset ${effectiveDatasetId} (missing=${missingStrategy}, dedup=${deduplicate}). Sign in to execute via Celery & Spark.`,
      });
      return;
    }

    setSubmitting(true);
    setNotice(null);
    try {
      const job = await triggerSparkBatchJob(effectiveDatasetId, {
        missing_strategy: missingStrategy,
        deduplicate,
      });
      setNotice({
        tone: "success",
        msg: `Queued PySpark batch job ${job.id} (${job.datasetName ?? effectiveDatasetId}).`,
      });
      await queryClient.invalidateQueries({ queryKey: ["processing-jobs"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    try {
      await cancelProcessingJob(jobId);
      setNotice({ tone: "info", msg: `Cancelled job ${jobId}.` });
      await queryClient.invalidateQueries({ queryKey: ["processing-jobs"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Data Processing Monitor</h1>
          <p className="text-xs text-muted-foreground">
            Execute PySpark Medallion pipelines (Bronze -&gt; Silver -&gt; Gold) and track job telemetry.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="h-9 text-xs">
            <option value="All">All Statuses</option>
            <option value="queued">Queued</option>
            <option value="running">Running</option>
            <option value="succeeded">Succeeded</option>
            <option value="failed">Failed</option>
            <option value="cancelled">Cancelled</option>
          </Select>
          {liveMode ? (
            <Button size="sm" variant="outline" onClick={() => jobsQuery.refetch()}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </Button>
          ) : null}
        </div>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Job Orchestrator" message={notice.msg} /> : null}

      <Card>
        <CardHeader>
          <CardTitle>Launch PySpark Batch Pipeline</CardTitle>
          <CardDescription>
            Normalizes columns, handles missing values, deduplicates rows, scores quality, and materializes Silver/Gold Parquet
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleTrigger} className="grid gap-3 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium">Dataset</label>
              <Select
                className="w-full"
                value={effectiveDatasetId}
                onChange={(e) => setTargetDatasetId(e.target.value)}
              >
                {availableDatasets.map((ds) => (
                  <option key={ds.id} value={ds.id}>
                    {ds.name} ({ds.fileFormat} · {ds.status})
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Missing Value Strategy</label>
              <Select
                className="w-full"
                value={missingStrategy}
                onChange={(e) => setMissingStrategy(e.target.value as "auto" | "drop" | "keep")}
              >
                <option value="auto">Auto Impute (Median / Unknown)</option>
                <option value="drop">Drop Rows With Nulls</option>
                <option value="keep">Preserve Nulls</option>
              </Select>
            </div>
            <div className="flex flex-col justify-end gap-2">
              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={deduplicate}
                  onChange={(e) => setDeduplicate(e.target.checked)}
                />
                Remove Duplicates
              </label>
              <Button type="submit" disabled={submitting}>
                <Play className="h-3.5 w-3.5" /> {submitting ? "Queuing..." : "Run Spark Pipeline"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Execution Queue ({jobs.length})</CardTitle>
          <CardDescription>Throughput, dropped duplicate/blank rows, and runtime telemetry</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {liveMode && jobsQuery.isLoading ? (
            <LoadingSkeleton rows={4} />
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Job / Dataset</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Engine</th>
                  <th className="py-2 pr-3">In / Out / Dropped</th>
                  <th className="py-2 pr-3">Duration</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr key={job.id} className="border-b last:border-0">
                    <td className="py-3 pr-3">
                      <div className="font-semibold">{job.datasetName}</div>
                      {job.errorMessage ? (
                        <div className="mt-0.5 text-[11px] text-rose-500">{job.errorMessage}</div>
                      ) : null}
                    </td>
                    <td className="py-3 pr-3 font-mono">{job.jobType}</td>
                    <td className="py-3 pr-3">{job.engine}</td>
                    <td className="py-3 pr-3 font-mono">
                      {formatNumber(job.recordsIn)} / {formatNumber(job.recordsOut)} /{" "}
                      <span className="text-amber-500">{formatNumber(job.recordsDropped)}</span>
                    </td>
                    <td className="py-3 pr-3 font-mono">{formatDurationMs(job.durationMs)}</td>
                    <td className="py-3 pr-3">
                      <Badge
                        tone={
                          job.status === "succeeded"
                            ? "success"
                            : job.status === "running" || job.status === "queued"
                              ? "info"
                              : "danger"
                        }
                      >
                        {job.status}
                      </Badge>
                    </td>
                    <td className="py-3 text-right">
                      {liveMode && (job.status === "queued" || job.status === "running") ? (
                        <Button size="sm" variant="ghost" onClick={() => handleCancel(job.id)}>
                          <Square className="h-3 w-3 text-rose-500" /> Cancel
                        </Button>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
