import { useHost } from "@getaudits/host-contract";
import { AppShell, Button, Header, SelectField, Sidebar, type SidebarItem } from "@getaudits/ui-kit";
import { Link, Outlet } from "react-router";
import { useCompanySelection } from "../session/CompanyProvider";
import { useSession } from "../session/SessionProvider";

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

export type HostShellProps = { menu?: SidebarItem[]; activeId?: string };

/**
 * Header with company switcher and sign out, the menu, and the remote area. The remote area is
 * keyed by company, so a switch re-mounts it and remote state and caches start fresh.
 */
export function HostShell({ menu = [], activeId }: HostShellProps) {
  const { session, company } = useHost();
  const { signOut } = useSession();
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
