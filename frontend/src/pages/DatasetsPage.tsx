import { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Search, Table, Trash2 } from "lucide-react";
import { extractApiError } from "@/api/client";
import { deleteDatasetById, fetchDatasetPreview, fetchDatasets } from "@/api/ingestion";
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
  Input,
  LoadingSkeleton,
} from "@/components/ui/Primitives";
import { PREVIEW_DATASETS } from "@/data/previewData";
import { formatBytes, formatNumber } from "@/lib/utils";
import { useAppStore } from "@/store/useAppStore";
import type { DatasetItem } from "@/types/platform";

export default function DatasetsPage() {
  const queryClient = useQueryClient();
  const { filters, accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<DatasetItem | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [notice, setNotice] = useState<{ tone: "info" | "warning" | "success"; msg: string } | null>(null);

  const datasetsQuery = useQuery({
    queryKey: ["datasets-catalog", search, filters.department],
    queryFn: () =>
      fetchDatasets({
        search: search || undefined,
        department: filters.department !== "All" ? filters.department : undefined,
      }),
    enabled: liveMode,
    retry: false,
  });

  const previewQuery = useQuery({
    queryKey: ["dataset-preview", selected?.id],
    queryFn: () => fetchDatasetPreview(selected!.id, 15),
    enabled: Boolean(liveMode && previewOpen && selected?.id),
    retry: false,
  });

  const items = useMemo(() => {
    if (liveMode && datasetsQuery.data) {
      return datasetsQuery.data;
    }
    return PREVIEW_DATASETS.filter((ds) => {
      if (filters.companyId !== "All" && ds.companyId !== filters.companyId) return false;
      if (filters.department !== "All" && ds.department !== filters.department) return false;
      if (search && !ds.name.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [liveMode, datasetsQuery.data, filters, search]);

  const activeSelection = selected ?? items[0] ?? null;

  const handleDelete = async (ds: DatasetItem) => {
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `Preview delete requested for ${ds.name}. Sign in to delete real MinIO/PostgreSQL datasets.`,
      });
      return;
    }

    try {
      await deleteDatasetById(ds.id);
      setNotice({ tone: "success", msg: `Deleted dataset "${ds.name}".` });
      if (selected?.id === ds.id) setSelected(null);
      await queryClient.invalidateQueries({ queryKey: ["datasets-catalog"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dataset Management</h1>
          <p className="text-xs text-muted-foreground">
            Inspect Bronze/Silver/Gold dataset schemas, quality scores, and sample rows.
          </p>
        </div>
        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search datasets..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Dataset Action" message={notice.msg} /> : null}
      {datasetsQuery.isError ? (
        <ActionNotice tone="warning" title="Fetch Error" message={extractApiError(datasetsQuery.error)} />
      ) : null}

      {liveMode && datasetsQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No Matching Datasets"
          description="Upload a dataset in Data Ingestion or widen your search/department filters."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Catalog ({items.length})</CardTitle>
              <CardDescription>Select a row to inspect schema profile or preview sample records</CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Rows</th>
                    <th className="py-2 pr-3">Size</th>
                    <th className="py-2 pr-3">Quality</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((ds) => (
                    <tr key={ds.id} className="border-b last:border-0">
                      <td className="py-3 pr-3">
                        <div className="font-semibold">{ds.name}</div>
                        <div className="text-[11px] text-muted-foreground">
                          {ds.department} · {ds.fileFormat} {ds.isSimulated ? "· Sample" : ""}
                        </div>
                      </td>
                      <td className="py-3 pr-3 font-mono">{formatNumber(ds.rowCount)}</td>
                      <td className="py-3 pr-3 font-mono">{formatBytes(ds.sizeBytes)}</td>
                      <td className="py-3 pr-3">
                        <Badge tone={(ds.qualityScore ?? 0) >= 92 ? "success" : "warning"}>
                          {ds.qualityScore ?? "—"}%
                        </Badge>
                      </td>
                      <td className="py-3 pr-3">
                        <Badge tone={ds.status === "ready" ? "success" : "info"}>{ds.status}</Badge>
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Inspect schema"
                            onClick={() => {
                              setSelected(ds);
                              setPreviewOpen(false);
                            }}
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Preview rows"
                            onClick={() => {
                              setSelected(ds);
                              setPreviewOpen(true);
                            }}
                          >
                            <Table className="h-3.5 w-3.5 text-primary" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Delete dataset"
                            onClick={() => handleDelete(ds)}
                          >
                            <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Schema & Profile</CardTitle>
              <CardDescription>{activeSelection ? activeSelection.name : "Select a dataset"}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {activeSelection ? (
                activeSelection.columns.map((col) => (
                  <div key={col.name} className="flex items-center justify-between rounded-lg border p-2.5 text-xs">
                    <div>
                      <div className="font-mono font-semibold">{col.name}</div>
                      <div className="text-[11px] text-muted-foreground">{col.dtype}</div>
                    </div>
                    <Badge tone={col.nullPct > 1 ? "warning" : "success"}>
                      {col.nullPct}% nulls
                    </Badge>
                  </div>
                ))
              ) : (
                <p className="text-xs text-muted-foreground">Select a dataset to view column details.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {previewOpen && activeSelection ? (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Data Preview: {activeSelection.name}</CardTitle>
              <CardDescription>First 15 records</CardDescription>
            </div>
            <Button size="sm" variant="outline" onClick={() => setPreviewOpen(false)}>
              Close Preview
            </Button>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            {!liveMode ? (
              <p className="text-xs text-muted-foreground">
                Row-level MongoDB/MinIO preview is active once signed in with a live backend session.
              </p>
            ) : previewQuery.isLoading ? (
              <LoadingSkeleton rows={3} />
            ) : previewQuery.isError ? (
              <ActionNotice tone="warning" title="Preview Error" message={extractApiError(previewQuery.error)} />
            ) : (
              <table className="w-full text-left font-mono text-[11px]">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    {(previewQuery.data?.columns ?? []).map((c) => (
                      <th key={c.name} className="py-2 pr-4">
                        {c.name}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {(previewQuery.data?.rows ?? []).map((row, idx) => (
                    <tr key={idx} className="border-b last:border-0">
                      {(previewQuery.data?.columns ?? []).map((c) => (
                        <td key={c.name} className="py-2 pr-4">
                          {row[c.name] === null || row[c.name] === undefined ? "null" : String(row[c.name])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
