import { type ReactNode, useEffect, useId, useState } from "react";
import { Icon } from "../states/Icon";
import { BrandMark, Copyright } from "./Brand";

export type AppShellProps = { header: ReactNode; sidebar: ReactNode; children: ReactNode };

/** Page frame: skip link, header, sidebar, the main area (id `ga-main`) and the copyright footer. */
export function AppShell({ header, sidebar, children }: AppShellProps) {
  return (
    <div className="ga-shell">
      <a className="ga-skip-link" href="#ga-main">
        Skip to content
      </a>
      {header}
      <div className="ga-shell__body">
        {sidebar}
        <main id="ga-main" className="ga-shell__main" tabIndex={-1}>
          {children}
        </main>
      </div>
      <footer className="ga-footer">
        <Copyright />
      </footer>
    </div>
  );
}

export type HeaderProps = { title?: ReactNode; children?: ReactNode };

/** Top bar; the title defaults to the brand mark (shield then GetAudits). */
export function Header({ title = <BrandMark />, children }: HeaderProps) {
  return (
    <header className="ga-header">
      <span className="ga-header__title">{title}</span>
      <div className="ga-header__end">{children}</div>
    </header>
  );
}

export type SidebarItem = {
  id: string;
  label: string;
  href: string;
  /** Menu group id; items without a known group are listed under "More" (014 T5). */
  group?: string;
  /** Icon name from the kit's icon set. */
  icon?: string;
};

export type SidebarGroup = { id: string; label: string };

export type SidebarLinkProps = {
  className: string;
  "aria-current"?: "page";
  title?: string;
  children: ReactNode;
};

export type SidebarProps = {
  label: string;
  items: SidebarItem[];
  activeId?: string;
  /** Groups in menu order. Without them the menu is one flat list, as before 014. */
  groups?: SidebarGroup[];
  /** Icons only, labels kept as accessible names and tooltips. */
  collapsed?: boolean;
  /** Shows the collapse button when given. */
  onToggleCollapsed?: () => void;
  /**
   * The host passes its router link; the kit never imports the router. `props.children` is the
   * icon and label to render inside the link.
   */
  renderLink?: (item: SidebarItem, props: SidebarLinkProps) => ReactNode;
};

const MORE: SidebarGroup = { id: "", label: "More" };

/**
 * Side menu (FR-014-04): groups under quiet headings, an icon beside each label, the active
 * module marked with the accent bar, collapsible to icons. On narrow screens a "Menu" button
 * naming the current module opens and closes the list, so the page is not pushed down.
 */
export function Sidebar({
  label,
  items,
  activeId,
  groups,
  collapsed = false,
  onToggleCollapsed,
  renderLink,
}: SidebarProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  // A choice on a narrow screen closes the list.
  useEffect(() => setOpen(false), [activeId]);

  const current = items.find((i) => i.id === activeId);
  const link = (item: SidebarItem) => {
    const active = item.id === activeId;
    const props: SidebarLinkProps = {
      className: active ? "ga-sidebar__link ga-sidebar__link--active" : "ga-sidebar__link",
      ...(active ? { "aria-current": "page" as const } : {}),
      ...(collapsed ? { title: item.label } : {}),
      children: (
        <>
          {item.icon ? <Icon name={item.icon} size={18} /> : null}
          <span className="ga-sidebar__label">{item.label}</span>
        </>
      ),
    };
    if (renderLink) return renderLink(item, props);
    const { children, ...rest } = props;
    return (
      <a href={item.href} {...rest}>
        {children}
      </a>
    );
  };
  const list = (list: SidebarItem[], name?: string) => (
    <ul className="ga-sidebar__list" aria-label={name}>
      {list.map((item) => (
        <li key={item.id}>{link(item)}</li>
      ))}
    </ul>
  );

  let body: ReactNode;
  if (!groups) {
    body = list(items);
  } else {
    const known = new Set(groups.map((g) => g.id));
    const sections = [...groups, MORE]
      .map((g) => ({
        group: g,
        members: items.filter((i) => (g === MORE ? !known.has(i.group ?? "") : i.group === g.id)),
      }))
      .filter((s) => s.members.length > 0);
    body = sections.map(({ group, members }) => {
      const headingId = `${listId}-${group.id || "more"}`;
      return (
        <section key={group.id || "more"} className="ga-sidebar__group" aria-labelledby={headingId}>
          <h2 id={headingId} className="ga-sidebar__heading">
            {group.label}
          </h2>
          {list(members, group.label)}
        </section>
      );
    });
  }

  return (
    <nav
      className="ga-sidebar"
      aria-label={label}
      data-collapsed={String(collapsed)}
      data-open={String(open)}
    >
      <button
        type="button"
        className="ga-sidebar__disclosure"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="menu" size={18} />
        <span>{current ? `Menu: ${current.label}` : "Menu"}</span>
      </button>
      <div id={listId} className="ga-sidebar__body">
        {body}
      </div>
      {onToggleCollapsed ? (
        <button
          type="button"
          className="ga-sidebar__collapse"
          aria-pressed={collapsed}
          onClick={onToggleCollapsed}
        >
          <Icon name="panel-left" size={18} />
          <span className="ga-sidebar__label">{collapsed ? "Expand menu" : "Collapse menu"}</span>
        </button>
      ) : null}
    </nav>
  );
}

export type PageHeaderProps = { title: string; description?: ReactNode; actions?: ReactNode };

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <div className="ga-page-header">
      <div>
        <h1 className="ga-page-header__title">{title}</h1>
        {description ? <p className="ga-page-header__description">{description}</p> : null}
      </div>
      {actions ? <div className="ga-page-header__actions">{actions}</div> : null}
    </div>
  );
}
