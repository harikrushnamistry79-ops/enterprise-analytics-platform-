import { type FormEvent, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BrainCircuit, CheckCircle2, Sparkles } from "lucide-react";
import { extractApiError } from "@/api/client";
import { fetchDatasets } from "@/api/ingestion";
import {
  activateMLModel,
  fetchMLModels,
  fetchPredictionHistory,
  predictWithMLModel,
  trainMLModel,
} from "@/api/ml";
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
  LoadingSkeleton,
  Select,
} from "@/components/ui/Primitives";
import { PREVIEW_DATASETS, PREVIEW_ML_MODELS } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";
import type { MLTaskType } from "@/types/platform";

const ML_TASKS: Array<{ id: MLTaskType; label: string }> = [
  { id: "sales_forecast", label: "Sales Forecasting" },
  { id: "churn", label: "Customer Churn Prediction" },
  { id: "fraud_anomaly", label: "Fraud & Anomaly Detection" },
  { id: "segmentation", label: "Customer Segmentation" },
  { id: "demand_forecast", label: "Demand Forecasting" },
  { id: "recommendation", label: "Product Recommendation" },
  { id: "employee_performance", label: "Employee Performance Analysis" },
];

export default function MLStudioPage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [taskType, setTaskType] = useState<MLTaskType>("churn");
  const [datasetId, setDatasetId] = useState("");
  const [modelName, setModelName] = useState("");
  const [targetCol, setTargetCol] = useState("");
  const [selectedModelId, setSelectedModelId] = useState("");
  const [featureInputs, setFeatureInputs] = useState<Record<string, string>>({});
  const [training, setTraining] = useState(false);
  const [predicting, setPredicting] = useState(false);
  const [predictionOutput, setPredictionOutput] = useState<Record<string, unknown> | null>(null);
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ["ml-datasets"],
    queryFn: () => fetchDatasets(),
    enabled: liveMode,
    retry: false,
  });

  const modelsQuery = useQuery({
    queryKey: ["ml-models"],
    queryFn: fetchMLModels,
    enabled: liveMode,
    retry: false,
  });

  const predsQuery = useQuery({
    queryKey: ["ml-predictions"],
    queryFn: () => fetchPredictionHistory(10),
    enabled: liveMode,
    retry: false,
  });

  const availableDatasets = liveMode && datasetsQuery.data ? datasetsQuery.data : PREVIEW_DATASETS;
  const effectiveDatasetId = datasetId || availableDatasets[0]?.id || "";
  const models = liveMode && modelsQuery.data ? modelsQuery.data : PREVIEW_ML_MODELS;
  const activeModel = models.find((m) => m.id === selectedModelId) ?? models[0] ?? null;

  useEffect(() => {
    if (!activeModel) return;
    const defaults: Record<string, string> = {};
    for (const col of activeModel.features.slice(0, 6)) {
      defaults[col] = featureInputs[col] ?? "";
    }
    setFeatureInputs(defaults);
    // Reset only when model ID changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeModel?.id]);

  const handleTrain = async (e: FormEvent) => {
    e.preventDefault();
    if (!effectiveDatasetId) {
      setNotice({ tone: "warning", msg: "Upload a dataset first before training." });
      return;
    }
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `Training request validated for "${taskType}" on ${effectiveDatasetId}. Sign in to train Scikit-learn/XGBoost models and save artifacts to MinIO.`,
      });
      return;
    }

    setTraining(true);
    setNotice(null);
    try {
      const created = await trainMLModel({
        dataset_id: effectiveDatasetId,
        task_type: taskType,
        name: modelName || undefined,
        target_column: targetCol || undefined,
      });
      setSelectedModelId(created.id);
      setNotice({
        tone: "success",
        msg: `Trained "${created.name}" v${created.version} (${created.algorithm}).`,
      });
      await queryClient.invalidateQueries({ queryKey: ["ml-models"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setTraining(false);
    }
  };

  const handlePredict = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeModel) return;

    const record: Record<string, unknown> = {};
    for (const [k, rawVal] of Object.entries(featureInputs)) {
      const trimmed = rawVal.trim();
      const num = Number(trimmed);
      record[k] = trimmed !== "" && !Number.isNaN(num) ? num : trimmed || null;
    }

    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `Sample inference payload prepared for ${activeModel.name}. Sign in to execute real joblib bundle scoring.`,
      });
      return;
    }

    setPredicting(true);
    setNotice(null);
    try {
      const results = await predictWithMLModel(activeModel.id, [record]);
      setPredictionOutput(results[0]?.prediction_output ?? null);
      await queryClient.invalidateQueries({ queryKey: ["ml-predictions"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setPredicting(false);
    }
  };

  const handleActivate = async (modelId: string) => {
    try {
      await activateMLModel(modelId);
      setNotice({ tone: "success", msg: "Activated selected model version." });
      await queryClient.invalidateQueries({ queryKey: ["ml-models"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Machine Learning Studio</h1>
        <p className="text-xs text-muted-foreground">
          Train, evaluate, version, and run live predictions across 7 enterprise ML workflows.
        </p>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="ML Studio" message={notice.msg} /> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-primary" /> Train &amp; Version Model
            </CardTitle>
            <CardDescription>Uses Scikit-learn &amp; XGBoost pipelines persisted to MinIO</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleTrain} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">ML Task</label>
                  <Select
                    className="w-full"
                    value={taskType}
                    onChange={(e) => setTaskType(e.target.value as MLTaskType)}
                  >
                    {ML_TASKS.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Training Dataset</label>
                  <Select
                    className="w-full"
                    value={effectiveDatasetId}
                    onChange={(e) => setDatasetId(e.target.value)}
                  >
                    {availableDatasets.map((ds) => (
                      <option key={ds.id} value={ds.id}>
                        {ds.name} ({ds.department})
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium">Model Name (optional)</label>
                  <Input
                    placeholder="Auto-named if empty"
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Target Column (optional)</label>
                  <Input
                    placeholder="Auto-inferred if empty"
                    value={targetCol}
                    onChange={(e) => setTargetCol(e.target.value)}
                  />
                </div>
              </div>
              <Button type="submit" disabled={training}>
                {training ? "Training & Evaluating..." : "Train & Evaluate Model"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-emerald-500" /> Interactive Inference Tester
            </CardTitle>
            <CardDescription>
              {activeModel ? `Scoring with ${activeModel.name} (v${activeModel.version})` : "Train or select a model"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {activeModel ? (
              <form onSubmit={handlePredict} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  {activeModel.features.slice(0, 6).map((feat) => (
                    <div key={feat}>
                      <label className="mb-1 block font-mono text-[11px] font-medium">{feat}</label>
                      <Input
                        value={featureInputs[feat] ?? ""}
                        onChange={(e) =>
                          setFeatureInputs((prev) => ({ ...prev, [feat]: e.target.value }))
                        }
                        placeholder={`Enter ${feat}`}
                      />
                    </div>
                  ))}
                </div>
                <Button type="submit" variant="outline" disabled={predicting}>
                  {predicting ? "Running Inference..." : "Run Prediction"}
                </Button>
              </form>
            ) : null}

            {predictionOutput ? (
              <pre className="rounded-lg border bg-muted/40 p-3 font-mono text-xs">
                {JSON.stringify(predictionOutput, null, 2)}
              </pre>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Model Registry &amp; Evaluation Metrics</CardTitle>
          <CardDescription>Versioned models tracked in PostgreSQL with MinIO artifacts</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {liveMode && modelsQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Model Name</th>
                  <th className="py-2 pr-3">Task</th>
                  <th className="py-2 pr-3">Algorithm</th>
                  <th className="py-2 pr-3">Version</th>
                  <th className="py-2 pr-3">Metrics</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id} className="border-b last:border-0">
                    <td className="py-3 pr-3 font-semibold">{m.name}</td>
                    <td className="py-3 pr-3 font-mono">{m.taskType}</td>
                    <td className="py-3 pr-3">{m.algorithm}</td>
                    <td className="py-3 pr-3">v{m.version}</td>
                    <td className="py-3 pr-3 font-mono">
                      {Object.entries(m.metrics)
                        .map(([k, v]) => `${k}=${v}`)
                        .join(", ")}
                    </td>
                    <td className="py-3 pr-3">
                      <Badge tone={m.isActive ? "success" : "neutral"}>
                        {m.isActive ? "Active" : "Archived"}
                      </Badge>
                    </td>
                    <td className="py-3 text-right">
                      <div className="inline-flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setSelectedModelId(m.id)}>
                          Use
                        </Button>
                        {liveMode && !m.isActive ? (
                          <Button size="sm" variant="outline" onClick={() => handleActivate(m.id)}>
                            <CheckCircle2 className="h-3.5 w-3.5" /> Activate
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      {liveMode && (predsQuery.data?.length ?? 0) > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle>Recent Prediction Log</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs font-mono">
            {predsQuery.data?.map((p) => (
              <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-2.5">
                <span>Input: {JSON.stringify(p.input_summary)}</span>
                <span>Output: {JSON.stringify(p.prediction_output)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
