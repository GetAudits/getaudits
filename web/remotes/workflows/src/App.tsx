import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useParams, useSearchParams } from "react-router";
import { APPROVALS, WORKFLOWS } from "./features";
import "./workflows.css";

// Each screen is its own chunk, loaded when first opened (004 plan A13).
const WorkflowsPage = lazy(() => import("./workflows/WorkflowsPage").then((m) => ({ default: m.WorkflowsPage })));
const WorkflowEditor = lazy(() => import("./workflows/WorkflowEditor").then((m) => ({ default: m.WorkflowEditor })));
const PendingApprovalsPage = lazy(() => import("./approvals/PendingApprovalsPage").then((m) => ({ default: m.PendingApprovalsPage })));
const ApprovalPage = lazy(() => import("./approvals/ApprovalPage").then((m) => ({ default: m.ApprovalPage })));
const RecordApproval = lazy(() => import("./approvals/RecordApproval").then((m) => ({ default: m.RecordApproval })));

/**
 * The module's root path, for example "/workflows/". The host mounts the module on a splat route,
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

function Guard({ allowed, what, children }: { allowed: boolean; what: string; children: ReactNode }) {
  if (!allowed) return <EmptyState title={`No access to ${what}`} description={`Ask an administrator for access to ${what}.`} />;
  return <Lazy>{children}</Lazy>;
}

function NewRoute({ root }: { root: string }) {
  const [params] = useSearchParams();
  const kind = params.get("kind") === "action" ? "action" : "audit";
  return <WorkflowEditor key={kind} root={root} kind={kind} />;
}

function EditRoute({ root }: { root: string }) {
  const { workflowId = "" } = useParams();
  return <WorkflowEditor key={workflowId} root={root} workflowId={workflowId} />;
}

function ApprovalRoute({ root }: { root: string }) {
  const { approvalId = "" } = useParams();
  return <ApprovalPage key={approvalId} root={root} approvalId={approvalId} />;
}

function RecordRoute({ root }: { root: string }) {
  const { kind = "", recordId = "" } = useParams();
  return <RecordApproval key={`${kind}-${recordId}`} root={root} kind={kind} recordId={recordId} />;
}

/** Exposed `./App`: workflows (set up) and approvals (decide), under `/workflows/*` (009 T5). */
export default function App() {
  const root = useModuleRoot();
  const setUp = useCan(WORKFLOWS.view);
  const decide = useCan(APPROVALS.view);
  if (!setUp && !decide) {
    return <EmptyState title="No access to workflows" description="Ask an administrator for access to workflows or approvals." />;
  }
  const workflows = (node: ReactNode) => (
    <Guard allowed={setUp} what="workflows">
      {node}
    </Guard>
  );
  const approvals = (node: ReactNode) => (
    <Guard allowed={decide} what="approvals">
      {node}
    </Guard>
  );
  return (
    <Routes>
      <Route index element={setUp ? workflows(<WorkflowsPage root={root} />) : <Navigate replace to={`${root}approvals`} />} />
      <Route path="archived" element={workflows(<WorkflowsPage root={root} archived />)} />
      <Route path="new" element={workflows(<NewRoute root={root} />)} />
      <Route path=":workflowId/edit" element={workflows(<EditRoute root={root} />)} />
      <Route path="approvals" element={approvals(<PendingApprovalsPage root={root} />)} />
      <Route path="approvals/record/:kind/:recordId" element={approvals(<RecordRoute root={root} />)} />
      <Route path="approvals/:approvalId" element={approvals(<ApprovalRoute root={root} />)} />
      <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to workflows</Link>} />} />
    </Routes>
  );
}
