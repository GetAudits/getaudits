"""What Copilot leaves out of a model request (010 T7; FR-010-03; AC-010-05)."""

from getaudits_copilot.privacy import EMAIL_MARK, PHONE_MARK, Redactor


def test_contact_details_are_removed():
    r = Redactor([])
    text = "Email ada.l@example.com or call +44 (20) 7946-0000 or 98450 12345 by 2027-01-05."
    assert r.text(text) == (
        f"Email {EMAIL_MARK} or call {PHONE_MARK} or {PHONE_MARK} by 2027-01-05."
    )


def test_figures_dates_and_ids_stay():
    r = Redactor([])
    assert r.text("Average 75.5 over 1,200 audits on 05/01/2027") == (
        "Average 75.5 over 1,200 audits on 05/01/2027"
    )
    row = {"locationId": "1" * 32, "ids": ["2" * 32], "name": "North", "phone": "0123456789"}
    assert r.value(row) == {
        "locationId": "1" * 32,
        "ids": ["2" * 32],
        "name": "North",
        "phone": PHONE_MARK,
    }


def test_names_become_people_and_come_back():
    r = Redactor(["Grace Hopper", "Ada Lovelace", "Al"])
    grace, ada = r.labels["Grace Hopper"], r.labels["Ada Lovelace"]
    sent = r.text("Did grace hopper or Ada Lovelace audit North? Ask Alan.")
    assert sent == f"Did {grace} or {ada} audit North? Ask Alan."
    assert "Hopper" not in sent and "Lovelace" not in sent
    assert r.restore(f"{grace} audited North; {ada} did not.") == (
        "Grace Hopper audited North; Ada Lovelace did not."
    )


def test_ten_or_more_people_are_told_apart():
    names = [f"Name{i:02d} Surname" for i in range(12)]
    r = Redactor(names)
    labels = {r.text(n) for n in names}
    assert len(labels) == 12
    back = {label: name for name, label in r.labels.items()}
    assert r.restore("Person 1 and Person 10") == f"{back['Person 1']} and {back['Person 10']}"


def test_codeant_432_more_than_50_ids_in_a_filter_is_refused_not_cut():
    import asyncio

    from getaudits_copilot.tools import run_tool

    class Analytics:
        calls = 0

        async def call(self, *args, **kwargs):
            Analytics.calls += 1
            return {}

    args = {
        "groupBy": "location",
        "from": None,
        "to": None,
        "companyIds": [],
        "locationIds": [f"{i:032x}" for i in range(51)],
        "checklistIds": [],
    }
    result = asyncio.run(run_tool(Analytics(), "a" * 32, "g", "audit_results", args, Redactor([])))
    assert result.is_error and "at most 50" in result.content
    assert Analytics.calls == 0
