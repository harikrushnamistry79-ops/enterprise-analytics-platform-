import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Building2, Check, Layers, Users } from "lucide-react";
import { completeCompanyOnboarding } from "@/api/auth";
import { extractApiError } from "@/api/client";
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
import { INDUSTRIES } from "@/data/previewData";
import { useAppStore } from "@/store/useAppStore";
import type { IndustryType } from "@/types/platform";

export default function OnboardingPage() {
  const navigate = useNavigate();
  const { accessToken, company } = useAppStore();
  const [step, setStep] = useState(1);
  const [companyName, setCompanyName] = useState(company?.name || "Apex Retail Corp");
  const [industry, setIndustry] = useState<IndustryType>(company?.industry || "retail_ecommerce");
  const [timezone, setTimezone] = useState("UTC");
  const [currency, setCurrency] = useState("USD");
  const [departments, setDepartments] = useState("Sales, Marketing, Operations");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [completed, setCompleted] = useState(false);

  const selectedTemplate = INDUSTRIES.find((i) => i.id === industry) ?? INDUSTRIES[0];

  const handleFinish = async () => {
    setError(null);
    if (!accessToken) {
      setCompleted(true);
      return;
    }

    setLoading(true);
    try {
      await completeCompanyOnboarding({
        name: companyName,
        industry,
        currency,
        timezone,
        departments: departments
          .split(",")
          .map((d) => d.trim())
          .filter(Boolean),
      });
      setCompleted(true);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold">Company Onboarding Wizard</h1>
            <p className="text-xs text-muted-foreground">
              Configure your tenant template, currency, timezone, and department layout.
            </p>
          </div>
          <Badge tone="info">Step {step} of 3</Badge>
        </div>

        <div className="grid grid-cols-3 gap-3">
          {[
            { num: 1, label: "Organization & Industry", icon: Building2 },
            { num: 2, label: "Region & Currency", icon: Layers },
            { num: 3, label: "Departments & Launch", icon: Users },
          ].map((item) => {
            const Icon = item.icon;
            const active = step === item.num;
            const done = step > item.num || completed;
            return (
              <div
                key={item.num}
                className={`flex items-center gap-2 rounded-xl border p-3 text-xs font-medium ${
                  active ? "border-primary bg-primary/5 text-primary" : "bg-card text-muted-foreground"
                }`}
              >
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-secondary">
                  {done ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <Icon className="h-3.5 w-3.5" />}
                </div>
                <span className="truncate">{item.label}</span>
              </div>
            );
          })}
        </div>

        {error ? <ActionNotice tone="warning" title="Onboarding Error" message={error} /> : null}

        <Card>
          <CardHeader>
            <CardTitle>
              {step === 1 && "1. Organization Profile & Industry Preset"}
              {step === 2 && "2. Timezone & Reporting Currency"}
              {step === 3 && "3. Departments & Workspace Activation"}
            </CardTitle>
            <CardDescription>
              Industry selection seeds default KPIs and recommended ML workflows.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {completed ? (
              <div className="space-y-4">
                <ActionNotice
                  tone="success"
                  title="Workspace Activated"
                  message={
                    accessToken
                      ? `Onboarding saved to PostgreSQL for ${companyName} (${selectedTemplate.label}).`
                      : `Preview onboarding completed for ${companyName}. Sign in to persist directly to your database.`
                  }
                />
                <Button onClick={() => navigate("/dashboard")}>Go to Main Dashboard</Button>
              </div>
            ) : (
              <>
                {step === 1 ? (
                  <div className="space-y-4">
                    <div>
                      <label className="mb-1 block text-xs font-medium">Organization Name</label>
                      <Input value={companyName} onChange={(e) => setCompanyName(e.target.value)} />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium">Industry Sector</label>
                      <Select
                        className="w-full"
                        value={industry}
                        onChange={(e) => setIndustry(e.target.value as IndustryType)}
                      >
                        {INDUSTRIES.map((item) => (
                          <option key={item.id} value={item.id}>
                            {item.label}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div className="rounded-lg bg-muted/50 p-3 text-xs">
                      <span className="font-semibold">Included Preset KPIs: </span>
                      {selectedTemplate.sampleKpis.join(" • ")}
                    </div>
                  </div>
                ) : null}

                {step === 2 ? (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-xs font-medium">Reporting Currency</label>
                      <Select className="w-full" value={currency} onChange={(e) => setCurrency(e.target.value)}>
                        <option value="USD">USD ($)</option>
                        <option value="EUR">EUR (€)</option>
                        <option value="GBP">GBP (£)</option>
                        <option value="INR">INR (₹)</option>
                      </Select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-medium">Primary Timezone</label>
                      <Select className="w-full" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
                        <option value="UTC">UTC</option>
                        <option value="America/New_York">America/New_York</option>
                        <option value="Europe/London">Europe/London</option>
                        <option value="Asia/Kolkata">Asia/Kolkata</option>
                      </Select>
                    </div>
                  </div>
                ) : null}

                {step === 3 ? (
                  <div className="space-y-3">
                    <div>
                      <label className="mb-1 block text-xs font-medium">
                        Departments (comma-separated)
                      </label>
                      <Input value={departments} onChange={(e) => setDepartments(e.target.value)} />
                    </div>
                  </div>
                ) : null}

                <div className="flex justify-between pt-2">
                  <Button variant="outline" disabled={step === 1} onClick={() => setStep(step - 1)}>
                    Previous
                  </Button>
                  {step < 3 ? (
                    <Button onClick={() => setStep(step + 1)}>Continue</Button>
                  ) : (
                    <Button onClick={handleFinish} disabled={loading}>
                      {loading ? "Saving..." : "Complete Onboarding"}
                    </Button>
                  )}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
