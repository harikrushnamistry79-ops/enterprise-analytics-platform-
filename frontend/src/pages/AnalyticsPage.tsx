import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  fetchComparativePrescriptive,
  fetchCorrelationAnalytics,
  fetchDescriptiveAnalytics,
  fetchDiagnosticAnalytics,
  fetchTrendAnalytics,
} from "@/api/analytics";
import { extractApiError } from "@/api/client";
import { fetchDatasets } from "@/api/ingestion";
import {
  CorrelationScatterChart,
  CustomerGrowthChart,
  RevenueTrendChart,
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
  LoadingSkeleton,
  Select,
} from "@/components/ui/Primitives";
import {
  DEPARTMENT_CORRELATION_POINTS,
  PREVIEW_DATASETS,
  REVENUE_TREND_SERIES,
} from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";

type TabKey = "descriptive" | "diagnostic" | "predictive" | "prescriptive";

export default function AnalyticsPage() {
  const { accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [tab, setTab] = useState<TabKey>("descriptive");
  const [selectedDatasetId, setSelectedDatasetId] = useState("");

  const datasetsQuery = useQuery({
    queryKey: ["analytics-datasets"],
    queryFn: () => fetchDatasets(),
    enabled: liveMode,
    retry: false,
  });

  const availableDatasets = liveMode && datasetsQuery.data ? datasetsQuery.data : PREVIEW_DATASETS;
  const activeDatasetId = selectedDatasetId || availableDatasets[0]?.id || "";

  const descriptiveQuery = useQuery({
    queryKey: ["analytics-descriptive", activeDatasetId],
    queryFn: () => fetchDescriptiveAnalytics(activeDatasetId),
    enabled: Boolean(liveMode && activeDatasetId && tab === "descriptive"),
    retry: false,
  });

  const diagnosticQuery = useQuery({
    queryKey: ["analytics-diagnostic", activeDatasetId],
    queryFn: () => fetchDiagnosticAnalytics(activeDatasetId),
    enabled: Boolean(liveMode && activeDatasetId && tab === "diagnostic"),
    retry: false,
  });

  const corrQuery = useQuery({
    queryKey: ["analytics-corr", activeDatasetId],
    queryFn: () => fetchCorrelationAnalytics(activeDatasetId),
    enabled: Boolean(liveMode && activeDatasetId && tab === "diagnostic"),
    retry: false,
  });

  const trendQuery = useQuery({
    queryKey: ["analytics-trend", activeDatasetId],
    queryFn: () => fetchTrendAnalytics(activeDatasetId),
    enabled: Boolean(liveMode && activeDatasetId && tab === "predictive"),
    retry: false,
  });

  const compareQuery = useQuery({
    queryKey: ["analytics-compare", activeDatasetId],
    queryFn: () => fetchComparativePrescriptive(activeDatasetId),
    enabled: Boolean(liveMode && activeDatasetId && tab === "prescriptive"),
    retry: false,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Analytics Studio</h1>
          <p className="text-xs text-muted-foreground">
            Descriptive, diagnostic, statistical correlation, predictive trends, and prescriptive insights.
          </p>
        </div>

        <Select
          aria-label="Target analytics dataset"
          className="h-9 text-xs"
          value={activeDatasetId}
          onChange={(e) => setSelectedDatasetId(e.target.value)}
        >
          {availableDatasets.map((ds) => (
            <option key={ds.id} value={ds.id}>
              {ds.name} ({ds.department})
            </option>
          ))}
        </Select>
      </div>

      <div className="flex flex-wrap gap-2">
        {(
          [
            ["descriptive", "Descriptive & Stats"],
            ["diagnostic", "Diagnostic & Correlations"],
            ["predictive", "Predictive Trends"],
            ["prescriptive", "Comparative & Prescriptive"],
          ] as const
        ).map(([key, label]) => (
          <Button
            key={key}
            size="sm"
            variant={tab === key ? "primary" : "outline"}
            onClick={() => setTab(key)}
          >
            {label}
          </Button>
        ))}
      </div>

      {tab === "descriptive" ? (
        liveMode && descriptiveQuery.isLoading ? (
          <LoadingSkeleton rows={4} />
        ) : liveMode && descriptiveQuery.isError ? (
          <ActionNotice tone="warning" title="Analytics Error" message={extractApiError(descriptiveQuery.error)} />
        ) : liveMode && descriptiveQuery.data ? (
          <Card>
            <CardHeader>
              <CardTitle>Statistical Summary — {descriptiveQuery.data.dataset_name}</CardTitle>
              <CardDescription>
                {descriptiveQuery.data.row_count} rows · {descriptiveQuery.data.column_count} columns
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Column</th>
                    <th className="py-2 pr-3">Mean</th>
                    <th className="py-2 pr-3">Median</th>
                    <th className="py-2 pr-3">Std Dev</th>
                    <th className="py-2 pr-3">Min / Max</th>
                    <th className="py-2">Skewness</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(descriptiveQuery.data.numeric_stats).map(([col, st]) => (
                    <tr key={col} className="border-b last:border-0 font-mono">
                      <td className="py-2.5 pr-3 font-sans font-semibold">{col}</td>
                      <td className="py-2.5 pr-3">{st.mean}</td>
                      <td className="py-2.5 pr-3">{st.median}</td>
                      <td className="py-2.5 pr-3">{st.std}</td>
                      <td className="py-2.5 pr-3">
                        {st.min} / {st.max}
                      </td>
                      <td className="py-2.5">{st.skewness}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Revenue Trend Analysis</CardTitle>
                <CardDescription>6-month Gold-layer performance curve (Sample Preview)</CardDescription>
              </CardHeader>
              <CardContent>
                <RevenueTrendChart data={REVENUE_TREND_SERIES} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Comparative Customer Growth</CardTitle>
                <CardDescription>Monthly cohort expansion across departments (Sample Preview)</CardDescription>
              </CardHeader>
              <CardContent>
                <CustomerGrowthChart data={REVENUE_TREND_SERIES} />
              </CardContent>
            </Card>
          </div>
        )
      ) : null}

      {tab === "diagnostic" ? (
        liveMode && (diagnosticQuery.isLoading || corrQuery.isLoading) ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>
                  {corrQuery.data?.x_label && corrQuery.data?.y_label
                    ? `Correlation: ${corrQuery.data.x_label} vs ${corrQuery.data.y_label}`
                    : "Spend vs. Revenue Correlation (r = 0.94)"}
                </CardTitle>
                <CardDescription>Pearson correlation diagnostic across numeric features</CardDescription>
              </CardHeader>
              <CardContent>
                <CorrelationScatterChart
                  data={
                    liveMode && corrQuery.data?.scatter_points.length
                      ? corrQuery.data.scatter_points
                      : DEPARTMENT_CORRELATION_POINTS
                  }
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Diagnostic Drivers & Statistical Outliers</CardTitle>
                <CardDescription>IQR & Z-score variance detection</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {liveMode && diagnosticQuery.data ? (
                  diagnosticQuery.data.drivers.map((drv, idx) => (
                    <div key={idx} className="rounded-lg border p-3">
                      {drv}
                    </div>
                  ))
                ) : (
                  <>
                    <div className="rounded-lg border p-3">
                      <div className="flex justify-between font-semibold">
                        <span>September Dip Root Cause</span>
                        <Badge tone="warning">-4.0% MoM</Badge>
                      </div>
                      <p className="mt-1 text-muted-foreground">
                        Driven by stockouts in North America Electronics SKU tier.
                      </p>
                    </div>
                    <div className="rounded-lg border p-3">
                      <div className="flex justify-between font-semibold">
                        <span>Q4 Surge Attribution</span>
                        <Badge tone="success">+13.8% MoM</Badge>
                      </div>
                      <p className="mt-1 text-muted-foreground">
                        Repeat loyalty cohort purchases rose 21% after automated discount clustering.
                      </p>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        )
      ) : null}

      {tab === "predictive" ? (
        <Card>
          <CardHeader>
            <CardTitle>Forward Linear & Seasonal Trend Projection</CardTitle>
            <CardDescription>
              {liveMode && trendQuery.data?.metric_column
                ? `Metric: ${trendQuery.data.metric_column} (slope ${trendQuery.data.slope_per_period}/period)`
                : "Forecasted metric horizon (Sample Preview)"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <RevenueTrendChart
              data={
                liveMode && trendQuery.data?.historical_and_forecast.length
                  ? trendQuery.data.historical_and_forecast
                  : REVENUE_TREND_SERIES
              }
            />
          </CardContent>
        </Card>
      ) : null}

      {tab === "prescriptive" ? (
        <div className="space-y-6">
          {liveMode && compareQuery.data && compareQuery.data.groups.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle>
                  Comparative Breakdown by {compareQuery.data.group_column}
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-3">Segment</th>
                      <th className="py-2 pr-3">Count</th>
                      <th className="py-2 pr-3">Total Metric</th>
                      <th className="py-2 pr-3">Average</th>
                      <th className="py-2">Share</th>
                    </tr>
                  </thead>
                  <tbody>
                    {compareQuery.data.groups.map((g) => (
                      <tr key={g.group} className="border-b last:border-0 font-mono">
                        <td className="py-2.5 pr-3 font-sans font-semibold">{g.group}</td>
                        <td className="py-2.5 pr-3">{g.count}</td>
                        <td className="py-2.5 pr-3">{g.total_metric ?? "—"}</td>
                        <td className="py-2.5 pr-3">{g.avg_metric ?? "—"}</td>
                        <td className="py-2.5">{g.share_pct ?? 0}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          ) : null}

          <div className="grid gap-4 md:grid-cols-3">
            {(
              liveMode && compareQuery.data?.recommendations.length
                ? compareQuery.data.recommendations
                : [
                    {
                      title: "Reallocate +15% Ad Spend to High-LTV Cohort",
                      impact: "Est. +$42,000 monthly revenue",
                      confidence: "High (91%)",
                    },
                    {
                      title: "Trigger Proactive Retention Offer for At-Risk Accounts",
                      impact: "Est. -3.2% churn reduction",
                      confidence: "High (88%)",
                    },
                    {
                      title: "Increase Warehouse Reorder Buffer for Top SKUs",
                      impact: "Avoid ~1,400 lost units",
                      confidence: "Medium (79%)",
                    },
                  ]
            ).map((rec) => (
              <Card key={rec.title}>
                <CardContent className="space-y-2 p-5">
                  <Badge tone="success">{rec.confidence}</Badge>
                  <h4 className="text-sm font-semibold">{rec.title}</h4>
                  <p className="text-xs text-muted-foreground">{rec.impact}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
