"""Occurrence statuses (004 plan A2; FR-004-13).

Stored: to do (1), in progress (2), completed (3), skipped (4). Worked out on read from the
time: a to-do is **due soon** from `due_soon_minutes` before its window starts until its late
period ends, and **missed** once its window and late period are over. `derive` and `status_sql`
apply the same rule, so the list, its filters and the tab counts always agree.
"""

from datetime import datetime, timedelta

from psycopg import sql

TO_DO, IN_PROGRESS, COMPLETED, SKIPPED = 1, 2, 3, 4
STORED = {TO_DO: "to_do", IN_PROGRESS: "in_progress", COMPLETED: "completed", SKIPPED: "skipped"}
ALL = ("in_progress", "to_do", "due_soon", "missed", "completed", "skipped")


def derive(
    stored: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    due_soon_minutes: int,
    late_minutes: int,
    now: datetime,
) -> str:
    if stored != TO_DO:
        return STORED[stored]
    if now >= ends_at + timedelta(minutes=late_minutes):
        return "missed"
    if now >= starts_at - timedelta(minutes=due_soon_minutes):
        return "due_soon"
    return "to_do"


def status_sql(now: datetime, occ: str = "o", schedule: str = "s") -> sql.Composable:
    """The derived status as SQL over an occurrence joined to its schedule."""
    o, s, t = sql.Identifier(occ), sql.Identifier(schedule), sql.Literal(now)
    return sql.SQL(
        "(CASE {o}.status WHEN 2 THEN 'in_progress' WHEN 3 THEN 'completed'"
        " WHEN 4 THEN 'skipped' ELSE CASE"
        " WHEN {t} >= {o}.ends_at + make_interval(mins => {s}.late_minutes) THEN 'missed'"
        " WHEN {t} >= {o}.starts_at - make_interval(mins => {s}.due_soon_minutes)"
        " THEN 'due_soon' ELSE 'to_do' END END)"
    ).format(o=o, s=s, t=t)
