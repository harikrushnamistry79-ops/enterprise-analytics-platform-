import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, Check, Radio, Zap } from "lucide-react";
import { extractApiError } from "@/api/client";
import {
  fetchAnomalyAlerts,
  fetchRealtimeStatus,
  fetchRecentStreamEvents,
  markAlertRead,
  triggerSimulatedBurst,
} from "@/api/realtime";
import { SystemThroughputChart } from "@/components/charts/AnalyticsCharts";
import {
  ActionNotice,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  StatCard,
} from "@/components/ui/Primitives";
import { PREVIEW_STREAM_EVENTS, SYSTEM_THROUGHPUT_SERIES } from "@/data/previewData";
import { useRealtimeStream } from "@/hooks/useRealtimeStream";
import { formatCompactNumber, formatCurrency } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";

export default function RealTimePage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [bursting, setBursting] = useState(false);
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const { connectionState, liveEvents } = useRealtimeStream(accessToken, liveMode);

  const statusQuery = useQuery({
    queryKey: ["realtime-status"],
    queryFn: fetchRealtimeStatus,
    enabled: liveMode,
    retry: false,
    refetchInterval: 10000,
  });

  const eventsQuery = useQuery({
    queryKey: ["realtime-events", onlyFlagged],
    queryFn: () => fetchRecentStreamEvents(30, onlyFlagged),
    enabled: liveMode,
    retry: false,
  });

  const alertsQuery = useQuery({
    queryKey: ["realtime-alerts"],
    queryFn: () => fetchAnomalyAlerts(15),
    enabled: liveMode,
    retry: false,
  });

  const events = useMemo(() => {
    if (!liveMode) {
      return PREVIEW_STREAM_EVENTS.filter((e) => (onlyFlagged ? e.status === "flagged" : true));
    }
    const merged = [...liveEvents, ...(eventsQuery.data ?? [])];
    const dedup = Array.from(new Map(merged.map((e) => [e.id, e])).values());
    return dedup.filter((e) => (onlyFlagged ? e.status === "flagged" : true)).slice(0, 30);
  }, [liveMode, liveEvents, eventsQuery.data, onlyFlagged]);

  const handleSimulatedBurst = async () => {
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: "Preview burst notice: sign in with a live backend session to stream simulated events through Kafka/Redis Pub/Sub & WebSockets.",
      });
      return;
    }

    setBursting(true);
    setNotice(null);
    try {
      const res = await triggerSimulatedBurst(8);
      setNotice({
        tone: "success",
        msg: `Dispatched ${res.accepted_count} simulated events (${res.flagged_count} flagged anomalies) via ${res.transport}.`,
      });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["realtime-status"] }),
        queryClient.invalidateQueries({ queryKey: ["realtime-events"] }),
        queryClient.invalidateQueries({ queryKey: ["realtime-alerts"] }),
      ]);
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setBursting(false);
    }
  };

  const handleAckAlert = async (id: string) => {
    try {
      await markAlertRead(id);
      await queryClient.invalidateQueries({ queryKey: ["realtime-alerts"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Real-Time Streaming Analytics</h1>
          <p className="text-xs text-muted-foreground">
            Apache Kafka (KRaft) + Spark Structured Streaming + Redis Pub/Sub WebSocket telemetry.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={connectionState === "connected" ? "success" : "neutral"}>
            WS: {liveMode ? connectionState : "preview"}
          </Badge>
          {liveMode ? (
            <Badge tone={statusQuery.data?.kafka_connected ? "success" : "warning"}>
              Kafka: {statusQuery.data?.kafka_connected ? "Connected" : "Redis Direct Fallback"}
            </Badge>
          ) : null}
          <Button size="sm" variant="outline" onClick={() => setOnlyFlagged(!onlyFlagged)}>
            <AlertTriangle className="h-3.5 w-3.5" />
            {onlyFlagged ? "Show All Events" : "Flagged Only"}
          </Button>
          <Button size="sm" onClick={handleSimulatedBurst} disabled={bursting}>
            <Radio className="h-3.5 w-3.5" /> {bursting ? "Streaming..." : "Send Simulated Burst"}
          </Button>
        </div>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Streaming Controller" message={notice.msg} /> : null}

      {liveMode && statusQuery.data ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard
            title="Streamed Events"
            value={formatCompactNumber(statusQuery.data.total_events)}
            delta={statusQuery.data.topic}
            deltaTone="info"
            icon={<Zap className="h-4 w-4" />}
          />
          <StatCard
            title="Flagged Anomalies"
            value={String(statusQuery.data.anomaly_count)}
            delta="Live Thresholds"
            deltaTone={statusQuery.data.anomaly_count > 0 ? "danger" : "success"}
            icon={<AlertTriangle className="h-4 w-4" />}
          />
          <StatCard
            title="Streamed Volume"
            value={formatCurrency(statusQuery.data.total_amount)}
            delta="Rolling Window"
            deltaTone="success"
            icon={<Activity className="h-4 w-4" />}
          />
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Streaming Throughput & Cluster Metrics</CardTitle>
            <CardDescription>Micro-batch processing velocity and system load</CardDescription>
          </CardHeader>
          <CardContent>
            <SystemThroughputChart data={SYSTEM_THROUGHPUT_SERIES} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-emerald-500" /> Live Event Feed ({events.length})
            </CardTitle>
            <CardDescription>Simulated events are explicitly tagged</CardDescription>
          </CardHeader>
          <CardContent className="max-h-72 space-y-3 overflow-y-auto">
            {events.map((evt) => (
              <div key={evt.id} className="flex items-start justify-between gap-3 rounded-lg border p-3 text-xs">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={evt.status === "flagged" ? "danger" : "success"}>
                      {evt.status === "flagged" ? "ANOMALY" : evt.eventType}
                    </Badge>
                    <span className="font-mono text-muted-foreground">{evt.timestamp}</span>
                    {evt.isSimulated ? <Badge tone="neutral">Simulated</Badge> : null}
                  </div>
                  <p className="mt-1.5 text-muted-foreground">{evt.summary}</p>
                </div>
                <span className="font-mono font-semibold">{formatCurrency(evt.amount)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      {liveMode && (alertsQuery.data?.length ?? 0) > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Persisted Anomaly Alerts</CardTitle>
            <CardDescription>Saved in PostgreSQL notifications under tenant RLS</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {alertsQuery.data?.map((alert) => (
              <div key={alert.id} className="flex items-center justify-between gap-3 rounded-lg border p-3">
                <div>
                  <div className="flex items-center gap-2 font-semibold">
                    <Badge tone="danger">{alert.severity}</Badge>
                    <span>{alert.title}</span>
                    {alert.is_simulated ? <Badge tone="neutral">Simulated</Badge> : null}
                  </div>
                  <p className="mt-1 text-muted-foreground">{alert.message}</p>
                </div>
                {!alert.is_read ? (
                  <Button size="sm" variant="outline" onClick={() => handleAckAlert(alert.id)}>
                    <Check className="h-3.5 w-3.5" /> Acknowledge
                  </Button>
                ) : (
                  <Badge tone="success">Read</Badge>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
