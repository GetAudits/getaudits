import {
  hasAnyFeature,
  licenceAllowed,
  type Entitlement,
  type LicenceType,
  type RemoteEntry,
  type RemotesManifest,
} from "@getaudits/host-contract";
import type { SidebarGroup, SidebarItem } from "@getaudits/ui-kit";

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

/** Menu items for the remotes the user may open, in manifest order. */
export function buildMenu(
  manifest: RemotesManifest,
  entitlement: Entitlement,
  licence: LicenceType,
): SidebarItem[] {
  return manifest.remotes
    .filter((r) => remoteAllowed(r, entitlement, licence))
    .map((r) => ({
      id: r.name,
      label: r.label,
      href: `/${r.path}`,
      ...(r.group ? { group: r.group } : {}),
      ...(r.icon ? { icon: r.icon } : {}),
    }));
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
