import { type FormEvent, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bot, Send, ShieldCheck, Trash2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { askAssistantQuestion, type AssistantChartSpec } from "@/api/assistant";
import { extractApiError } from "@/api/client";
import { fetchDatasets } from "@/api/ingestion";
import { RevenueTrendChart } from "@/components/charts/AnalyticsCharts";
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
import { PREVIEW_DATASETS, REVENUE_TREND_SERIES } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";

interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  text: string;
  sql?: string | null;
  provider?: string;
  chart?: AssistantChartSpec | null;
  showPreviewChart?: boolean;
}

const SAMPLE_PROMPTS = [
  "What were our total sales this month?",
  "Which products generated the highest revenue?",
  "Why did sales decrease?",
  "Predict next month's sales.",
  "Which customers are likely to leave?",
  "Show unusual transactions.",
];

export default function AIAssistantPage() {
  const { filters, accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [question, setQuestion] = useState("");
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: "m-init",
      role: "assistant",
      text: "Ask natural-language questions about your company's authorized datasets. All SQL is validated by sqlglot AST, limited to read-only analytics tables under PostgreSQL RLS, and capped at 200 rows.",
    },
  ]);

  const datasetsQuery = useQuery({
    queryKey: ["assistant-datasets"],
    queryFn: () => fetchDatasets(),
    enabled: liveMode,
    retry: false,
  });

  const availableDatasets = liveMode && datasetsQuery.data ? datasetsQuery.data : PREVIEW_DATASETS;
  const activeDatasetId = selectedDatasetId || availableDatasets[0]?.id || undefined;

  const sendQuestion = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || loading) return;

    setError(null);
    const userMsg: ChatEntry = { id: `u-${Date.now()}`, role: "user", text: trimmed };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");

    if (!liveMode) {
      const replyMsg: ChatEntry = {
        id: `a-${Date.now() + 1}`,
        role: "assistant",
        text: `Preview BI response for "${trimmed}" (tenant=${filters.companyId}). Sign in with a live session to query real PostgreSQL tables via analytics_reader and your uploaded datasets.`,
        sql: "SELECT department, SUM(row_count) AS rows, AVG(quality_score) AS avg_quality\nFROM datasets\nGROUP BY department\nLIMIT 200;",
        provider: "preview_mode",
        showPreviewChart: true,
      };
      setMessages((prev) => [...prev, replyMsg]);
      return;
    }

    setLoading(true);
    try {
      const res = await askAssistantQuestion({
        question: trimmed,
        dataset_id: activeDatasetId,
        session_id: sessionId,
      });
      setSessionId(res.session_id);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now() + 1}`,
          role: "assistant",
          text: res.answer,
          sql: res.generated_sql,
          provider: res.provider_used,
          chart: res.chart,
        },
      ]);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendQuestion(question);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">AI Business Intelligence Assistant</h1>
          <p className="text-xs text-muted-foreground">
            Natural-language analytics powered by Ollama / safe planner + sqlglot AST firewall.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Assistant target dataset"
            className="h-8 text-xs"
            value={activeDatasetId ?? ""}
            onChange={(e) => setSelectedDatasetId(e.target.value)}
          >
            {availableDatasets.map((d) => (
              <option key={d.id} value={d.id}>
                Context: {d.name}
              </option>
            ))}
          </Select>
          <Badge tone="success">
            <ShieldCheck className="h-3.5 w-3.5" /> Read-Only · RLS · AST-Validated
          </Badge>
        </div>
      </div>

      {error ? <ActionNotice tone="warning" title="Assistant Error" message={error} /> : null}

      <div className="flex flex-wrap gap-2">
        {SAMPLE_PROMPTS.map((p) => (
          <Button key={p} size="sm" variant="outline" onClick={() => void sendQuestion(p)}>
            {p}
          </Button>
        ))}
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Bot className="h-4 w-4 text-primary" /> Conversation
            </CardTitle>
            <CardDescription>Tenant-scoped insights stored in MongoDB ai_chat_sessions</CardDescription>
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setSessionId(undefined);
              setMessages([messages[0]]);
            }}
          >
            <Trash2 className="h-3.5 w-3.5" /> Clear
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="max-h-[480px] space-y-4 overflow-y-auto pr-1">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`rounded-xl border p-4 text-xs ${
                  m.role === "user" ? "ml-auto max-w-xl bg-primary/10 border-primary/20" : "bg-muted/30"
                }`}
              >
                <div className="mb-1 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                  <span>{m.role === "user" ? "You" : "DataPulse AI BI"}</span>
                  {m.provider ? <Badge tone="neutral">{m.provider}</Badge> : null}
                </div>
                <p className="leading-relaxed">{m.text}</p>
                {m.sql ? (
                  <pre className="mt-3 overflow-x-auto rounded-lg border bg-card p-3 font-mono text-[11px]">
                    {m.sql}
                  </pre>
                ) : null}
                {m.chart && m.chart.data.length > 0 ? (
                  <div className="mt-4 rounded-lg border bg-card p-3">
                    <div className="mb-2 text-[11px] font-semibold text-muted-foreground">
                      {m.chart.title}
                    </div>
                    {m.chart.chart_type === "trend" ? (
                      <RevenueTrendChart
                        data={m.chart.data as Array<{ month: string; revenue: number; forecast: number }>}
                      />
                    ) : (
                      <div className="h-60 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={m.chart.data}>
                            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                            <XAxis dataKey={m.chart.x_key} fontSize={11} />
                            <YAxis fontSize={11} />
                            <Tooltip />
                            <Bar dataKey={m.chart.y_key} fill="#4f46e5" radius={[6, 6, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                  </div>
                ) : null}
                {m.showPreviewChart ? (
                  <div className="mt-4 rounded-lg border bg-card p-3">
                    <div className="mb-2 text-[11px] font-semibold text-muted-foreground">
                      Preview Visualization (Sample Data)
                    </div>
                    <RevenueTrendChart data={REVENUE_TREND_SERIES} />
                  </div>
                ) : null}
              </div>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="flex gap-2">
            <Input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a question about sales, churn, anomalies, or forecasts..."
              disabled={loading}
            />
            <Button type="submit" disabled={loading}>
              <Send className="h-4 w-4" /> {loading ? "Analyzing..." : "Ask"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
