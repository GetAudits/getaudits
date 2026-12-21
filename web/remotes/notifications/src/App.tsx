import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, NavLink, Route, Routes, useLocation, useParams } from "react-router";
import { RULES, SETTINGS } from "./features";
import "./notifications.css";

// Each screen is its own chunk, loaded when first opened (006 plan A25).
const InboxPage = lazy(() => import("./inbox/InboxPage").then((m) => ({ default: m.InboxPage })));
const PreferencesPage = lazy(() => import("./preferences/PreferencesPage").then((m) => ({ default: m.PreferencesPage })));
const SystemPage = lazy(() => import("./system/SystemPage").then((m) => ({ default: m.SystemPage })));
const CustomPage = lazy(() => import("./custom/CustomPage").then((m) => ({ default: m.CustomPage })));
const TemplatesPage = lazy(() => import("./templates/TemplatesPage").then((m) => ({ default: m.TemplatesPage })));
const RulesPage = lazy(() => import("./rules/RulesPage").then((m) => ({ default: m.RulesPage })));
const ChannelsPage = lazy(() => import("./channels/ChannelsPage").then((m) => ({ default: m.ChannelsPage })));
const DeliveriesPage = lazy(() => import("./deliveries/DeliveriesPage").then((m) => ({ default: m.DeliveriesPage })));
const WebhooksPage = lazy(() => import("./webhooks/WebhooksPage").then((m) => ({ default: m.WebhooksPage })));
const WebhookLogPage = lazy(() => import("./webhooks/WebhooksPage").then((m) => ({ default: m.WebhookLogPage })));
const BroadcastsPage = lazy(() => import("./broadcasts/BroadcastsPage").then((m) => ({ default: m.BroadcastsPage })));

/**
 * The module's root path, for example "/notifications/". The host mounts the module on a splat
 * route, where React Router resolves relative links against the whole URL, so links are built
 * from it.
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

const NO_ACCESS = <EmptyState title="No access" description="Ask an administrator for access to notification settings." />;

/**
 * Exposed `./App`, under `/notifications/*`: everyone's own notifications and preferences, and the
 * notification settings for those who hold them.
 */
export default function App() {
  const canSettings = useCan(SETTINGS.view);
  const canRules = useCan(RULES.view);
  const root = useModuleRoot();
  const links: [string, string, boolean][] = [
    ["", "My notifications", true],
    ["preferences", "My preferences", true],
    ["system", "System notifications", canSettings],
    ["custom", "Custom notifications", canSettings],
    ["templates", "Email templates", canSettings],
    ["rules", "Distribution rules", canRules],
    ["channels", "Channels", canSettings],
    ["deliveries", "Delivery log", canSettings],
    ["broadcasts", "Broadcasts", canSettings],
    ["webhooks", "Webhooks", canSettings],
  ];
  const guard = (allowed: boolean, page: ReactNode) => (allowed ? <Lazy>{page}</Lazy> : NO_ACCESS);
  return (
    <>
      <nav aria-label="Notifications" className="ga-subnav">
        {links
          .filter(([, , shown]) => shown)
          .map(([path, label]) => (
            <NavLink key={path} end={path === ""} to={`${root}${path}`} className="ga-subnav__link">
              {label}
            </NavLink>
          ))}
      </nav>
      <Routes>
        <Route index element={<Lazy><InboxPage /></Lazy>} />
        <Route path="preferences" element={<Lazy><PreferencesPage /></Lazy>} />
        <Route path="system" element={guard(canSettings, <SystemPage />)} />
        <Route path="custom" element={guard(canSettings, <CustomPage />)} />
        <Route path="templates" element={guard(canSettings, <TemplatesPage />)} />
        <Route path="rules" element={guard(canRules, <RulesPage />)} />
        <Route path="channels" element={guard(canSettings, <ChannelsPage />)} />
        <Route path="deliveries" element={guard(canSettings, <DeliveriesPage />)} />
        <Route path="broadcasts" element={guard(canSettings, <BroadcastsPage />)} />
        <Route path="webhooks" element={guard(canSettings, <WebhooksPage root={root} />)} />
        <Route path="webhooks/:webhookId" element={guard(canSettings, <WebhookLogPage root={root} />)} />
        <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to my notifications</Link>} />} />
      </Routes>
    </>
  );
}
