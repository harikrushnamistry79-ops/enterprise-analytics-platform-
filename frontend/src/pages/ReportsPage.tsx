import { type FormEvent, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSpreadsheet, Plus, Trash2 } from "lucide-react";
import { extractApiError } from "@/api/client";
import { createReport, deleteReportById, downloadReportBlob, fetchReports } from "@/api/reports";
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
import { PREVIEW_REPORTS } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";

export default function ReportsPage() {
  const queryClient = useQueryClient();
  const { accessToken, previewMode } = useAppStore();
  const liveMode = Boolean(accessToken && !previewMode);

  const [title, setTitle] = useState("Weekly Executive Revenue & Quality Digest");
  const [reportType, setReportType] = useState<"daily" | "weekly" | "monthly" | "adhoc">("weekly");
  const [format, setFormat] = useState<"pdf" | "xlsx">("pdf");
  const [recipients, setRecipients] = useState("leadership@apexdemo.local");
  const [submitting, setSubmitting] = useState(false);
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "warning"; msg: string } | null>(null);

  const reportsQuery = useQuery({
    queryKey: ["tenant-reports"],
    queryFn: fetchReports,
    enabled: liveMode,
    retry: false,
  });

  const reports = liveMode && reportsQuery.data ? reportsQuery.data : PREVIEW_REPORTS;

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setNotice(null);
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `Validated ${reportType} ${format.toUpperCase()} report "${title}". Sign in to generate real PDF/Excel artifacts and dispatch via Mailpit/SMTP.`,
      });
      return;
    }

    setSubmitting(true);
    try {
      const emailList = recipients
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await createReport({
        title,
        report_type: reportType,
        format,
        recipient_emails: emailList,
        run_now: true,
      });
      setNotice({
        tone: "success",
        msg: `Generated "${created.title}" (${created.format.toUpperCase()}) and updated schedule.`,
      });
      await queryClient.invalidateQueries({ queryKey: ["tenant-reports"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownload = async (id: string, fmt: "pdf" | "xlsx", reportTitle: string) => {
    if (!liveMode) {
      setNotice({
        tone: "info",
        msg: `Preview export for "${reportTitle}" (${fmt.toUpperCase()}). Sign in to download real MinIO report files.`,
      });
      return;
    }
    try {
      await downloadReportBlob(id, fmt);
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await deleteReportById(id);
      await queryClient.invalidateQueries({ queryKey: ["tenant-reports"] });
    } catch (err) {
      setNotice({ tone: "warning", msg: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Automated Report Management</h1>
        <p className="text-xs text-muted-foreground">
          Generate and schedule daily, weekly, and monthly PDF &amp; Excel executive reports.
        </p>
      </div>

      {notice ? <ActionNotice tone={notice.tone} title="Reporting Engine" message={notice.msg} /> : null}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Plus className="h-4 w-4 text-primary" /> Create &amp; Generate Report
          </CardTitle>
          <CardDescription>Stored in MinIO and emailed automatically via Celery Beat &amp; Mailpit/SMTP</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="grid gap-3 sm:grid-cols-4">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium">Report Title</label>
              <Input value={title} onChange={(e) => setTitle(e.target.value)} required />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Cadence</label>
              <Select
                className="w-full"
                value={reportType}
                onChange={(e) => setReportType(e.target.value as typeof reportType)}
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="adhoc">One-Time (Ad-Hoc)</option>
              </Select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Format</label>
              <Select
                className="w-full"
                value={format}
                onChange={(e) => setFormat(e.target.value as typeof format)}
              >
                <option value="pdf">PDF Document</option>
                <option value="xlsx">Excel Workbook (.xlsx)</option>
              </Select>
            </div>
            <div className="sm:col-span-3">
              <label className="mb-1 block text-xs font-medium">Recipient Emails (comma-separated)</label>
              <Input value={recipients} onChange={(e) => setRecipients(e.target.value)} />
            </div>
            <div className="flex items-end">
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Generating..." : "Generate & Schedule"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileSpreadsheet className="h-4 w-4 text-emerald-500" /> Report History &amp; Schedules ({reports.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          {liveMode && reportsQuery.isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Title</th>
                  <th className="py-2 pr-3">Cadence</th>
                  <th className="py-2 pr-3">Format</th>
                  <th className="py-2 pr-3">Recipients</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.id} className="border-b last:border-0">
                    <td className="py-3 pr-3 font-semibold">{r.title}</td>
                    <td className="py-3 pr-3 capitalize">{r.reportType}</td>
                    <td className="py-3 pr-3 font-mono uppercase">{r.format}</td>
                    <td className="py-3 pr-3 text-muted-foreground">{r.recipients.join(", ") || "—"}</td>
                    <td className="py-3 pr-3">
                      <Badge tone={r.status === "ready" ? "success" : "info"}>{r.status}</Badge>
                    </td>
                    <td className="py-3 text-right">
                      <div className="inline-flex gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleDownload(r.id, r.format, r.title)}
                        >
                          <Download className="h-3.5 w-3.5" /> Export
                        </Button>
                        {liveMode ? (
                          <Button size="sm" variant="ghost" onClick={() => void handleDelete(r.id)}>
                            <Trash2 className="h-3.5 w-3.5 text-rose-500" />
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
    </div>
  );
}
