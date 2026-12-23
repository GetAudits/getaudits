"""The submitted event carries each failed question's settings and answer (019 T2;
FR-019-05, 06; plan A5, A6)."""

from getaudits_shared.ids import new_id

from .helpers import checklist, content
from .test_audits_api import save, started
from .test_events_006 import events
from .test_lifecycle import post


def test_failed_questions_carry_action_required_notify_and_answer(api, tenant, in_tenant, db_rows):
    doc, _ = content()
    section = doc["pages"][0]["sections"][0]
    first = section["questions"][0]
    plain = {**first, "id": new_id(), "required": False, "text": "Floor clean?"}
    plain["options"] = [{**o, "id": new_id(), "requireComment": False} for o in first["options"]]
    flagged = {
        **plain,
        "id": new_id(),
        "text": "Door shut?",
        "actionRequired": True,
        "notifyOnFail": {"userIds": ["a" * 32], "roleIds": ["b" * 32]},
        "tagIds": ["c" * 32],
    }
    flagged["options"] = [{**o, "id": new_id()} for o in plain["options"]]
    section["questions"] = [plain, flagged]
    cl = checklist(in_tenant, tenant, doc=doc)
    audit = started(api, tenant, cl)
    no = next(o for o in plain["options"] if o.get("failed"))
    no2 = next(o for o in flagged["options"] if o.get("failed"))
    changes = [
        {"questionId": plain["id"], "value": [no["id"]]},
        {"questionId": flagged["id"], "value": [no2["id"]]},
    ]
    assert save(api, tenant, audit, changes).status_code == 200
    assert post(api, tenant, audit, "submit").status_code == 200

    [event] = events(db_rows, tenant, "audit.submitted")
    assert event["data"]["failed_questions"] == [
        {
            "id": plain["id"],
            "text": "Floor clean?",
            "answer": no["label"],
            "action_required": False,
            "notify_user_ids": [],
            "notify_role_ids": [],
            "tag_ids": [],
        },
        {
            "id": flagged["id"],
            "text": "Door shut?",
            "answer": no2["label"],
            "action_required": True,
            "notify_user_ids": ["a" * 32],
            "notify_role_ids": ["b" * 32],
            "tag_ids": ["c" * 32],
        },
    ]
