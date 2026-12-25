import { useLayoutEffect, useRef, type ReactNode } from "react";
import { FilterButton } from "../data/FilterBar";
import { BrandMark, Copyright } from "./Brand";

export type AppShellProps = { header: ReactNode; sidebar: ReactNode; children: ReactNode };

/**
 * Page frame: skip link, the menu, then one sheet holding the header, the main area (id
 * `ga-main`) and the copyright footer (023).
 */
export function AppShell({ header, sidebar, children }: AppShellProps) {
  return (
    <div className="ga-shell">
      <a className="ga-skip-link" href="#ga-main">
        Skip to content
      </a>
      {sidebar}
      <div className="ga-shell__scroll">
        {header}
        <main id="ga-main" className="ga-shell__main" tabIndex={-1}>
          {children}
        </main>
        <footer className="ga-footer">
          <Copyright />
        </footer>
      </div>
    </div>
  );
}

export type HeaderProps = { title?: ReactNode; children?: ReactNode };

/** Top bar; the title defaults to the brand mark (shield then GetAudits). */
export function Header({ title = <BrandMark />, children }: HeaderProps) {
  const ref = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => el.parentElement?.style.setProperty("--ga-header-now", `${el.offsetHeight}px`));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return (
    <header ref={ref} className="ga-header">
      <span className="ga-header__title">{title}</span>
      <div className="ga-header__end">{children}</div>
    </header>
  );
}

/** A module the user may open, with its pages; the host places them in areas (023). */
export type SidebarItem = {
  id: string;
  label: string;
  href: string;
  /** Menu group id; decides the area of a page no area names (023 BR-023-02). */
  group?: string;
  /** Icon name from the kit's icon set. */
  icon?: string;
  /** The module's pages (017 FR-017-02). */
  children?: SidebarItem[];
};

export type BreadcrumbItem = { label: string; href?: string };

/**
 * Where the user is (017 FR-017-07): the module, then the page. Items with an `href` are links
 * (through `renderLink` when the host passes its router link); a last
 * item without one is the current page. On a page below a listed page, every item is a link.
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
              {!item.href ? (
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

/** The header's More menu: the kit's filter button as a menu of buttons; a choice closes it. */
function MoreMenu({ items }: { items: PageAction[] }) {
  return (
    <div className="ga-more-menu">
      <FilterButton
        label="More"
        buttonLabel="More actions"
        align="end"
        done={false}
        content={
          <>
            More
            <span className="ga-filter-button__caret" aria-hidden="true" />
          </>
        }
      >
        <ul className="ga-more-menu__list">
          {items.map((item) => (
            <li key={item.label}>
              <button type="button" className="ga-more-menu__item" data-close disabled={item.disabled} onClick={item.onSelect}>
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      </FilterButton>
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
