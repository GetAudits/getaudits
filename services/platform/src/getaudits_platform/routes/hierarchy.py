"""Location hierarchy (FR-001-10 read list; feature 002 T16: FR-002-44, AC-002-26, plan A14).

Types are the levels (region, area); nodes form one tree under the tenant's root. A move
rewrites the moved subtree's paths in the request transaction. A node is archived only when
no active child node and no active location sits on it. The People tab reads
`GET /users/people-tree` (Q7).
"""

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Header, Query, Request
from getaudits_shared.activity import write_activity
from getaudits_shared.auth import Claims, current_claims
from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id, normalize_id

from getaudits_platform.access import check_company_header, granting, require_action
from getaudits_platform.context import RequestContext, request_context
from getaudits_platform.repo import hierarchy as repo
from getaudits_platform.repo import tags as tags_repo
from getaudits_platform.repo.locations import hierarchy_nodes
from getaudits_platform.schemas.hierarchy import (
    HierarchyTypeIn,
    HierarchyTypeOut,
    NodeCreate,
    NodeMove,
    NodeOut,
    NodeUpdate,
)
from getaudits_platform.schemas.locations import HierarchyNodeOut

router = APIRouter(tags=["hierarchy"])
FEATURE = "feat:hierarchy_nodes"
ClaimsDep = Annotated[Claims, Depends(current_claims)]
CompanyHeader = Annotated[str | None, Header(alias="X-Company-Id")]
DUPLICATE_TYPE = "A hierarchy type with this name already exists"
DUPLICATE_CODE = "A node with this code already exists"
READERS = ((FEATURE, "hierarchy_node:portal:view"), ("feat:locations", "location:portal:view"))


def _can_read(ctx: RequestContext) -> None:
    if not any(granting(ctx.access, f, a) for f, a in READERS):
        raise ApiError(403, "forbidden", "Not allowed: hierarchy")


def _id(value: str, what: str) -> str:
    try:
        return normalize_id(value)
    except ValueError as exc:
        raise ApiError(404, "not_found", f"{what} not found") from exc


async def _log(ctx: RequestContext, action: str, kind: str, before, after, out) -> None:
    def snap(row: dict) -> dict:
        return out.model_validate(row).model_dump(mode="json", by_alias=True)

    await write_activity(
        ctx.cur,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user["id"],
        action=action,
        entity_type=kind,
        entity_id=after["id"],
        before=snap(before) if before else None,
        after=snap(after),
        request_id=ctx.request_id,
    )


@router.get(
    "/hierarchy-nodes",
    response_model=list[HierarchyNodeOut],
    summary="Active hierarchy nodes, optionally of one hierarchy type",
)
async def list_hierarchy_nodes(
    request: Request, claims: ClaimsDep, hierarchy_type: str | None = None
) -> list[HierarchyNodeOut]:
    async with request_context(request, claims) as ctx:
        _can_read(ctx)
        rows = await hierarchy_nodes(ctx.cur, hierarchy_type)
    return [HierarchyNodeOut.model_validate(r) for r in rows]


# Types


@router.get("/hierarchy-types", response_model=list[HierarchyTypeOut], summary="Hierarchy types")
async def list_types(request: Request, claims: ClaimsDep) -> list[HierarchyTypeOut]:
    async with request_context(request, claims) as ctx:
        _can_read(ctx)
        rows = await repo.types(ctx.cur)
    return [HierarchyTypeOut.model_validate(r) for r in rows]


@router.post(
    "/hierarchy-types",
    response_model=HierarchyTypeOut,
    status_code=201,
    summary="Create a hierarchy type",
)
async def create_type(
    request: Request, claims: ClaimsDep, body: HierarchyTypeIn, x_company_id: CompanyHeader = None
) -> HierarchyTypeOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "hierarchy_node:portal:create")
            if await repo.name_taken(ctx.cur, body.name):
                raise ApiError(409, "duplicate_name", DUPLICATE_TYPE)
            row = await repo.insert_type(
                ctx.cur,
                {
                    "id": new_id(),
                    "tenant_id": ctx.tenant_id,
                    "type": repo.type_key(body.name),
                    "name": body.name,
                    "is_analytics_spine": body.is_analytics_spine,
                },
            )
            if body.is_analytics_spine:
                await repo.clear_spine(ctx.cur, row["id"])
            await _log(ctx, "create", "hierarchy_type", None, row, HierarchyTypeOut)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_name", DUPLICATE_TYPE) from exc
    return HierarchyTypeOut.model_validate(row)


@router.put(
    "/hierarchy-types/{type_id}",
    response_model=HierarchyTypeOut,
    summary="Rename a hierarchy type or make it the analytics spine",
)
async def update_type(
    request: Request,
    claims: ClaimsDep,
    type_id: str,
    body: HierarchyTypeIn,
    x_company_id: CompanyHeader = None,
) -> HierarchyTypeOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "hierarchy_node:portal:edit")
        before = await repo.get_type(ctx.cur, _id(type_id, "Hierarchy type"), lock=True)
        if before is None:
            raise ApiError(404, "not_found", "Hierarchy type not found")
        if await repo.name_taken(ctx.cur, body.name, before["id"]):
            raise ApiError(409, "duplicate_name", DUPLICATE_TYPE)
        after = await repo.update_type(ctx.cur, before["id"], body.name, body.is_analytics_spine)
        if body.is_analytics_spine:
            await repo.clear_spine(ctx.cur, before["id"])
        await _log(ctx, "update", "hierarchy_type", before, after, HierarchyTypeOut)
    return HierarchyTypeOut.model_validate(after)


# Nodes


@router.get("/hierarchy", response_model=list[NodeOut], summary="The hierarchy tree with counts")
async def tree(
    request: Request,
    claims: ClaimsDep,
    status: Annotated[int, Query(ge=1, le=2, description="1 active, 2 archived")] = 1,
) -> list[NodeOut]:
    async with request_context(request, claims) as ctx:
        require_action(ctx.access, FEATURE, "hierarchy_node:portal:view")
        rows = await repo.nodes(ctx.cur, status)
    return [NodeOut.model_validate(r) for r in rows]


async def _load(ctx: RequestContext, node_id: str, *, lock: bool = False) -> dict:
    row = await repo.get_node(ctx.cur, _id(node_id, "Node"), lock=lock)
    if row is None:
        raise ApiError(404, "not_found", "Node not found")
    return row


async def _active_parent(ctx: RequestContext, parent_id: str) -> dict:
    try:
        pid = normalize_id(parent_id)
    except ValueError:
        pid = None
    parent = await repo.get_node(ctx.cur, pid, lock=True) if pid else None
    if parent is None or parent["status"] != 1:
        raise ApiError(422, "invalid_parent", "Choose an active parent node", {"field": "parentId"})
    return parent


def _not_root(node: dict, verb: str) -> None:
    if node["parent_id"] is None:
        raise ApiError(403, "system_record", f"The root node cannot be {verb}")


@router.post("/hierarchy-nodes", response_model=NodeOut, status_code=201, summary="Create a node")
async def create_node(
    request: Request, claims: ClaimsDep, body: NodeCreate, x_company_id: CompanyHeader = None
) -> NodeOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "hierarchy_node:portal:create")
            htype = await repo.get_type(ctx.cur, _id(body.hierarchy_type_id, "Hierarchy type"))
            if htype is None or htype["status"] != 1:
                raise ApiError(
                    422,
                    "invalid_hierarchy_type",
                    "Choose an active hierarchy type",
                    {"field": "hierarchyTypeId"},
                )
            parent = await _active_parent(ctx, body.parent_id)
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags)
            node_id = new_id()
            await repo.insert_node(
                ctx.cur,
                {
                    "id": node_id,
                    "tenant_id": ctx.tenant_id,
                    "hierarchy_type_id": htype["id"],
                    "parent_id": parent["id"],
                    "name": body.name,
                    "code": body.code,
                    "path": f"{parent['path']}{node_id}/",
                    "tags": list(dict.fromkeys(body.tags)),
                },
            )
            row = await repo.get_node(ctx.cur, node_id)
            await _log(ctx, "create", "hierarchy_node", None, row, NodeOut)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", DUPLICATE_CODE, {"field": "code"}) from exc
    return NodeOut.model_validate(row)


@router.put("/hierarchy-nodes/{node_id}", response_model=NodeOut, summary="Edit a node")
async def update_node(
    request: Request,
    claims: ClaimsDep,
    node_id: str,
    body: NodeUpdate,
    x_company_id: CompanyHeader = None,
) -> NodeOut:
    try:
        async with request_context(request, claims) as ctx:
            await check_company_header(ctx.cur, ctx.access, x_company_id)
            require_action(ctx.access, FEATURE, "hierarchy_node:portal:edit")
            before = await _load(ctx, node_id, lock=True)
            if before["status"] == 2:
                raise ApiError(409, "node_archived", "Restore the node before changing it")
            await tags_repo.check_labels(ctx.cur, ctx.tenant_id, body.tags, before["tags"])
            await repo.update_node(
                ctx.cur,
                before["id"],
                {"name": body.name, "code": body.code, "tags": list(dict.fromkeys(body.tags))},
            )
            after = await repo.get_node(ctx.cur, before["id"])
            await _log(ctx, "update", "hierarchy_node", before, after, NodeOut)
    except psycopg.errors.UniqueViolation as exc:
        raise ApiError(409, "duplicate_code", DUPLICATE_CODE, {"field": "code"}) from exc
    return NodeOut.model_validate(after)


@router.post(
    "/hierarchy-nodes/{node_id}/move",
    response_model=NodeOut,
    summary="Move a node and its subtree under another parent",
)
async def move_node(
    request: Request,
    claims: ClaimsDep,
    node_id: str,
    body: NodeMove,
    x_company_id: CompanyHeader = None,
) -> NodeOut:
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "hierarchy_node:portal:edit")
        before = await _load(ctx, node_id, lock=True)
        _not_root(before, "moved")
        if before["status"] == 2:
            raise ApiError(409, "node_archived", "Restore the node before moving it")
        parent = await _active_parent(ctx, body.parent_id)
        if parent["path"].startswith(before["path"]):
            raise ApiError(
                422,
                "invalid_parent",
                "A node cannot move under itself or one of its own nodes",
                {"field": "parentId"},
            )
        if parent["id"] == before["parent_id"]:
            return NodeOut.model_validate(before)
        new_path = f"{parent['path']}{before['id']}/"
        await repo.move_subtree(ctx.cur, before["id"], parent["id"], before["path"], new_path)
        after = await repo.get_node(ctx.cur, before["id"])
        await _log(ctx, "move", "hierarchy_node", before, after, NodeOut)
    return NodeOut.model_validate(after)


async def _set_status(request, claims, node_id, x_company_id, status: int) -> NodeOut:
    action = "archive" if status == 2 else "restore"
    async with request_context(request, claims) as ctx:
        await check_company_header(ctx.cur, ctx.access, x_company_id)
        require_action(ctx.access, FEATURE, "hierarchy_node:portal:archive")
        before = await _load(ctx, node_id, lock=True)
        _not_root(before, "archived")
        if before["status"] == status:
            return NodeOut.model_validate(before)
        if status == 2 and before["location_count"]:
            raise ApiError(
                409,
                "node_has_locations",
                "Move this node's locations to another node before archiving it",
                {"locations": before["location_count"]},
            )
        if status == 2 and before["child_count"]:
            raise ApiError(
                409,
                "node_has_children",
                "Move or archive this node's child nodes first",
                {"children": before["child_count"]},
            )
        if status == 1:
            parent = await repo.get_node(ctx.cur, before["parent_id"])
            if parent is None or parent["status"] != 1:
                raise ApiError(409, "parent_archived", "Restore the parent node first")
        await repo.update_node(ctx.cur, before["id"], {"status": status})
        after = await repo.get_node(ctx.cur, before["id"])
        await _log(ctx, action, "hierarchy_node", before, after, NodeOut)
    return NodeOut.model_validate(after)


@router.post("/hierarchy-nodes/{node_id}/archive", response_model=NodeOut, summary="Archive a node")
async def archive_node(
    request: Request, claims: ClaimsDep, node_id: str, x_company_id: CompanyHeader = None
) -> NodeOut:
    """Refused while active locations or child nodes sit on it (AC-002-26)."""
    return await _set_status(request, claims, node_id, x_company_id, 2)


@router.post("/hierarchy-nodes/{node_id}/restore", response_model=NodeOut, summary="Restore a node")
async def restore_node(
    request: Request, claims: ClaimsDep, node_id: str, x_company_id: CompanyHeader = None
) -> NodeOut:
    return await _set_status(request, claims, node_id, x_company_id, 1)
