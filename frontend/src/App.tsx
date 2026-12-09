import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ErrorBoundary } from "@/components/common/ErrorBoundary";
import { AppShell } from "@/components/layout/AppShell";
import { LoadingSkeleton } from "@/components/ui/Primitives";

const LandingPage = lazy(() => import("@/pages/LandingPage"));
const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const RegisterPage = lazy(() => import("@/pages/auth/RegisterPage"));
const OnboardingPage = lazy(() => import("@/pages/auth/OnboardingPage"));
const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const DataUploadPage = lazy(() => import("@/pages/DataUploadPage"));
const DatasetsPage = lazy(() => import("@/pages/DatasetsPage"));
const ProcessingMonitorPage = lazy(() => import("@/pages/ProcessingMonitorPage"));
const AnalyticsPage = lazy(() => import("@/pages/AnalyticsPage"));
const MLStudioPage = lazy(() => import("@/pages/MLStudioPage"));
const RealTimePage = lazy(() => import("@/pages/RealTimePage"));
const AIAssistantPage = lazy(() => import("@/pages/AIAssistantPage"));
const ReportsPage = lazy(() => import("@/pages/ReportsPage"));
const UsersPage = lazy(() => import("@/pages/UsersPage"));
const CompanySettingsPage = lazy(() => import("@/pages/CompanySettingsPage"));
const AdminDashboardPage = lazy(() => import("@/pages/AdminDashboardPage"));

function PageFallback() {
  return (
    <div className="p-6">
      <LoadingSkeleton rows={5} />
    </div>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />

          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/ingest" element={<DataUploadPage />} />
            <Route path="/datasets" element={<DatasetsPage />} />
            <Route path="/jobs" element={<ProcessingMonitorPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/ml" element={<MLStudioPage />} />
            <Route path="/realtime" element={<RealTimePage />} />
            <Route path="/assistant" element={<AIAssistantPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/users" element={<UsersPage />} />
            <Route path="/settings" element={<CompanySettingsPage />} />
            <Route path="/admin" element={<AdminDashboardPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
