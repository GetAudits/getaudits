"""SQL for the tag catalogue (plan A13). Records keep tag labels as text; this module keeps the
catalogue and the labels in step. Runs inside the request transaction; RLS limits rows."""

from typing import Any

from getaudits_shared.errors import ApiError
from getaudits_shared.ids import new_id
from psycopg import AsyncCursor, sql

UNCATEGORISED = "Uncategorised"
# Tables whose `tags` column holds labels.
TAGGED = ("locations", "users", "hierarchy_nodes", "departments")
CAT_COLS = "id, name, status, created_at, updated_at"
TAG_COLS = "id, category_id, name, status, created_at, updated_at"


def label(category: str, tag: str) -> str:
    return tag if category == UNCATEGORISED else f"{category}: {tag}"


def split(value: str) -> tuple[str, str]:
    """Category and tag of a label, as migration 0007 splits them."""
    category, sep, tag = value.partition(": ")
    if sep and category and tag and ":" not in category:
        return category, tag
    return UNCATEGORISED, value


async def categories(cur: AsyncCursor, *, include_archived: bool) -> list[dict[str, Any]]:
    where = "" if include_archived else " WHERE status = 1"
    await cur.execute(
        f"SELECT {CAT_COLS} FROM platform.tag_categories{where} ORDER BY name, id"  # noqa: S608
    )
    return list(await cur.fetchall())


async def tags(cur: AsyncCursor, *, include_archived: bool) -> list[dict[str, Any]]:
    where = "" if include_archived else " WHERE status = 1"
    await cur.execute(
        f"SELECT {TAG_COLS} FROM platform.tags{where} ORDER BY name, id"  # noqa: S608
    )
    return list(await cur.fetchall())


async def usage_counts(cur: AsyncCursor) -> dict[str, dict[str, int]]:
    """Label to counts of active locations, users and departments carrying it."""
    await cur.execute(
        "SELECT t, count(*) FILTER (WHERE src = 'l') AS locations,"
        " count(*) FILTER (WHERE src = 'u') AS users,"
        " count(*) FILTER (WHERE src = 'd') AS departments FROM ("
        " SELECT unnest(tags) AS t, 'l' AS src FROM platform.locations WHERE status = 1"
        " UNION ALL SELECT unnest(tags), 'u' FROM platform.users WHERE status <> 2"
        " UNION ALL SELECT unnest(tags), 'd' FROM platform.departments WHERE status = 1"
        ") x GROUP BY t"
    )
    return {
        r["t"]: {"locations": r["locations"], "users": r["users"], "departments": r["departments"]}
        for r in await cur.fetchall()
    }


async def usage(cur: AsyncCursor, value: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for key, table, active in (
        ("locations", "locations", "status = 1"),
        ("users", "users", "status <> 2"),
        ("departments", "departments", "status = 1"),
    ):
        await cur.execute(
            sql.SQL(
                "SELECT id, name FROM platform.{t} WHERE {active} AND %s = ANY(tags)"
                " ORDER BY name, id"
            ).format(t=sql.Identifier(table), active=sql.SQL(active)),
            (value,),
        )
        out[key] = list(await cur.fetchall())
    return out


async def get_category(cur: AsyncCursor, cid: str, *, lock: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if lock else ""
    await cur.execute(
        f"SELECT {CAT_COLS} FROM platform.tag_categories WHERE id = %s{suffix}",  # noqa: S608
        (cid,),
    )
    return await cur.fetchone()


async def get_tag(cur: AsyncCursor, tid: str, *, lock: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if lock else ""
    await cur.execute(
        f"SELECT {TAG_COLS} FROM platform.tags WHERE id = %s{suffix}",  # noqa: S608
        (tid,),
    )
    return await cur.fetchone()


async def category_tags(cur: AsyncCursor, cid: str) -> list[dict[str, Any]]:
    await cur.execute(
        f"SELECT {TAG_COLS} FROM platform.tags WHERE category_id = %s",  # noqa: S608
        (cid,),
    )
    return list(await cur.fetchall())


async def insert_category(cur: AsyncCursor, tenant_id: str, name: str) -> dict:
    await cur.execute(
        "INSERT INTO platform.tag_categories (id, tenant_id, name) VALUES (%s, %s, %s)"  # noqa: S608  (fixed text)
        f" RETURNING {CAT_COLS}",
        (new_id(), tenant_id, name),
    )
    return await cur.fetchone()


async def insert_tag(cur: AsyncCursor, tenant_id: str, category_id: str, name: str) -> dict:
    await cur.execute(
        "INSERT INTO platform.tags (id, tenant_id, category_id, name) VALUES (%s, %s, %s, %s)"  # noqa: S608  (fixed text)
        f" RETURNING {TAG_COLS}",
        (new_id(), tenant_id, category_id, name),
    )
    return await cur.fetchone()


async def update_category(cur: AsyncCursor, cid: str, fields: dict[str, Any]) -> dict:
    return await _update(cur, "tag_categories", CAT_COLS, cid, fields)


async def update_tag(cur: AsyncCursor, tid: str, fields: dict[str, Any]) -> dict:
    return await _update(cur, "tags", TAG_COLS, tid, fields)


async def _update(cur: AsyncCursor, table: str, cols: str, rid: str, fields: dict) -> dict:
    sets = sql.SQL(", ").join(
        sql.SQL("{} = {}").format(sql.Identifier(k), sql.Placeholder(k)) for k in fields
    )
    await cur.execute(
        sql.SQL(
            "UPDATE platform.{t} SET {sets}, updated_at = now() WHERE id = %(id)s RETURNING {cols}"
        ).format(t=sql.Identifier(table), sets=sets, cols=sql.SQL(cols)),
        {**fields, "id": rid},
    )
    return await cur.fetchone()


async def rewrite_label(cur: AsyncCursor, old: str, new: str) -> None:
    """Replace a label on every record and permission set location tag (FR-002-36)."""
    if old == new:
        return
    for table in TAGGED:
        await cur.execute(
            sql.SQL(
                "UPDATE platform.{t} SET tags = array_replace(tags, %s, %s) WHERE %s = ANY(tags)"
            ).format(t=sql.Identifier(table)),
            (old, new, old),
        )
    await cur.execute(
        "UPDATE platform.policies SET policy_payload = jsonb_set(policy_payload,"
        " '{locationTags}', (SELECT coalesce(jsonb_agg(CASE WHEN v = %s THEN %s ELSE v END),"
        " '[]'::jsonb) FROM jsonb_array_elements_text(policy_payload -> 'locationTags') v))"
        " WHERE policy_payload -> 'locationTags' ? %s",
        (old, new, old),
    )


async def check_labels(
    cur: AsyncCursor, tenant_id: str, labels: list[str], keep: list[str] | None = None
) -> None:
    """Labels newly applied to a record must not be archived; unknown ones join the catalogue,
    so it lists every label (FR-002-35, plan A13). Labels the record already had are kept."""
    kept = set(keep or [])
    for value in dict.fromkeys(labels):
        if value in kept:
            continue
        category, tag = split(value)
        await cur.execute(
            "SELECT c.id AS cid, c.status AS cstatus, t.id AS tid, t.status AS tstatus"
            " FROM platform.tag_categories c LEFT JOIN platform.tags t"
            " ON t.tenant_id = c.tenant_id AND t.category_id = c.id AND t.name = %s"
            " WHERE c.name = %s",
            (tag, category),
        )
        row = await cur.fetchone()
        if row and (row["cstatus"] == 2 or (row["tid"] and row["tstatus"] == 2)):
            raise ApiError(
                422,
                "tag_archived",
                f"The tag {value} is archived and cannot be applied",
                {"tag": value},
            )
        if row and row["tid"]:
            continue
        cid = row["cid"] if row else (await insert_category(cur, tenant_id, category))["id"]
        await insert_tag(cur, tenant_id, cid, tag)
