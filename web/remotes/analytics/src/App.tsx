import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { ANALYTICS } from "./features";
import "./analytics.css";

// Each page is its own chunk, loaded when first opened (007 plan A18).
const HomePage = lazy(() => import("./home/HomePage").then((m) => ({ default: m.HomePage })));
const BriefPage = lazy(() => import("./brief/BriefPage").then((m) => ({ default: m.BriefPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage })));
const QuestionPage = lazy(() => import("./pages/QuestionPage").then((m) => ({ default: m.QuestionPage })));
const SummaryPage = lazy(() => import("./pages/SummaryPage").then((m) => ({ default: m.SummaryPage })));
const TrendsPage = lazy(() => import("./pages/TrendsPage").then((m) => ({ default: m.TrendsPage })));
const PerformancePage = lazy(() => import("./pages/PerformancePage").then((m) => ({ default: m.PerformancePage })));
const AuditorsPage = lazy(() => import("./pages/AuditorsPage").then((m) => ({ default: m.AuditorsPage })));
const ActionPlanPage = lazy(() => import("./pages/ActionPlanPage").then((m) => ({ default: m.ActionPlanPage })));
const IncidentsPage = lazy(() => import("./pages/IncidentsPage").then((m) => ({ default: m.IncidentsPage })));
const IncidentSummaryPage = lazy(() => import("./pages/IncidentSummaryPage").then((m) => ({ default: m.IncidentSummaryPage })));
const SearchPage = lazy(() => import("./pages/SearchPage").then((m) => ({ default: m.SearchPage })));
const AnswerSearchPage = lazy(() => import("./pages/AnswerSearchPage").then((m) => ({ default: m.AnswerSearchPage })));
const ExportPage = lazy(() => import("./pages/ExportPage").then((m) => ({ default: m.ExportPage })));
const InsightsPage = lazy(() => import("./pages/InsightsPage").then((m) => ({ default: m.InsightsPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const ManagementPage = lazy(() => import("./pages/ManagementPage").then((m) => ({ default: m.ManagementPage })));
const ManagerPage = lazy(() => import("./pages/ManagementPage").then((m) => ({ default: m.ManagerPage })));
const HealthPage = lazy(() => import("./pages/HealthPage").then((m) => ({ default: m.HealthPage })));

/**
 * The module's root path, for example "/analytics/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

/**
 * Exposed `./App`: the analytics home and pages under `/analytics/*`. The host's `/` opens the
 * first module in remotes.json, which is analytics, so its home is the product's home (plan A18).
 */
export default function App() {
  const canView = useCan(ANALYTICS.view);
  const root = useModuleRoot();
  if (!canView) {
    return <EmptyState title="No access to analytics" description="Ask an administrator for access to analytics." />;
  }
  return (
    <Routes>
      <Route index element={<Lazy><HomePage root={root} /></Lazy>} />
      <Route path="brief" element={<Lazy><BriefPage root={root} /></Lazy>} />
      <Route path="dashboard" element={<Lazy><DashboardPage root={root} /></Lazy>} />
      <Route path="dashboard/:checklistId/:questionId" element={<Lazy><QuestionPage root={root} /></Lazy>} />
      <Route path="summary" element={<Lazy><SummaryPage root={root} /></Lazy>} />
      <Route path="trends" element={<Lazy><TrendsPage root={root} /></Lazy>} />
      <Route path="performance" element={<Lazy><PerformancePage root={root} /></Lazy>} />
      <Route path="performance/auditors" element={<Lazy><AuditorsPage root={root} /></Lazy>} />
      <Route path="actions" element={<Lazy><ActionPlanPage root={root} /></Lazy>} />
      <Route path="incidents" element={<Lazy><IncidentsPage root={root} /></Lazy>} />
      <Route path="incidents/summary" element={<Lazy><IncidentSummaryPage root={root} /></Lazy>} />
      <Route path="search" element={<Lazy><SearchPage root={root} /></Lazy>} />
      <Route path="search/answers" element={<Lazy><AnswerSearchPage root={root} /></Lazy>} />
      <Route path="export" element={<Lazy><ExportPage root={root} /></Lazy>} />
      <Route path="insights" element={<Navigate to="audits" replace />} />
      <Route path="insights/:kind" element={<Lazy><InsightsPage root={root} /></Lazy>} />
      <Route path="settings" element={<Lazy><SettingsPage root={root} /></Lazy>} />
      <Route path="management" element={<Lazy><ManagementPage root={root} /></Lazy>} />
      <Route path="management/managers/:managerId" element={<Lazy><ManagerPage root={root} /></Lazy>} />
      <Route path="configuration-health" element={<Lazy><HealthPage root={root} /></Lazy>} />
      <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to home</Link>} />} />
    </Routes>
  );
}
