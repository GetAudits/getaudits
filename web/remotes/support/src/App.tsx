import { useCan } from "@getaudits/host-contract";
import { PageHeader, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useParams } from "react-router";
import { STAFF } from "./features";
import "./support.css";

// Each screen is its own chunk, so a customer who asks for help never loads the staff pages.
const HelpPage = lazy(() => import("./help/HelpPage").then((m) => ({ default: m.HelpPage })));
const HelpRequestPage = lazy(() => import("./help/HelpRequestPage").then((m) => ({ default: m.HelpRequestPage })));
const OverviewPage = lazy(() => import("./staff/OverviewPage").then((m) => ({ default: m.OverviewPage })));
const CustomersPage = lazy(() => import("./staff/CustomersPage").then((m) => ({ default: m.CustomersPage })));
const CustomerPage = lazy(() => import("./staff/CustomerPage").then((m) => ({ default: m.CustomerPage })));
const InboxPage = lazy(() => import("./staff/InboxPage").then((m) => ({ default: m.InboxPage })));
const RequestPage = lazy(() => import("./staff/RequestPage").then((m) => ({ default: m.RequestPage })));
const PeoplePage = lazy(() => import("./staff/PeoplePage").then((m) => ({ default: m.PeoplePage })));
const AnnouncementsPage = lazy(() => import("./staff/AnnouncementsPage").then((m) => ({ default: m.AnnouncementsPage })));
const TeamPage = lazy(() => import("./staff/TeamPage").then((m) => ({ default: m.TeamPage })));
const LogPage = lazy(() => import("./staff/LogPage").then((m) => ({ default: m.LogPage })));

/**
 * The module's root path, for example "/support/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

const Lazy = ({ children }: { children: ReactNode }) => <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;

const missing = (root: string) => <PageHeader title="Page not found" description={<Link to={root}>Go to Help</Link>} />;

/** A staff page. To anyone else it looks like an address that does not exist, as the service says too. */
function Staff({ action, root, children }: { action: string; root: string; children: ReactNode }) {
  return useCan(action) ? <Lazy>{children}</Lazy> : missing(root);
}

function MyRequest() {
  const { requestId = "" } = useParams();
  return <HelpRequestPage key={requestId} requestId={requestId} />;
}

function OneCustomer({ root }: { root: string }) {
  const { customerId = "" } = useParams();
  return <CustomerPage key={customerId} root={root} customerId={customerId} />;
}

function OneRequest({ root }: { root: string }) {
  const { customerId = "", requestId = "" } = useParams();
  return <RequestPage key={requestId} root={root} customerId={customerId} requestId={requestId} />;
}

/** The staff pages and what each needs. The menu's own list is in remote.json. */
const STAFF_PAGES: { path: string; action: string; Page: (props: { root: string }) => ReactNode }[] = [
  { path: "overview", action: STAFF.view, Page: OverviewPage },
  { path: "customers", action: STAFF.view, Page: CustomersPage },
  { path: "customers/:customerId", action: STAFF.view, Page: OneCustomer },
  { path: "inbox", action: STAFF.help, Page: InboxPage },
  { path: "inbox/:customerId/:requestId", action: STAFF.help, Page: OneRequest },
  { path: "people", action: STAFF.help, Page: PeoplePage },
  { path: "announcements", action: STAFF.view, Page: AnnouncementsPage },
  { path: "team", action: STAFF.help, Page: TeamPage },
  { path: "log", action: STAFF.team, Page: LogPage },
];

/** Exposed `./App`: Help for everyone and the staff pages, under `/support/*` (027). */
export default function App() {
  const root = useModuleRoot();
  return (
    <Routes>
      <Route
        index
        element={
          <Lazy>
            <HelpPage root={root} />
          </Lazy>
        }
      />
      <Route
        path="requests/:requestId"
        element={
          <Lazy>
            <MyRequest />
          </Lazy>
        }
      />
      {STAFF_PAGES.map(({ path, action, Page }) => (
        <Route
          key={path}
          path={path}
          element={
            <Staff action={action} root={root}>
              <Page root={root} />
            </Staff>
          }
        />
      ))}
      <Route path="*" element={missing(root)} />
    </Routes>
  );
}
