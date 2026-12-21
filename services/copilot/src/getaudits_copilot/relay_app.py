"""Relay app for the copilot relay function (010 T10; 005 plan A3).

An EventBridge rule posts to /events every minute; the app publishes `copilot.outbox`
(`ai.setting_changed`, `ai.allowance_warning` and the activity log for the audit trail) to the
events topic named by `GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_copilot.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("copilot")
