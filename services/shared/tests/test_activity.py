"""Activity writer schema choice (003 T7): each service writes its own schema's log."""

import pytest
from getaudits_shared.activity import write_activity

pytestmark = pytest.mark.anyio


class _Cursor:
    def __init__(self) -> None:
        self.statements: list[str] = []

    async def execute(self, statement, params) -> None:
        self.statements.append(
            statement.as_string(None) if hasattr(statement, "as_string") else statement
        )


async def _write(cur, **extra):
    return await write_activity(
        cur,
        tenant_id="a" * 32,
        user_id=None,
        action="create",
        entity_type="checklist",
        entity_id="b" * 32,
        before=None,
        after={"name": "x"},
        request_id=None,
        **extra,
    )


async def test_default_schema_is_platform():
    cur = _Cursor()
    await _write(cur)
    assert '"platform".activity_log' in cur.statements[0]


async def test_a_service_names_its_own_schema():
    cur = _Cursor()
    await _write(cur, schema="forms")
    assert '"forms".activity_log' in cur.statements[0]


@pytest.mark.parametrize("bad", ["", "Forms", "forms; drop", "forms.x", "1forms"])
async def test_schema_must_be_a_plain_lowercase_name(bad):
    with pytest.raises(ValueError):
        await _write(_Cursor(), schema=bad)


async def test_user_name_is_written_when_given():
    cur = _Cursor()
    await _write(cur, schema="schedules", user_name="Dev User")
    assert "user_name" in cur.statements[0]
    plain = _Cursor()
    await _write(plain)
    assert "user_name" not in plain.statements[0]
