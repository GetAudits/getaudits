import { useCan, useHost } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ComponentType, type LazyExoticComponent } from "react";
import { Link, Navigate, Route, Routes, useLocation, useParams } from "react-router";
import { ACTIONS } from "./features";
import "./configuration.css";

type Screen = {
  path: string;
  label: string;
  /** The view action that opens the screen; the server checks again. */
  action: string;
  /** Another action that opens it just as well. */
  orAction?: string;
  /** 009 T19: for the account Owner only, whatever their actions (billing). */
  ownerOnly?: boolean;
  Page: LazyExoticComponent<ComponentType>;
};

// Each screen is its own chunk, loaded when first opened (plan A10 of feature 002).
const SCREENS: Screen[] = [
  {
    path: "companies",
    label: "Companies",
    action: ACTIONS.company.view,
    Page: lazy(() => import("./companies/CompaniesPage").then((m) => ({ default: m.CompaniesPage }))),
  },
  {
    path: "locations",
    label: "Locations",
    action: ACTIONS.location.view,
    Page: lazy(() => import("./locations/LocationsPage").then((m) => ({ default: m.LocationsPage }))),
  },
  {
    path: "users",
    label: "Users",
    action: ACTIONS.user.view,
    Page: lazy(() => import("./users/UsersPage").then((m) => ({ default: m.UsersPage }))),
  },
  {
    path: "roles",
    label: "Roles",
    action: ACTIONS.role.view,
    Page: lazy(() => import("./access/RolesPage").then((m) => ({ default: m.RolesPage }))),
  },
  {
    path: "permissions",
    label: "Permission sets",
    action: ACTIONS.policy.view,
    Page: lazy(() => import("./access/PermissionsPage").then((m) => ({ default: m.PermissionsPage }))),
  },
  {
    path: "departments",
    label: "Departments",
    action: ACTIONS.department.view,
    Page: lazy(() => import("./departments/DepartmentsPage").then((m) => ({ default: m.DepartmentsPage }))),
  },
  {
    path: "people-seen",
    label: "People seen",
    action: ACTIONS.personSeen.view,
    Page: lazy(() => import("./people/PeopleSeenPage").then((m) => ({ default: m.PeopleSeenPage }))),
  },
  {
    path: "group-audits",
    label: "Group audits",
    action: ACTIONS.groupAudit.view,
    Page: lazy(() => import("./people/GroupAuditsPage").then((m) => ({ default: m.GroupAuditsPage }))),
  },
  {
    path: "custom-fields",
    label: "Custom fields",
    action: ACTIONS.customField.view,
    Page: lazy(() => import("./custom-fields/CustomFieldsPage").then((m) => ({ default: m.CustomFieldsPage }))),
  },
  {
    path: "associations",
    label: "Associations",
    action: ACTIONS.association.view,
    Page: lazy(() => import("./associations/AssociationsPage").then((m) => ({ default: m.AssociationsPage }))),
  },
  {
    path: "hierarchy",
    label: "Location hierarchy",
    action: ACTIONS.hierarchy.view,
    Page: lazy(() => import("./hierarchy/HierarchyPage").then((m) => ({ default: m.HierarchyPage }))),
  },
  {
    path: "tags",
    label: "Tags",
    action: ACTIONS.tag.view,
    Page: lazy(() => import("./tags/TagsPage").then((m) => ({ default: m.TagsPage }))),
  },
  {
    path: "api-keys",
    label: "API keys",
    action: ACTIONS.apiKey.view,
    Page: lazy(() => import("./api-keys/ApiKeysPage").then((m) => ({ default: m.ApiKeysPage }))),
  },
  {
    path: "governance",
    label: "Governance",
    action: ACTIONS.governance.view,
    Page: lazy(() => import("./governance/GovernancePage").then((m) => ({ default: m.GovernancePage }))),
  },
  {
    path: "sessions",
    label: "Who is signed in",
    action: ACTIONS.governance.view,
    Page: lazy(() => import("./sessions/SessionsPage").then((m) => ({ default: m.SessionsPage }))),
  },
  {
    path: "past-changes",
    label: "Past changes",
    action: ACTIONS.location.edit,
    orAction: ACTIONS.user.edit,
    Page: lazy(() => import("./bulk/PastChangesPage").then((m) => ({ default: m.PastChangesPage }))),
  },
  {
    path: "audit-trail",
    label: "Audit trail",
    action: ACTIONS.auditTrail.view,
    Page: lazy(() => import("./governance/AuditTrailPage").then((m) => ({ default: m.AuditTrailPage }))),
  },
  {
    path: "billing",
    label: "Billing",
    action: "",
    ownerOnly: true,
    Page: lazy(() => import("./billing/BillingPage").then((m) => ({ default: m.BillingPage }))),
  },
  {
    path: "api-reference",
    label: "API reference",
    action: ACTIONS.apiKey.view,
    Page: lazy(() => import("./api-keys/ApiReferencePage").then((m) => ({ default: m.ApiReferencePage }))),
  },
];

/** The screens this user may open, in menu order. */
function useAllowedScreens(): Screen[] {
  const allowed = SCREENS.map((s) => useCan(s.action)); // fixed list, so hook order is stable
  const others = SCREENS.map((s) => useCan(s.orAction ?? s.action));
  const owner = useHost().session.owner === true;
  return SCREENS.filter((s, i) => (s.ownerOnly ? owner : allowed[i] || others[i]));
}

/**
 * The module's root path, for example "/configuration/". The host mounts the module on a splat
 * route, where React Router resolves relative links against the whole URL, so links built from
 * the root stay correct whichever screen is open.
 */
function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

/** Exposed `./App`. Routes are relative to the host's `/configuration/*`. */
export default function App() {
  const screens = useAllowedScreens();
  const first = screens[0];
  const root = useModuleRoot();
  return (
    <>
      <Routes>
        <Route
          index
          element={
            first ? (
              <Navigate to={first.path} replace />
            ) : (
              <EmptyState title="Nothing to configure" description="You have no configuration access." />
            )
          }
        />
        {SCREENS.map(({ path, Page }) => (
          <Route
            key={path}
            path={`${path}/*`}
            element={
              <Suspense fallback={<Spinner label="Loading" />}>
                <Page />
              </Suspense>
            }
          />
        ))}
        <Route
          path="*"
          element={
            <EmptyState
              title="Page not found"
              action={first ? <Link to={`${root}${first.path}`}>Go to {first.label.toLowerCase()}</Link> : undefined}
            />
          }
        />
      </Routes>
    </>
  );
}
