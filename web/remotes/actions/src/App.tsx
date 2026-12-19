import { useCan } from "@getaudits/host-contract";
import { Button, EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, useState, type ReactNode } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router";
import { ACTIONS } from "./features";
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

/** Exposed `./App`: Manage actions and the screens for one action, under `/actions/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const root = useModuleRoot();
  if (!canView) {
    return (
      <EmptyState
        title="No access to actions"
        description="Ask an administrator for access to actions."
      />
    );
  }
  return (
    <>
      <nav aria-label="Actions" className="ga-subnav">
        <NavLink end to={root} className="ga-subnav__link">
          Manage actions
        </NavLink>
        <NavLink to={`${root}mine`} className="ga-subnav__link">
          My actions
        </NavLink>
        <NavLink to={`${root}extensions`} className="ga-subnav__link">
          Extension requests
        </NavLink>
      </nav>
      <Routes>
        <Route index element={<ListRoute root={root} />} />
        <Route
          path="mine"
          element={
            <Lazy>
              <MyActionsPage root={root} />
            </Lazy>
          }
        />
        <Route
          path="extensions"
          element={
            <Lazy>
              <ExtensionsPage root={root} />
            </Lazy>
          }
        />
        <Route
          path=":actionId"
          element={
            <Lazy>
              <ActionPage root={root} />
            </Lazy>
          }
        />
        <Route
          path="*"
          element={
            <EmptyState title="Page not found" action={<Link to={root}>Go to actions</Link>} />
          }
        />
      </Routes>
    </>
  );
}
