import {
  can,
  hasAnyFeature,
  licenceAllowed,
  type Entitlement,
  type LicenceType,
  type RemoteEntry,
  type RemotesManifest,
} from "@getaudits/host-contract";
import type { BreadcrumbItem, MenuArea, SidebarItem } from "@getaudits/ui-kit";
import { ACCOUNT_PAGE, areaOf, pagesOf } from "./areas";

/**
 * Whether the user may open a remote: their licence is in `requires.licences` and they hold one
 * of `requires.anyFeature`. Missing or empty lists allow everyone. The server still checks every
 * API call; this only decides what the host shows (AC-001-02).
 */
export function remoteAllowed(
  remote: RemoteEntry,
  entitlement: Entitlement,
  licence: LicenceType,
): boolean {
  return (
    licenceAllowed(licence, remote.requires?.licences) &&
    hasAnyFeature(entitlement, remote.requires?.anyFeature ?? [])
  );
}

/** The address of one of a remote's pages; the empty path is the module's own index. */
function pageHref(remote: RemoteEntry, path: string): string {
  return path ? `/${remote.path}/${path}` : `/${remote.path}`;
}

/**
 * Menu items for the remotes the user may open, in manifest order, each with the pages the user
 * may open under it (017 plan A2): a page needs any of its actions (none listed: everyone), or
 * the account owner for an owner-only page. A module with pages links to its first allowed one.
 * The menu only hides; every route and API still checks on the server.
 */
export function buildMenu(
  manifest: RemotesManifest,
  entitlement: Entitlement,
  licence: LicenceType,
  owner = false,
): SidebarItem[] {
  return manifest.remotes
    .filter((r) => remoteAllowed(r, entitlement, licence))
    .flatMap((r) => {
      const children = (r.pages ?? [])
        .filter((p) => (p.ownerOnly ? owner : !p.anyAction?.length || p.anyAction.some((a) => can(entitlement, a))))
        .map((p) => ({ id: `${r.name}/${p.path}`, label: p.label, href: pageHref(r, p.path) }));
      // Every page needs a permission the user lacks: nothing in this module to open.
      if (r.pages?.length && !children.length) return [];
      return {
        id: r.name,
        label: r.label,
        href: children[0]?.href ?? `/${r.path}`,
        ...(r.group ? { group: r.group } : {}),
        ...(r.icon ? { icon: r.icon } : {}),
        ...(children.length ? { children } : {}),
      };
    });
}

/**
 * The menu id of the current page (017 plan A3; `account` is the host's own page): the listed page whose address is the longest
 * prefix of the pathname, else the module, else nothing.
 */
export function activePage(manifest: RemotesManifest, pathname: string): string | undefined {
  if (pathname === ACCOUNT_PAGE.href) return ACCOUNT_PAGE.id;
  const remote = remoteForPath(manifest, pathname);
  if (!remote) return undefined;
  const rest = pathname.split("/").filter(Boolean).slice(1).join("/");
  let best: string | undefined;
  for (const p of remote.pages ?? []) {
    const fits = p.path === "" || rest === p.path || rest.startsWith(`${p.path}/`);
    if (fits && (best === undefined || p.path.length > best.length)) best = p.path;
  }
  return best === undefined ? remote.name : `${remote.name}/${best}`;
}

/** The breadcrumb for the current page (023 FR-023-05): the area, then the page. */
export function breadcrumbFor(areas: MenuArea[], activeId: string | undefined, pathname = ""): BreadcrumbItem[] {
  const area = areaOf(areas, activeId);
  if (!area) return [];
  const page = pagesOf(area).find((p) => p.id === activeId);
  if (!page) return [{ label: area.label }];
  // Below a listed page (one checklist, one audit) its name leads back to it.
  const below = pathname.startsWith(`${page.href}/`) && pathname !== `${page.href}/`;
  return [{ label: area.label, href: area.href }, { label: page.label, ...(below ? { href: page.href } : {}) }];
}

/** The remote that owns a pathname, by its first segment. */
export function remoteForPath(manifest: RemotesManifest, pathname: string): RemoteEntry | undefined {
  const segment = pathname.split("/").filter(Boolean)[0];
  return manifest.remotes.find((r) => r.path === segment);
}
