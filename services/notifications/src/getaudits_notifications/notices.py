"""From events to notifications (006 T24; FR-006-31, 33 to 35; plan A2, A20).

- System notifications (FR-006-34): each key has a tenant setting (on or off, channels, whether
  people may turn it off for themselves); without a saved row it is on, in-app and email, and
  user controlled. `action.changed` and `occurrence.changed` name the key and the people: the
  assignees, or the person who raised the action for submissions and extension requests. The
  person who made the change is never told about their own change.
- Custom notifications (FR-006-35) on `audit.submitted`: a score below a value, or a failed
  answer on chosen questions, inside the notification's scope. Overdue-by-days and escalations
  are timed, so the sweeper checks them (T25).
- Distribution rules (FR-006-31, 33) on `report.ready`: every active rule matching the checklist
  and location emails its template, filled with the audit's values and a link to the PDF that
  works for 7 days without signing in; people with an account also get an in-app item that opens
  the report. Each address once per event, whatever the number of rules (BR-006-07).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from psycopg import AsyncCursor

from getaudits_notifications.internal import Person, Platform
from getaudits_notifications.send import EMAIL, IN_APP, ItemText, Notice, Result, Sender
from getaudits_notifications.templates import Rendered, render

# FR-006-34: key, feature, the name the settings list shows, and when it fires.
SYSTEM: dict[str, tuple[str, str, str]] = {
    "action_assigned": ("actions", "Action assigned", "An action is raised with you as assignee"),
    "action_due_soon": ("actions", "Action due soon", "24 hours before an action is due"),
    "action_overdue": ("actions", "Action overdue", "When an action passes its due time"),
    "action_submitted": (
        "actions",
        "Action submitted for review",
        "An assignee submits an action for review",
    ),
    "action_rejected": ("actions", "Action rejected", "A reviewer sends an action back"),
    "action_closed": ("actions", "Action closed", "A reviewer closes an action"),
    "extension_requested": (
        "actions",
        "Extension requested",
        "An assignee asks for more time",
    ),
    "extension_decided": (
        "actions",
        "Extension decided",
        "A request for more time is approved or rejected",
    ),
    "schedule_missed": ("schedules", "Schedule missed", "A scheduled audit was not done in time"),
    "schedule_skipped": ("schedules", "Schedule skipped", "A scheduled audit is skipped"),
    "audit_submitted": (
        "audits",
        "Audit submitted",
        "A scheduled audit is submitted (to the occurrence's assignees)",
    ),
    # 019 FR-019-05: to the people a question names, when it is answered with a failed answer.
    "question_failed": (
        "audits",
        "Question failed",
        "A question set to notify is answered with a failed answer (to the people it names)",
    ),
    # 009 T4 (FR-009-07): sent for audits and actions; each notice names its own feature.
    "approval_waiting": (
        "audits",
        "Approval waiting",
        "An audit or action waits for your approval, and once more if it is overdue",
    ),
    "approval_decided": (
        "audits",
        "Approval decided",
        "Your audit or action is approved or rejected (to the submitter)",
    ),
    # 010 T3 (FR-010-04): once a month, to the administrator who turned AI on.
    "ai_allowance": (
        "copilot",
        "AI allowance",
        "80 percent of this month's AI allowance is used (to the administrator who turned AI on)",
    ),
}
ALL_CHANNELS = (IN_APP, EMAIL)
# action.changed `change` to the system key and who is told.
ACTION_CHANGES: dict[str, tuple[str, str]] = {
    "raised": ("action_assigned", "assignees"),
    # 007 plan A14: a manual reminder resends the assignment notice.
    "reminder": ("action_assigned", "assignees"),
    "due_soon": ("action_due_soon", "assignees"),
    "overdue": ("action_overdue", "assignees"),
    "submitted": ("action_submitted", "raiser"),
    "rejected": ("action_rejected", "assignees"),
    "closed": ("action_closed", "everyone"),
    "extension_requested": ("extension_requested", "raiser"),
    "extension_approved": ("extension_decided", "assignees"),
    "extension_rejected": ("extension_decided", "assignees"),
}
OCCURRENCE_REASONS = {
    "missed": "schedule_missed",
    "skipped": "schedule_skipped",
    "completed": "audit_submitted",
}


@dataclass(frozen=True)
class SystemSetting:
    key: str
    enabled: bool
    channels: tuple[str, ...]
    user_controlled: bool


async def system_setting(cur: AsyncCursor, key: str) -> SystemSetting:
    await cur.execute(
        "SELECT enabled, channels, user_controlled FROM notifications.system_settings"
        " WHERE key = %s",
        (key,),
    )
    row = await cur.fetchone()
    if row is None:
        return SystemSetting(key, True, ALL_CHANNELS, True)
    return SystemSetting(key, row["enabled"], tuple(row["channels"]), row["user_controlled"])


def message(subject: str, lines: list[str], link: str | None) -> Rendered:
    """A plain message with escaped values: the texts go in as values, never as the template,
    so nothing in a name or title can act as a placeholder or as markup."""
    values = {f"l{i}": line for i, line in enumerate(lines)}
    body = "\n\n".join(f"{{{{l{i}}}}}" for i in range(len(lines)))
    if link:
        values["report_link"] = link
        body += "\n\n{{report_link}}"
    values["s"] = subject
    return render("{{s}}", body, values)


def absolute(origin: str | None, path: str | None) -> str | None:
    """The page or file on the product's address; None without a configured origin."""
    if not path:
        return None
    if path.startswith(("https://", "http://")):
        return path
    return f"{origin.rstrip('/')}{path}" if origin else None


def _people_of(data: dict[str, Any], who: str) -> list[str]:
    assignees = [a["user_id"] for a in data.get("assignees") or [] if a.get("user_id")]
    raiser = [data["raised_by"]] if data.get("raised_by") else []
    if who == "assignees":
        return assignees
    if who == "raiser":
        return raiser
    return assignees + raiser


def _record_link(data: dict[str, Any]) -> str:
    """The audit or action page an approval is about."""
    kind = "audits" if data.get("kind") == "audit" else "actions"
    return f"/{kind}/{data.get('record_id', '')}"


class Notifier:
    def __init__(self, platform: Platform, sender: Sender, origin: str | None) -> None:
        self.platform = platform
        self.sender = sender
        self.origin = origin

    async def _system(
        self,
        cur: AsyncCursor,
        tenant_id: str,
        event_id: str,
        key: str,
        user_ids: list[str],
        actor: str | None,
        title: str,
        lines: list[str],
        link: str,
        now: datetime,
        feature: str | None = None,
    ) -> Result:
        setting = await system_setting(cur, key)
        user_ids = [u for u in dict.fromkeys(user_ids) if u != actor]
        if not setting.enabled or not setting.channels or not user_ids:
            return Result()
        people = await self.platform.people(tenant_id, users=user_ids)
        default_feature, name, _ = SYSTEM[key]
        feature = feature or default_feature
        notice = Notice(
            event_id=event_id,
            key=key,
            feature=feature,
            name=name,
            channels=setting.channels,
            item=ItemText(title=title, body=lines[0] if lines else None, link=link),
            email=message(title, lines, absolute(self.origin, link)),
            user_controlled=setting.user_controlled,
        )
        return await self.sender.deliver(cur, tenant_id, notice, people, now)

    async def action_changed(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        found = ACTION_CHANGES.get(data.get("change", ""))
        if found is None or data.get("archived"):
            return Result()
        key, who = found
        title = f"{SYSTEM[key][1]}: {data.get('number', '')} {data.get('title', '')}".strip()
        where = data.get("location_name") or "no location"
        lines = [f"{data.get('number', '')} {data.get('title', '')} at {where}".strip()]
        if data.get("due_at"):
            lines.append(f"Due {data['due_at']} ({data.get('time_zone') or 'UTC'})")
        if data.get("reason"):
            lines.append(f"Reason: {data['reason']}")
        return await self._system(
            cur,
            tenant_id,
            event_id,
            key,
            _people_of(data, who),
            data.get("user_id"),
            title,
            lines,
            f"/actions/{data['action_id']}",
            now,
        )

    async def approval_started(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """FR-009-07: a level's approvers hear it waits, and once more when it is overdue."""
        kind, ref = data.get("kind"), data.get("reference") or ""
        what = "Audit" if kind == "audit" else "Action"
        overdue = data.get("change") == "overdue"
        title = f"{'Approval overdue' if overdue else 'Approval waiting'}: {what} {ref}".strip()
        lines = [
            f"{what} {ref} waits for your approval ({data.get('workflow_name', '')},"
            f" level {data.get('level')} of {data.get('levels')}).",
            f"Due {data.get('due_at', '')} (UTC)",
        ]
        if data.get("submitted_by_name"):
            lines.append(f"Submitted by {data['submitted_by_name']}")
        return await self._system(
            cur,
            tenant_id,
            event_id,
            "approval_waiting",
            list(data.get("approver_ids") or []),
            data.get("submitted_by"),
            title,
            lines,
            _record_link(data),
            now,
            feature="audits" if kind == "audit" else "actions",
        )

    async def approval_decided(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """FR-009-06, 07; AC-009-03: the submitter hears the outcome, with a rejection's reason."""
        outcome = data.get("outcome")
        if outcome not in ("approved", "rejected") or not data.get("submitted_by"):
            return Result()
        kind, ref = data.get("kind"), data.get("reference") or ""
        what = "Audit" if kind == "audit" else "Action"
        title = f"{what} {ref} {outcome}".replace("  ", " ")
        first = f"{what} {ref} was {outcome} in {data.get('workflow_name', 'approval')}."
        if outcome == "rejected":
            # The in-app notice shows only the first line, so the reason goes in it.
            again = "reopened" if kind == "audit" else "sent back to its assignees"
            first += f" Reason: {data.get('comment') or 'none given'}. It is {again}."
        lines = [first]
        if data.get("user_name"):
            lines.append(f"Decided by {data['user_name']}")
        return await self._system(
            cur,
            tenant_id,
            event_id,
            "approval_decided",
            [data["submitted_by"]],
            data.get("user_id"),
            title,
            lines,
            _record_link(data),
            now,
            feature="audits" if kind == "audit" else "actions",
        )

    async def ai_allowance(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """FR-010-04: the administrator who turned AI on hears 80 percent is used, once a month."""
        admin = data.get("administrator_id")
        if not admin:
            return Result()
        resets = str(data.get("resets_at", ""))[:10]
        title = f"AI allowance {data.get('percent', 80)} percent used"
        used, allowance = data.get("used", 0), data.get("allowance", 0)
        lines = [
            f"Your organisation has used {used:,} of its {allowance:,}"
            f" AI tokens this month. AI stops when the allowance is used up and starts again on"
            f" {resets}.",
        ]
        return await self._system(
            cur,
            tenant_id,
            event_id,
            "ai_allowance",
            [admin],
            None,
            title,
            lines,
            "/configuration/ai-settings",
            now,
        )

    async def occurrence_changed(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        key = OCCURRENCE_REASONS.get(data.get("reason", ""))
        if key is None:
            return Result()
        what = data.get("schedule_title") or data.get("checklist_name") or "A scheduled audit"
        title = f"{SYSTEM[key][1]}: {what}"
        lines = [
            f"{data.get('checklist_name', '')} at {data.get('location_name', '')}".strip(),
            f"Window {data.get('starts_at', '')} to {data.get('ends_at', '')}"
            f" ({data.get('time_zone') or 'UTC'})",
        ]
        if data.get("skip_reason"):
            lines.append(f"Reason: {data['skip_reason']}")
        if data.get("report_no"):
            lines.append(f"Report {data['report_no']}")
        link = (
            f"/reports/{data['audit_id']}"
            if key == "audit_submitted" and data.get("audit_id")
            else f"/schedules/{data['schedule_id']}"
        )
        actor = data.get("by_user_id") or data.get("user_id")
        return await self._system(
            cur,
            tenant_id,
            event_id,
            key,
            list(data.get("assignee_ids") or []),
            actor,
            title,
            lines,
            link,
            now,
        )

    async def audit_submitted(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """Custom notifications whose trigger and scope match the submitted audit, then each
        failed question's own notify list (019 plan A6)."""
        total = await self._questions_failed(cur, tenant_id, event_id, data, now)
        await cur.execute(
            "SELECT id, name, trigger, scope, recipients, channels"
            " FROM notifications.custom_notifications"
            " WHERE feature = 'audits' AND enabled AND NOT archived ORDER BY created_at, id"
        )
        for row in await cur.fetchall():
            if not in_scope(row["scope"], data) or not triggered(row["trigger"], data):
                continue
            recipients = row["recipients"] or {}
            people = await self.platform.people(
                tenant_id,
                users=recipients.get("users"),
                roles=recipients.get("roles"),
                location_id=data.get("location_id"),
                hierarchy_level=recipients.get("hierarchy_level"),
            )
            pct = data.get("percentage")
            score = "not scored" if pct is None else f"{pct}%"
            title = f"{row['name']}: {data.get('report_no', '')} at {data.get('location_name', '')}"
            lines = [
                f"{data.get('checklist_name', '')} at {data.get('location_name', '')} on"
                f" {data.get('audit_date', '')} scored {score}.",
                f"Auditor: {data.get('auditor_name', '')}",
            ]
            link = f"/reports/{data['audit_id']}"
            notice = Notice(
                event_id=event_id,
                key=f"custom:{row['id']}",
                feature="audits",
                name=row["name"],
                channels=tuple(row["channels"]),
                item=ItemText(title=title, body=lines[0], link=link),
                email=message(title, lines, absolute(self.origin, link)),
            )
            result = await self.sender.deliver(cur, tenant_id, notice, people, now)
            total.in_app += result.in_app
            total.emails += result.emails
            total.skipped += result.skipped
            total.failed += result.failed
        return total

    async def _questions_failed(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """One notice per failed question set to notify, to the users and role members it
        names (FR-019-05, AC-019-04); the system setting can turn it off or limit channels."""
        total = Result()
        named = [
            q
            for q in data.get("failed_questions") or []
            if q.get("notify_user_ids") or q.get("notify_role_ids")
        ]
        if not named:
            return total
        setting = await system_setting(cur, "question_failed")
        if not setting.enabled or not setting.channels:
            return total
        link = f"/reports/{data['audit_id']}"
        for question in named:
            people = await self.platform.people(
                tenant_id,
                users=question.get("notify_user_ids"),
                roles=question.get("notify_role_ids"),
            )
            people = list({p.user_id or p.email: p for p in people}.values())
            text = question.get("text") or "A question"
            title = f"Question failed: {text}"
            lines = [
                f"{text} was answered {question.get('answer') or 'with a failed answer'}.",
                f"{data.get('checklist_name', '')} at {data.get('location_name', '')} on"
                f" {data.get('audit_date', '')}, report {data.get('report_no', '')}.",
                f"Auditor: {data.get('auditor_name', '')}",
            ]
            notice = Notice(
                event_id=event_id,
                key="question_failed",
                feature="audits",
                name=SYSTEM["question_failed"][1],
                channels=setting.channels,
                item=ItemText(title=title, body=lines[0], link=link),
                email=message(title, lines, absolute(self.origin, link)),
                user_controlled=setting.user_controlled,
            )
            result = await self.sender.deliver(cur, tenant_id, notice, people, now)
            total.in_app += result.in_app
            total.emails += result.emails
            total.skipped += result.skipped
            total.failed += result.failed
        return total

    async def report_ready(
        self, cur: AsyncCursor, tenant_id: str, event_id: str, data: dict[str, Any], now: datetime
    ) -> Result:
        """Distribution rules: the report email to each rule's people (FR-006-31, 33)."""
        await cur.execute(
            "SELECT r.id, r.name, r.recipients, t.subject, t.body"
            " FROM notifications.distribution_rules r"
            " JOIN notifications.templates t ON t.id = r.template_id AND NOT t.archived"
            " WHERE r.active AND NOT r.archived"
            "   AND (cardinality(r.checklist_ids) = 0 OR %s = ANY(r.checklist_ids))"
            "   AND (cardinality(r.location_ids) = 0 OR %s = ANY(r.location_ids))"
            " ORDER BY r.created_at, r.id",
            (data.get("checklist_id"), data.get("location_id")),
        )
        rules = await cur.fetchall()
        if not rules:
            return Result()
        link = absolute(self.origin, data.get("link"))
        values = report_values(data, link)
        total = Result()
        for rule in rules:
            recipients = rule["recipients"] or {}
            people = await self.platform.people(
                tenant_id,
                users=recipients.get("users"),
                roles=recipients.get("roles"),
                location_id=data.get("location_id"),
                hierarchy_level=recipients.get("hierarchy_level"),
            )
            people += [
                Person(user_id=None, name=e, email=e) for e in recipients.get("emails") or []
            ]
            email = render(rule["subject"], rule["body"], values)
            notice = Notice(
                event_id=event_id,
                key="distribution",
                feature="reports",
                name=rule["name"],
                channels=ALL_CHANNELS,
                item=ItemText(
                    title=f"Report {data.get('report_no', '')}: {data.get('location_name', '')}",
                    body=email.subject,
                    link=f"/reports/{data['audit_id']}",
                ),
                email=email,
            )
            result = await self.sender.deliver(cur, tenant_id, notice, people, now)
            total.in_app += result.in_app
            total.emails += result.emails
            total.skipped += result.skipped
            total.failed += result.failed
        return total


def report_values(data: dict[str, Any], link: str | None) -> dict[str, str]:
    """FR-006-32's placeholders from `report.ready`."""
    pct = data.get("percentage")
    return {
        "audit_date": str(data.get("audit_date") or ""),
        "location_code": str(data.get("location_code") or ""),
        "location": str(data.get("location_name") or ""),
        "checklist": str(data.get("checklist_name") or ""),
        "score": "Not scored" if pct is None else f"{pct}%",
        "rating": str(data.get("rating_label") or data.get("rating") or ""),
        "auditor": str(data.get("auditor_name") or ""),
        "report_no": str(data.get("report_no") or ""),
        "report_link": link or "",
        "status": "Submitted",
    }


def _within(values: list[str] | None, value: str | None) -> bool:
    return not values or (value is not None and value in values)


def in_scope(scope: dict[str, Any] | None, data: dict[str, Any]) -> bool:
    """Empty lists mean no restriction (002 plan A6); departments match any of the audit's."""
    scope = scope or {}
    departments = scope.get("department_ids") or []
    return (
        _within(scope.get("company_ids"), data.get("company_id"))
        and _within(scope.get("location_ids"), data.get("location_id"))
        and _within(scope.get("checklist_ids"), data.get("checklist_id"))
        and (not departments or bool(set(departments) & set(data.get("department_ids") or [])))
    )


def triggered(trigger: dict[str, Any] | None, data: dict[str, Any]) -> bool:
    trigger = trigger or {}
    kind = trigger.get("type")
    if kind == "score_below":
        pct = data.get("percentage")
        return pct is not None and float(pct) < float(trigger.get("value", 0))
    if kind == "failed_question":
        failed = {q.get("id") for q in data.get("failed_questions") or []}
        return bool(failed & set(trigger.get("question_ids") or []))
    return False
