import { useEffect, useId, useRef, type ReactNode } from "react";
import { Icon } from "../states/Icon";
import { BrandMark } from "./Brand";

export type MenuPage = {
  id: string;
  label: string;
  href: string;
  /** Shown after the label, such as an unread count. */
  badge?: ReactNode;
};

export type MenuSection = { heading?: string; pages: MenuPage[] };

export type MenuArea = {
  id: string;
  label: string;
  /** Icon name from the kit's icon set. */
  icon: string;
  /** The area's first page the user may open. */
  href: string;
  sections: MenuSection[];
  badge?: ReactNode;
};

export type MenuLinkProps = {
  className: string;
  "aria-current"?: "page" | "true";
  onClick?: () => void;
  children: ReactNode;
};

export type AreaMenuProps = {
  label: string;
  areas: MenuArea[];
  activeArea?: string;
  activePage?: string;
  /** Whether the current area's pages show. */
  expanded: boolean;
  /** The pages open over the screen (narrow screens) instead of beside it. */
  overlay?: boolean;
  /** Called to close the overlay: Escape, a click outside, or a page chosen. */
  onClose?: () => void;
  /** Id of the page list, for the button that opens it. */
  pagesId?: string;
  /** Address the brand mark opens (025); without it the mark is plain. */
  homeHref?: string;
  /** True on the page the brand mark opens. */
  atHome?: boolean;
  /** The host passes its router link; the kit never imports the router. */
  renderLink?: (item: { href: string }, props: MenuLinkProps) => ReactNode;
};

/**
 * The menu (023 FR-023-01 to 05): a navy rail with one entry per area, and the current area's
 * pages in a column beside it. On a phone the rail is a bar at the bottom of the screen.
 */
export function AreaMenu({
  label,
  areas,
  activeArea,
  activePage,
  expanded,
  overlay = false,
  onClose,
  pagesId,
  homeHref,
  atHome = false,
  renderLink = ({ href }, props) => <a href={href} {...props} />,
}: AreaMenuProps) {
  const ownId = useId();
  const id = pagesId ?? ownId;
  const pages = useRef<HTMLDivElement>(null);
  const area = areas.find((a) => a.id === activeArea);
  const open = expanded && area !== undefined;
  const floating = open && overlay;

  useEffect(() => {
    if (!floating) return;
    const links = pages.current;
    (links?.querySelector<HTMLElement>("[aria-current]") ?? links?.querySelector<HTMLElement>("a"))?.focus();
  }, [floating]);

  // A long area opens with the current page in view.
  useEffect(() => {
    pages.current?.querySelector("[aria-current]")?.scrollIntoView?.({ block: "nearest" });
  }, [activePage, open]);

  return (
    <nav
      className="ga-menu"
      aria-label={label}
      data-overlay={String(overlay)}
      onKeyDown={(e) => {
        if (!floating) return;
        if (e.key === "Escape") onClose?.();
        if (e.key !== "Tab") return;
        // The page behind the open list is covered, so Tab goes round the menu.
        const links = e.currentTarget.querySelectorAll<HTMLElement>("a[href], button");
        const edge = e.shiftKey ? links[0] : links[links.length - 1];
        if (document.activeElement !== edge) return;
        e.preventDefault();
        (e.shiftKey ? links[links.length - 1] : links[0])?.focus();
      }}
    >
      <div className="ga-menu__rail">
        {homeHref ? (
          renderLink(
            { href: homeHref },
            {
              className: "ga-menu__mark ga-menu__mark--link",
              ...(atHome ? { "aria-current": "page" as const } : {}),
              children: (
                <>
                  <BrandMark size={28} />{" "}
                  <span className="ga-visually-hidden">home</span>
                </>
              ),
            },
          )
        ) : (
          <span className="ga-menu__mark">
            <BrandMark size={28} />
          </span>
        )}
        <ul className="ga-menu__areas" aria-label="Areas">
          {areas.map((a) => (
            <li key={a.id}>
              {renderLink(a, {
                className: "ga-menu__area",
                ...(a.id === activeArea ? { "aria-current": "true" as const } : {}),
                children: (
                  <>
                    <Icon name={a.icon} size={22} />
                    <span>{a.label}</span>
                    {a.badge}
                  </>
                ),
              })}
            </li>
          ))}
        </ul>
      </div>
      {floating ? <div className="ga-menu__scrim" aria-hidden="true" onClick={onClose} /> : null}
      {open ? (
        <div id={id} ref={pages} className="ga-menu__pages">
          <p className="ga-menu__title">{area.label}</p>
          {area.sections.map((s, i) => (
            <div key={s.heading ?? i}>
              {s.heading ? <p className="ga-menu__heading">{s.heading}</p> : null}
              <ul className="ga-menu__list" aria-label={s.heading ?? area.label}>
                {s.pages.map((p) => (
                  <li key={p.id}>
                    {renderLink(p, {
                      className: "ga-menu__page",
                      ...(p.id === activePage ? { "aria-current": "page" as const } : {}),
                      ...(overlay ? { onClick: onClose } : {}),
                      children: (
                        <>
                          <span>{p.label}</span>
                          {p.badge}
                        </>
                      ),
                    })}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      ) : null}
    </nav>
  );
}
