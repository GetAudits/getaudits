import { type ReactNode, useEffect, useId, useRef, useState } from "react";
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
  /** The module's pages (017 FR-017-02); with two or more the entry opens to list them. */
  children?: SidebarItem[];
  /** Shown after the label, link or fold-open button alike, such as an unread count. */
  badge?: ReactNode;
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
  /** Folded section ids (017 FR-017-04); with `onToggleGroup` the headings fold and unfold. */
  foldedGroups?: string[];
  onToggleGroup?: (groupId: string) => void;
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
  foldedGroups,
  onToggleGroup,
}: SidebarProps) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  // The module that holds the current page (017 FR-017-03).
  const holder = items.find((i) => i.id === activeId || i.children?.some((c) => c.id === activeId));
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(holder ? [holder.id] : []));
  // A choice on a narrow screen closes the list; the module holding a new page opens.
  useEffect(() => {
    setOpen(false);
    if (holder) setExpanded((e) => (e.has(holder.id) ? e : new Set([...e, holder.id])));
  }, [activeId, holder]);

  const current = holder;
  const nested = (item: SidebarItem) => !collapsed && (item.children?.length ?? 0) > 1;
  const link = (item: SidebarItem, child = false) => {
    const active = item.id === activeId || (!child && !nested(item) && item.id === holder?.id);
    const base = child ? "ga-sidebar__link ga-sidebar__link--child" : "ga-sidebar__link";
    const props: SidebarLinkProps = {
      className: active ? `${base} ga-sidebar__link--active` : base,
      ...(active ? { "aria-current": "page" as const } : {}),
      ...(collapsed ? { title: item.label } : {}),
      children: (
        <>
          {item.icon && !child ? <Icon name={item.icon} size={18} /> : null}
          <span className="ga-sidebar__label">{item.label}</span>
          {item.badge}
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
  const entry = (item: SidebarItem) => {
    if (!nested(item)) {
      // One page, or icons only: the module links straight to its (first) page.
      const only = item.children?.length === 1 ? { ...item, href: item.children[0]!.href } : item;
      return link(only);
    }
    const isOpen = expanded.has(item.id);
    const pagesId = `${listId}-${item.id}`;
    return (
      <>
        <button
          type="button"
          className={item.id === holder?.id ? "ga-sidebar__link ga-sidebar__module ga-sidebar__module--current" : "ga-sidebar__link ga-sidebar__module"}
          aria-expanded={isOpen}
          aria-controls={pagesId}
          onClick={() =>
            setExpanded((e) => {
              const next = new Set(e);
              if (next.has(item.id)) next.delete(item.id);
              else next.add(item.id);
              return next;
            })
          }
        >
          {item.icon ? <Icon name={item.icon} size={18} /> : null}
          <span className="ga-sidebar__label">{item.label}</span>
          {item.badge}
          <span className="ga-sidebar__chevron" aria-hidden="true" />
        </button>
        {isOpen ? (
          <ul id={pagesId} className="ga-sidebar__pages" aria-label={item.label}>
            {item.children!.map((c) => (
              <li key={c.id}>{link(c, true)}</li>
            ))}
          </ul>
        ) : null}
      </>
    );
  };
  const list = (list: SidebarItem[], name?: string) => (
    <ul className="ga-sidebar__list" aria-label={name}>
      {list.map((item) => (
        <li key={item.id}>{entry(item)}</li>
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
    const foldable = Boolean(onToggleGroup) && !collapsed;
    body = sections.map(({ group, members }) => {
      const headingId = `${listId}-${group.id || "more"}`;
      const folded = foldable && (foldedGroups ?? []).includes(group.id);
      // A folded section still shows the module holding the current page (017 plan, Risks).
      const shown = folded ? members.filter((m) => m.id === holder?.id) : members;
      return (
        <section key={group.id || "more"} className="ga-sidebar__group" aria-labelledby={headingId}>
          <h2 id={headingId} className="ga-sidebar__heading">
            {foldable ? (
              <button type="button" className="ga-sidebar__fold" aria-expanded={!folded} onClick={() => onToggleGroup!(group.id)}>
                {group.label}
                <span className="ga-sidebar__chevron" aria-hidden="true" />
              </button>
            ) : (
              group.label
            )}
          </h2>
          {shown.length ? list(shown, group.label) : null}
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

export type BreadcrumbItem = { label: string; href?: string };

/**
 * Where the user is (017 FR-017-07): the module, then the page. Items with an `href` are links
 * (through `renderLink` when the host passes its router link); the last is the current page.
 */
export function Breadcrumb({
  items,
  renderLink,
}: {
  items: BreadcrumbItem[];
  renderLink?: (item: BreadcrumbItem & { href: string }, className: string) => ReactNode;
}) {
  if (!items.length) return null;
  return (
    <nav className="ga-breadcrumb" aria-label="Breadcrumb">
      <ol>
        {items.map((item, i) => {
          const last = i === items.length - 1;
          return (
            <li key={`${i}-${item.label}`}>
              {last || !item.href ? (
                <span aria-current={last ? "page" : undefined}>{item.label}</span>
              ) : renderLink ? (
                renderLink({ ...item, href: item.href }, "ga-breadcrumb__link")
              ) : (
                <a className="ga-breadcrumb__link" href={item.href}>
                  {item.label}
                </a>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** One less used page action, listed in the header's More menu (018, FR-018-02). */
export type PageAction = { label: string; onSelect: () => void; disabled?: boolean };

export type PageHeaderProps = {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  /** Less used actions (Export, Print, Duplicate), shown in a "More" menu after `actions`. */
  more?: PageAction[];
};

/** The header's More menu: a disclosure of buttons; Escape or a choice closes it and focus returns. */
function MoreMenu({ items }: { items: PageAction[] }) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    button.current?.focus();
  };
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);
  return (
    <div
      ref={root}
      className="ga-more-menu"
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          e.stopPropagation();
          close();
        }
      }}
    >
      <button
        ref={button}
        type="button"
        className="ga-button ga-button--secondary ga-button--md ga-more-menu__trigger"
        aria-label="More actions"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((v) => !v)}
      >
        More
        <span className="ga-filter-button__caret" aria-hidden="true" />
      </button>
      <ul id={listId} className="ga-more-menu__list" hidden={!open}>
        {items.map((item) => (
          <li key={item.label}>
            <button
              type="button"
              className="ga-more-menu__item"
              disabled={item.disabled}
              onClick={() => {
                item.onSelect();
                close();
              }}
            >
              {item.label}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function PageHeader({ title, description, actions, more }: PageHeaderProps) {
  const hasMore = Boolean(more && more.length > 0);
  return (
    <div className="ga-page-header">
      <div>
        <h1 className="ga-page-header__title">{title}</h1>
        {description ? <p className="ga-page-header__description">{description}</p> : null}
      </div>
      {actions || hasMore ? (
        <div className="ga-page-header__actions">
          {actions}
          {hasMore ? <MoreMenu items={more!} /> : null}
        </div>
      ) : null}
    </div>
  );
}
