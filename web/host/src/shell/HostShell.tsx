import "@getaudits/ui-kit/menu.css";
import "@getaudits/ui-kit/phone.css";
import "./shell.css";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useHost, type Session } from "@getaudits/host-contract";
import {
  AppShell,
  AreaMenu,
  Breadcrumb,
  Button,
  FilterButton,
  Header,
  Icon,
  SelectField,
  ShieldIcon,
  useMediaQuery,
  useTheme,
  type Density,
  type MenuPage,
  type ThemeChoice,
} from "@getaudits/ui-kit";
import { Link, Outlet, useLocation } from "react-router";
import { areaOf, breadcrumbFor, buildAreas, pagesOf } from "../menu/areas";
import { useMenu } from "../menu/useMenu";
import {
  BroadcastBanners,
  NOTIFICATIONS_REMOTE,
  useUnreadCount,
} from "../notifications/notifications";
import { useCompanySelection } from "../session/CompanyProvider";
import { readPrefs, writePrefs } from "../session/prefs";
import { useSession } from "../session/SessionProvider";
import { TOUR_EVENT, TourGate } from "../tour/TourGate";
import { News } from "./News";

// The command palette is its own chunk: the shell carries only the shortcut and the button (plan A6).
const CommandPalette = lazy(() => import("./CommandPalette"));

/** Below this width the pages of an area open over the screen (`--ga-bp-md`). */
const NARROW_MENU = "(max-width: 64rem)";
const MENU_BUTTON = "ga-menu-button";
const MENU_PAGES = "ga-menu-pages";
/** Every screen by area (025). */
const HOME = "/home";
/** The menu id of My notifications. */
const INBOX = `${NOTIFICATIONS_REMOTE}/`;

/** True for Ctrl+K, or Cmd+K on a Mac, without other modifiers. */
export function isPaletteKey(e: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "altKey" | "shiftKey">): boolean {
  return (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k";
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
 * Density (014 T14), My account, Help and Sign out.
 */
export function AccountMenu({ session, help = false, onSignOut }: { session: Session; help?: boolean; onSignOut: () => void }) {
  const { pathname } = useLocation();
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
        {/* Help knows which page the person came from, so support need not ask (027). */}
        {help ? <Link to={`/support?from=${encodeURIComponent(pathname)}`}>Help</Link> : null}
        <Button size="sm" data-close onClick={() => window.dispatchEvent(new Event(TOUR_EVENT))}>
          Show me this screen
        </Button>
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
  const { signOut, state } = useSession();
  const { items: menuItems, activeId } = useMenu();
  const { pathname } = useLocation();
  const unread = useUnreadCount();
  // The unread count rides on the Notifications entry, a link or a fold-open button (017).
  const areas = useMemo(() => {
    const badge = unread ? <UnreadBadge count={unread} /> : undefined;
    // The unread count rides on My notifications, and on its area so it shows from anywhere.
    return buildAreas(menuItems).map((area) => {
      const inbox = badge && pagesOf(area).some((p) => p.id === INBOX || p.id === NOTIFICATIONS_REMOTE);
      if (!inbox) return area;
      const mark = (p: MenuPage) => (p.id === INBOX || p.id === NOTIFICATIONS_REMOTE ? { ...p, badge } : p);
      return { ...area, badge, sections: area.sections.map((s) => ({ ...s, pages: s.pages.map(mark) })) };
    });
  }, [menuItems, unread]);
  const area = areaOf(areas, activeId);
  // Beside the screen on a wide window (and remembered); over it, one visit at a time, below.
  const narrow = useMediaQuery(NARROW_MENU);
  const [menuCollapsed, setMenuCollapsed] = useState(() => readPrefs(session.userId).menuCollapsed ?? false);
  const [menuOpen, setMenuOpen] = useState(false);
  const expanded = narrow ? menuOpen : !menuCollapsed;
  useEffect(() => setMenuOpen(false), [activeId, narrow]);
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
    if (narrow) return setMenuOpen(!menuOpen);
    setMenuCollapsed(!menuCollapsed);
    writePrefs(session.userId, { menuCollapsed: !menuCollapsed });
  };
  const closeMenu = () => {
    setMenuOpen(false);
    document.getElementById(MENU_BUTTON)?.focus();
  };
  return (
    <AppShell
      header={
        <Header title={null}>
          {/* The menu's own mark is hidden on a phone, so the way home sits here (025). */}
          <Link to={HOME} className="ga-home-link" {...(pathname === HOME ? { "aria-current": "page" as const } : {})}>
            <ShieldIcon size={26} />
            <span className="ga-visually-hidden">GetAudits home</span>
          </Link>
          {area ? (
            <button
              id={MENU_BUTTON}
              type="button"
              className="ga-menu-button"
              aria-expanded={expanded}
              aria-controls={expanded ? MENU_PAGES : undefined}
              onClick={toggleMenu}
            >
              <Icon name="menu" size={20} />
              <span className="ga-visually-hidden">Menu: {area.label} pages</span>
            </button>
          ) : null}
          <button type="button" className="ga-goto" aria-keyshortcuts="Control+K Meta+K" onClick={() => setPaletteOpen(true)}>
            <Icon name="search" size={16} />
            <span className="ga-goto__text">Search or go to</span>
            <kbd className="ga-kbd" aria-hidden="true">
              Ctrl K
            </kbd>
          </button>
          <CompanySwitcher />
          <AccountMenu session={session} help={menuItems.some((m) => m.id === "support")} onSignOut={() => void signOut()} />
        </Header>
      }
      sidebar={
        <AreaMenu
          label="Main"
          areas={areas}
          activeArea={area?.id}
          activePage={activeId}
          expanded={expanded}
          overlay={narrow}
          onClose={closeMenu}
          pagesId={MENU_PAGES}
          homeHref={HOME}
          atHome={pathname === HOME}
          renderLink={(item, { children, ...props }) => (
            <Link to={item.href} {...props}>
              {children}
            </Link>
          )}
        />
      }
    >
      <RenewalBanner session={session} />
      <News items={state.status === "ready" ? state.me.announcements : []} userId={session.userId} />
      <BroadcastBanners />
      <div key={company.id} className="ga-remote-area" data-company-id={company.id}>
        <Breadcrumb
          items={breadcrumbFor(areas, activeId, pathname)}
          renderLink={(item, className) => (
            <Link className={className} to={item.href}>
              {item.label}
            </Link>
          )}
        />
        <Outlet />
      </div>
      <TourGate userId={session.userId} pathname={pathname} />
      {paletteOpen ? (
        <Suspense fallback={null}>
          <CommandPalette areas={areas} onClose={() => setPaletteOpen(false)} />
        </Suspense>
      ) : null}
    </AppShell>
  );
}
