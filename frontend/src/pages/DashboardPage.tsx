import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, BrainCircuit, Cpu, Database, DollarSign, Gauge, Layers, Sparkles } from "lucide-react";
import { fetchDashboardOverview } from "@/api/analytics";
import { extractApiError } from "@/api/client";
import {
  CustomerGrowthChart,
  RevenueTrendChart,
  SystemThroughputChart,
} from "@/components/charts/AnalyticsCharts";
import {
  ActionNotice,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  LoadingSkeleton,
  StatCard,
} from "@/components/ui/Primitives";
import {
  PREVIEW_DATASETS,
  PREVIEW_JOBS,
  PREVIEW_ML_MODELS,
  PREVIEW_STREAM_EVENTS,
  REVENUE_TREND_SERIES,
  SYSTEM_THROUGHPUT_SERIES,
} from "@/data/previewData";
import { formatCompactNumber, formatCurrency } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";

const DATE_MULTIPLIER: Record<"7d" | "30d" | "90d" | "1y", number> = {
  "7d": 0.25,
  "30d": 1,
  "90d": 2.8,
  "1y": 11.4,
};

export default function DashboardPage() {
  const navigate = useNavigate();
  const { filters, accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const liveQuery = useQuery({
    queryKey: ["dashboard-overview", filters.dateRange, filters.department, filters.datasetId],
    queryFn: () =>
      fetchDashboardOverview({
        date_range: filters.dateRange,
        department: filters.department,
        dataset_id: filters.datasetId,
      }),
    enabled: liveMode,
    retry: false,
  });

  const filteredPreviewDatasets = useMemo(() => {
    return PREVIEW_DATASETS.filter((ds) => {
      if (filters.companyId !== "All" && ds.companyId !== filters.companyId) return false;
      if (filters.department !== "All" && ds.department !== filters.department) return false;
      if (filters.datasetId !== "All" && ds.id !== filters.datasetId) return false;
      return true;
    });
  }, [filters]);

  const filteredPreviewJobs = useMemo(() => {
    return PREVIEW_JOBS.filter(
      (job) => filters.companyId === "All" || job.companyId === filters.companyId
    );
  }, [filters.companyId]);

  const filteredPreviewEvents = useMemo(() => {
    return PREVIEW_STREAM_EVENTS.filter((evt) => {
      if (filters.companyId !== "All" && evt.companyId !== filters.companyId) return false;
      if (filters.department !== "All" && evt.department !== filters.department) return false;
      return true;
    });
  }, [filters.companyId, filters.department]);

  if (liveMode && liveQuery.isLoading) {
    return <LoadingSkeleton rows={6} />;
  }

  if (liveMode && liveQuery.isError) {
    return <ActionNotice tone="warning" title="Dashboard Error" message={extractApiError(liveQuery.error)} />;
  }

  if (liveMode && liveQuery.data && liveQuery.data.kpis.total_datasets === 0) {
    return (
      <EmptyState
        title="Welcome to Your Isolated Workspace"
        description="No datasets ingested for this filter window yet. Upload your first CSV, Excel, or JSON dataset to unlock PySpark metrics and dashboards."
        action={<Button onClick={() => navigate("/ingest")}>Upload First Dataset</Button>}
      />
    );
  }

  if (!liveMode && filteredPreviewDatasets.length === 0) {
    return (
      <EmptyState
        title="No Datasets Match Current Filters"
        description="Try widening the Department, Dataset, or Company filter in the top bar."
      />
    );
  }

  const live = liveMode ? liveQuery.data : null;
  const scale = DATE_MULTIPLIER[filters.dateRange];

  const kpis = live
    ? live.kpis
    : {
        total_records_processed: filteredPreviewDatasets.reduce((sum, d) => sum + d.rowCount, 0),
        total_datasets: filteredPreviewDatasets.length,
        active_processing_jobs: filteredPreviewJobs.filter(
          (j) => j.status === "running" || j.status === "queued"
        ).length,
        processing_speed_rows_per_sec: 64300,
        data_quality_score: Number(
          (
            filteredPreviewDatasets.reduce((sum, d) => sum + (d.qualityScore ?? 0), 0) /
            Math.max(1, filteredPreviewDatasets.length)
          ).toFixed(1)
        ),
        business_revenue: Math.round(
          489000 * scale * Math.max(0.35, filteredPreviewDatasets.length / 3)
        ),
      };

  const revenueSeries = live
    ? live.revenue_trend.length > 0
      ? live.revenue_trend
      : [{ month: "Current", revenue: kpis.business_revenue, forecast: kpis.business_revenue }]
    : REVENUE_TREND_SERIES.map((pt) => ({
        ...pt,
        revenue: Math.round(pt.revenue * (scale === 0.25 ? 0.35 : scale > 2 ? 1.4 : 1)),
        forecast: Math.round(pt.forecast * (scale === 0.25 ? 0.35 : scale > 2 ? 1.4 : 1)),
      }));

  const growthSeries = live
    ? live.customer_growth.length > 0
      ? live.customer_growth
      : [{ month: "Current", customers: kpis.total_records_processed }]
    : REVENUE_TREND_SERIES;

  const perfSeries = live
    ? live.system_performance.length > 0
      ? live.system_performance
      : [{ time: "Now", rowsPerSec: kpis.processing_speed_rows_per_sec, cpuPct: 22, kafkaLag: 0 }]
    : SYSTEM_THROUGHPUT_SERIES;

  const mlModels = live ? live.ml_models : PREVIEW_ML_MODELS.slice(0, 3);
  const events = live ? live.recent_alerts : filteredPreviewEvents;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Enterprise Overview Dashboard</h1>
          <p className="text-xs text-muted-foreground">
            Unified KPIs across PySpark pipelines, Kafka streams, data quality, and ML predictions.
          </p>
        </div>
        {live ? (
          <Badge tone={live.cached ? "info" : "success"}>
            {live.cached ? "Live API · Redis Cached" : "Live API · Fresh Postgres"}
          </Badge>
        ) : (
          <Badge tone="warning">Simulated Sample Telemetry</Badge>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
        <StatCard
          title="Total Records Processed"
          value={formatCompactNumber(kpis.total_records_processed)}
          delta="Lakehouse"
          deltaTone="success"
          subtitle="Bronze / Silver / Gold"
          icon={<Layers className="h-4 w-4" />}
        />
        <StatCard
          title="Total Datasets"
          value={String(kpis.total_datasets)}
          delta="Active"
          deltaTone="info"
          subtitle="MinIO S3A"
          icon={<Database className="h-4 w-4" />}
        />
        <StatCard
          title="Active Processing Jobs"
          value={String(kpis.active_processing_jobs)}
          delta={kpis.active_processing_jobs > 0 ? "Running" : "Idle"}
          deltaTone={kpis.active_processing_jobs > 0 ? "info" : "neutral"}
          subtitle="PySpark / Celery"
          icon={<Cpu className="h-4 w-4" />}
        />
        <StatCard
          title="Processing Speed"
          value={`${formatCompactNumber(kpis.processing_speed_rows_per_sec)}/s`}
          delta="Avg Throughput"
          deltaTone="success"
          subtitle="Rows per sec"
          icon={<Gauge className="h-4 w-4" />}
        />
        <StatCard
          title="Data Quality Score"
          value={`${kpis.data_quality_score}%`}
          delta={kpis.data_quality_score >= 90 ? "Healthy" : "Needs Clean"}
          deltaTone={kpis.data_quality_score >= 90 ? "success" : "warning"}
          subtitle="Completeness & Valid"
          icon={<Sparkles className="h-4 w-4" />}
        />
        <StatCard
          title="Business Revenue"
          value={formatCurrency(kpis.business_revenue)}
          delta={`Window: ${filters.dateRange}`}
          deltaTone="success"
          subtitle="Gold Metric Sum"
          icon={<DollarSign className="h-4 w-4" />}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-7">
        <Card className="lg:col-span-4">
          <CardHeader>
            <CardTitle>Sales Trends & Forecast</CardTitle>
            <CardDescription>Aggregated business metric vs projected trend</CardDescription>
          </CardHeader>
          <CardContent>
            <RevenueTrendChart data={revenueSeries} />
          </CardContent>
        </Card>

        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>{live ? "Ingested Record Volume" : "Customer Growth"}</CardTitle>
            <CardDescription>Cohort volume across selected filter window</CardDescription>
          </CardHeader>
          <CardContent>
            <CustomerGrowthChart data={growthSeries} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-primary" /> ML Prediction Results
            </CardTitle>
            <CardDescription>Deployed models for this tenant</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {mlModels.length === 0 ? (
              <p className="text-xs text-muted-foreground">No ML models trained yet. Visit ML Studio.</p>
            ) : (
              mlModels.map((model) => (
                <div key={model.id} className="rounded-lg border p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold">
                    <span>{model.name}</span>
                    <Badge tone="success">v{model.version}</Badge>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-muted-foreground">
                    <span>{model.algorithm}</span>
                    <span className="font-mono">
                      {Object.entries(model.metrics)
                        .slice(0, 2)
                        .map(([k, v]) => `${k.toUpperCase()}: ${v}`)
                        .join(" · ")}
                    </span>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-500" /> Real-Time Activity
            </CardTitle>
            <CardDescription>Recent stream events & anomaly alerts</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {events.length === 0 ? (
              <p className="text-xs text-muted-foreground">No recent streaming alerts.</p>
            ) : (
              events.map((evt) => (
                <div key={evt.id} className="flex items-start justify-between gap-2 rounded-lg border p-3 text-xs">
                  <div>
                    <div className="flex items-center gap-2">
                      <Badge tone={evt.status === "flagged" ? "danger" : "neutral"}>
                        {evt.eventType}
                      </Badge>
                      <span className="font-mono text-[11px] text-muted-foreground">{evt.timestamp}</span>
                    </div>
                    <p className="mt-1 text-muted-foreground">{evt.summary}</p>
                  </div>
                  <span className="font-mono font-semibold">{formatCurrency(evt.amount)}</span>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>System Performance</CardTitle>
            <CardDescription>Spark job throughput (rows/sec) & cluster utilization</CardDescription>
          </CardHeader>
          <CardContent>
            <SystemThroughputChart data={perfSeries} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
