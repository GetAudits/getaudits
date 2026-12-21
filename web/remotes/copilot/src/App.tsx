import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useParams } from "react-router";
import { AI_SETTINGS, COPILOT } from "./features";
import "./copilot.css";

// Each screen is its own chunk, loaded when first opened (as the other remotes).
const CopilotPage = lazy(() => import("./chat/CopilotPage").then((m) => ({ default: m.CopilotPage })));
const AiSettingsPage = lazy(() => import("./settings/AiSettingsPage").then((m) => ({ default: m.AiSettingsPage })));

/**
 * The module's root path, for example "/copilot/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

function Guard({ allowed, what, children }: { allowed: boolean; what: string; children: ReactNode }) {
  if (!allowed) return <EmptyState title={`No access to ${what}`} description={`Ask an administrator for access to ${what}.`} />;
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

// One component for both chat routes, so moving from a new conversation to its own address keeps
// the page (and the answer streaming into it) mounted.
function ChatRoute({ root }: { root: string }) {
  const { conversationId } = useParams();
  return <CopilotPage root={root} conversationId={conversationId} />;
}

/**
 * Exposed `./App`: the Copilot page and AI settings, under `/copilot/*` (010 T9). While AI is off
 * `/me` leaves out `feat:copilot`, so only administrators with AI settings see the menu item, and
 * it opens AI settings.
 */
export default function App() {
  const root = useModuleRoot();
  const ask = useCan(COPILOT.view);
  const settings = useCan(AI_SETTINGS.view);
  if (!ask && !settings) {
    return <EmptyState title="No access to Copilot" description="Ask an administrator to turn on AI features or give you Copilot access." />;
  }
  const chat = (node: ReactNode) => (
    <Guard allowed={ask} what="Copilot">
      {node}
    </Guard>
  );
  return (
    <>
      {ask && settings ? (
        <nav className="ga-copilot-tabs" aria-label="Copilot">
          <NavLink to={root} end>
            Copilot
          </NavLink>
          <NavLink to={`${root}settings`}>AI settings</NavLink>
        </nav>
      ) : null}
      <Routes>
        <Route index element={ask ? chat(<ChatRoute root={root} />) : <Navigate replace to={`${root}settings`} />} />
        <Route path="c/:conversationId" element={chat(<ChatRoute root={root} />)} />
        <Route
          path="settings"
          element={
            <Guard allowed={settings} what="AI settings">
              <AiSettingsPage copilotPath={root} />
            </Guard>
          }
        />
        <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to Copilot</Link>} />} />
      </Routes>
    </>
  );
}
