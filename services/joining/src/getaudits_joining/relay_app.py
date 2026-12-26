"""Relay app for the joining relay function (033 T3; 005 plan A3).

An EventBridge rule posts to /events every minute; the app publishes `joining.outbox` (the audit
trail feed) to the events topic named by `GETAUDITS_EVENTS_TOPIC_ARN`.

    uvicorn getaudits_joining.relay_app:app    GETAUDITS_DATABASE_URL from the environment
"""

from getaudits_shared.relay import create_relay_app

app = create_relay_app("joining")
