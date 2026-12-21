import { useCan } from "@getaudits/host-contract";
import { Button, EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, useState, type ReactNode } from "react";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router";
import { ACTIONS, SCHEDULES, SETTINGS } from "./features";
import "./actions.css";

// Each screen is its own chunk, loaded when first opened (006 plan A25).
const ActionsPage = lazy(() =>
  import("./list/ActionsPage").then((m) => ({ default: m.ActionsPage })),
);
const ActionPage = lazy(() =>
  import("./action/ActionPage").then((m) => ({ default: m.ActionPage })),
);
const MyActionsPage = lazy(() =>
  import("./mine/MyActionsPage").then((m) => ({ default: m.MyActionsPage })),
);
const ExtensionsPage = lazy(() =>
  import("./extensions/ExtensionsPage").then((m) => ({ default: m.ExtensionsPage })),
);
const SettingsPage = lazy(() => import("./settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));
const ConfigurationEditor = lazy(() => import("./settings/ConfigurationEditor").then((m) => ({ default: m.ConfigurationEditor })));
const AssigneeRulesPage = lazy(() => import("./assignees/AssigneeRulesPage").then((m) => ({ default: m.AssigneeRulesPage })));
const SchedulesPage = lazy(() => import("./schedules/SchedulesPage").then((m) => ({ default: m.SchedulesPage })));
const RaiseDialog = lazy(() =>
  import("./raise/RaiseDialog").then((m) => ({ default: m.RaiseDialog })),
);

/**
 * The module's root path, for example "/actions/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root =
    rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

function ListRoute({ root }: { root: string }) {
  const [params] = useSearchParams();
  const questionId = params.get("questionId") ?? "";
  const canCreate = useCan(ACTIONS.create);
  const navigate = useNavigate();
  const [raising, setRaising] = useState(false);
  return (
    <Lazy>
      <ActionsPage
        key={questionId}
        root={root}
        questionId={questionId}
        actions={canCreate ? <Button onClick={() => setRaising(true)}>Create action</Button> : null}
      />
      {raising ? (
        <RaiseDialog
          open
          onClose={() => setRaising(false)}
          onRaised={(a) => navigate(`${root}${a.id}`)}
        />
      ) : null}
    </Lazy>
  );
}

/** Exposed `./App`: actions, extension requests, action settings and assignee rules, under `/actions/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const canSettings = useCan(SETTINGS.view);
  const canSchedules = useCan(SCHEDULES.view);
  const root = useModuleRoot();
  if (!canView && !canSettings && !canSchedules) {
    return <EmptyState title="No access to actions" description="Ask an administrator for access to actions." />;
  }
  const wrap = (node: ReactNode) => <Lazy>{node}</Lazy>;
  return (
    <>
      <nav aria-label="Actions" className="ga-subnav">
        {canView ? (
          <>
            <NavLink end to={root} className="ga-subnav__link">
              Manage actions
            </NavLink>
            <NavLink to={`${root}mine`} className="ga-subnav__link">
              My actions
            </NavLink>
            <NavLink to={`${root}extensions`} className="ga-subnav__link">
              Extension requests
            </NavLink>
          </>
        ) : null}
        {canSchedules ? (
          <NavLink to={`${root}schedules`} className="ga-subnav__link">
            Action schedules
          </NavLink>
        ) : null}
        {canSettings ? (
          <>
            <NavLink to={`${root}settings`} className="ga-subnav__link">
              Action settings
            </NavLink>
            <NavLink to={`${root}assignees`} className="ga-subnav__link">
              Assignee rules
            </NavLink>
          </>
        ) : null}
      </nav>
      <Routes>
        {canSettings ? (
          <>
            <Route path="settings" element={wrap(<SettingsPage root={root} />)} />
            <Route path="settings/:configurationId" element={wrap(<ConfigurationEditor root={root} />)} />
            <Route path="assignees" element={wrap(<AssigneeRulesPage />)} />
          </>
        ) : null}
        {canSchedules ? <Route path="schedules" element={wrap(<SchedulesPage root={root} />)} /> : null}
        {canView ? (
          <>
            <Route index element={<ListRoute root={root} />} />
            <Route path="mine" element={wrap(<MyActionsPage root={root} />)} />
            <Route path="extensions" element={wrap(<ExtensionsPage root={root} />)} />
            <Route path=":actionId" element={wrap(<ActionPage root={root} />)} />
          </>
        ) : (
          <Route index element={<Navigate to={canSettings ? "settings" : "schedules"} replace />} />
        )}
        <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to actions</Link>} />} />
      </Routes>
    </>
  );
}
