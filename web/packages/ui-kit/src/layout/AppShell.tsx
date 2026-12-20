import type { ReactNode } from "react";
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

export type SidebarItem = { id: string; label: string; href: string };

export type SidebarProps = {
  label: string;
  items: SidebarItem[];
  activeId?: string;
  /** The host passes its router link; the kit never imports the router. */
  renderLink?: (item: SidebarItem, props: { className: string; "aria-current"?: "page" }) => ReactNode;
};

export function Sidebar({ label, items, activeId, renderLink }: SidebarProps) {
  return (
    <nav className="ga-sidebar" aria-label={label}>
      <ul>
        {items.map((item) => {
          const active = item.id === activeId;
          const props = {
            className: active ? "ga-sidebar__link ga-sidebar__link--active" : "ga-sidebar__link",
            ...(active ? { "aria-current": "page" as const } : {}),
          };
          return (
            <li key={item.id}>
              {renderLink ? (
                renderLink(item, props)
              ) : (
                <a href={item.href} {...props}>
                  {item.label}
                </a>
              )}
            </li>
          );
        })}
      </ul>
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
