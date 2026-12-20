import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, NavLink, Route, Routes, useLocation, useParams } from "react-router";
import { ACTIONS } from "./features";
import "./forms.css";

// Each screen is its own chunk, loaded when first opened (003 plan A10).
const LibraryPage = lazy(() => import("./library/LibraryPage").then((m) => ({ default: m.LibraryPage })));
const ChecklistsPage = lazy(() => import("./checklists/ChecklistsPage").then((m) => ({ default: m.ChecklistsPage })));
const TemplateLibraryPage = lazy(() =>
  import("./library/TemplateLibraryPage").then((m) => ({ default: m.TemplateLibraryPage })),
);
const TemplatePage = lazy(() => import("./library/TemplatePage").then((m) => ({ default: m.TemplatePage })));
const GetStartedPage = lazy(() => import("./get-started/GetStartedPage").then((m) => ({ default: m.GetStartedPage })));
const MyRequestsPage = lazy(() => import("./get-started/MyRequestsPage").then((m) => ({ default: m.MyRequestsPage })));
const GuidePage = lazy(() => import("./get-started/learn").then((m) => ({ default: m.GuidePage })));
const BuilderPage = lazy(() => import("./builder/BuilderPage").then((m) => ({ default: m.BuilderPage })));

/**
 * The module's root path, for example "/forms/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

/** Exposed `./App`: Template builder, Checklists, the template library and the builder, under `/forms/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const canEdit = useCan(ACTIONS.edit);
  const root = useModuleRoot();
  if (!canView) {
    return <EmptyState title="No access to checklists" description="Ask an administrator for access to checklists." />;
  }
  const builderPath = (id: string) => `${root}builder/${id}`;
  const templatePath = (id: string) => `${root}templates/${id}`;
  return (
    <>
      <nav aria-label="Forms" className="ga-subnav">
        <NavLink end to={root} className="ga-subnav__link">
          Template builder
        </NavLink>
        <NavLink to={`${root}checklists`} className="ga-subnav__link">
          Checklists
        </NavLink>
        <NavLink to={`${root}templates`} className="ga-subnav__link">
          Template library
        </NavLink>
        {canEdit ? (
          <NavLink to={`${root}get-started`} className="ga-subnav__link">
            Get started
          </NavLink>
        ) : null}
      </nav>
      <Routes>
        <Route
          index
          element={
            <Lazy>
              <LibraryPage builderPath={builderPath} />
            </Lazy>
          }
        />
        <Route
          path="checklists"
          element={
            <Lazy>
              <ChecklistsPage builderPath={builderPath} />
            </Lazy>
          }
        />
        <Route
          path="templates"
          element={
            <Lazy>
              <TemplateLibraryPage templatePath={templatePath} />
            </Lazy>
          }
        />
        <Route
          path="templates/:id"
          element={
            <Lazy>
              <TemplatePage libraryPath={`${root}templates`} builderPath={builderPath} />
            </Lazy>
          }
        />
        <Route
          path="get-started"
          element={
            <Lazy>
              <GetStartedPage root={root} builderPath={builderPath} />
            </Lazy>
          }
        />
        <Route
          path="get-started/requests"
          element={
            <Lazy>
              <MyRequestsPage getStartedPath={`${root}get-started`} />
            </Lazy>
          }
        />
        <Route
          path="get-started/learn/:guide"
          element={
            <Lazy>
              <GuidePage backPath={`${root}get-started?tab=learn`} />
            </Lazy>
          }
        />
        <Route
          path="builder/:id"
          element={
            <Lazy>
              <BuilderPage key={root} libraryPath={root} />
            </Lazy>
          }
        />
        <Route
          path="*"
          element={<EmptyState title="Page not found" action={<Link to={root}>Go to the template builder</Link>} />}
        />
      </Routes>
    </>
  );
}
