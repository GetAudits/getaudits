import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveNodeApiPlatformHierarchyNodesNodeIdArchivePost,
  createNodeApiPlatformHierarchyNodesPost,
  createTypeApiPlatformHierarchyTypesPost,
  listTypesApiPlatformHierarchyTypesGet,
  moveNodeApiPlatformHierarchyNodesNodeIdMovePost,
  restoreNodeApiPlatformHierarchyNodesNodeIdRestorePost,
  treeApiPlatformHierarchyGet,
  updateNodeApiPlatformHierarchyNodesNodeIdPut,
  updateTypeApiPlatformHierarchyTypesTypeIdPut,
} from "../api/generated/sdk.gen";
import type { HierarchyTypeIn, HierarchyTypeOut, NodeCreate, NodeOut, NodeUpdate } from "../api/generated/types.gen";

export type { HierarchyTypeIn, HierarchyTypeOut, NodeCreate, NodeOut, NodeUpdate };

export const listNodes = (client: Client, archived: boolean, signal?: AbortSignal) =>
  unwrap(treeApiPlatformHierarchyGet({ client, signal, query: { status: archived ? 2 : 1 } }));

export const listTypes = (client: Client, signal?: AbortSignal) =>
  unwrap(listTypesApiPlatformHierarchyTypesGet({ client, signal }));

export const createType = (client: Client, body: HierarchyTypeIn) =>
  unwrap(createTypeApiPlatformHierarchyTypesPost({ client, body }));

export const updateType = (client: Client, id: string, body: HierarchyTypeIn) =>
  unwrap(updateTypeApiPlatformHierarchyTypesTypeIdPut({ client, path: { type_id: id }, body }));

export const createNode = (client: Client, body: NodeCreate) =>
  unwrap(createNodeApiPlatformHierarchyNodesPost({ client, body }));

export const updateNode = (client: Client, id: string, body: NodeUpdate) =>
  unwrap(updateNodeApiPlatformHierarchyNodesNodeIdPut({ client, path: { node_id: id }, body }));

export const moveNode = (client: Client, id: string, parentId: string) =>
  unwrap(moveNodeApiPlatformHierarchyNodesNodeIdMovePost({ client, path: { node_id: id }, body: { parentId } }));

export const setNodeArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveNodeApiPlatformHierarchyNodesNodeIdArchivePost({ client, path: { node_id: id } })
      : restoreNodeApiPlatformHierarchyNodesNodeIdRestorePost({ client, path: { node_id: id } }),
  );

/** Names from the root down to the node, for a breadcrumb such as "Global Root / North". */
export function trail(node: NodeOut, byId: Map<string, NodeOut>): string {
  const names: string[] = [];
  let current: NodeOut | undefined = node;
  const seen = new Set<string>();
  while (current && !seen.has(current.id)) {
    seen.add(current.id);
    names.unshift(current.name);
    current = current.parentId ? byId.get(current.parentId) : undefined;
  }
  return names.join(" / ");
}
