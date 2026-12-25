import { useHost } from "@getaudits/host-contract";
import type { SidebarItem } from "@getaudits/ui-kit";
import { useMemo } from "react";
import { useLocation } from "react-router";
import { useRemotes } from "../remotes/RemotesProvider";
import { activePage, buildMenu } from "./menu";

/** Menu items the user may open, from the manifest and their entitlement. */
export function useMenu(): { items: SidebarItem[]; activeId?: string } {
  const { state } = useRemotes();
  const { entitlement, session } = useHost();
  const { pathname } = useLocation();
  const manifest = state.status === "ready" ? state.manifest : undefined;
  const { licenceType, owner } = session;
  const items = useMemo(
    () => (manifest ? buildMenu(manifest, entitlement, licenceType, owner === true) : []),
    [manifest, entitlement, licenceType, owner],
  );
  // The current page when the module lists its pages, else the module (017 plan A3).
  return { items, activeId: manifest && activePage(manifest, pathname) };
}
