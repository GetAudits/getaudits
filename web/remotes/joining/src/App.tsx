import { useCan } from "@getaudits/host-contract";
import { PageHeader, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { INVITE, SETTINGS, STAFF } from "./features";
import "./joining.css";

const WelcomePage = lazy(() => import("./welcome/WelcomePage").then((m) => ({ default: m.WelcomePage })));
const InvitationsPage = lazy(() => import("./list/InvitationsPage").then((m) => ({ default: m.InvitationsPage })));
const InvitePage = lazy(() => import("./invite/InvitePage").then((m) => ({ default: m.InvitePage })));
const TeamPage = lazy(() => import("./invite/TeamPage").then((m) => ({ default: m.TeamPage })));
const SettingsPage = lazy(() => import("./list/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const StaffInvitationsPage = lazy(() => import("./staff/StaffInvitationsPage").then((m) => ({ default: m.StaffInvitationsPage })));

/**
 * The module's root path, for example "/joining/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

const missing = <PageHeader title="Page not found" description={<Link to="/">Go to the start page</Link>} />;

/** To someone who may not open it, a page looks like an address that does not exist. */
function Needs({ action, children }: { action: string; children: ReactNode }) {
  return useCan(action) ? children : missing;
}

/** Exposed `./App`: invitations and what follows them, under `/joining/*` (033). */
export default function App() {
  const root = useModuleRoot();
  return (
    <Suspense fallback={<Spinner label="Loading" />}>
      <Routes>
        <Route index element={<Navigate to={`${root}invitations`} replace />} />
        <Route path="welcome" element={<WelcomePage root={root} />} />
        <Route path="invitations" element={<Needs action={INVITE}><InvitationsPage root={root} /></Needs>} />
        <Route path="invite" element={<Needs action={INVITE}><InvitePage root={root} /></Needs>} />
        <Route path="team" element={<Needs action={INVITE}><TeamPage /></Needs>} />
        <Route path="settings" element={<Needs action={SETTINGS}><SettingsPage /></Needs>} />
        <Route path="staff" element={<Needs action={STAFF.view}><StaffInvitationsPage /></Needs>} />
        <Route path="*" element={missing} />
      </Routes>
    </Suspense>
  );
}
