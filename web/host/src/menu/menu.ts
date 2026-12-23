import {
  can,
  hasAnyFeature,
  licenceAllowed,
  type Entitlement,
  type LicenceType,
  type RemoteEntry,
  type RemotesManifest,
} from "@getaudits/host-contract";
import type { BreadcrumbItem, SidebarGroup, SidebarItem } from "@getaudits/ui-kit";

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
    .map((r) => {
      const children = (r.pages ?? [])
        .filter((p) => (p.ownerOnly ? owner : !p.anyAction?.length || p.anyAction.some((a) => can(entitlement, a))))
        .map((p) => ({ id: `${r.name}/${p.path}`, label: p.label, href: pageHref(r, p.path) }));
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
 * The menu id of the current page (017 plan A3): the listed page whose address is the longest
 * prefix of the pathname, else the module, else nothing.
 */
export function activePage(manifest: RemotesManifest, pathname: string): string | undefined {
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

/** The breadcrumb for the current menu id (017 FR-017-07): the module, then the page. */
export function breadcrumbFor(items: SidebarItem[], activeId: string | undefined): BreadcrumbItem[] {
  if (!activeId) return [];
  for (const item of items) {
    if (item.id === activeId) return [{ label: item.label }];
    const page = item.children?.find((c) => c.id === activeId);
    if (page) return [{ label: item.label, href: item.href }, { label: page.label }];
  }
  return [];
}

/** Side menu groups in the order the menu shows them (014 FR-014-04). */
export const MENU_GROUP_LIST: SidebarGroup[] = [
  { id: "operate", label: "Operate" },
  { id: "setup", label: "Set up" },
  { id: "insights", label: "Insights" },
];

/** The remote that owns a pathname, by its first segment. */
export function remoteForPath(manifest: RemotesManifest, pathname: string): RemoteEntry | undefined {
  const segment = pathname.split("/").filter(Boolean)[0];
  return manifest.remotes.find((r) => r.path === segment);
}
