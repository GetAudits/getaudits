import { useHost } from "@getaudits/host-contract";
import { AppShell, Button, Header, SelectField, Sidebar, type SidebarItem } from "@getaudits/ui-kit";
import { Link, Outlet, useLocation } from "react-router";
import { buildMenu, remoteForPath } from "../menu/menu";
import { useRemotes } from "../remotes/RemotesProvider";
import { useCompanySelection } from "../session/CompanyProvider";
import { useSession } from "../session/SessionProvider";

/** Menu items the user may open, from the manifest and their entitlement. */
export function useMenu(): { items: SidebarItem[]; activeId?: string } {
  const { state } = useRemotes();
  const { entitlement, session } = useHost();
  const { pathname } = useLocation();
  if (state.status !== "ready") return { items: [] };
  return {
    items: buildMenu(state.manifest, entitlement, session.licenceType),
    activeId: remoteForPath(state.manifest, pathname)?.name,
  };
}

export function CompanySwitcher() {
  const { company, companies, selectCompany } = useCompanySelection();
  return (
    <div className="ga-company-switcher">
      <SelectField
        label="Company"
        value={company.id}
        options={companies.map((c) => ({ value: c.id, label: `${c.name} (${c.code})` }))}
        onChange={(e) => selectCompany(e.target.value)}
      />
    </div>
  );
}

/**
 * Header with company switcher and sign out, the menu, and the remote area. The remote area is
 * keyed by company, so a switch re-mounts it and remote state and caches start fresh.
 */
export function HostShell() {
  const { session, company } = useHost();
  const { signOut } = useSession();
  const { items: menu, activeId } = useMenu();
  return (
    <AppShell
      header={
        <Header title="GetAudits">
          <CompanySwitcher />
          <span className="ga-user-name">{session.name}</span>
          <Button size="sm" onClick={() => void signOut()}>
            Sign out
          </Button>
        </Header>
      }
      sidebar={
        <Sidebar
          label="Main"
          items={menu}
          activeId={activeId}
          renderLink={(item, props) => (
            <Link to={item.href} {...props}>
              {item.label}
            </Link>
          )}
        />
      }
    >
      <div key={company.id} className="ga-remote-area" data-company-id={company.id}>
        <Outlet />
      </div>
    </AppShell>
  );
}
