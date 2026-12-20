"""Filter bar options (007 T17; FR-007-01, 03): the companies, checklists and locations the user's
audits cover, the location tags of those locations and the custom field values answered on them,
always inside the user's access scope."""

from datetime import UTC, datetime

from getaudits_shared.ids import new_id

NOW = datetime(2027, 1, 6, 12, 0, tzinfo=UTC)
C1, C2 = "1" * 32, "2" * 32
L1, L2, L3 = "a" * 32, "b" * 32, "c" * 32
K1, K2 = "d" * 32, "e" * 32
FIELD = "f" * 32
TAG_N, TAG_S = "3" * 32, "4" * 32


def audit(
    db_rows, tenant, company, location, checklist, day="2026-12-20", status="submitted", changed=NOW
):
    audit_id = new_id()
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_facts (tenant_id, audit_id, status, report_no, company_id,"
        " company_name, location_id, location_name, checklist_id, checklist_name, audit_date,"
        " time_zone, submitted_at, percentage, changed_at) VALUES (%s, %s, %s, 'AUD-1', %s, %s,"
        " %s, %s, %s, %s, %s, 'UTC', %s, 80, %s)",
        (
            tenant,
            audit_id,
            status,
            company,
            {C1: "Acme", C2: "Bolt"}[company],
            location,
            {L1: "North", L2: "South", L3: "West"}[location],
            checklist,
            {K1: "Kitchen", K2: "Safety"}[checklist],
            day,
            NOW if status == "submitted" else None,
            changed,
        ),
    )
    return audit_id


def field(db_rows, tenant, audit_id, value, name="Region"):
    db_rows(
        tenant,
        "INSERT INTO analytics.audit_fields (tenant_id, audit_id, field_id, field_name, value_text)"
        " VALUES (%s, %s, %s, %s, %s)",
        (tenant, audit_id, FIELD, name, value),
    )


def platform_locations(op, tenant, args):
    assert op == "locations"
    return {
        "locations": [
            {"id": L1, "tags": [{"id": TAG_N, "label": "Region: North"}]},
            {"id": L2, "tags": [{"id": TAG_S, "label": "Region: South"}]},
            {"id": L3, "tags": [{"id": TAG_S, "label": "Region: South"}]},
        ],
        "next": None,
    }


def test_options_list_what_the_users_audits_cover(api, db_rows, tenant, services):
    a1 = audit(db_rows, tenant, C1, L1, K1)
    a2 = audit(db_rows, tenant, C1, L2, K2, day="2025-01-01")  # outside any period: still offered
    audit(db_rows, tenant, C2, L3, K1, status="in_progress")
    field(db_rows, tenant, a1, "East")
    field(db_rows, tenant, a2, "east")  # same value, other case: offered once
    _, platform = services
    platform.answer = platform_locations
    r = api.client.get("/api/analytics/options", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["companies"] == [{"id": C1, "name": "Acme"}, {"id": C2, "name": "Bolt"}]
    assert body["checklists"] == [{"id": K1, "name": "Kitchen"}, {"id": K2, "name": "Safety"}]
    assert body["locations"] == [
        {"id": L1, "name": "North", "companyId": C1},
        {"id": L2, "name": "South", "companyId": C1},
        {"id": L3, "name": "West", "companyId": C2},
    ]
    assert body["locationTags"] == [
        {"id": TAG_N, "name": "Region: North"},
        {"id": TAG_S, "name": "Region: South"},
    ]
    assert body["fields"] == [{"id": FIELD, "name": "Region", "values": ["East"]}]
    assert body["unavailable"] == []


def test_options_stay_inside_the_access_scope(api, db_rows, tenant, services):
    audit(db_rows, tenant, C1, L1, K1)
    audit(db_rows, tenant, C2, L3, K2)
    _, platform = services
    platform.answer = platform_locations
    headers = api.as_user(tenant, location_ids=[L1])
    body = api.client.get("/api/analytics/options", headers=headers).json()
    assert [c["id"] for c in body["companies"]] == [C1]
    assert [k["id"] for k in body["checklists"]] == [K1]
    assert [loc["id"] for loc in body["locations"]] == [L1]
    assert [t["id"] for t in body["locationTags"]] == [TAG_N]


def test_tags_are_left_out_when_the_platform_is_down(api, db_rows, tenant, services):
    audit(db_rows, tenant, C1, L1, K1)
    _, platform = services
    platform.down = True
    body = api.client.get("/api/analytics/options", headers=api.as_user(tenant)).json()
    assert body["locationTags"] == []
    assert body["unavailable"] == ["platform"]
    assert [c["id"] for c in body["companies"]] == [C1]


def test_options_need_analytics_access(api, tenant):
    r = api.client.get("/api/analytics/options", headers=api.as_user(tenant, actions=()))
    assert r.status_code == 403


def test_a_renamed_field_shows_its_newest_name(api, db_rows, tenant, services):
    old = audit(db_rows, tenant, C1, L1, K1, changed=datetime(2026, 12, 1, tzinfo=UTC))
    new = audit(db_rows, tenant, C1, L2, K1, changed=NOW)
    field(db_rows, tenant, old, "East", name="Region")
    field(db_rows, tenant, new, "West", name="Area")  # renamed since; sorts before "Region"
    _, platform = services
    platform.answer = platform_locations
    r = api.client.get("/api/analytics/options", headers=api.as_user(tenant))
    assert r.status_code == 200, r.text
    assert r.json()["fields"] == [{"id": FIELD, "name": "Area", "values": ["East", "West"]}]


A1, A2 = "5" * 32, "6" * 32
U1, U2 = "7" * 32, "8" * 32


def action(db_rows, tenant, location, assignees, priority, archived=False):
    db_rows(
        tenant,
        "INSERT INTO analytics.action_facts (tenant_id, action_id, number, title, status, priority,"
        " company_id, company_name, location_id, location_name, assignee_ids, assignee_names,"
        " raised_at, archived, changed_at) VALUES (%s, %s, 'ACT-1', 'Fix', 'open', %s, %s,"
        " 'Acme', %s, 'North', %s, %s, %s, %s, %s)",
        (
            tenant,
            new_id(),
            priority,
            C1,
            location,
            [a[0] for a in assignees],
            [a[1] for a in assignees],
            NOW,
            archived,
            NOW,
        ),
    )


def set_auditor(db_rows, tenant, audit_id, auditor_id, name):
    db_rows(
        tenant,
        "UPDATE analytics.audit_facts SET auditor_id = %s, auditor_name = %s WHERE audit_id = %s",
        (auditor_id, name, audit_id),
    )


def test_options_list_auditors_assignees_and_priorities(api, db_rows, tenant, services):
    a1 = audit(db_rows, tenant, C1, L1, K1)
    a2 = audit(db_rows, tenant, C1, L2, K1)
    set_auditor(db_rows, tenant, a1, A1, "Asha")
    set_auditor(db_rows, tenant, a2, A2, "Ben")
    action(db_rows, tenant, L1, [(U1, "Uma"), (U2, "Vik")], "High")
    action(db_rows, tenant, L1, [(U1, "Uma")], "Low")
    action(db_rows, tenant, L1, [(U2, "Vik")], "Urgent", archived=True)  # archived: left out
    _, platform = services
    platform.answer = platform_locations
    body = api.client.get("/api/analytics/options", headers=api.as_user(tenant)).json()
    assert body["auditors"] == [{"id": A1, "name": "Asha"}, {"id": A2, "name": "Ben"}]
    assert body["assignees"] == [{"id": U1, "name": "Uma"}, {"id": U2, "name": "Vik"}]
    assert body["priorities"] == ["High", "Low"]


def test_assignees_need_action_access(api, db_rows, tenant, services):
    audit(db_rows, tenant, C1, L1, K1)
    action(db_rows, tenant, L1, [(U1, "Uma")], "High")
    _, platform = services
    platform.answer = platform_locations
    headers = api.as_user(tenant, sees=("schedules",))
    r = api.client.get("/api/analytics/options", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["assignees"] == []
    assert body["priorities"] == []
