"""People seen and group audits (009 T21; FR-009-25 to 28; plan A13)."""

import psycopg
import pytest
from getaudits_audits.access import ALL_ACTIONS, CREATE, VIEW
from getaudits_shared.ids import new_id
from psycopg import sql

from .helpers import LOCATION, OTHER_LOCATION, checklist, content, start_body
from .test_audits_api import URL, start, started
from .test_lifecycle import answer_all, post

PEOPLE = {
    "feat:people_seen": [f"person_seen:portal:{v}" for v in ("view", "create", "edit", "archive")]
}
GROUPS = {
    "feat:group_audits": [f"group_audit:portal:{v}" for v in ("view", "create", "edit", "archive")]
}


def admin(api, tenant, **over):
    return api.as_user(tenant, extra={**PEOPLE, **GROUPS}, **over)


def asking(in_tenant, tenant, setting="required", name="Fire safety"):
    doc, ids = content()
    doc["personSeen"] = setting
    made = checklist(in_tenant, tenant, doc=doc, name=name)
    return made | {"q": ids}


def plain(in_tenant, tenant, name="Kitchen"):
    return checklist(in_tenant, tenant, name=name)


def add_person(api, tenant, **body):
    r = api.client.post(
        f"{URL}/people-seen",
        json={"name": "Priya Shah", "role": "Duty manager", **body},
        headers=admin(api, tenant),
    )
    assert r.status_code == 201, r.text
    return r.json()


def add_group(api, tenant, checklist_ids, **body):
    return api.client.post(
        f"{URL}/group-audits",
        json={"name": "Opening checks", "checklistIds": checklist_ids, **body},
        headers=admin(api, tenant),
    )


# People seen (FR-009-25)


def test_people_seen_are_added_changed_archived_and_restored_with_the_log(api, tenant, db_rows):
    person = add_person(api, tenant, reference="EMP-7", locationIds=[LOCATION])
    assert person | {"id": "", "updatedAt": ""} == {
        "id": "",
        "name": "Priya Shah",
        "reference": "EMP-7",
        "role": "Duty manager",
        "locationIds": [LOCATION],
        "archived": False,
        "updatedAt": "",
    }
    headers = admin(api, tenant)
    r = api.client.put(
        f"{URL}/people-seen/{person['id']}",
        json={"name": "Priya S. Shah", "role": "Store manager"},
        headers=headers,
    )
    assert r.status_code == 200 and r.json()["locationIds"] == [] and r.json()["reference"] == ""
    assert api.client.post(f"{URL}/people-seen/{person['id']}/archive", headers=headers).json()[
        "archived"
    ]
    listed = api.client.get(f"{URL}/people-seen", headers=headers).json()
    assert listed["total"] == 0
    archived = api.client.get(f"{URL}/people-seen?status=archived", headers=headers).json()
    assert [p["name"] for p in archived["items"]] == ["Priya S. Shah"]
    restored = api.client.post(f"{URL}/people-seen/{person['id']}/restore", headers=headers)
    assert restored.json()["archived"] is False
    actions = [
        r["action"]
        for r in db_rows(
            tenant,
            "SELECT action FROM audits.activity_log WHERE entity_id = %s ORDER BY at, id",
            (person["id"],),
        )
    ]
    assert actions == ["create", "update", "archive", "restore"]


def test_people_seen_search_and_location_filter(api, tenant):
    add_person(api, tenant, name="Ann Lee", reference="A-1", locationIds=[LOCATION])
    add_person(api, tenant, name="Bob Roy", role="Chef", locationIds=[OTHER_LOCATION])
    add_person(api, tenant, name="Cy Fox")
    headers = admin(api, tenant)

    def names(query):
        return [
            p["name"]
            for p in api.client.get(f"{URL}/people-seen?{query}", headers=headers).json()["items"]
        ]

    assert names("search=chef") == ["Bob Roy"]
    assert names("search=a-1") == ["Ann Lee"]
    assert names(f"locationId={LOCATION}") == ["Ann Lee", "Cy Fox"]
    at = api.client.get(
        f"{URL}/people-seen/at-location/{OTHER_LOCATION}", headers=api.as_user(tenant)
    )
    assert [p["name"] for p in at.json()] == ["Bob Roy", "Cy Fox"]


def test_people_seen_need_their_own_row_and_stay_in_their_tenant(api, tenant):
    person = add_person(api, tenant)
    plain_user = api.as_user(tenant)
    assert api.client.get(f"{URL}/people-seen", headers=plain_user).status_code == 403
    assert (
        api.client.post(f"{URL}/people-seen", json={"name": "X"}, headers=plain_user).status_code
        == 403
    )
    reader = api.as_user(tenant, extra={"feat:people_seen": ["person_seen:portal:view"]})
    assert api.client.get(f"{URL}/people-seen", headers=reader).status_code == 200
    assert (
        api.client.post(f"{URL}/people-seen/{person['id']}/archive", headers=reader).status_code
        == 403
    )
    starter_only = api.as_user(tenant, [VIEW])
    assert (
        api.client.get(
            f"{URL}/people-seen/at-location/{LOCATION}", headers=starter_only
        ).status_code
        == 403
    )

    other = new_id()
    theirs = admin(api, other)
    assert api.client.get(f"{URL}/people-seen", headers=theirs).json()["total"] == 0
    r = api.client.put(f"{URL}/people-seen/{person['id']}", json={"name": "Taken"}, headers=theirs)
    assert r.status_code == 404
    assert (
        api.client.put(
            f"{URL}/people-seen/not-an-id", json={"name": "X"}, headers=theirs
        ).status_code
        == 404
    )


def test_people_seen_fields_are_checked(api, tenant):
    headers = admin(api, tenant)
    for body in (
        {"name": ""},
        {"name": "x" * 101},
        {"name": "A", "reference": "r" * 51},
        {"name": "A", "locationIds": ["nope"]},
        {"name": "A", "extra": 1},
    ):
        assert (
            api.client.post(f"{URL}/people-seen", json=body, headers=headers).status_code == 422
        ), body


# The person seen on an audit (FR-009-26)


def test_a_checklist_that_requires_the_person_seen_records_them(api, tenant, in_tenant, db_rows):
    cl = asking(in_tenant, tenant)
    startable = api.client.get(f"{URL}/checklists/startable", headers=api.as_user(tenant)).json()
    assert [c["personSeen"] for c in startable] == ["required"]
    r = start(api, tenant, cl)
    assert r.status_code == 422 and r.json()["error"]["code"] == "person_seen_required"

    elsewhere = add_person(api, tenant, name="Out Of Town", locationIds=[OTHER_LOCATION])
    r = start(api, tenant, cl, personSeenId=elsewhere["id"])
    assert r.status_code == 422 and r.json()["error"]["code"] == "person_seen_not_available"
    gone = add_person(api, tenant, name="Gone")
    api.client.post(f"{URL}/people-seen/{gone['id']}/archive", headers=admin(api, tenant))
    assert (
        start(api, tenant, cl, personSeenId=gone["id"]).json()["error"]["code"]
        == "person_seen_not_available"
    )

    person = add_person(api, tenant, locationIds=[LOCATION])
    audit = started(api, tenant, cl, personSeenId=person["id"])
    assert (audit["personSeenId"], audit["personSeenName"]) == (person["id"], "Priya Shah")
    # The audit keeps the name it recorded when the person changes later.
    api.client.put(
        f"{URL}/people-seen/{person['id']}", json={"name": "Renamed"}, headers=admin(api, tenant)
    )
    shown = api.client.get(f"{URL}/audits/{audit['id']}", headers=api.as_user(tenant)).json()
    assert shown["personSeenName"] == "Priya Shah"
    listed = api.client.get(
        f"{URL}/audits?personSeenId={person['id']}", headers=api.as_user(tenant)
    ).json()["items"]
    assert [(a["id"], a["personSeenName"]) for a in listed] == [(audit["id"], "Priya Shah")]
    event = db_rows(
        tenant,
        "SELECT data->'data' AS data FROM audits.outbox WHERE kind = 'audit.started'"
        " AND data->'data'->>'audit_id' = %s",
        (audit["id"],),
    )[0]["data"]
    assert (event["person_seen_id"], event["person_seen_name"]) == (person["id"], "Priya Shah")


def test_optional_and_off_checklists(api, tenant, in_tenant):
    optional = asking(in_tenant, tenant, "optional", name="Optional")
    assert started(api, tenant, optional)["personSeenId"] is None
    person = add_person(api, tenant)
    assert (
        started(api, tenant, optional, personSeenId=person["id"])["personSeenName"] == "Priya Shah"
    )
    # A checklist that does not ask records no one, whatever the request says.
    off = plain(in_tenant, tenant)
    assert started(api, tenant, off, personSeenId=person["id"])["personSeenId"] is None


# Group audits (FR-009-27, 28)


def test_group_audits_hold_two_to_ten_available_checklists_once(api, tenant, in_tenant):
    a, b = plain(in_tenant, tenant, "A"), plain(in_tenant, tenant, "B")
    draft = checklist(in_tenant, tenant, name="Draft", in_use=False)
    assert add_group(api, tenant, [a["id"]]).status_code == 422
    assert add_group(api, tenant, [new_id() for _ in range(11)]).status_code == 422
    r = add_group(api, tenant, [a["id"], a["id"]])
    assert r.status_code == 422 and r.json()["error"]["code"] == "duplicate_checklist"
    r = add_group(api, tenant, [a["id"], draft["id"]])
    assert r.status_code == 422 and r.json()["error"]["details"]["checklistIds"] == [draft["id"]]

    made = add_group(api, tenant, [b["id"], a["id"]], locationIds=[LOCATION])
    assert made.status_code == 201, made.text
    group = made.json()
    assert [(c["name"], c["available"]) for c in group["checklists"]] == [("B", True), ("A", True)]
    assert add_group(api, tenant, [a["id"], b["id"]], name="opening CHECKS").status_code == 409

    headers = admin(api, tenant)
    r = api.client.put(
        f"{URL}/group-audits/{group['id']}",
        json={"name": "Opening checks", "checklistIds": [a["id"], b["id"]]},
        headers=headers,
    )
    assert [c["name"] for c in r.json()["checklists"]] == ["A", "B"] and r.json()[
        "locationIds"
    ] == []
    assert api.client.post(f"{URL}/group-audits/{group['id']}/archive", headers=headers).json()[
        "archived"
    ]
    # Another group can take the name while this one is archived; then it cannot be restored.
    assert add_group(api, tenant, [a["id"], b["id"]]).status_code == 201
    r = api.client.post(f"{URL}/group-audits/{group['id']}/restore", headers=headers)
    assert r.status_code == 409
    listed = api.client.get(f"{URL}/group-audits?status=archived", headers=headers).json()
    assert [g["id"] for g in listed["items"]] == [group["id"]]
    assert api.client.get(f"{URL}/group-audits", headers=api.as_user(tenant)).status_code == 403


def test_a_group_starts_one_audit_per_checklist_and_is_done_when_all_are_submitted(
    api, tenant, in_tenant, db_rows
):
    first = asking(in_tenant, tenant, "required", name="First")
    second = plain(in_tenant, tenant, "Second")
    group = add_group(api, tenant, [first["id"], second["id"]]).json()
    me = api.as_user(tenant)
    startable = api.client.get(
        f"{URL}/group-audits/startable?locationId={LOCATION}&companyId={'c' * 32}", headers=me
    ).json()
    assert [g["id"] for g in startable] == [group["id"]]
    assert startable[0]["checklists"][0]["personSeen"] == "required"

    body = start_body(first["id"])
    body.pop("checklistId")
    r = api.client.post(f"{URL}/group-audits/{group['id']}/start", json=body, headers=me)
    assert r.status_code == 422 and r.json()["error"]["code"] == "person_seen_required"
    assert db_rows(tenant, "SELECT count(*) AS n FROM audits.audits")[0]["n"] == 0

    person = add_person(api, tenant)
    r = api.client.post(
        f"{URL}/group-audits/{group['id']}/start",
        json=body | {"personSeenId": person["id"]},
        headers=me,
    )
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["groupName"] == "Opening checks" and run["done"] is False
    assert [a["checklistName"] for a in run["audits"]] == ["First", "Second"]
    audits = {a["checklistName"]: a for a in run["audits"]}
    rows = db_rows(
        tenant,
        "SELECT checklist_name, person_seen_name, group_ref, group_id FROM audits.audits"
        " ORDER BY report_no",
    )
    assert [(r["checklist_name"], r["person_seen_name"]) for r in rows] == [
        ("First", "Priya Shah"),
        ("Second", None),
    ]
    assert {r["group_ref"] for r in rows} == {run["groupRef"]}
    listed = api.client.get(f"{URL}/audits?groupRef={run['groupRef']}", headers=me).json()
    assert listed["total"] == 2 and {a["groupName"] for a in listed["items"]} == {"Opening checks"}

    for name, cl in (("First", first), ("Second", second)):
        audit = api.client.get(f"{URL}/audits/{audits[name]['id']}", headers=me).json()
        answered = answer_all(api, tenant, audit, cl)
        assert post(api, tenant, answered, "submit").status_code == 200
        done = api.client.get(f"{URL}/group-runs/{run['groupRef']}", headers=me).json()["done"]
        assert done is (name == "Second")


def test_a_group_starts_all_its_audits_or_none(api, tenant, in_tenant, db_rows):
    a, b = plain(in_tenant, tenant, "A"), plain(in_tenant, tenant, "B")
    group = add_group(api, tenant, [a["id"], b["id"]], locationIds=[LOCATION]).json()
    body = start_body(a["id"])
    body.pop("checklistId")
    # The caller reaches only the first checklist: the second is refused and nothing stays.
    limited = api.as_user(tenant, checklist_ids=[a["id"]])
    r = api.client.post(f"{URL}/group-audits/{group['id']}/start", json=body, headers=limited)
    assert r.status_code == 403 and r.json()["error"]["code"] == "out_of_scope"
    startable = api.client.get(
        f"{URL}/group-audits/startable?locationId={LOCATION}&companyId={'c' * 32}", headers=limited
    ).json()
    assert startable == []
    elsewhere = body | {"location": body["location"] | {"id": OTHER_LOCATION}}
    r = api.client.post(
        f"{URL}/group-audits/{group['id']}/start", json=elsewhere, headers=api.as_user(tenant)
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "group_not_at_location"
    # A checklist withdrawn after the group was set up stops the group from starting.
    checklist(
        in_tenant, tenant, checklist_id=b["id"], version_id=b["version_id"], name="B", in_use=False
    )
    r = api.client.post(
        f"{URL}/group-audits/{group['id']}/start", json=body, headers=api.as_user(tenant)
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "checklist_not_available"
    assert db_rows(tenant, "SELECT count(*) AS n FROM audits.audits")[0]["n"] == 0
    headers = admin(api, tenant)
    api.client.post(f"{URL}/group-audits/{group['id']}/archive", headers=headers)
    r = api.client.post(
        f"{URL}/group-audits/{group['id']}/start", json=body, headers=api.as_user(tenant)
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "group_archived"
    no_start = api.as_user(tenant, [a for a in ALL_ACTIONS if a != CREATE])
    r = api.client.post(f"{URL}/group-audits/{group['id']}/start", json=body, headers=no_start)
    assert r.status_code == 403


def test_group_runs_stay_in_their_tenant(api, tenant, in_tenant):
    a, b = plain(in_tenant, tenant, "A"), plain(in_tenant, tenant, "B")
    group = add_group(api, tenant, [a["id"], b["id"]]).json()
    body = start_body(a["id"])
    body.pop("checklistId")
    run = api.client.post(
        f"{URL}/group-audits/{group['id']}/start", json=body, headers=api.as_user(tenant)
    ).json()
    other = new_id()
    assert (
        api.client.get(
            f"{URL}/group-runs/{run['groupRef']}", headers=api.as_user(other)
        ).status_code
        == 404
    )
    r = api.client.post(
        f"{URL}/group-audits/{group['id']}/start", json=body, headers=api.as_user(other)
    )
    assert r.status_code == 404
    assert api.client.get(f"{URL}/group-audits", headers=admin(api, other)).json()["total"] == 0


@pytest.mark.parametrize("table", ["people_seen", "group_audits"])
def test_new_tables_are_tenant_isolated_and_never_deleted(migrated_db, table):
    """Constitution Articles 2 and 4 for the 009 T21 tables."""
    tenant, other = new_id(), new_id()
    columns = (
        "(id, tenant_id, name, created_at, created_by, updated_at, updated_by)"
        if table == "people_seen"
        else "(id, tenant_id, name, checklist_ids, created_at, created_by, updated_at, updated_by)"
    )
    values = (
        "(%s, %s, 'Row', now(), %s, now(), %s)"
        if table == "people_seen"
        else "(%s, %s, 'Row', ARRAY[%s, %s]::char(32)[], now(), %s, now(), %s)"
    )
    extra = () if table == "people_seen" else (new_id(), new_id())
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(tenant)))
        conn.execute(
            sql.SQL("INSERT INTO audits.{} {} VALUES {}").format(
                sql.Identifier(table), sql.SQL(columns), sql.SQL(values)
            ),
            (new_id(), tenant, *extra, "1" * 32, "1" * 32),
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql.SQL("DELETE FROM audits.{}").format(sql.Identifier(table)))
    with migrated_db.app() as conn, conn.transaction():
        conn.execute(sql.SQL("SET LOCAL app.tenant_id = {}").format(sql.Literal(other)))
        count = conn.execute(
            sql.SQL("SELECT count(*) FROM audits.{}").format(sql.Identifier(table))
        )
        assert count.fetchone() == (0,)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                sql.SQL("INSERT INTO audits.{} {} VALUES {}").format(
                    sql.Identifier(table), sql.SQL(columns), sql.SQL(values)
                ),
                (new_id(), tenant, *extra, "1" * 32, "1" * 32),
            )
