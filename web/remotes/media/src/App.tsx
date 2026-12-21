import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useParams } from "react-router";
import { MEDIA } from "./features";
import "./media.css";

// Each screen is its own chunk, loaded when first opened (004 plan A13).
const GalleryPage = lazy(() => import("./gallery/GalleryPage").then((m) => ({ default: m.GalleryPage })));
const ItemPage = lazy(() => import("./gallery/ItemPage").then((m) => ({ default: m.ItemPage })));
const ReportsPage = lazy(() => import("./reports/ReportsPage").then((m) => ({ default: m.ReportsPage })));

/**
 * The module's root path, for example "/media/". The host mounts the module on a splat route,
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

function ItemRoute({ root }: { root: string }) {
  const { itemId = "" } = useParams();
  return <ItemPage key={itemId} root={root} itemId={itemId} />;
}

/** Exposed `./App`: the media gallery and media reports, under `/media/*` (009 T10). */
export default function App() {
  const root = useModuleRoot();
  const canView = useCan(MEDIA.view);
  if (!canView) {
    return <EmptyState title="No access to the media gallery" description="Ask an administrator for access to the media gallery." />;
  }
  return (
    <Routes>
      <Route
        index
        element={
          <Lazy>
            <GalleryPage root={root} />
          </Lazy>
        }
      />
      <Route
        path="items/:itemId"
        element={
          <Lazy>
            <ItemRoute root={root} />
          </Lazy>
        }
      />
      <Route
        path="reports"
        element={
          <Lazy>
            <ReportsPage root={root} />
          </Lazy>
        }
      />
      <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to the media gallery</Link>} />} />
    </Routes>
  );
}
