import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Bot,
  BrainCircuit,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  Lock,
  Moon,
  ShieldCheck,
  Sun,
  UploadCloud,
} from "lucide-react";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/Primitives";
import { INDUSTRIES } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";

const MODULE_HIGHLIGHTS = [
  { icon: UploadCloud, title: "Multi-Source Ingestion", desc: "CSV, Excel, JSON, JDBC databases, REST APIs, and Kafka streams with schema validation." },
  { icon: Database, title: "PySpark Medallion Engine", desc: "Bronze-Silver-Gold distributed cleaning, deduplication, partitioning, and quality scoring." },
  { icon: BarChart3, title: "4-Tier Business Analytics", desc: "Descriptive, diagnostic, predictive, and prescriptive analytics across departments." },
  { icon: BrainCircuit, title: "7-Task ML Studio", desc: "Sales forecasting, churn, fraud anomaly detection, clustering, and recommendations." },
  { icon: Activity, title: "Kafka Real-Time Streaming", desc: "Spark Structured Streaming micro-batches with instant WebSocket KPI & anomaly alerts." },
  { icon: Bot, title: "Guardrailed AI BI Assistant", desc: "Natural-language queries translated into AST-validated, tenant-isolated read-only SQL." },
  { icon: FileSpreadsheet, title: "Automated Reporting", desc: "Scheduled daily, weekly, and monthly PDF & Excel reports delivered automatically." },
  { icon: Lock, title: "Enterprise RLS Security", desc: "JWT RBAC + PostgreSQL Row-Level Security isolating every company at the database tier." },
];

export default function LandingPage() {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useAppStore();
  const [selectedIndustry, setSelectedIndustry] = useState(INDUSTRIES[2]);

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b bg-card/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">
              DP
            </div>
            <div>
              <span className="text-base font-bold">DataPulse Enterprise</span>
              <span className="ml-2 hidden rounded-full bg-primary/10 px-2 py-0.5 text-[10px] font-semibold text-primary sm:inline-block">
                Big Data & AI Automation
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border p-2 hover:bg-accent"
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Button variant="ghost" onClick={() => navigate("/login")}>
              Sign In
            </Button>
            <Button variant="outline" onClick={() => navigate("/dashboard")}>
              Preview Dashboard
            </Button>
            <Button onClick={() => navigate("/register")}>
              Get Started <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </header>

      <section className="mx-auto max-w-7xl px-6 py-16 lg:py-24">
        <div className="mx-auto max-w-3xl text-center">
          <Badge tone="info" className="mb-4">
            PySpark + Kafka KRaft + PostgreSQL RLS + ML + Guardrailed AI
          </Badge>
          <h1 className="text-4xl font-bold tracking-tight sm:text-5xl">
            Enterprise Big Data Analytics & Intelligent Operations Platform
          </h1>
          <p className="mt-5 text-base text-muted-foreground sm:text-lg">
            Ingest millions of records across files, databases, and live event streams. Clean data
            automatically, train practical ML models, ask natural-language BI questions safely, and
            automate executive reporting per tenant.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <Button size="lg" onClick={() => navigate("/dashboard")}>
              Launch Workspace Preview <ArrowRight className="h-4 w-4" />
            </Button>
            <Button size="lg" variant="outline" onClick={() => navigate("/onboarding")}>
              Company Onboarding Demo
            </Button>
          </div>
        </div>

        {/* 8-Industry Interactive Selector */}
        <Card className="mt-16">
          <CardHeader>
            <CardTitle>Built for 8 Enterprise Industries</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {INDUSTRIES.map((ind) => (
                <Button
                  key={ind.id}
                  size="sm"
                  variant={selectedIndustry.id === ind.id ? "primary" : "outline"}
                  onClick={() => setSelectedIndustry(ind)}
                >
                  {ind.label}
                </Button>
              ))}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-muted/40 p-4">
              <div>
                <div className="text-sm font-semibold">{selectedIndustry.label} KPI Template</div>
                <p className="text-xs text-muted-foreground">
                  Pre-configured Gold data marts, anomaly rules, and executive report layouts.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {selectedIndustry.sampleKpis.map((kpi) => (
                  <Badge key={kpi} tone="success">
                    <CheckCircle2 className="h-3 w-3" /> {kpi}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Core Modules Grid */}
        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {MODULE_HIGHLIGHTS.map((item) => {
            const Icon = item.icon;
            return (
              <Card key={item.title}>
                <CardContent className="p-5">
                  <div className="mb-3 inline-flex rounded-lg bg-primary/10 p-2.5 text-primary">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-sm font-semibold">{item.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{item.desc}</p>
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* Pricing / Subscription Tiers */}
        <div className="mt-16 grid gap-6 md:grid-cols-3">
          {[
            { name: "Starter", price: "$0", rows: "500K rows/dataset", storage: "2 GB Lake", users: "10 Users" },
            { name: "Growth", price: "$199", rows: "5M rows/dataset", storage: "20 GB Lake", users: "50 Users" },
            { name: "Enterprise", price: "$999", rows: "50M rows/dataset", storage: "200 GB Lake", users: "500 Users" },
          ].map((tier) => (
            <Card key={tier.name} className={tier.name === "Growth" ? "border-primary" : ""}>
              <CardContent className="p-6">
                <div className="flex items-center justify-between">
                  <span className="text-base font-bold">{tier.name}</span>
                  {tier.name === "Growth" ? <Badge tone="info">Popular</Badge> : null}
                </div>
                <div className="mt-3 text-3xl font-bold">
                  {tier.price}
                  <span className="text-xs font-normal text-muted-foreground"> / month</span>
                </div>
                <ul className="mt-4 space-y-2 text-xs text-muted-foreground">
                  <li className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-500" /> {tier.rows}</li>
                  <li className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-500" /> {tier.storage}</li>
                  <li className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-emerald-500" /> {tier.users}</li>
                </ul>
                <Button className="mt-6 w-full" variant={tier.name === "Growth" ? "primary" : "outline"} onClick={() => navigate("/register")}>
                  Select {tier.name}
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
