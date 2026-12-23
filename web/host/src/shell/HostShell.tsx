import { lazy, Suspense, useEffect, useState } from "react";
import { useHost, type Session } from "@getaudits/host-contract";
import {
  AppShell,
  Breadcrumb,
  Button,
  FilterButton,
  Header,
  Icon,
  SelectField,
  Sidebar,
  useTheme,
  type Density,
  type SidebarItem,
  type ThemeChoice,
} from "@getaudits/ui-kit";
import { Link, Outlet, useLocation } from "react-router";
import { activePage, breadcrumbFor, buildMenu, MENU_GROUP_LIST } from "../menu/menu";
import {
  BroadcastBanners,
  NOTIFICATIONS_REMOTE,
  useUnreadCount,
} from "../notifications/notifications";
import { useRemotes } from "../remotes/RemotesProvider";
import { useCompanySelection } from "../session/CompanyProvider";
import { readPrefs, writePrefs } from "../session/prefs";
import { useSession } from "../session/SessionProvider";

// The command palette is its own chunk: the shell carries only the shortcut and the button (plan A6).
const CommandPalette = lazy(() => import("./CommandPalette"));

/** True for Ctrl+K, or Cmd+K on a Mac, without other modifiers. */
export function isPaletteKey(e: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "altKey" | "shiftKey">): boolean {
  return (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k";
}

/** Menu items the user may open, from the manifest and their entitlement. */
export function useMenu(): { items: SidebarItem[]; activeId?: string } {
  const { state } = useRemotes();
  const { entitlement, session } = useHost();
  const { pathname } = useLocation();
  if (state.status !== "ready") return { items: [] };
  return {
    items: buildMenu(state.manifest, entitlement, session.licenceType, session.owner === true),
    // The current page when the module lists its pages, else the module (017 plan A3).
    activeId: activePage(state.manifest, pathname),
  };
}

export function CompanySwitcher() {
  const { company, companies, selectCompany } = useCompanySelection();
  return (
    <div className="ga-company-switcher">
      <SelectField
        label="Company"
        hideLabel
        value={company.id}
        options={companies.map((c) => ({ value: c.id, label: `${c.name} (${c.code})` }))}
        onChange={(e) => selectCompany(e.target.value)}
      />
    </div>
  );
}

/** The unread count on the Notifications menu entry; read as "3 unread" (FR-006-36). */
export function UnreadBadge({ count }: { count: number }) {
  const shown = count > 99 ? "99+" : String(count);
  return (
    <span className="ga-badge ga-unread">
      <span aria-hidden="true">{shown}</span>
      <span className="ga-visually-hidden">, {count} unread</span>
    </span>
  );
}

const THEME_OPTIONS = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "Match device" },
];
const DENSITY_OPTIONS = [
  { value: "comfortable", label: "Comfortable" },
  { value: "compact", label: "Compact" },
];

/**
 * Theme and density for this user on this device (014 T14, FR-014-11): applied when they sign
 * in, saved on each change, and put back to the defaults when the shell closes.
 */
/** "TA" for "Test Admin": the first letters of the first and last words; "" for no name (016 A3). */
export function accountInitials(name: string): string {
  const words = name.trim().split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  const first = words[0]![0]!;
  return (words.length > 1 ? first + words[words.length - 1]![0]! : first).toUpperCase();
}

/**
 * The account menu (016 FR-016-03): an initials mark that opens the user's name, Theme and
 * Density (014 T14), My account and Sign out.
 */
export function AccountMenu({ session, onSignOut }: { session: Session; onSignOut: () => void }) {
  const initials = accountInitials(session.name) || "?";
  return (
    <FilterButton
      label="Account"
      // The name comes from the button's own text: hidden words, then the initials it shows,
      // so speech users can say what they see. An aria-label here failed axe's
      // label-content-name-mismatch check in the e2e run (review of pull 549).
      content={
        <>
          <span className="ga-visually-hidden">{`Account, ${session.name},`}</span>{" "}
          <span className="ga-avatar">{initials}</span>
        </>
      }
      done={false}
      align="end"
    >
      <p className="ga-account__name">{session.name}</p>
      <DisplayMenu userId={session.userId} />
      <div className="ga-account__actions">
        <Link to="/account">My account</Link>
        <Button size="sm" onClick={onSignOut}>
          Sign out
        </Button>
      </div>
    </FilterButton>
  );
}

export function DisplayMenu({ userId }: { userId: string }) {
  const { choice, setTheme, density, setDensity } = useTheme();
  useEffect(() => {
    const prefs = readPrefs(userId);
    setTheme(prefs.theme ?? "system");
    setDensity(prefs.density ?? "comfortable");
    return () => {
      setTheme("system");
      setDensity("comfortable");
    };
  }, [userId, setTheme, setDensity]);
  return (
    <>
      <SelectField
        label="Theme"
        value={choice}
        options={THEME_OPTIONS}
        onChange={(e) => {
          const theme = e.target.value as ThemeChoice;
          setTheme(theme);
          writePrefs(userId, { theme });
        }}
      />
      <SelectField
        label="Density"
        value={density}
        options={DENSITY_OPTIONS}
        onChange={(e) => {
          const next = e.target.value as Density;
          setDensity(next);
          writePrefs(userId, { density: next });
        }}
      />
    </>
  );
}

/**
 * The renewal notice (009 T19; FR-009-33). The platform writes the text for this person in the
 * tenant's date format, which keeps the host within its size budget.
 */
export function RenewalBanner({ session }: { session: Session }) {
  const text = session.billing?.notice;
  if (!text) return null;
  return (
    <div className="ga-broadcast" role="status">
      <p className="ga-broadcast__message">{text}</p>
      {session.owner ? <Link to="/configuration/billing">Open Billing</Link> : null}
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
  const { items: menuItems, activeId } = useMenu();
  const unread = useUnreadCount();
  // The unread count rides on the Notifications entry, a link or a fold-open button (017).
  const menu = unread
    ? menuItems.map((item) => (item.id === NOTIFICATIONS_REMOTE ? { ...item, badge: <UnreadBadge count={unread} /> } : item))
    : menuItems;
  const [menuCollapsed, setMenuCollapsed] = useState(() => readPrefs(session.userId).menuCollapsed ?? false);
  const [menuFolded, setMenuFolded] = useState(() => readPrefs(session.userId).menuFolded ?? []);
  const toggleGroup = (groupId: string) => {
    const next = menuFolded.includes(groupId) ? menuFolded.filter((g) => g !== groupId) : [...menuFolded, groupId];
    setMenuFolded(next);
    writePrefs(session.userId, { menuFolded: next });
  };
  const [paletteOpen, setPaletteOpen] = useState(false);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!isPaletteKey(e)) return;
      e.preventDefault();
      setPaletteOpen(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const toggleMenu = () => {
    const next = !menuCollapsed;
    setMenuCollapsed(next);
    writePrefs(session.userId, { menuCollapsed: next });
  };
  return (
    <AppShell
      header={
        <Header>
          <button type="button" className="ga-goto" aria-keyshortcuts="Control+K Meta+K" onClick={() => setPaletteOpen(true)}>
            <Icon name="search" size={16} />
            <span className="ga-goto__text">Search or go to</span>
            <kbd className="ga-kbd" aria-hidden="true">
              Ctrl K
            </kbd>
          </button>
          <CompanySwitcher />
          <AccountMenu session={session} onSignOut={() => void signOut()} />
        </Header>
      }
      sidebar={
        <Sidebar
          label="Main"
          items={menu}
          groups={MENU_GROUP_LIST}
          activeId={activeId}
          collapsed={menuCollapsed}
          foldedGroups={menuFolded}
          onToggleGroup={toggleGroup}
          onToggleCollapsed={toggleMenu}
          renderLink={(item, { children, ...props }) => (
            <Link to={item.href} {...props}>
              {children}
            </Link>
          )}
        />
      }
    >
      <RenewalBanner session={session} />
      <BroadcastBanners />
      <div key={company.id} className="ga-remote-area" data-company-id={company.id}>
        <Breadcrumb
          items={breadcrumbFor(menu, activeId)}
          renderLink={(item, className) => (
            <Link className={className} to={item.href}>
              {item.label}
            </Link>
          )}
        />
        <Outlet />
      </div>
      {paletteOpen ? (
        <Suspense fallback={null}>
          <CommandPalette items={menu} groups={MENU_GROUP_LIST} onClose={() => setPaletteOpen(false)} />
        </Suspense>
      ) : null}
    </AppShell>
  );
}
